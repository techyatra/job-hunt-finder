@echo off
setlocal enabledelayedexpansion

echo ============================================================
echo  Job Hunt Finder - Setup
echo ============================================================
echo.

rem --- Step 1: check for a real Python install ----------------
rem On Windows, if Python isn't installed, the "python" command can
rem silently open the Microsoft Store instead of failing cleanly, so a
rem plain "where python" success isn't enough to trust. We check that
rem "python --version" actually prints something starting with "Python".
set PYTHON_OK=0
for /f "delims=" %%i in ('python --version 2^>^&1') do (
    echo %%i | findstr /b "Python" >nul && set PYTHON_OK=1
)

if "!PYTHON_OK!"=="0" (
    echo Python was not found.
    echo.
    where winget >nul 2>nul
    if !errorlevel! equ 0 (
        echo Trying to install Python automatically via winget...
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
        echo.
        echo Python was just installed. Windows needs a FRESH terminal window
        echo for the "python" command to be recognized.
        echo.
        echo Please CLOSE this window, open a NEW Command Prompt in this same
        echo folder, and run setup.bat again.
        pause
        exit /b 0
    ) else (
        echo winget isn't available on this computer, so Python can't be
        echo installed automatically. Please install it manually:
        echo.
        echo   1. Go to https://www.python.org/downloads/
        echo   2. Download and run the installer
        echo   3. IMPORTANT: check the box "Add Python to PATH" before clicking Install
        echo   4. Close this window, open a new Command Prompt, and run setup.bat again
        pause
        exit /b 1
    )
)

echo Found:
python --version
echo.

rem --- Step 2: create the virtual environment if missing -------
if not exist .venv (
    echo Creating virtual environment...
    python -m venv .venv
    if !errorlevel! neq 0 (
        echo.
        echo Failed to create the virtual environment. See the error above.
        pause
        exit /b 1
    )
) else (
    echo Virtual environment already exists.
)
echo.

rem --- Step 3: install dependencies -----------------------------
echo Installing required packages (this can take a few minutes)...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if !errorlevel! neq 0 (
    echo.
    echo Installing packages failed. See the error above.
    pause
    exit /b 1
)

echo.
echo Downloading the browser Naukri's fallback scraper needs...
playwright install chromium

echo.
echo ============================================================
echo  Setup complete!
echo ============================================================
echo.
echo Next steps:
echo   1. Put your resume in input\resume.pdf or input\resume.docx
echo   2. Copy input\search_profile.txt.example to input\search_profile.txt
echo      and fill in your roles/locations
echo   3. Double-click run.bat (or run it from this Command Prompt)
echo      whenever you want to search for jobs
echo.
pause
