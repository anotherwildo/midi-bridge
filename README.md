# MIDI Bridge

A small desktop app for Linux that connects MIDI devices, for example a MIDI
controller to a synth. It's built with Qt (PySide6), so it looks native on KDE
Plasma. It was written for Fedora 45 but runs on any distro that has ALSA or
PipeWire.

![screenshot](docs/screenshot.png)

## Features

- **Connect anything to anything.** Pick an input (controller, keyboard, pad)
  and an output (hardware synth, FluidSynth/Qsynth, Surge XT, Vital…), then
  press **Connect**.
- **Direct connections** are routed by the kernel (ALSA sequencer), the same
  way `aconnect` does it. This adds no latency.
- **Processed connections** go through the app, so you can:
  - listen on one channel only, or move everything to a different channel
  - transpose by up to ±4 octaves
  - scale velocity or set a fixed velocity
  - block notes, CC, pitch bend, program change, aftertouch, clock/transport
    or SysEx
  - a note-off always matches its note-on, even if you change settings while
    a key is held, so notes don't get stuck
- **Survives re-plugging and reboots.** Connections are saved by device name,
  not by ALSA number. They show *Waiting for device…* when a device is
  unplugged and reconnect on their own when it comes back.
- An activity light for each connection, a **Panic** button (all notes off),
  a system tray icon and an optional start at login.

## Install from the download (Fedora, Debian/Ubuntu or Arch)

Download the zip from [williammaitland.net/apps.html](https://williammaitland.net/apps.html#midi-bridge), or clone this repo:

```bash
git clone https://github.com/anotherwildo/midi-bridge.git
cd midi-bridge
./install.sh
```

The script installs `python3-pyside6` and Rust (`cargo`, to build the routing
core) with your package manager. It then puts the app in
`~/.local/share/midi-bridge` and adds a **MIDI Bridge** entry to the
application menu. If needed, it also loads the `snd-seq` kernel module. To
remove the app, run `./uninstall.sh`.

To run it from the source folder without installing:

```bash
sudo dnf install python3-pyside6 cargo
pip install --user alsa-midi maturin
maturin develop --release      # builds the Rust core into midibridge/_core
python3 -m midibridge          # real MIDI
python3 -m midibridge --demo   # fake devices, to try the interface
```

## Notes

- **The synth has to offer an ALSA MIDI port.** Hardware synths always do.
  FluidSynth/Qsynth, Surge XT, ZynAddSubFX, Yoshimi and most other standalone
  synths do too (check their MIDI settings for "ALSA"). A program that only has
  JACK MIDI ports won't show up in the list. Use qpwgraph for those.
- Closing the window keeps the app running in the tray, and your connections
  stay active. Choose **File → Quit** to stop. Quitting removes the
  connections the app made.
- Settings are saved in `~/.config/midi-bridge/routes.json`.

## Development

```bash
pip install pytest maturin && maturin develop --release && python3 -m pytest
cargo test -p midi-bridge-core
```

Project layout: `core/` is **midi-bridge-core**, the routing and message
processing in Rust (channel filter and remap, transpose, velocity, message
filters, matching note-offs), working on raw MIDI bytes with no ALSA or UI
code. `python/` builds it into the `midibridge._core` module. Ouroboros
Studio's MIDI page uses the same crate, so both route MIDI the same way, and it
builds on macOS and iOS too.

`midibridge/engine.py` (ALSA), `midibridge/transform.py` (hands each message to
the core), `midibridge/gui.py` (Qt) and `midibridge/model.py` (saved routes).

## License

MIT

## Install on Debian, Ubuntu or Arch

**Debian 13 and Ubuntu 26.04:** add the apt repository once, then install as usual. Updates come with `sudo apt upgrade`.

```bash
sudo curl -fsSLo /etc/apt/keyrings/wildo-apps.gpg https://anotherwildo.github.io/Packages/wildo-apps.gpg
sudo curl -fsSLo /etc/apt/sources.list.d/wildo-apps.sources https://anotherwildo.github.io/Packages/wildo-apps.sources
sudo apt update
sudo apt install midi-bridge
```

**Arch Linux:** from the AUR, for example `yay -S midi-bridge`.

These packages are built from this repository's release tags by
[anotherwildo/packages](https://github.com/anotherwildo/Packages).

## Install from Copr (Fedora)

```bash
sudo dnf copr enable anotherwildo/apps
sudo dnf install midi-bridge
```

New versions then arrive with your normal `sudo dnf upgrade` (or in Discover). If you
installed MIDI Bridge earlier with `install.sh`, run `./uninstall.sh` first so the old copy
doesn't shadow the packaged one.

## Publishing a release

1. Bump `version` in `pyproject.toml` and add an entry to `%changelog` in
   `packaging/midi-bridge.spec`.
2. Commit, then tag and push: `git tag vX.Y.Z && git push origin main vX.Y.Z`.

The **Copr release** workflow checks the tag matches `pyproject.toml` and starts a build in
the `anotherwildo/apps` Copr project. The **RPM build** workflow test-builds and installs
the package on every push. It needs the repository secret `COPR_CONFIG` (your token from
<https://copr.fedorainfracloud.org/api/>) and the repository variable `COPR_PROJECT` set to
`anotherwildo/apps`.
