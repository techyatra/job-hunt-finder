@echo off
rem Activates the virtual environment and runs the job search, so you never
rem have to remember the activate/python commands separately.

if not exist .venv (
    echo No virtual environment found. Run setup.bat first.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
python run.py
echo.
pause
