import os
import sys
from pathlib import Path


def app_dir() -> Path:
    """Per-user data folder (settings + history). Override with SLOUCH_MONITOR_HOME."""
    override = os.environ.get("SLOUCH_MONITOR_HOME")
    if override:
        p = Path(override)
    elif sys.platform == "win32":
        p = Path(os.environ.get("APPDATA", Path.home())) / "SlouchMonitor"
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / "SlouchMonitor"
    else:
        p = Path.home() / ".config" / "slouch-monitor"
    p.mkdir(parents=True, exist_ok=True)
    return p
