"""Entry point: python -m slouch_monitor"""
import argparse
import csv
import time
from dataclasses import asdict
from typing import Dict, Optional

import cv2
import mediapipe as mp

from .alerts import notify
from .config import Config
from .posture import FACE_KEYS, OPTIONAL, REQUIRED, Baseline, Landmarks, SlouchTracker, classify, compute_metrics

PL = mp.solutions.pose.PoseLandmark
IDS = {
    "nose": PL.NOSE, "left_eye": PL.LEFT_EYE, "right_eye": PL.RIGHT_EYE,
    "mouth_left": PL.MOUTH_LEFT, "mouth_right": PL.MOUTH_RIGHT,
    "left_ear": PL.LEFT_EAR, "right_ear": PL.RIGHT_EAR,
    "left_shoulder": PL.LEFT_SHOULDER, "right_shoulder": PL.RIGHT_SHOULDER,
    "left_hip": PL.LEFT_HIP, "right_hip": PL.RIGHT_HIP,
}


# Face Mesh indices: forehead, chin, nose tip, cheek edges, upper/lower inner lip.
FACE_IDS = {"forehead": 10, "chin": 152, "nose_tip": 1, "cheek_left": 234,
            "cheek_right": 454, "lip_top": 13, "lip_bottom": 14}


def extract_face(face_landmarks) -> Landmarks:
    return {k: (face_landmarks.landmark[i].x, face_landmarks.landmark[i].y, face_landmarks.landmark[i].z)
            for k, i in FACE_IDS.items()}


def parse_args() -> Config:
    d = Config()
    p = argparse.ArgumentParser(description="Real-time slouch detection")
    p.add_argument("--camera", type=int, default=d.camera_index)
    p.add_argument("--hold", type=float, default=d.slouch_hold_seconds, help="seconds of bad posture before alert")
    p.add_argument("--cooldown", type=float, default=d.alert_cooldown_seconds, help="seconds between alerts")
    p.add_argument("--no-window", action="store_true", help="run without the preview window")
    p.add_argument("--log", metavar="CSV", help="write metrics to a CSV file (for tuning thresholds)")
    a = p.parse_args()
    return Config(camera_index=a.camera, slouch_hold_seconds=a.hold, alert_cooldown_seconds=a.cooldown,
                  show_window=not a.no_window, log_path=a.log)


def extract(landmarks, min_vis: float, keys) -> Landmarks:
    out: Landmarks = {}
    for k in keys:
        p = landmarks.landmark[IDS[k]]
        if p.visibility >= min_vis:
            out[k] = (p.x, p.y, p.z)
    return out


def main() -> None:
    cfg = parse_args()
    cap = cv2.VideoCapture(cfg.camera_index)
    if not cap.isOpened():
        raise SystemExit("Could not open camera. Check camera permission and --camera index.")

    print("Camera is used only locally; frames are never saved. Press 'q' to quit, 'c' to recalibrate.")
    pose = mp.solutions.pose.Pose(min_detection_confidence=0.5, min_tracking_confidence=0.5)
    face_mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, min_detection_confidence=0.5,
                                                min_tracking_confidence=0.5)
    draw = mp.solutions.drawing_utils

    log_file = writer = None
    if cfg.log_path:
        log_file = open(cfg.log_path, "w", newline="")

    base = Baseline()
    calibrating, cal_start = True, time.time()
    tracker = SlouchTracker(cfg)
    status, color = "Calibrating: sit upright", (0, 200, 255)
    lines = []

    while cap.isOpened():
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = pose.process(rgb)
        face_res = face_mesh.process(rgb)
        face = (extract_face(face_res.multi_face_landmarks[0])
                if face_res.multi_face_landmarks else None)
        now = time.time()

        metrics = None
        if res.pose_landmarks:
            lm = extract(res.pose_landmarks, cfg.min_visibility, REQUIRED + OPTIONAL)
            world = (extract(res.pose_world_landmarks, cfg.min_visibility, REQUIRED + OPTIONAL)
                     if res.pose_world_landmarks else None)
            metrics = compute_metrics(lm, world, face)
            if cfg.show_window:
                draw.draw_landmarks(frame, res.pose_landmarks, mp.solutions.pose.POSE_CONNECTIONS)
                if face:
                    h, w = frame.shape[:2]
                    for pt in face.values():
                        cv2.circle(frame, (int(pt[0] * w), int(pt[1] * h)), 3, (255, 200, 0), -1)
                    sm = ((lm["left_shoulder"][0] + lm["right_shoulder"][0]) / 2 * w,
                          (lm["left_shoulder"][1] + lm["right_shoulder"][1]) / 2 * h) \
                        if "left_shoulder" in lm and "right_shoulder" in lm else None
                    if sm:  # neck line: chin -> shoulder midpoint
                        cv2.line(frame, (int(face["chin"][0] * w), int(face["chin"][1] * h)),
                                 (int(sm[0]), int(sm[1])), (255, 200, 0), 2)

        reason, slouching = "", False
        if metrics is None:
            status, color = "Move into view (head + shoulders)", (0, 165, 255)
            tracker.update(False, now)
            lines = []
        else:
            if calibrating:
                base.add(metrics)
                if now - cal_start >= cfg.calibration_seconds and base.finish():
                    calibrating = False
                    print("Calibration complete.")
            else:
                slouching, reason = classify(metrics, base, cfg)
                status, color = ((f"Slouching: {reason}", (0, 0, 255)) if slouching
                                 else ("Good posture", (0, 200, 0)))
                if tracker.update(slouching, now):
                    notify(f"You are slouching ({reason}). Sit upright!")
            lines = [f"{k}: {v:.2f}" for k, v in asdict(metrics).items() if v is not None]

            if log_file:
                row = {"time": round(now, 2), "slouching": int(slouching), "reason": reason, **asdict(metrics)}
                if writer is None:
                    writer = csv.DictWriter(log_file, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)

        if cfg.show_window:
            panel_h = 45 + 20 * len(lines)
            overlay = frame.copy()
            cv2.rectangle(overlay, (0, 0), (330, panel_h), (0, 0, 0), -1)
            frame = cv2.addWeighted(overlay, 0.6, frame, 0.4, 0)
            cv2.putText(frame, status, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            for i, t in enumerate(lines):
                cv2.putText(frame, t, (10, 55 + 20 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            cv2.imshow("Slouch Monitor", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("c"):
                base, calibrating, cal_start = Baseline(), True, time.time()
        else:
            time.sleep(0.03)

    cap.release()
    cv2.destroyAllWindows()
    pose.close()
    face_mesh.close()
    if log_file:
        log_file.close()


if __name__ == "__main__":
    main()
