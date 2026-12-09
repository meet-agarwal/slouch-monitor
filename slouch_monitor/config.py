from dataclasses import dataclass
from typing import Optional


@dataclass
class Config:
    camera_index: int = 0
    calibration_seconds: float = 4.0

    # --- Thresholds relative to the user's upright baseline ---
    # Mouth/ears-to-shoulder vertical distance (in shoulder widths) falls below this fraction.
    neck_ratio_threshold: float = 0.80
    # Shoulders / face look this much larger than baseline (leaning toward the screen).
    shoulder_growth_threshold: float = 1.20
    face_growth_threshold: float = 1.15
    # Head pushed forward of the shoulders (depth, in shoulder widths) beyond baseline.
    head_forward_delta: float = 0.30
    # Upper body leaning forward from the hips (degrees beyond baseline). Needs hips in view.
    torso_lean_delta_deg: float = 12.0
    # Face Mesh signals (degrees beyond baseline): head nodding down, neck leaning sideways.
    head_pitch_delta_deg: float = 15.0
    neck_lean_delta_deg: float = 12.0
    # Absolute tilts (degrees).
    max_shoulder_tilt_deg: float = 15.0
    max_head_tilt_deg: float = 20.0

    # --- Alert behaviour ---
    slouch_hold_seconds: float = 3.0
    alert_cooldown_seconds: float = 30.0
    min_visibility: float = 0.5

    show_window: bool = True
    log_path: Optional[str] = None  # CSV of metrics, useful for tuning thresholds
