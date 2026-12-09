"""Tray icon + Tkinter window. All engine events reach the UI through a queue (Tk is single-threaded)."""
import queue
import sys
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import Callable, Optional

from . import autostart
from .alerts import notify
from .history import History
from .monitor import State, Status
from .settings import PRESETS, Settings

# Tray menu works on Windows/Linux. On macOS pystray needs the main thread, so closing quits there.
USE_TRAY = sys.platform != "darwin"

GREEN, RED, ORANGE, GREY = "#2e9e4f", "#d64545", "#e0953a", "#8a8f98"
LOOK = {
    State.CALIBRATING: ("Calibrating…", ORANGE, "Sit upright and look at the screen. This sets your personal baseline."),
    State.GOOD: ("Good posture", GREEN, "You're sitting well. Keep it up."),
    State.SLOUCHING: ("Slouching", RED, ""),
    State.NO_PERSON: ("Can't see you", GREY, "Keep your head and shoulders in view of the camera."),
    State.PAUSED: ("Paused", GREY, "Monitoring is off and the camera is released."),
    State.SNOOZED: ("Snoozed", GREY, ""),
    State.CAMERA_BUSY: ("Camera unavailable", ORANGE,
                        "Another app may be using the camera (Teams, Zoom…). Retrying automatically."),
}
CONSENT = ("Slouch Monitor uses your webcam to watch your sitting posture.\n\n"
           "• Video is processed on this computer only.\n"
           "• No images or video are saved or sent anywhere.\n"
           "• Only time spent in good / slouched posture is stored, locally.\n\n"
           "You can pause monitoring any time, which also releases the camera.")


def _default_engine(settings, **callbacks):
    from .engine import Engine          # imported lazily: pulls in OpenCV + MediaPipe
    return Engine(settings, **callbacks)


def _dot_image(color: str):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((6, 6, 58, 58), fill=color)
    return img


class App:
    def __init__(self, start_hidden: bool = False, engine_factory: Optional[Callable] = None,
                 settings: Optional[Settings] = None, history: Optional[History] = None) -> None:
        self.settings = settings or Settings.load()
        self.history = history or History()
        self.q: "queue.Queue" = queue.Queue()
        self.status = Status(State.CALIBRATING)
        self.tray = None
        self._photo = None

        self.root = tk.Tk()
        self.root.title("Slouch Monitor")
        self.root.geometry("480x720")
        self.root.minsize(440, 640)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.engine = (engine_factory or _default_engine)(
            self.settings,
            on_status=lambda s: self.q.put(("status", s)),
            on_alert=lambda r: self.q.put(("alert", r)),
            on_break=lambda: self.q.put(("break", None)),
            on_stats=self.history.add_usage,
        )
        self._build()
        self._start_tray()
        if not self.settings.first_run_done:
            self.root.after(200, self._onboarding)
        else:
            self.engine.start()
            if start_hidden and self.tray:
                self.root.withdraw()
        self.root.after(100, self._poll)
        self.root.after(300, self._refresh_today)

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        home, sett = ttk.Frame(nb, padding=12), ttk.Frame(nb, padding=12)
        nb.add(home, text="  Status  ")
        nb.add(sett, text="  Settings  ")

        # status header
        head = ttk.Frame(home)
        head.pack(fill="x")
        self.dot = tk.Canvas(head, width=34, height=34, highlightthickness=0)
        self.dot.pack(side="left")
        self._dot_item = self.dot.create_oval(3, 3, 31, 31, fill=GREY, outline="")
        self.title_lbl = ttk.Label(head, text="Starting…", font=("Segoe UI", 18, "bold"))
        self.title_lbl.pack(side="left", padx=10)
        self.sub_lbl = ttk.Label(home, text="", wraplength=420, foreground="#555")
        self.sub_lbl.pack(fill="x", pady=(4, 8))
        self.progress = ttk.Progressbar(home, maximum=1.0)

        # controls
        row = ttk.Frame(home)
        row.pack(fill="x", pady=4)
        self.pause_btn = ttk.Button(row, text="Pause", command=lambda: self._cmd("toggle_pause"))
        self.pause_btn.pack(side="left", padx=(0, 6))
        ttk.Button(row, text="Snooze 30 min", command=lambda: self._cmd("snooze30")).pack(side="left", padx=3)
        ttk.Button(row, text="Snooze 1 h", command=lambda: self._cmd("snooze60")).pack(side="left", padx=3)
        ttk.Button(row, text="Recalibrate", command=lambda: self._cmd("recalibrate")).pack(side="left", padx=3)

        # preview
        self.preview_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(home, text="Show camera preview (helps you position the camera)",
                        variable=self.preview_var, command=self._toggle_preview).pack(anchor="w", pady=(10, 2))
        self.preview_lbl = ttk.Label(home)
        self.preview_lbl.pack()

        # today
        box = ttk.LabelFrame(home, text="Today", padding=10)
        box.pack(fill="x", pady=(10, 0))
        self.score_lbl = ttk.Label(box, text="–", font=("Segoe UI", 26, "bold"))
        self.score_lbl.pack(anchor="w")
        self.detail_lbl = ttk.Label(box, text="No data yet", foreground="#555")
        self.detail_lbl.pack(anchor="w")
        self.chart = tk.Canvas(box, width=420, height=90, highlightthickness=0)
        self.chart.pack(pady=(8, 0))

        self._build_settings(sett)
        self._apply_look(self.status)

    def _build_settings(self, f: ttk.Frame) -> None:
        s = self.settings
        self.v_sens = tk.StringVar(value=s.sensitivity)
        self.v_hold = tk.DoubleVar(value=s.hold_seconds)
        self.v_cool = tk.IntVar(value=int(s.cooldown_seconds))
        self.v_sound = tk.BooleanVar(value=s.sound)
        self.v_cam = tk.IntVar(value=s.camera_index)
        self.v_quiet = tk.BooleanVar(value=s.quiet_enabled)
        self.v_qs, self.v_qe = tk.StringVar(value=s.quiet_start), tk.StringVar(value=s.quiet_end)
        self.v_break = tk.IntVar(value=s.break_minutes)
        self.v_auto = tk.BooleanVar(value=s.autostart)

        sens = ttk.LabelFrame(f, text="Sensitivity", padding=8)
        sens.pack(fill="x")
        for key, label in (("low", "Low (fewer alerts)"), ("medium", "Medium"), ("high", "High (strict)")):
            ttk.Radiobutton(sens, text=label, value=key, variable=self.v_sens).pack(anchor="w")

        def spin(parent, label, var, lo, hi, step=1):
            r = ttk.Frame(parent)
            r.pack(fill="x", pady=3)
            ttk.Label(r, text=label, width=34).pack(side="left")
            ttk.Spinbox(r, from_=lo, to=hi, increment=step, textvariable=var, width=7).pack(side="left")

        al = ttk.LabelFrame(f, text="Alerts", padding=8)
        al.pack(fill="x", pady=8)
        spin(al, "Alert after bad posture lasts (seconds)", self.v_hold, 1, 20)
        spin(al, "Minimum time between alerts (seconds)", self.v_cool, 10, 600, 10)
        ttk.Checkbutton(al, text="Play a sound", variable=self.v_sound).pack(anchor="w")
        q = ttk.Frame(al)
        q.pack(fill="x", pady=3)
        ttk.Checkbutton(q, text="Quiet hours (no alerts):", variable=self.v_quiet).pack(side="left")
        ttk.Entry(q, textvariable=self.v_qs, width=6).pack(side="left", padx=4)
        ttk.Label(q, text="to").pack(side="left")
        ttk.Entry(q, textvariable=self.v_qe, width=6).pack(side="left", padx=4)
        spin(al, "Break reminder every N minutes (0 = off)", self.v_break, 0, 180, 5)

        gen = ttk.LabelFrame(f, text="General", padding=8)
        gen.pack(fill="x")
        spin(gen, "Camera number (0 = default)", self.v_cam, 0, 5)
        ttk.Checkbutton(gen, text="Start with Windows (runs in the tray)",
                        variable=self.v_auto).pack(anchor="w", pady=3)
        ttk.Button(f, text="Save settings", command=self._save_settings).pack(pady=12)
        ttk.Label(f, text="Camera video never leaves this computer and is never saved.",
                  foreground="#555").pack()

    # ------------------------------------------------------------------ onboarding
    def _onboarding(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Welcome to Slouch Monitor")
        win.geometry("440x380")
        win.transient(self.root)
        win.grab_set()
        ttk.Label(win, text="Welcome", font=("Segoe UI", 18, "bold")).pack(pady=(14, 4))
        ttk.Label(win, text=CONSENT, wraplength=390, justify="left").pack(padx=20, pady=6)
        ttk.Label(win, text="Tip: place the camera so your head and shoulders are visible, then "
                  "sit upright for a few seconds while it calibrates.",
                  wraplength=390, foreground="#555").pack(padx=20, pady=6)
        auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(win, text="Start with Windows (runs quietly in the tray)", variable=auto).pack()

        def agree() -> None:
            self.settings.first_run_done = True
            self.settings.autostart = auto.get()
            self.v_auto.set(auto.get())
            self.settings.save()
            autostart.set_enabled(auto.get())
            win.destroy()
            self.engine.start()

        ttk.Button(win, text="I agree – start monitoring", command=agree).pack(pady=14)
        win.protocol("WM_DELETE_WINDOW", self._quit)

    # ------------------------------------------------------------------ tray
    def _start_tray(self) -> None:
        if not USE_TRAY:
            return
        try:
            import pystray
            put = lambda name: (lambda *_: self.q.put(("cmd", name)))
            menu = pystray.Menu(
                pystray.MenuItem("Open Slouch Monitor", put("open"), default=True),
                pystray.MenuItem(lambda item: "Resume" if self.engine.is_paused else "Pause", put("toggle_pause")),
                pystray.MenuItem("Snooze 30 minutes", put("snooze30")),
                pystray.MenuItem("Recalibrate", put("recalibrate")),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", put("quit")),
            )
            self.tray = pystray.Icon("SlouchMonitor", _dot_image(GREY), "Slouch Monitor", menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None

    # ------------------------------------------------------------------ events
    def _cmd(self, name: str) -> None:
        e = self.engine
        if name == "open":
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        elif name == "toggle_pause":
            e.resume() if e.is_paused else e.pause()
            self.pause_btn.config(text="Pause" if e.is_paused is False else "Resume")
        elif name == "snooze30":
            e.snooze(30)
        elif name == "snooze60":
            e.snooze(60)
        elif name == "recalibrate":
            e.recalibrate()
        elif name == "quit":
            self._quit()

    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "status":
                    self.status = payload
                    self._apply_look(payload)
                elif kind == "alert":
                    self.history.add_alert(payload)
                    notify(f"You're slouching ({payload}). Sit upright!", sound=self.settings.sound)
                elif kind == "break":
                    notify("You've been sitting a while. Stand up and stretch!", title="Time for a break",
                           sound=self.settings.sound)
                elif kind == "cmd":
                    self._cmd(payload)
        except queue.Empty:
            pass
        if self.preview_var.get():
            self._draw_preview()
        self.root.after(120, self._poll)

    def _apply_look(self, st: Status) -> None:
        title, color, sub = LOOK[st.state]
        if st.state == State.SLOUCHING:
            sub = f"Detected: {st.reason}. Sit up straight."
        if st.state == State.SNOOZED:
            sub = f"Alerts resume at {datetime.fromtimestamp(st.snooze_until):%H:%M}."
        self.dot.itemconfig(self._dot_item, fill=color)
        self.title_lbl.config(text=title)
        self.sub_lbl.config(text=sub)
        self.pause_btn.config(text="Resume" if st.state == State.PAUSED else "Pause")
        if st.state == State.CALIBRATING:
            self.progress.pack(fill="x", pady=(0, 6), after=self.sub_lbl)
            self.progress["value"] = st.progress
        else:
            self.progress.pack_forget()
        if self.tray:
            try:
                self.tray.icon = _dot_image(color)
                self.tray.title = f"Slouch Monitor – {title}"
            except Exception:
                pass

    def _toggle_preview(self) -> None:
        self.engine.set_preview(self.preview_var.get())
        if not self.preview_var.get():
            self.preview_lbl.config(image="")
            self._photo = None

    def _draw_preview(self) -> None:
        frame = self.engine.get_preview()
        if frame is None:
            return
        from PIL import Image, ImageTk
        self._photo = ImageTk.PhotoImage(Image.fromarray(frame))
        self.preview_lbl.config(image=self._photo)

    def _refresh_today(self) -> None:
        d = self.history.day_summary()
        self.score_lbl.config(text="–" if d.score is None else f"{d.score}%  good posture")
        self.detail_lbl.config(
            text=f"{d.good_s / 60:.0f} min good · {d.slouch_s / 60:.0f} min slouched · {d.alerts} alerts")
        c = self.chart
        c.delete("all")
        peak = max((g + s for g, s in d.hourly), default=0) or 1
        w = 420 / 24
        for h, (g, s) in enumerate(d.hourly):
            x0 = h * w + 2
            gh, sh = 70 * g / peak, 70 * s / peak
            c.create_rectangle(x0, 75 - gh, x0 + w - 4, 75, fill=GREEN, outline="")
            c.create_rectangle(x0, 75 - gh - sh, x0 + w - 4, 75 - gh, fill=RED, outline="")
            if h % 6 == 0:
                c.create_text(x0 + 4, 84, text=f"{h:02d}h", font=("Segoe UI", 7), fill="#777")
        self.root.after(5000, self._refresh_today)

    # ------------------------------------------------------------------ settings / lifecycle
    def _save_settings(self) -> None:
        s = self.settings
        s.sensitivity = self.v_sens.get() if self.v_sens.get() in PRESETS else "medium"
        s.hold_seconds = float(self.v_hold.get())
        s.cooldown_seconds = float(self.v_cool.get())
        s.sound = self.v_sound.get()
        s.camera_index = int(self.v_cam.get())
        s.quiet_enabled, s.quiet_start, s.quiet_end = self.v_quiet.get(), self.v_qs.get(), self.v_qe.get()
        s.break_minutes = int(self.v_break.get())
        s.autostart = self.v_auto.get()
        s.save()
        autostart.set_enabled(s.autostart)
        self.engine.apply_settings(s)

    def _on_close(self) -> None:
        if self.tray:
            self.root.withdraw()        # keep monitoring from the tray
        else:
            self._quit()

    def _quit(self) -> None:
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.engine.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def run(start_hidden: bool = False) -> None:
    from .single_instance import acquire
    lock = acquire()
    if lock is None:
        print("Slouch Monitor is already running (check the system tray).")
        return
    App(start_hidden=start_hidden).run()
