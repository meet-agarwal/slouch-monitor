import os

import pytest

tk = pytest.importorskip("tkinter")

# Tk 8.5 (macOS Command Line Tools Python) can hang headless, so this is opt-in: RUN_UI_TESTS=1
pytestmark = pytest.mark.skipif(not os.environ.get("RUN_UI_TESTS"), reason="set RUN_UI_TESTS=1 to run")

from slouch_monitor.monitor import State, Status
from slouch_monitor.settings import Settings


class FakeEngine:
    def __init__(self, settings, **cb):
        self.cb, self.started, self.paused, self.applied = cb, False, False, None

    is_paused = property(lambda self: self.paused)
    def start(self): self.started = True
    def stop(self): self.started = False
    def pause(self): self.paused = True
    def resume(self): self.paused = False
    def snooze(self, m): self.snoozed = m
    def recalibrate(self): self.recal = True
    def apply_settings(self, s): self.applied = s
    def set_preview(self, e): pass
    def get_preview(self): return None


def test_app_lifecycle_with_fake_engine(monkeypatch):
    from slouch_monitor import ui
    monkeypatch.setattr(ui, "USE_TRAY", False)
    monkeypatch.setattr(ui, "notify", lambda *a, **k: None)
    try:
        app = ui.App(engine_factory=FakeEngine, settings=Settings(first_run_done=True))
    except tk.TclError:
        pytest.skip("no display available")
    eng = app.engine
    assert eng.started
    app.q.put(("status", Status(State.SLOUCHING, "head dropped")))
    app.q.put(("alert", "head dropped"))
    app.root.update()
    app._poll()
    assert app.title_lbl.cget("text") == "Slouching"
    assert app.history.day_summary().alerts == 1
    app._cmd("toggle_pause")
    assert eng.paused
    app.v_sens.set("high")
    app._save_settings()
    assert eng.applied.sensitivity == "high" and Settings.load().sensitivity == "high"
    app._refresh_today()
    app.root.update()
    app._quit()
    assert not eng.started
