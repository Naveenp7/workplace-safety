@echo off
setlocal
title SafetyAI
cd /d "%~dp0"

if not exist "backend\venv\Scripts\activate.bat" (
    echo Backend is not installed yet - running setup first...
    call setup.bat || exit /b 1
)

echo Starting SafetyAI...
start "SafetyAI backend" /min cmd /k "cd /d %~dp0backend && call venv\Scripts\activate.bat && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"

rem HTTPS lets phones on the same Wi-Fi use their camera through the browser (QR code on the Cameras page).
start "SafetyAI dashboard" /min cmd /k "cd /d %~dp0frontend && npm run dev:https"

timeout /t 6 >nul
start "" https://localhost:3000

echo.
echo ============================================
echo   Dashboard:  https://localhost:3000
echo   (Your browser warns once about the certificate - it is this computer's own;
echo    choose Advanced ^> Continue.)
echo   Phones on the same Wi-Fi: see the Cameras page.
echo   To stop: close the two minimised "SafetyAI" windows.
echo ============================================
echo.
pause
