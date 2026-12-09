import subprocess
import sys


def notify(message: str, title: str = "Slouch Monitor") -> None:
    """Show an instant desktop notification (best effort, falls back to terminal bell)."""
    try:
        if sys.platform == "darwin":
            script = f'display notification "{message}" with title "{title}" sound name "Ping"'
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
            return
        if sys.platform.startswith("linux"):
            subprocess.run(["notify-send", title, message], check=False, timeout=5)
            return
    except (OSError, subprocess.SubprocessError):
        pass
    print(f"\a[{title}] {message}")
