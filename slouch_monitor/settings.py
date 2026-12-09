import json
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import Config
from .paths import app_dir

# How strict detection is. "medium" = Config defaults.
PRESETS = {
    "low": dict(neck_ratio_threshold=0.72, shoulder_growth_threshold=1.30, face_growth_threshold=1.25,
                head_forward_delta=0.40, head_pitch_delta_deg=20.0, neck_lean_delta_deg=18.0,
                max_shoulder_tilt_deg=20.0, max_head_tilt_deg=28.0),
    "medium": {},
    "high": dict(neck_ratio_threshold=0.86, shoulder_growth_threshold=1.12, face_growth_threshold=1.08,
                 head_forward_delta=0.20, head_pitch_delta_deg=10.0, neck_lean_delta_deg=8.0,
                 max_shoulder_tilt_deg=11.0, max_head_tilt_deg=15.0),
}


@dataclass
class Settings:
    sensitivity: str = "medium"        # low | medium | high
    hold_seconds: float = 3.0          # bad posture must last this long before an alert
    cooldown_seconds: float = 60.0     # minimum gap between alerts
    sound: bool = True
    camera_index: int = 0
    quiet_enabled: bool = False        # no alerts during quiet hours
    quiet_start: str = "22:00"
    quiet_end: str = "07:00"
    break_minutes: int = 0             # 0 = off; otherwise "take a break" reminder
    autostart: bool = False            # start with Windows
    first_run_done: bool = False

    @staticmethod
    def path() -> Path:
        return app_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(cls.path().read_text())
            known = {f.name for f in fields(cls)}
            s = cls(**{k: v for k, v in data.items() if k in known})
        except (OSError, ValueError, TypeError):
            s = cls()
        if s.sensitivity not in PRESETS:
            s.sensitivity = "medium"
        return s

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2))

    def to_config(self) -> Config:
        cfg = Config(camera_index=self.camera_index, slouch_hold_seconds=self.hold_seconds,
                     alert_cooldown_seconds=self.cooldown_seconds)
        for k, v in PRESETS.get(self.sensitivity, {}).items():
            setattr(cfg, k, v)
        return cfg


def _minutes(hhmm: str) -> Optional[int]:
    try:
        h, m = hhmm.split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def in_quiet_hours(s: Settings, now: Optional[datetime] = None) -> bool:
    if not s.quiet_enabled:
        return False
    start, end = _minutes(s.quiet_start), _minutes(s.quiet_end)
    if start is None or end is None or start == end:
        return False
    now = now or datetime.now()
    cur = now.hour * 60 + now.minute
    return start <= cur < end if start < end else (cur >= start or cur < end)
