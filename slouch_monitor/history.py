import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .paths import app_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (day TEXT, hour INTEGER, good REAL DEFAULT 0, slouch REAL DEFAULT 0,
                                  absent REAL DEFAULT 0, PRIMARY KEY (day, hour));
CREATE TABLE IF NOT EXISTS alerts (ts TEXT, reason TEXT);
"""


@dataclass
class DaySummary:
    good_s: float = 0.0
    slouch_s: float = 0.0
    alerts: int = 0
    hourly: List[Tuple[float, float]] = field(default_factory=lambda: [(0.0, 0.0)] * 24)

    @property
    def score(self) -> Optional[int]:
        total = self.good_s + self.slouch_s
        return round(100 * self.good_s / total) if total > 0 else None


class History:
    """Local-only usage history. Stores seconds per posture state, never images."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else app_dir() / "history.db"
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5)

    def add_usage(self, stats: Dict[str, float], when: Optional[datetime] = None) -> None:
        good, slouch, absent = stats.get("good", 0), stats.get("slouching", 0), stats.get("no_person", 0)
        if not (good or slouch or absent):
            return
        when = when or datetime.now()
        with self._conn() as c:
            c.execute("INSERT OR IGNORE INTO usage (day, hour) VALUES (?, ?)", (when.date().isoformat(), when.hour))
            c.execute("UPDATE usage SET good = good + ?, slouch = slouch + ?, absent = absent + ? "
                      "WHERE day = ? AND hour = ?", (good, slouch, absent, when.date().isoformat(), when.hour))

    def add_alert(self, reason: str, when: Optional[datetime] = None) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO alerts VALUES (?, ?)", ((when or datetime.now()).isoformat(), reason))

    def day_summary(self, day: Optional[date] = None) -> DaySummary:
        d = (day or date.today()).isoformat()
        s = DaySummary()
        hourly = [(0.0, 0.0)] * 24
        with self._conn() as c:
            for hour, good, slouch in c.execute("SELECT hour, good, slouch FROM usage WHERE day = ?", (d,)):
                hourly[hour] = (good, slouch)
                s.good_s += good
                s.slouch_s += slouch
            s.alerts = c.execute("SELECT COUNT(*) FROM alerts WHERE ts LIKE ?", (d + "%",)).fetchone()[0]
        s.hourly = hourly
        return s
