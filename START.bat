@echo off
setlocal EnableExtensions
title SafetyAI - RUNNING  (close this window to stop)
cd /d "%~dp0"

if not exist "%~dp0backend\venv\setup_ok.txt" (
    echo SafetyAI is not set up on this computer yet - starting the one-time setup...
    call "%~dp0setup.bat"
    if not exist "%~dp0backend\venv\setup_ok.txt" exit /b 1
)

rem Already running? Just open the dashboard.
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul
if not errorlevel 1 (
    echo SafetyAI is already running - opening the dashboard...
    start "" http://localhost:8000
    timeout /t 3 >nul
    exit /b 0
)

"%~dp0backend\venv\Scripts\python.exe" "%~dp0backend\run.py"

echo.
echo SafetyAI has stopped. You can close this window.
timeout /t 5 >nul
