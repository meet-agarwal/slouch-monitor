@echo off
REM Run on Windows with Python 3.10 or 3.11 installed (the "py" launcher) and Inno Setup 6 (optional).
py -3.11 -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat
pip install -r requirements.txt pyinstaller || exit /b 1
python packaging\make_icon.py || exit /b 1
pyinstaller packaging\slouch_monitor.spec --noconfirm || exit /b 1
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
  "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" packaging\installer.iss
) else (
  echo Inno Setup not found: skipping installer. The app is in dist\SlouchMonitor\SlouchMonitor.exe
)
