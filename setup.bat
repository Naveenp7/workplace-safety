@echo off
setlocal EnableExtensions
title SafetyAI - Setup (one time only)
cd /d "%~dp0"
color 0F
echo.
echo  ==============================================================
echo    SafetyAI - ONE-TIME SETUP
echo  ==============================================================
echo    This installs everything SafetyAI needs. It is free and
echo    takes 10-20 minutes the first time (depends on internet).
echo    Keep the internet ON and do not close this window.
echo  ==============================================================
echo.

rem ------------------------------------------------------------------
rem  STEP 1 - Python 3.11 (installed automatically when missing)
rem ------------------------------------------------------------------
echo  [1/6] Checking Python...
set "PY="
call :find_python
if defined PY goto :have_python

echo        Python 3.11 not found - installing it now (free, from python.org)...
where winget >nul 2>&1
if not errorlevel 1 winget install -e --id Python.Python.3.11 --scope user --silent --accept-package-agreements --accept-source-agreements
call :find_python
if defined PY goto :have_python

echo        Downloading the Python installer...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile \"$env:TEMP\python-3.11.9-amd64.exe\""
if exist "%TEMP%\python-3.11.9-amd64.exe" "%TEMP%\python-3.11.9-amd64.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1
call :find_python
if defined PY goto :have_python
echo.
echo  [X] Python could not be installed automatically.
echo      Please install "Python 3.11" from https://www.python.org/downloads/
echo      (tick "Add python.exe to PATH"), then double-click setup.bat again.
goto :fail

:have_python
echo        [OK] Python found: %PY%

rem ------------------------------------------------------------------
rem  STEP 2 - private Python environment for SafetyAI
rem ------------------------------------------------------------------
echo.
echo  [2/6] Preparing SafetyAI's private Python folder...
set "VPY=%~dp0backend\venv\Scripts\python.exe"
if exist "%VPY%" (
    "%VPY%" -c "import sys" >nul 2>&1
    if errorlevel 1 (
        echo        Old environment is broken - recreating it...
        rmdir /s /q "%~dp0backend\venv"
    )
)
if not exist "%VPY%" (
    "%PY%" -m venv "%~dp0backend\venv"
    if errorlevel 1 goto :fail
)
echo        [OK]

rem ------------------------------------------------------------------
rem  STEP 3 - Python packages (CPU-only AI, no C++ compiler, no dlib)
rem ------------------------------------------------------------------
echo.
echo  [3/6] Installing AI and server packages (the longest step)...
"%VPY%" -m pip install --upgrade pip --quiet --disable-pip-version-check
"%VPY%" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu --quiet --disable-pip-version-check
if errorlevel 1 goto :fail_net
"%VPY%" -m pip install -r "%~dp0backend\requirements.txt" --quiet --disable-pip-version-check
if errorlevel 1 goto :fail_net
echo        [OK] Packages installed

rem ------------------------------------------------------------------
rem  STEP 4 - AI model files
rem ------------------------------------------------------------------
echo.
echo  [4/6] Downloading AI model files...
"%VPY%" "%~dp0backend\scripts\download_models.py"
if errorlevel 1 goto :fail_net

rem ------------------------------------------------------------------
rem  STEP 5 - Dashboard (already built in the folder; built here only if missing)
rem ------------------------------------------------------------------
echo.
echo  [5/6] Preparing the dashboard...
if exist "%~dp0frontend\dist\index.html" (
    echo        [OK] Dashboard is ready
    goto :models
)
echo        Dashboard not built yet - Node.js is needed once to build it.
where npm >nul 2>&1
if errorlevel 1 (
    where winget >nul 2>&1
    if not errorlevel 1 winget install -e --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements
    set "PATH=%ProgramFiles%\nodejs;%PATH%"
)
where npm >nul 2>&1
if errorlevel 1 (
    echo  [X] Node.js could not be installed. Install the LTS version from https://nodejs.org
    echo      then double-click setup.bat again.
    goto :fail
)
pushd "%~dp0frontend"
call npm install --no-audit --no-fund --loglevel=error
if errorlevel 1 (popd & goto :fail_net)
call npm run build
if errorlevel 1 (popd & goto :fail)
popd
echo        [OK] Dashboard built

:models
rem ------------------------------------------------------------------
rem  STEP 6 - optimise AI for this computer + desktop shortcuts
rem ------------------------------------------------------------------
echo.
echo  [6/6] Optimising the AI for this computer (about 1 minute)...
"%VPY%" "%~dp0backend\scripts\prepare_models.py"
if errorlevel 1 echo        [!] Could not pre-optimise - it will happen on first start instead.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d=[Environment]::GetFolderPath('Desktop'); $s=New-Object -ComObject WScript.Shell;" ^
  "foreach($p in @(@('SafetyAI - Start','START.bat'),@('SafetyAI - Stop','STOP.bat'))){" ^
  "$l=$s.CreateShortcut((Join-Path $d ($p[0]+'.lnk'))); $l.TargetPath=(Join-Path '%~dp0' $p[1]);" ^
  "$l.WorkingDirectory='%~dp0'; $l.IconLocation=(Join-Path '%~dp0' 'safetyai.ico'); $l.Save()}"
echo        [OK] Shortcuts "SafetyAI - Start" and "SafetyAI - Stop" added to the Desktop

echo ok> "%~dp0backend\venv\setup_ok.txt"
echo.
echo  ==============================================================
echo    SETUP COMPLETE!
echo.
echo    To start SafetyAI: double-click "SafetyAI - Start" on the Desktop
echo    To stop SafetyAI:  double-click "SafetyAI - Stop"
echo  ==============================================================
echo.
pause
exit /b 0

rem ------------------------------------------------------------------
:find_python
set "PY="
for /f "delims=" %%E in ('py -3.11 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%E"
if defined PY exit /b 0
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PY=%LocalAppData%\Programs\Python\Python311\python.exe"
if defined PY exit /b 0
if exist "%ProgramFiles%\Python311\python.exe" set "PY=%ProgramFiles%\Python311\python.exe"
if defined PY exit /b 0
rem any Python 3.10 - 3.12 on PATH also works
for /f "delims=" %%E in ('python -c "import sys;print(sys.executable if (3,10)<=sys.version_info[:2]<=(3,12) else '')" 2^>nul') do set "PY=%%E"
exit /b 0

:fail_net
echo.
echo  [X] A download failed. Check the internet connection and
echo      double-click setup.bat again - it continues where it stopped.
goto :end_fail

:fail
echo.
echo  [X] Setup did not finish - see the message above.
echo      Double-click setup.bat to try again.

:end_fail
echo.
pause
exit /b 1
