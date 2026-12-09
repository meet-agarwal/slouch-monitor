import subprocess
import sys


def notify(message: str, title: str = "Slouch Monitor", sound: bool = True) -> None:
    """Desktop notification: Windows toast, macOS banner, Linux notify-send; else terminal bell."""
    try:
        if sys.platform == "win32":
            try:
                from winotify import Notification, audio
                toast = Notification(app_id="Slouch Monitor", title=title, msg=message, duration="short")
                if sound:
                    toast.set_audio(audio.Default, loop=False)
                toast.show()
            except ImportError:
                if sound:
                    import winsound
                    winsound.MessageBeep()
            return
        if sys.platform == "darwin":
            snd = ' sound name "Ping"' if sound else ""
            script = f'display notification "{message}" with title "{title}"{snd}'
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
            return
        if sys.platform.startswith("linux"):
            subprocess.run(["notify-send", title, message], check=False, timeout=5)
            return
    except (OSError, subprocess.SubprocessError):
        pass
    print(f"\a[{title}] {message}")
