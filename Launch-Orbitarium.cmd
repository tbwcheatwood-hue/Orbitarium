@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="--setup" (
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    echo Orbitarium setup complete.
    exit /b 0
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" app.py %*
) else (
    where py >nul 2>nul
    if errorlevel 1 (python app.py %*) else (py -3 app.py %*)
)
if errorlevel 1 pause
