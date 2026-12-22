@echo off
setlocal
cd /d "%~dp0"
title ClassRescue - AIgnite 2026
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py") else (set "PY=python")
%PY% --version
if errorlevel 1 (echo Python 3.10 or newer was not found. Install Python and enable Add Python to PATH.& pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (echo Could not create virtual environment.& pause & exit /b 1)
)
echo Installing dependencies...
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (echo Dependency installation failed. Check internet connection.& pause & exit /b 1)
echo Starting ClassRescue at http://127.0.0.1:5000
.venv\Scripts\python.exe app.py
pause
