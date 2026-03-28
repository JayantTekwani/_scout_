#!/bin/zsh
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$ROOT/sentinel_rag"
VENV_DIR="$APP_DIR/.venv"

if command -v python3.11 >/dev/null 2>&1; then
  PYTHON_BIN="python3.11"
elif command -v python3.10 >/dev/null 2>&1; then
  PYTHON_BIN="python3.10"
else
  echo "Python was not found."
  echo "Install Python 3.11 and try again."
  read -k 1 "?Press any key to close..."
  echo
  exit 1
fi

if [ ! -x "$VENV_DIR/bin/python" ]; then
  echo "Creating virtual environment..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

VENV_PYTHON_VERSION="$("$VENV_DIR/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
if [ "$VENV_PYTHON_VERSION" != "3.11" ] && [ "$VENV_PYTHON_VERSION" != "3.10" ]; then
  echo "Existing virtual environment uses Python $VENV_PYTHON_VERSION."
  echo "Delete sentinel_rag/.venv and run start.command again after installing Python 3.11."
  read -k 1 "?Press any key to close..."
  echo
  exit 1
fi

echo "Installing dependencies..."
"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install -r "$APP_DIR/requirements.txt"

echo "Starting SCOUT backend..."
osascript <<APPLESCRIPT
tell application "Terminal"
  do script "cd \"$APP_DIR\" && \"$VENV_DIR/bin/python\" api_server.py"
  activate
end tell
APPLESCRIPT

sleep 3

echo "Opening frontend..."
open "$ROOT/site/index.html"

echo "SCOUT should now be starting."
echo "Keep the backend terminal open while using the site."
read -k 1 "?Press any key to close..."
echo
