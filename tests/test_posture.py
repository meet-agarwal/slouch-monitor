from slouch_monitor.config import Config
from slouch_monitor.posture import Baseline, SlouchTracker, classify, compute_metrics


def pose(nose_y=0.30, mouth_y=0.36, ear_y=0.30, sw=0.20, eye=0.06, sh_tilt=0.0, ear_tilt=0.0):
    sh_y = 0.6
    return {
        "nose": (0.5, nose_y, 0), "mouth_left": (0.48, mouth_y, 0), "mouth_right": (0.52, mouth_y, 0),
        "left_eye": (0.5 - eye / 2, nose_y - 0.03, 0), "right_eye": (0.5 + eye / 2, nose_y - 0.03, 0),
        "left_ear": (0.44, ear_y - ear_tilt, 0), "right_ear": (0.56, ear_y + ear_tilt, 0),
        "left_shoulder": (0.5 - sw / 2, sh_y - sh_tilt, 0), "right_shoulder": (0.5 + sw / 2, sh_y + sh_tilt, 0),
    }


def world(ear_z=0.0, hip_z=0.0, sh_z=0.0):
    return {
        "left_ear": (-0.08, -0.5, ear_z), "right_ear": (0.08, -0.5, ear_z),
        "left_shoulder": (-0.18, -0.3, sh_z), "right_shoulder": (0.18, -0.3, sh_z),
        "left_hip": (-0.1, 0.2, hip_z), "right_hip": (0.1, 0.2, hip_z),
    }


def base(lm=None, w=None):
    b = Baseline()
    b.add(compute_metrics(lm or pose(), w or world()))
    assert b.finish()
    return b


def check(lm, w=None, b=None):
    return classify(compute_metrics(lm, w), b or base(), Config())


def test_upright_is_ok():
    assert check(pose(), world())[0] is False


def test_missing_landmarks_returns_none():
    lm = pose()
    del lm["left_ear"]
    assert compute_metrics(lm) is None


def test_head_drop():
    ok, why = check(pose(nose_y=0.42, mouth_y=0.48, ear_y=0.42))
    assert ok and "head dropped" in why


def test_leaning_toward_screen_via_face_size():
    ok, why = check(pose(eye=0.08))
    assert ok and "leaning toward" in why


def test_head_pushed_forward_uses_depth():
    ok, why = check(pose(), world(ear_z=-0.20))   # ears much closer to camera than shoulders
    assert ok and "head pushed forward" in why


def test_torso_lean_uses_hips():
    ok, why = check(pose(), world(sh_z=-0.25))    # shoulders ahead of hips
    assert ok and "torso" in why


def test_sideways_and_head_tilt():
    assert "sideways" in check(pose(sh_tilt=0.05))[1]
    assert "head tilted" in check(pose(ear_tilt=0.05))[1]


def test_works_without_world_or_hips():
    b = base(pose(), None)
    assert classify(compute_metrics(pose(), None), b, Config())[0] is False


def test_tracker_debounce_and_cooldown():
    t = SlouchTracker(Config(slouch_hold_seconds=3, alert_cooldown_seconds=30))
    assert not t.update(True, 0)
    assert not t.update(True, 2)
    assert t.update(True, 3)
    assert not t.update(True, 10)
    assert not t.update(False, 11)
    assert not t.update(True, 40)
    assert t.update(True, 43)
