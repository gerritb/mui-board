#!/usr/bin/env bash
# Install PipeWire + Linux Voice Assistant (HA voice satellite) + Sendspin player on the Board.
# Run from the Mac: ./scripts/install-voice.sh   (idempotent; reboot afterwards)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# your Board's ssh target: MUI_HOST=pi@<hostname>.local, or put that line into .board.env
[ -f "$ROOT/.board.env" ] && . "$ROOT/.board.env"
HOST="${MUI_HOST:-pi@mui-board.local}"
LVA_VERSION="${LVA_VERSION:-v2.0.0}"
# same pin as the Music Assistant Local Audio add-on; the SHA guards against a moved tag
SENDSPIN_REF="${SENDSPIN_REF:-v1.0.1}"
SENDSPIN_SHA="${SENDSPIN_SHA:-ee76f35f851a468e9eae01f22354a38a98d85129}"

scp -q "$ROOT/os/pipewire/50-mui-alsa-output.conf" "$ROOT/os/pipewire/linux-voice-assistant.conf" \
  "$ROOT/os/systemd/linux-voice-assistant.service" "$ROOT/os/systemd/sendspin-cli.service" \
  "$ROOT/os/sendspin/sendspin-cli.conf" "$HOST:/tmp/"

ssh "$HOST" LVA_VERSION="$LVA_VERSION" SENDSPIN_REF="$SENDSPIN_REF" SENDSPIN_SHA="$SENDSPIN_SHA" 'bash -s' <<'REMOTE'
set -euo pipefail
echo "== packages"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  pipewire wireplumber pipewire-audio pipewire-pulse pipewire-alsa pipewire-bin pulseaudio-utils \
  avahi-utils alsa-utils build-essential libmpv-dev libasound2-plugins \
  ca-certificates iproute2 procps git jq curl python3-venv python3-dev \
  cmake pkg-config libasound2-dev libavahi-compat-libdnssd-dev libpipewire-0.3-dev libpulse-dev >/dev/null

echo "== pipewire config"
sudo ln -sf /usr/share/alsa/alsa.conf.d/50-pipewire.conf /etc/alsa/conf.d/
sudo mkdir -p /var/lib/systemd/linger && sudo touch /var/lib/systemd/linger/pi
sudo usermod -aG pipewire,audio pi
sudo install -D -m 644 /tmp/50-mui-alsa-output.conf /etc/wireplumber/wireplumber.conf.d/50-mui-alsa-output.conf
sudo install -D -m 644 /tmp/linux-voice-assistant.conf /etc/pipewire/pipewire.conf.d/linux-voice-assistant.conf

echo "== linux-voice-assistant $LVA_VERSION"
cd /home/pi
if [ ! -d linux-voice-assistant/.git ]; then
  git clone -q https://github.com/OHF-Voice/linux-voice-assistant.git
fi
cd linux-voice-assistant
git fetch -q --tags
git checkout -q "$LVA_VERSION"
chmod +x docker-entrypoint.sh
script/setup

echo "== sendspin-cli $SENDSPIN_REF (Music Assistant player, LVA ducks it)"
if [ "$(sendspin-cli --version 2>/dev/null | awk 'NR==1{print "v"$2}')" != "$SENDSPIN_REF" ]; then
  cd /home/pi && rm -rf sendspin-cpp-cli
  git clone -q --depth 1 --branch "$SENDSPIN_REF" https://github.com/Sendspin/sendspin-cpp-cli.git
  cd sendspin-cpp-cli
  [ "$(git rev-parse HEAD)" = "$SENDSPIN_SHA" ] || { echo "sendspin-cli $SENDSPIN_REF is not $SENDSPIN_SHA" >&2; exit 1; }
  cmake -B build -DCMAKE_BUILD_TYPE=Release -DSENDSPIN_CLI_WITH_MDNS=ON -DSENDSPIN_CLI_WITH_PORTAUDIO=OFF \
    -DSENDSPIN_CLI_WITH_PULSE=ON -DSENDSPIN_CLI_WITH_PIPEWIRE=ON -DSENDSPIN_CLI_WITH_TUI=OFF -DSENDSPIN_CLI_BUILD_TESTS=OFF >/dev/null
  cmake --build build -j3 >/dev/null
  sudo cmake --install build --component sendspin-cli --strip >/dev/null
fi
sudo install -m 644 /tmp/sendspin-cli.conf /etc/sendspin-cli.conf

echo "== services"
sudo install -m 644 /tmp/linux-voice-assistant.service /tmp/sendspin-cli.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable linux-voice-assistant sendspin-cli >/dev/null
echo "done - reboot to start PipeWire (new groups), the voice assistant and the player"
REMOTE
