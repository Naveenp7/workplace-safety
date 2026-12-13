@echo off
setlocal EnableExtensions
title SafetyAI - Stop
cd /d "%~dp0"
set "STOPPED="

rem 1) the process SafetyAI recorded when it started
set "PIDFILE=%~dp0backend\data\safetyai.pid"
if exist "%PIDFILE%" (
    set /p SPID=<"%PIDFILE%"
    call :kill %%SPID%%
    del "%PIDFILE%" >nul 2>&1
)

rem 2) anything still serving the dashboard / phone ports
for %%P in (8000 8443) do (
    for /f "tokens=5" %%I in ('netstat -ano ^| findstr /R /C:":%%P .*LISTENING"') do call :kill %%I
)

if defined STOPPED (
    echo.
    echo   SafetyAI has been stopped. Cameras are off.
) else (
    echo.
    echo   SafetyAI was not running.
)
echo.
timeout /t 4 >nul
exit /b 0

:kill
if "%~1"=="" exit /b 0
if "%~1"=="0" exit /b 0
taskkill /PID %~1 /T /F >nul 2>&1
if not errorlevel 1 set "STOPPED=1"
exit /b 0
