"""Background camera engine: runs pose + face detection in a thread and drives the Monitor."""
import sys
import threading
import time
from typing import Callable, Optional

import cv2
import mediapipe as mp

from .monitor import Monitor, State, Status
from .posture import OPTIONAL, REQUIRED, compute_metrics
from .settings import Settings, in_quiet_hours
from .vision import draw_overlay, extract, extract_face

TARGET_FPS = 8            # plenty for posture; keeps CPU low
RETRY_CAMERA_S = 5
STATS_FLUSH_S = 10


class Engine:
    def __init__(self, settings: Settings,
                 on_status: Callable[[Status], None],
                 on_alert: Callable[[str], None],
                 on_break: Callable[[], None],
                 on_stats: Callable[[dict], None]) -> None:
        self.settings = settings
        self.monitor = Monitor(settings.to_config(), on_alert=on_alert, on_break=on_break,
                               break_minutes=settings.break_minutes)
        self._on_status, self._on_stats = on_status, on_stats
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._reopen = False
        self._preview = False
        self._frame = None
        self._frame_lock = threading.Lock()

    # ----- controls (safe to call from the UI thread) -----
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="engine", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        self._flush_stats()

    @property
    def is_paused(self) -> bool:
        return self.monitor.paused

    def pause(self) -> None:
        self.monitor.pause()

    def resume(self) -> None:
        self.monitor.resume()

    def snooze(self, minutes: float) -> None:
        self.monitor.snooze(minutes, time.time())

    def recalibrate(self) -> None:
        self.monitor.recalibrate()

    def apply_settings(self, settings: Settings) -> None:
        if settings.camera_index != self.settings.camera_index:
            self._reopen = True
        self.settings = settings
        self.monitor.update_config(settings.to_config(), settings.break_minutes)

    def set_preview(self, enabled: bool) -> None:
        self._preview = enabled
        if not enabled:
            with self._frame_lock:
                self._frame = None

    def get_preview(self):
        with self._frame_lock:
            return self._frame

    # ----- internals -----
    def _flush_stats(self) -> None:
        stats = self.monitor.drain_stats()
        if stats:
            self._on_stats(stats)

    def _open_camera(self):
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.settings.camera_index, backend)
        if not cap.isOpened():
            cap.release()
            return None
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        return cap

    def _run(self) -> None:
        pose = mp.solutions.pose.Pose(model_complexity=0, min_detection_confidence=0.5,
                                      min_tracking_confidence=0.5)
        face_mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, min_detection_confidence=0.5,
                                                    min_tracking_confidence=0.5)
        cap = None
        last_status: Optional[Status] = None
        last_flush = time.time()

        def emit(st: Status) -> None:
            nonlocal last_status
            key = lambda s: (s.state, s.reason, round(s.progress, 1), s.snooze_until)
            if last_status is None or key(st) != key(last_status):
                last_status = st
                self._on_status(st)

        try:
            while not self._stop.is_set():
                loop_start = time.time()
                if self._reopen and cap is not None:
                    cap.release()
                    cap = None
                self._reopen = False

                if self.monitor.is_inactive(loop_start):          # paused / snoozed: free the camera
                    if cap is not None:
                        cap.release()
                        cap = None
                    with self._frame_lock:
                        self._frame = None                          # no stale preview while paused
                    emit(self.monitor.feed(None, loop_start))
                    self._stop.wait(0.3)
                    continue

                if cap is None:
                    cap = self._open_camera()
                    if cap is None:
                        emit(Status(State.CAMERA_BUSY))
                        self._stop.wait(RETRY_CAMERA_S)
                        continue
                ok, frame = cap.read()
                if not ok:
                    cap.release()
                    cap = None
                    emit(Status(State.CAMERA_BUSY))
                    self._stop.wait(RETRY_CAMERA_S)
                    continue

                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res = pose.process(rgb)
                face_res = face_mesh.process(rgb)
                face = (extract_face(face_res.multi_face_landmarks[0])
                        if face_res.multi_face_landmarks else None)

                metrics, lm = None, None
                if res.pose_landmarks:
                    vis = self.monitor.cfg.min_visibility
                    lm = extract(res.pose_landmarks, vis, REQUIRED + OPTIONAL)
                    world = extract(res.pose_world_landmarks, vis, REQUIRED + OPTIONAL) \
                        if res.pose_world_landmarks else None
                    metrics = compute_metrics(lm, world, face)

                now = time.time()
                emit(self.monitor.feed(metrics, now, alerts_allowed=not in_quiet_hours(self.settings)))

                if self._preview:
                    draw_overlay(rgb, res.pose_landmarks, face, lm)
                    small = cv2.resize(rgb, (420, int(420 * rgb.shape[0] / rgb.shape[1])))
                    with self._frame_lock:
                        self._frame = small

                if now - last_flush >= STATS_FLUSH_S:
                    self._flush_stats()
                    last_flush = now
                self._stop.wait(max(0.0, 1 / TARGET_FPS - (time.time() - loop_start)))
        finally:
            if cap is not None:
                cap.release()
            pose.close()
            face_mesh.close()
