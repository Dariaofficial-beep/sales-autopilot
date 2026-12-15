#!/bin/bash
# Double-click to run the Sales Autopilot setup wizard on macOS.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed: get it from https://www.python.org/downloads/"
  read -r -p "Press Enter to close"
  exit 1
fi
python3 start.py
read -r -p "Press Enter to close"
