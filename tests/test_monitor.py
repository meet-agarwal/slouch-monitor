from slouch_monitor.config import Config, exit_config
from slouch_monitor.monitor import Monitor, State
from slouch_monitor.posture import Smoother, compute_metrics
from tests.test_posture import face, pose, world

GOOD = compute_metrics(pose(), world(), face())
BAD = compute_metrics(pose(nose_y=0.42, mouth_y=0.48, ear_y=0.42), world(), face(chin_y=0.52))


def make(**kw):
    alerts, breaks = [], []
    cfg = Config(calibration_seconds=2, slouch_hold_seconds=2, alert_cooldown_seconds=30, smooth_seconds=0.3, **kw)
    return Monitor(cfg, on_alert=alerts.append, on_break=lambda: breaks.append(1)), alerts, breaks


def run(mon, metrics, start, seconds, step=0.25, **kw):
    t, st = start, None
    while t < start + seconds:
        st = mon.feed(metrics, t, **kw)
        t += step
    return st, t


def calibrated(mon):
    st, t = run(mon, GOOD, 0, 3)
    assert st.state == State.GOOD
    return t


def test_calibration_then_good():
    mon, *_ = make()
    st, _ = run(mon, GOOD, 0, 1)
    assert st.state == State.CALIBRATING and 0 < st.progress < 1
    st, _ = run(mon, GOOD, 1, 3)
    assert st.state == State.GOOD


def test_calibration_only_counts_time_with_person():
    mon, *_ = make()
    run(mon, None, 0, 5)
    assert mon.feed(GOOD, 5.1).state == State.CALIBRATING


def test_slouch_alerts_after_hold_then_respects_cooldown():
    mon, alerts, _ = make()
    t = calibrated(mon)
    st, t = run(mon, BAD, t, 1)
    assert st.state == State.SLOUCHING and not alerts   # not held long enough yet
    _, t = run(mon, BAD, t, 2)
    assert len(alerts) == 1
    run(mon, BAD, t, 10)
    assert len(alerts) == 1                            # cooldown


def test_quiet_hours_suppress_alerts():
    mon, alerts, _ = make()
    t = calibrated(mon)
    st, _ = run(mon, BAD, t, 6, alerts_allowed=False)
    assert st.state == State.SLOUCHING and not alerts


def test_no_person_and_recovery():
    mon, *_ = make()
    t = calibrated(mon)
    assert mon.feed(None, t).state == State.NO_PERSON
    st, _ = run(mon, GOOD, t + 0.25, 1)
    assert st.state == State.GOOD


def test_pause_resume_snooze():
    mon, alerts, _ = make()
    t = calibrated(mon)
    mon.pause()
    assert mon.feed(BAD, t).state == State.PAUSED and mon.is_inactive(t)
    mon.resume()
    mon.snooze(1, t)
    assert mon.feed(BAD, t + 1).state == State.SNOOZED
    assert mon.feed(GOOD, t + 61).state == State.GOOD


def test_recalibrate_restarts():
    mon, *_ = make()
    t = calibrated(mon)
    mon.recalibrate()
    assert mon.feed(GOOD, t).state == State.CALIBRATING


def test_break_reminder():
    mon, _, breaks = make()
    mon.update_config(mon.cfg, break_minutes=1)
    t = calibrated(mon)
    run(mon, GOOD, t, 70)
    assert len(breaks) == 1


def test_stats_accumulate_and_drain():
    mon, *_ = make()
    t = calibrated(mon)
    run(mon, BAD, t, 3)
    s = mon.drain_stats()
    assert s["good"] > 0 and s["slouching"] > 0 and mon.drain_stats() == {}


def test_hysteresis_exit_is_stricter_than_entry():
    c = Config()
    e = exit_config(c)
    assert e.neck_ratio_threshold > c.neck_ratio_threshold
    assert e.shoulder_growth_threshold < c.shoulder_growth_threshold


def test_smoother_rejects_single_frame_glitch():
    s = Smoother(1.0)
    for i in range(5):
        out = s.add(GOOD, i * 0.1)
    out = s.add(BAD, 0.5)                               # one glitch frame
    assert abs(out.neck_ratio - GOOD.neck_ratio) < 1e-9
