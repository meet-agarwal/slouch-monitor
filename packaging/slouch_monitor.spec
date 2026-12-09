# PyInstaller spec. Build with:  pyinstaller packaging/slouch_monitor.spec --noconfirm
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files("mediapipe")           # bundled .tflite pose / face models
hidden = collect_submodules("pystray") + ["winotify", "PIL._tkinter_finder"]

a = Analysis(["../run_app.py"], pathex=[".."], datas=datas, hiddenimports=hidden,
             excludes=["pytest"]   # matplotlib must stay: mediapipe imports it at startup)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SlouchMonitor",
          console=False, icon="app.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="SlouchMonitor")
