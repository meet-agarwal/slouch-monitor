@echo off
setlocal
cd /d "%~dp0"
title Slouch Monitor
echo Starting Slouch Monitor... (first run downloads Python and packages, about a minute)

set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo Installing uv, a small Python tool installer. No admin rights needed.
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
)
where uv >nul 2>nul
if errorlevel 1 (
  echo.
  echo Could not install uv. Check your internet connection and try again.
  pause
  exit /b 1
)

uv run --python 3.11 --with-requirements requirements.txt python -m slouch_monitor %*
if errorlevel 1 (
  echo.
  echo Slouch Monitor stopped with an error. Take a screenshot of this window.
  pause
)
