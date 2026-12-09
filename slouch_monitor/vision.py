import cv2
import mediapipe as mp

from .posture import Landmarks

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


def extract(landmarks, min_vis: float, keys) -> Landmarks:
    out: Landmarks = {}
    for k in keys:
        p = landmarks.landmark[IDS[k]]
        if p.visibility >= min_vis:
            out[k] = (p.x, p.y, p.z)
    return out


def extract_face(face_landmarks) -> Landmarks:
    lm = face_landmarks.landmark
    return {k: (lm[i].x, lm[i].y, lm[i].z) for k, i in FACE_IDS.items()}


def draw_overlay(img, pose_landmarks, face, lm, rgb: bool = True) -> None:
    """Draw pose points, face points (chin, forehead, cheeks, lips) and the chin->shoulder neck line."""
    if pose_landmarks is not None:
        mp.solutions.drawing_utils.draw_landmarks(img, pose_landmarks, mp.solutions.pose.POSE_CONNECTIONS)
    if not face:
        return
    h, w = img.shape[:2]
    color = (0, 200, 255) if rgb else (255, 200, 0)
    for pt in face.values():
        cv2.circle(img, (int(pt[0] * w), int(pt[1] * h)), 3, color, -1)
    if lm and "left_shoulder" in lm and "right_shoulder" in lm:
        sx = (lm["left_shoulder"][0] + lm["right_shoulder"][0]) / 2 * w
        sy = (lm["left_shoulder"][1] + lm["right_shoulder"][1]) / 2 * h
        cv2.line(img, (int(face["chin"][0] * w), int(face["chin"][1] * h)), (int(sx), int(sy)), color, 2)
