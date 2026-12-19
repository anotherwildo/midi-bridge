#!/usr/bin/env bash
# Install MIDI Bridge for the current user on Fedora, Debian/Ubuntu or Arch.
set -euo pipefail
cd "$(dirname "$0")"

PREFIX="$HOME/.local"
APPDIR="$PREFIX/share/midi-bridge"
VENV="$APPDIR/venv"

# Install the system packages with whichever package manager this distro uses.
# (Anything a distro doesn't have is installed from PyPI into the app's own
# environment below instead.)
install_system_packages() {
  if command -v dnf >/dev/null; then
    sudo dnf install -y python3 python3-pip python3-pyside6 alsa-lib cargo
  elif command -v apt-get >/dev/null; then
    sudo apt-get update -q
    sudo apt-get install -y python3-venv python3-pip cargo
    for p in python3-pyside6.qtwidgets; do sudo apt-get install -y "$p" 2>/dev/null || true; done
  elif command -v pacman >/dev/null; then
    sudo pacman -S --needed --noconfirm python python-pip pyside6 alsa-lib rust
  else
    echo "Couldn't find dnf, apt or pacman. Install Python 3 with venv and pip yourself, then run this again."
  fi
}

echo "==> Installing system packages (needs sudo)…"
install_system_packages

echo "==> Creating app environment in $VENV"
mkdir -p "$APPDIR"
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
PY_ALSA_MIDI_NO_COMPILE=1 "$VENV/bin/pip" install --quiet .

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
