#!/usr/bin/env sh
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Voiceey is not set up yet. Run ./setup.sh first."; exit 1; }
exec .venv/bin/python run.py
