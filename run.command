#!/bin/sh
# Interview Copilot for macOS and Linux (on Windows use run.bat).
# macOS: double-click this file. Linux: run ./run.command in a terminal.
cd "$(dirname "$0")" || exit 1

# --- "./run.command stop": quit the copy running in the background ---
if [ "$1" = "stop" ]; then
  [ -x .venv/bin/python ] && exec .venv/bin/python -m app.server --stop
  echo " Interview Copilot isn't set up yet."
  exit 0
fi

fail() {
  echo
  echo " Setup failed. Scroll up for the error."
  echo " On Debian/Ubuntu you may need: sudo apt install python3-venv"
  echo " Then delete the .venv folder and run this again."
  exit 1
}

# --- find Python 3.10+ (specific versions first: on a Mac, plain python3 may be the old 3.9) ---
PY=""
for c in python3.15 python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"
    break
  fi
done
if [ -z "$PY" ]; then
  echo
  echo " Python 3.10 or newer was not found. Install Python 3.12 from https://www.python.org/downloads/"
  echo " (Linux: sudo apt install python3 python3-venv), then run this again."
  exit 1
fi

# --- first run: create a private environment and install packages ---
if [ ! -x .venv/bin/python ]; then
  echo "Setting up for the first time. This takes a minute or two..."
  "$PY" -m venv .venv || fail
fi
# installed.flag is a copy of the requirements last installed, so an update installs what it adds
if ! cmp -s requirements.txt .venv/installed.flag; then
  echo "Installing what this version needs. This takes a minute or two, please keep this window open..."
  .venv/bin/python -m pip install --upgrade pip -q
  .venv/bin/python -m pip install -r requirements.txt -q || fail
  cp requirements.txt .venv/installed.flag
fi

# --- start the app in the background (your browser opens automatically) ---
# It keeps running after this window closes. Quit it in the app's Settings, or with: ./run.command stop
exec .venv/bin/python -m app.server --background
