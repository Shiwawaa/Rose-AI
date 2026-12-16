#!/usr/bin/env bash
# Start Rose on Linux. Extra arguments are passed on, e.g.  ./start_rose.sh --open --no-voice
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
if [ ! -x .venv/bin/python ]; then
  python -m venv --system-site-packages .venv   # system packages give the tray its menu (python-gobject)
  .venv/bin/pip install -r requirements.txt
fi
# API keys live outside the project so they can never be committed
env_file="${XDG_CONFIG_HOME:-$HOME/.config}/rose/env"
if [ -f "$env_file" ]; then set -a; . "$env_file"; set +a; fi
export PYSTRAY_BACKEND="${PYSTRAY_BACKEND:-appindicator}"
exec .venv/bin/python -m rose.main "$@"
