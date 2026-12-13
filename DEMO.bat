@echo off
title SafetyAI - DEMO (close this window to stop)
cd /d "%~dp0"
if not exist "%~dp0backend\venv\setup_ok.txt" (
    echo Please run setup.bat first.
    pause
    exit /b 1
)
echo Demo mode: a simulated site camera with workers (no real camera needed).
echo Uses separate demo data. Sign in as admin / admin123.
echo Close this window to stop the demo.
start "" cmd /c "timeout /t 8 >nul & start http://localhost:8000"
"%~dp0backend\venv\Scripts\python.exe" "%~dp0backend\scripts\demo.py"
