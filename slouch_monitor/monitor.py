"""Camera-free state machine: calibration, smoothing, slouch decision, alerts, stats.
The Engine feeds it one Metrics per frame; it is fully unit-testable."""
import threading
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, Optional

from .config import Config, exit_config
from .posture import Baseline, Metrics, Smoother, SlouchTracker, classify

MAX_DT = 2.0           # ignore gaps longer than this when accumulating time
ABSENT_RESET_S = 120   # leaving for this long counts as a break


class State(str, Enum):
    CALIBRATING = "calibrating"
    GOOD = "good"
    SLOUCHING = "slouching"
    NO_PERSON = "no_person"
    PAUSED = "paused"
    SNOOZED = "snoozed"
    CAMERA_BUSY = "camera_busy"


@dataclass(frozen=True)
class Status:
    state: State
    reason: str = ""
    progress: float = 0.0        # calibration progress 0..1
    snooze_until: float = 0.0


class Monitor:
    def __init__(self, cfg: Config, on_alert: Optional[Callable[[str], None]] = None,
                 on_break: Optional[Callable[[], None]] = None, break_minutes: float = 0) -> None:
        self._lock = threading.RLock()
        self.on_alert = on_alert or (lambda reason: None)
        self.on_break = on_break or (lambda: None)
        self.break_minutes = break_minutes
        self._paused = False
        self._snooze_until = 0.0
        self._stats: Dict[str, float] = {}
        self._last_t: Optional[float] = None
        self._presence = 0.0
        self._absent = 0.0
        self.update_config(cfg, break_minutes)
        self.recalibrate()

    # ----- controls -----
    def update_config(self, cfg: Config, break_minutes: Optional[float] = None) -> None:
        with self._lock:
            self.cfg, self._exit_cfg = cfg, exit_config(cfg)
            if break_minutes is not None:
                self.break_minutes = break_minutes
            if hasattr(self, "_smoother"):
                self._smoother.seconds = cfg.smooth_seconds
                self._tracker.cfg = cfg

    def recalibrate(self) -> None:
        with self._lock:
            self._baseline = Baseline()
            self._smoother = Smoother(self.cfg.smooth_seconds)
            self._tracker = SlouchTracker(self.cfg)
            self._calibrating = True
            self._cal_time = 0.0
            self._cal_frames = 0
            self._slouching = False

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False
        self._snooze_until = 0.0

    def snooze(self, minutes: float, now: float) -> None:
        self._snooze_until = now + minutes * 60

    @property
    def paused(self) -> bool:
        return self._paused

    def is_inactive(self, now: float) -> bool:
        return self._paused or now < self._snooze_until

    def drain_stats(self) -> Dict[str, float]:
        with self._lock:
            out, self._stats = self._stats, {}
            return out

    # ----- per-frame -----
    def _add(self, state: State, dt: float) -> None:
        self._stats[state.value] = self._stats.get(state.value, 0.0) + dt

    def feed(self, metrics: Optional[Metrics], now: float, alerts_allowed: bool = True) -> Status:
        with self._lock:
            dt = 0.0 if self._last_t is None else min(max(now - self._last_t, 0.0), MAX_DT)
            self._last_t = now
            if self._paused:
                return Status(State.PAUSED)
            if now < self._snooze_until:
                return Status(State.SNOOZED, snooze_until=self._snooze_until)

            if metrics is None:
                self._absent += dt
                if self._absent >= ABSENT_RESET_S:
                    self._presence = 0.0
                self._smoother.clear()
                self._slouching = False
                self._tracker.update(False, now)
                self._add(State.NO_PERSON, dt)
                return Status(State.NO_PERSON)

            self._absent = 0.0
            self._presence += dt
            smooth = self._smoother.add(metrics, now)

            if self._calibrating:
                self._cal_time += dt
                self._cal_frames += 1
                self._baseline.add(smooth)
                if self._cal_time >= self.cfg.calibration_seconds and self._cal_frames >= 8 \
                        and self._baseline.finish():
                    self._calibrating = False
                else:
                    self._add(State.CALIBRATING, dt)
                    return Status(State.CALIBRATING,
                                  progress=min(1.0, self._cal_time / max(self.cfg.calibration_seconds, 0.1)))

            if self.break_minutes > 0 and self._presence >= self.break_minutes * 60:
                self._presence = 0.0
                self.on_break()

            cfg = self._exit_cfg if self._slouching else self.cfg
            slouching, reason = classify(smooth, self._baseline, cfg)
            self._slouching = slouching
            if self._tracker.update(slouching and alerts_allowed, now):
                self.on_alert(reason)
            state = State.SLOUCHING if slouching else State.GOOD
            self._add(state, dt)
            return Status(state, reason)
