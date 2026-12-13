@echo off
setlocal
title SafetyAI - Setup
echo ============================================
echo   SafetyAI - First-time setup
echo ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Install Python 3.10 - 3.12 from https://www.python.org/downloads/
    echo and tick "Add Python to PATH" during install.
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version') do echo [OK] Python %%v

where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js not found. Install the LTS version from https://nodejs.org/
    pause
    exit /b 1
)
echo [OK] Node.js found
echo.

cd /d "%~dp0backend"
if not exist "venv" (
    echo [1/4] Creating Python virtual environment...
    python -m venv venv || goto :fail
)
call venv\Scripts\activate.bat

echo [2/4] Installing backend packages (CPU build of PyTorch, no C++ compiler needed)...
python -m pip install --upgrade pip --quiet
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu --quiet || goto :fail
pip install -r requirements.txt --quiet || goto :fail
echo [OK] Backend packages installed

echo [3/4] Checking AI model files...
python scripts\download_models.py
if errorlevel 1 echo [WARN] Some models could not be downloaded - check your internet and run setup again.

echo [4/4] Installing frontend packages...
cd /d "%~dp0frontend"
call npm install --no-audit --no-fund || goto :fail

echo.
echo ============================================
echo   Setup complete!  Run START.bat to launch.
echo   (First start optimises the AI models for this CPU - takes ~1 minute once.)
echo ============================================
pause
exit /b 0

:fail
echo.
echo [ERROR] Setup failed - see the messages above.
pause
exit /b 1
