# Slouch Monitor

Real-time slouch detection for students using a laptop/desktop webcam
(Python, OpenCV, MediaPipe Pose, NumPy). Based on the project logbook.

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Run
```bash
python -m slouch_monitor            # preview window; q = quit, c = recalibrate
python -m slouch_monitor --hold 5 --cooldown 60 --no-window
```
Sit upright for ~4 seconds at start: this sets your personal baseline. A desktop
notification fires when any slouch signal lasts longer than `--hold` seconds; alerts are
rate-limited by `--cooldown`. Add `--log session.csv` to record every metric for tuning.

## Tracked data points
| Metric | Landmarks | Catches |
|---|---|---|
| neck_ratio | mouth, shoulders | head dropping / neck bending |
| ear_ratio | ears, shoulders | head dropping (steadier than the mouth) |
| shoulder_width | shoulders | leaning toward the screen |
| face_width | eyes | leaning toward the screen |
| shoulder_tilt_deg | shoulders | leaning sideways |
| head_tilt_deg | ears | head tilted sideways |
| chin_ratio | chin (Face Mesh), shoulders | neck compressing / head sinking |
| lips_ratio | lips (Face Mesh), shoulders | head dropping, more precise than pose mouth |
| face_height, jaw_width | forehead, chin, cheeks | leaning toward the screen |
| head_pitch_deg | forehead + chin depth | head tilted down / chin tucked |
| neck_lean_deg | chin -> shoulder midpoint line | neck leaning sideways |
| head_forward | ears + shoulders depth (3D world) | forward head posture |
| torso_lean_deg | hips + shoulders depth (3D world) | torso leaning forward (only if hips are visible) |

The neck itself has no landmark; it is measured as the chin-to-shoulder-midpoint line.
Depth metrics need MediaPipe's 3D world landmarks; the hip metric is skipped automatically
on laptop cameras that cannot see the hips.

## Test
```bash
pytest
```

## Privacy
The camera is used only locally. Frames are never saved or sent anywhere.

## Layout
- `slouch_monitor/posture.py` posture metrics, classification, debounce (unit tested)
- `slouch_monitor/main.py` camera loop, calibration, overlay
- `slouch_monitor/alerts.py` desktop notifications
- `slouch_monitor/config.py` thresholds
