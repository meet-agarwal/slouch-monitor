"""Pure posture logic (no camera / MediaPipe dependency, so it is easy to test)."""
import math
import statistics
from collections import deque
from dataclasses import dataclass, fields
from typing import Dict, List, Optional, Tuple

from .config import Config

Point3 = Tuple[float, float, float]  # x, y (normalised image, y down), z (depth, smaller = closer)
Landmarks = Dict[str, Point3]

REQUIRED = ["nose", "mouth_left", "mouth_right", "left_eye", "right_eye",
            "left_ear", "right_ear", "left_shoulder", "right_shoulder"]
OPTIONAL = ["left_hip", "right_hip"]
FACE_KEYS = ["forehead", "chin", "nose_tip", "cheek_left", "cheek_right", "lip_top", "lip_bottom"]


@dataclass
class Metrics:
    neck_ratio: float                 # mouth-mid -> shoulder-mid vertical gap / shoulder width
    ear_ratio: float                  # ear-mid -> shoulder-mid vertical gap / shoulder width
    shoulder_width: float             # image-space shoulder distance (grows when leaning in)
    face_width: float                 # eye-to-eye distance (grows when closer to the screen)
    shoulder_tilt_deg: float          # sideways lean of the shoulder line
    head_tilt_deg: float              # sideways tilt of the ear line
    head_forward: Optional[float]     # ears ahead of shoulders in depth, in shoulder widths
    torso_lean_deg: Optional[float]   # forward lean of hips->shoulders (needs hips visible)
    # --- Face Mesh based (None if no face mesh supplied) ---
    chin_ratio: Optional[float] = None     # chin -> shoulder-mid vertical gap / shoulder width (neck length)
    lips_ratio: Optional[float] = None     # lips -> shoulder-mid vertical gap / shoulder width
    face_height: Optional[float] = None    # forehead -> chin (grows when closer to the screen)
    jaw_width: Optional[float] = None      # cheek-to-cheek width (grows when closer to the screen)
    head_pitch_deg: Optional[float] = None # nod: negative = chin tucked / looking down
    neck_lean_deg: Optional[float] = None  # shoulder-mid -> chin line vs vertical (neck leaning sideways)


def _mid(a: Tuple[float, ...], b: Tuple[float, ...]) -> Tuple[float, ...]:
    return tuple((x + y) / 2 for x, y in zip(a, b))


def _tilt(left: Point3, right: Point3) -> float:
    ang = abs(math.degrees(math.atan2(right[1] - left[1], right[0] - left[0])))
    return min(ang, 180 - ang)


def compute_metrics(lm: Landmarks, world: Optional[Landmarks] = None,
                    face: Optional[Landmarks] = None) -> Optional[Metrics]:
    """lm: pose landmarks. world: optional 3D pose landmarks. face: optional Face Mesh points."""
    if any(k not in lm for k in REQUIRED):
        return None
    ls, rs = lm["left_shoulder"], lm["right_shoulder"]
    width = math.hypot(ls[0] - rs[0], ls[1] - rs[1])
    eye_dist = math.hypot(lm["left_eye"][0] - lm["right_eye"][0], lm["left_eye"][1] - lm["right_eye"][1])
    if width < 1e-6 or eye_dist < 1e-6:
        return None

    sh_mid_y = (ls[1] + rs[1]) / 2
    mouth_y = _mid(lm["mouth_left"], lm["mouth_right"])[1]
    ear_y = _mid(lm["left_ear"], lm["right_ear"])[1]

    head_forward = torso_lean = None
    if world and all(k in world for k in ("left_ear", "right_ear", "left_shoulder", "right_shoulder")):
        w = world
        w_width = math.dist(w["left_shoulder"], w["right_shoulder"])
        if w_width > 1e-6:
            ear_z = _mid(w["left_ear"], w["right_ear"])[2]
            sh_z = _mid(w["left_shoulder"], w["right_shoulder"])[2]
            head_forward = (sh_z - ear_z) / w_width  # positive = head ahead of shoulders
        if all(k in w for k in OPTIONAL):
            hip = _mid(w["left_hip"], w["right_hip"])
            sh = _mid(w["left_shoulder"], w["right_shoulder"])
            torso_lean = math.degrees(math.atan2(hip[2] - sh[2], abs(hip[1] - sh[1]) + 1e-9))

    extra: Dict[str, Optional[float]] = {}
    if face and all(k in face for k in FACE_KEYS):
        fh, chin = face["forehead"], face["chin"]
        sh_mid_x = (ls[0] + rs[0]) / 2
        lips_y = (face["lip_top"][1] + face["lip_bottom"][1]) / 2
        extra = dict(
            chin_ratio=(sh_mid_y - chin[1]) / width,
            lips_ratio=(sh_mid_y - lips_y) / width,
            face_height=math.hypot(chin[0] - fh[0], chin[1] - fh[1]),
            jaw_width=math.hypot(face["cheek_left"][0] - face["cheek_right"][0],
                                 face["cheek_left"][1] - face["cheek_right"][1]),
            head_pitch_deg=math.degrees(math.atan2(fh[2] - chin[2], chin[1] - fh[1])),
            neck_lean_deg=math.degrees(math.atan2(chin[0] - sh_mid_x, sh_mid_y - chin[1])),
        )

    return Metrics(
        neck_ratio=(sh_mid_y - mouth_y) / width,
        ear_ratio=(sh_mid_y - ear_y) / width,
        shoulder_width=width,
        face_width=eye_dist,
        shoulder_tilt_deg=_tilt(ls, rs),
        head_tilt_deg=_tilt(lm["left_ear"], lm["right_ear"]),
        head_forward=head_forward,
        torso_lean_deg=torso_lean,
        **extra,
    )


class Baseline:
    """Averages upright-posture samples; optional metrics are averaged over frames that had them."""

    def __init__(self) -> None:
        self._samples: List[Metrics] = []
        self.values: Dict[str, Optional[float]] = {}

    def add(self, m: Metrics) -> None:
        self._samples.append(m)

    def finish(self) -> bool:
        if not self._samples:
            return False
        for f in fields(Metrics):
            vals = [getattr(s, f.name) for s in self._samples if getattr(s, f.name) is not None]
            self.values[f.name] = sum(vals) / len(vals) if vals else None
        return True

    def get(self, name: str) -> Optional[float]:
        return self.values.get(name)


def classify(m: Metrics, base: Baseline, cfg: Config) -> Tuple[bool, str]:
    """Return (is_slouching, reasons joined by '; ')."""
    r: List[str] = []

    def drop(cur: float, name: str, frac: float) -> bool:
        b = base.get(name)
        return b is not None and b > 0 and cur < b * frac

    def grow(cur: float, name: str, frac: float) -> bool:
        b = base.get(name)
        return b is not None and b > 0 and cur > b * frac

    def val_drop(cur: Optional[float], name: str) -> bool:
        return cur is not None and drop(cur, name, cfg.neck_ratio_threshold)

    def val_grow(cur: Optional[float], name: str, frac: float) -> bool:
        return cur is not None and grow(cur, name, frac)

    if drop(m.neck_ratio, "neck_ratio", cfg.neck_ratio_threshold) or \
            drop(m.ear_ratio, "ear_ratio", cfg.neck_ratio_threshold) or \
            val_drop(m.chin_ratio, "chin_ratio") or val_drop(m.lips_ratio, "lips_ratio"):
        r.append("head dropped / neck bent")
    if grow(m.shoulder_width, "shoulder_width", cfg.shoulder_growth_threshold) or \
            grow(m.face_width, "face_width", cfg.face_growth_threshold) or \
            val_grow(m.face_height, "face_height", cfg.face_growth_threshold) or \
            val_grow(m.jaw_width, "jaw_width", cfg.face_growth_threshold):
        r.append("leaning toward screen")
    b = base.get("head_pitch_deg")
    if m.head_pitch_deg is not None and b is not None and b - m.head_pitch_deg > cfg.head_pitch_delta_deg:
        r.append("head tilted down")
    b = base.get("neck_lean_deg")
    if m.neck_lean_deg is not None and b is not None and abs(m.neck_lean_deg - b) > cfg.neck_lean_delta_deg:
        r.append("neck leaning sideways")
    b = base.get("head_forward")
    if m.head_forward is not None and b is not None and m.head_forward - b > cfg.head_forward_delta:
        r.append("head pushed forward")
    b = base.get("torso_lean_deg")
    if m.torso_lean_deg is not None and b is not None and m.torso_lean_deg - b > cfg.torso_lean_delta_deg:
        r.append("torso leaning forward")
    if m.shoulder_tilt_deg > cfg.max_shoulder_tilt_deg:
        r.append("leaning sideways")
    if m.head_tilt_deg > cfg.max_head_tilt_deg:
        r.append("head tilted")
    return bool(r), "; ".join(r)


class SlouchTracker:
    """Debounces slouch detection and rate-limits alerts."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self._bad_since: Optional[float] = None
        self._last_alert: float = -1e18

    def update(self, slouching: bool, now: float) -> bool:
        if not slouching:
            self._bad_since = None
            return False
        if self._bad_since is None:
            self._bad_since = now
        held = now - self._bad_since >= self.cfg.slouch_hold_seconds
        cooled = now - self._last_alert >= self.cfg.alert_cooldown_seconds
        if held and cooled:
            self._last_alert = now
            return True
        return False


class Smoother:
    """Median filter over a sliding time window; robust to single-frame landmark glitches."""

    def __init__(self, seconds: float = 1.0) -> None:
        self.seconds = seconds
        self._buf: "deque[Tuple[float, Metrics]]" = deque()

    def clear(self) -> None:
        self._buf.clear()

    def add(self, m: Metrics, now: float) -> Metrics:
        self._buf.append((now, m))
        while self._buf and now - self._buf[0][0] > self.seconds:
            self._buf.popleft()
        out = {}
        for f in fields(Metrics):
            vals = [getattr(x, f.name) for _, x in self._buf if getattr(x, f.name) is not None]
            out[f.name] = statistics.median(vals) if vals else None
        return Metrics(**out)
