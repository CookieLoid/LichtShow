@echo off
cd /d "%~dp0"
if not exist venv\Scripts\python.exe python -m venv venv
fc requirements.txt venv\geinstalleerd.txt >nul 2>nul
if errorlevel 1 (
  echo Installing components...
  venv\Scripts\python -m pip install -q -r requirements.txt && copy /y requirements.txt venv\geinstalleerd.txt >nul
)
venv\Scripts\python pc.py %*
pause
