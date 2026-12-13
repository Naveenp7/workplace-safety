@echo off
title SafetyAI - Demo mode
cd /d "%~dp0"
echo Demo mode: simulated site camera with workers (no webcam or AI models needed).
echo Uses separate demo data in backend\demo_data. Sign in as admin / admin123.
start "SafetyAI demo backend" /min cmd /k "cd /d %~dp0backend && call venv\Scripts\activate.bat && python scripts\demo.py"
start "SafetyAI dashboard" /min cmd /k "cd /d %~dp0frontend && npm run dev"
timeout /t 6 >nul
start "" http://localhost:3000
