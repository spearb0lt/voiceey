#!/usr/bin/env sh
# One-time setup on macOS / Linux: creates .venv, installs dependencies,
# downloads the default offline packs (Hindi, Bengali, English).
set -e
cd "$(dirname "$0")"

PY=""
for v in 3.12 3.11 3.13 3.10; do
  if command -v "python$v" >/dev/null 2>&1; then PY="python$v"; break; fi
done
if [ -z "$PY" ] && python3 -c 'import sys; sys.exit(not (3,10)<=sys.version_info[:2]<=(3,13))' 2>/dev/null; then
  PY=python3
fi
[ -n "$PY" ] || { echo "Python 3.10 to 3.13 is required."; exit 1; }
echo "Using $PY"

[ -x .venv/bin/python ] || "$PY" -m venv .venv
VPY=.venv/bin/python
$VPY -m pip install --upgrade pip
if [ "$(uname)" = "Darwin" ]; then
  $VPY -m pip install torch
else
  $VPY -m pip install torch --index-url https://download.pytorch.org/whl/cpu
fi
$VPY -m pip install -r requirements.txt

echo
echo "Downloading default offline packs (about 145 MB each)..."
$VPY -m voiceey.cli download hin ben eng || true

echo
echo "Setup finished. Run ./start.sh to launch Voiceey."
