#!/usr/bin/env bash
set -euo pipefail
PREFIX="$HOME/.local"
rm -rf "$PREFIX/share/midi-bridge"
rm -f "$PREFIX/bin/midi-bridge" \
      "$PREFIX/share/applications/midi-bridge.desktop" \
      "$PREFIX/share/icons/hicolor/scalable/apps/midi-bridge.svg" \
      "$HOME/.config/autostart/midi-bridge.desktop"
echo "MIDI Bridge removed. Your saved connections are kept in ~/.config/midi-bridge (delete it to reset)."
