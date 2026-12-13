#!/usr/bin/env bash
set -e

echo "============================================================"
echo " Job Hunt Finder - Setup"
echo "============================================================"
echo

# --- Step 1: find a real Python 3 install ---------------------------------
PYTHON_BIN=""
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo "Python 3 was not found."
    echo
    if command -v brew >/dev/null 2>&1; then
        echo "Trying to install it via Homebrew..."
        brew install python
        PYTHON_BIN="python3"
    elif command -v apt >/dev/null 2>&1; then
        echo "Trying to install it via apt (you may be asked for your password)..."
        sudo apt update && sudo apt install -y python3 python3-pip python3-venv
        PYTHON_BIN="python3"
    else
        echo "Could not detect Homebrew or apt to install Python automatically."
        echo "Please install Python 3.10+ yourself:"
        echo "  macOS:  install Homebrew from https://brew.sh/, then run: brew install python"
        echo "  Linux:  use your distro's package manager, e.g.: sudo apt install python3 python3-pip python3-venv"
        echo "Then run this script again."
        exit 1
    fi
fi

echo "Found: $("$PYTHON_BIN" --version)"
echo

# --- Step 2: create the virtual environment if missing --------------------
if [ ! -d .venv ]; then
    echo "Creating virtual environment..."
    "$PYTHON_BIN" -m venv .venv
else
    echo "Virtual environment already exists."
fi
echo

# --- Step 3: install dependencies ------------------------------------------
echo "Installing required packages (this can take a few minutes)..."
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

echo
echo "Downloading the browser Naukri's fallback scraper needs..."
playwright install chromium

echo
echo "============================================================"
echo " Setup complete!"
echo "============================================================"
echo
echo "Next steps:"
echo "  1. Put your resume in input/resume.pdf or input/resume.docx"
echo "  2. Copy input/search_profile.txt.example to input/search_profile.txt"
echo "     and fill in your roles/locations"
echo "  3. Run ./run.sh whenever you want to search for jobs"
