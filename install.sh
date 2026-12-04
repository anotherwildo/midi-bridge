#!/usr/bin/env bash
# Install MIDI Bridge for the current user on Fedora (KDE Plasma or any desktop).
set -euo pipefail
cd "$(dirname "$0")"

PREFIX="$HOME/.local"
APPDIR="$PREFIX/share/midi-bridge"
VENV="$APPDIR/venv"

echo "==> Installing system packages (needs sudo)…"
sudo dnf install -y python3 python3-pip python3-pyside6 alsa-lib

echo "==> Creating app environment in $VENV"
mkdir -p "$APPDIR"
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet .

echo "==> Adding launcher, menu entry and icon"
mkdir -p "$PREFIX/bin" "$PREFIX/share/applications" "$PREFIX/share/icons/hicolor/scalable/apps"
ln -sf "$VENV/bin/midi-bridge" "$PREFIX/bin/midi-bridge"
install -m644 data/midi-bridge.desktop "$PREFIX/share/applications/midi-bridge.desktop"
sed -i "s|^Exec=midi-bridge|Exec=$PREFIX/bin/midi-bridge|" "$PREFIX/share/applications/midi-bridge.desktop"
install -m644 midibridge/icons/midi-bridge.svg "$PREFIX/share/icons/hicolor/scalable/apps/midi-bridge.svg"
update-desktop-database "$PREFIX/share/applications" 2>/dev/null || true
kbuildsycoca6 >/dev/null 2>&1 || true

# Make sure the ALSA sequencer is available now and after reboot.
if [ ! -e /dev/snd/seq ]; then
  echo "==> Loading snd-seq kernel module"
  sudo modprobe snd-seq || true
  echo snd-seq | sudo tee /etc/modules-load.d/snd-seq.conf >/dev/null
fi

echo
echo "Done. Launch \"MIDI Bridge\" from the application menu, or run: midi-bridge"
