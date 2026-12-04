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

## Install (Fedora)

Download the zip from [williammaitland.net/apps.html](https://williammaitland.net/apps.html#midi-bridge), or clone this repo:

```bash
git clone https://github.com/anotherwildo/midi-bridge.git
cd midi-bridge
./install.sh
```

The script installs `python3-pyside6` with dnf. It then puts the app in
`~/.local/share/midi-bridge` and adds a **MIDI Bridge** entry to the
application menu. If needed, it also loads the `snd-seq` kernel module. To
remove the app, run `./uninstall.sh`.

To run it from the source folder without installing:

```bash
sudo dnf install python3-pyside6
pip install --user alsa-midi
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
pip install pytest && python3 -m pytest
```

Project layout: `midibridge/engine.py` (ALSA), `midibridge/transform.py`
(event processing, no ALSA calls), `midibridge/gui.py` (Qt) and
`midibridge/model.py` (saved routes).

## License

MIT
