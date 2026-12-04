#!/usr/bin/env bash
# Push the muiboard package and /etc config to the Board (with --boot also the overlays + config.txt section).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# your Board's ssh target: MUI_HOST=pi@<hostname>.local, or put that line into .board.env
[ -f "$ROOT/.board.env" ] && . "$ROOT/.board.env"
HOST="${MUI_HOST:-pi@mui-board.local}"

ssh "$HOST" 'sudo mkdir -p /opt/muiboard && sudo chown "$USER" /opt/muiboard; python3 -c "import serial, evdev, PIL, websockets, zeroconf" 2>/dev/null || sudo apt-get install -y -qq python3-serial python3-evdev python3-pil python3-websockets python3-zeroconf'
rsync -a --delete --exclude __pycache__ "$ROOT/muiboard" "$ROOT/tools" "$HOST:/opt/muiboard/"

# system config: named ALSA devices for tests without PipeWire (see the file)
scp -q "$ROOT/os/etc/asound.conf" "$HOST:/tmp/asound.conf"
ssh "$HOST" 'sudo install -m 644 /tmp/asound.conf /etc/asound.conf'

# the Board service (gestures, display, API for HA); restarted so new code runs
scp -q "$ROOT/os/systemd/muiboard.service" "$HOST:/tmp/muiboard.service"
ssh "$HOST" 'sudo install -m 644 /tmp/muiboard.service /etc/systemd/system/muiboard.service
  sudo systemctl daemon-reload && sudo systemctl enable muiboard >/dev/null 2>&1 && sudo systemctl restart muiboard'

if [[ "${1:-}" == "--boot" ]]; then
  tmp="$(mktemp -d)"
  for dts in "$ROOT"/os/boot/overlays/*.dts; do
    dtc -@ -q -I dts -O dtb -o "$tmp/$(basename "${dts%.dts}").dtbo" "$dts"
  done
  scp -q "$tmp"/*.dtbo "$ROOT/os/boot/config.txt.append" "$HOST:/tmp/"
  ssh "$HOST" 'set -e
    sudo cp /tmp/*.dtbo /boot/firmware/overlays/
    cfg=/boot/firmware/config.txt
    sudo cp "$cfg" "$cfg.bak.$(date +%Y%m%d%H%M%S)"
    # replace our managed section (everything from the marker on) with the current one
    sudo sed -i "/^# ===== mui Board Gen 2 hardware/,\$d" "$cfg"
    sudo tee -a "$cfg" < /tmp/config.txt.append >/dev/null
    echo "boot config updated; reboot to apply"'
  rm -rf "$tmp"
fi
echo "deployed to $HOST:/opt/muiboard"
