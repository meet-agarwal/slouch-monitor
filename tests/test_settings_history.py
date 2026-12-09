from datetime import date, datetime

from slouch_monitor.history import History
from slouch_monitor.settings import Settings, in_quiet_hours


def test_settings_roundtrip_and_corrupt_file():
    s = Settings(sensitivity="high", break_minutes=30)
    s.save()
    assert Settings.load().sensitivity == "high"
    Settings.path().write_text("{not json")
    assert Settings.load() == Settings()                # falls back to defaults
    Settings.path().write_text('{"sensitivity": "bogus", "unknown": 1}')
    assert Settings.load().sensitivity == "medium"


def test_presets_change_thresholds():
    lo, hi = Settings(sensitivity="low").to_config(), Settings(sensitivity="high").to_config()
    assert lo.neck_ratio_threshold < Settings().to_config().neck_ratio_threshold < hi.neck_ratio_threshold


def test_quiet_hours_overnight_and_same_day():
    s = Settings(quiet_enabled=True, quiet_start="22:00", quiet_end="07:00")
    assert in_quiet_hours(s, datetime(2026, 1, 1, 23, 0)) and in_quiet_hours(s, datetime(2026, 1, 1, 6, 0))
    assert not in_quiet_hours(s, datetime(2026, 1, 1, 12, 0))
    assert not in_quiet_hours(Settings(quiet_enabled=False), datetime(2026, 1, 1, 23, 0))
    assert not in_quiet_hours(Settings(quiet_enabled=True, quiet_start="bad"), datetime(2026, 1, 1, 23, 0))


def test_history_summary():
    h = History()
    when = datetime.now().replace(hour=10)
    h.add_usage({"good": 90, "slouching": 30}, when)
    h.add_usage({"good": 10}, when)
    h.add_alert("head dropped", when)
    d = h.day_summary(date.today())
    assert d.good_s == 100 and d.slouch_s == 30 and d.alerts == 1 and d.score == 77
    assert d.hourly[10] == (100, 30)
    assert History().day_summary(date(2000, 1, 1)).score is None
