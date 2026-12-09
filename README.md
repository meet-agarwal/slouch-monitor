# Slouch Monitor

A Windows desktop app that watches your sitting posture through the webcam and gives a
gentle alert when you slouch. Built with Python, OpenCV, MediaPipe (Pose + Face Mesh), Tkinter.

## Run from source
```bash
python -m venv .venv && .venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m slouch_monitor                # the app (tray icon + window)
python -m slouch_monitor --minimized    # start hidden in the tray
python -m slouch_monitor --cli --log session.csv   # developer mode: OpenCV window + CSV of all metrics
```

## Using the app
1. **First run:** read the privacy note, accept, and sit upright for a few seconds (calibration).
2. It then runs from the **system tray** (green = good, red = slouching, grey = paused / can't see you).
   Closing the window keeps monitoring; use tray → *Quit* to exit.
3. **Tray menu / Status tab:** pause (releases the camera), snooze 30 min / 1 h, recalibrate, camera preview.
4. **Settings tab:** sensitivity (low / medium / high), alert delay and cooldown, sound, quiet hours,
   break reminders, camera number, start with Windows.
5. **Today** shows a posture score and an hourly good/slouched chart (stored locally in SQLite).

Settings and history live in `%APPDATA%\SlouchMonitor`.

## How detection works
Each frame yields ~16 measurements (mouth/chin/ears to shoulders, face size, shoulder width, head
nod, neck lean, tilts, depth-based head-forward, torso lean when hips are visible). They are
median-filtered over 1 second, compared with *your own* upright baseline, and a slouch alert fires
only if it lasts longer than the alert delay. Once slouching, you must return clearly to normal
(hysteresis) before it resets, so it doesn't flicker.

| Layer | File |
|---|---|
| Metrics, classification, smoothing | `slouch_monitor/posture.py` |
| State machine (calibration, alerts, stats) | `slouch_monitor/monitor.py` |
| Camera thread | `slouch_monitor/engine.py` |
| Tray + window | `slouch_monitor/ui.py` |
| Settings, history, autostart, toasts | `settings.py`, `history.py`, `autostart.py`, `alerts.py` |

## Build the Windows installer
On a Windows PC with Python 3.10/3.11 (and optionally Inno Setup 6): run `build_windows.bat`.
Output: `dist\SlouchMonitor\SlouchMonitor.exe` and `dist\SlouchMonitor-Setup.exe`.
Unsigned executables trigger a Windows SmartScreen warning ("More info → Run anyway").

## Tests
```bash
pytest                       # logic tests (no camera needed)
RUN_UI_TESTS=1 pytest        # also the Tk UI smoke test (needs a Python with a working Tk 8.6+)
```

## Privacy
Video is processed locally and never saved or sent anywhere. Only seconds spent in good/slouched
posture are stored.
