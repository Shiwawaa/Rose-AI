#!/usr/bin/env bash
# Start Rose at login (Linux, systemd user service). Undo with: systemctl --user disable rose
set -euo pipefail
here="$(dirname "$(readlink -f "$0")")"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$unit_dir"
cat > "$unit_dir/rose.service" <<UNIT
[Unit]
Description=Rose assistant
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart="$here/start_rose.sh"
Restart=on-failure
RestartSec=5
# apps Rose opened for you stay open when she stops; only her own music player is closed
KillMode=process
ExecStopPost=-/usr/bin/pkill -f input-ipc-server=%t/rose-

[Install]
WantedBy=graphical-session.target
UNIT
systemctl --user daemon-reload
systemctl --user enable rose.service
echo "Rose will start at your next login. Start her now with: systemctl --user start rose"
