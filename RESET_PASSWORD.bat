@echo off
title SafetyAI - Reset admin password
cd /d "%~dp0"
if not exist "%~dp0backend\venv\setup_ok.txt" (
    echo Please run setup.bat first.
    pause
    exit /b 1
)
echo This resets the "admin" login password to: admin123
echo (other users and all data are not changed)
echo.
choice /C YN /M "Reset the admin password now"
if errorlevel 2 exit /b 0
"%~dp0backend\venv\Scripts\python.exe" "%~dp0backend\scripts\reset_admin.py"
pause
