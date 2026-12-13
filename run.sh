#!/usr/bin/env bash
set -e

if [ ! -d .venv ]; then
    echo "No virtual environment found. Run ./setup.sh first."
    exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python run.py
