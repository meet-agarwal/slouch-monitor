"""Pure posture logic (no camera / MediaPipe dependency, so it is easy to test)."""
import math
from dataclasses import dataclass, fields
from typing import Dict, List, Optional, Tuple

from .config import Config

Point3 = Tuple[float, float, float]  # x, y (normalised image, y down), z (depth, smaller = closer)
Landmarks = Dict[str, Point3]

REQUIRED = ["nose", "mouth_left", "mouth_right", "left_eye", "right_eye",
            "left_ear", "right_ear", "left_shoulder", "right_shoulder"]
OPTIONAL = ["left_hip", "right_hip"]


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


def _mid(a: Tuple[float, ...], b: Tuple[float, ...]) -> Tuple[float, ...]:
    return tuple((x + y) / 2 for x, y in zip(a, b))


def _tilt(left: Point3, right: Point3) -> float:
    ang = abs(math.degrees(math.atan2(right[1] - left[1], right[0] - left[0])))
    return min(ang, 180 - ang)


def compute_metrics(lm: Landmarks, world: Optional[Landmarks] = None) -> Optional[Metrics]:
    """lm: image landmarks. world: optional 3D (metric) landmarks for depth-based metrics."""
    if any(k not in lm for k in REQUIRED):
        return None
    ls, rs = lm["left_shoulder"], lm["right_shoulder"]
    width = math.hypot(ls[0] - rs[0], ls[1] - rs[1])
    face = math.hypot(lm["left_eye"][0] - lm["right_eye"][0], lm["left_eye"][1] - lm["right_eye"][1])
    if width < 1e-6 or face < 1e-6:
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

    return Metrics(
        neck_ratio=(sh_mid_y - mouth_y) / width,
        ear_ratio=(sh_mid_y - ear_y) / width,
        shoulder_width=width,
        face_width=face,
        shoulder_tilt_deg=_tilt(ls, rs),
        head_tilt_deg=_tilt(lm["left_ear"], lm["right_ear"]),
        head_forward=head_forward,
        torso_lean_deg=torso_lean,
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

    if drop(m.neck_ratio, "neck_ratio", cfg.neck_ratio_threshold) or \
            drop(m.ear_ratio, "ear_ratio", cfg.neck_ratio_threshold):
        r.append("head dropped / neck bent")
    if grow(m.shoulder_width, "shoulder_width", cfg.shoulder_growth_threshold) or \
            grow(m.face_width, "face_width", cfg.face_growth_threshold):
        r.append("leaning toward screen")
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
