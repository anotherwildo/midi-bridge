"""MIDI engine for macOS and Windows, through RtMidi (Linux uses ALSA, in engine.py).

There's no system-wide patchbay to hand connections to here, so every message
passes through the app: direct routes send it on unchanged, processed routes run
it through midi-bridge-core first. Each device is opened once and shared by all
its routes, because Windows often lets a program open a MIDI port only once.

On a Mac the app also has two ports of its own, both called "MIDI Bridge", for
programs that don't make ports themselves. They're listed as "Other apps". On
Windows apps can't make ports, so that takes a virtual MIDI cable (loopMIDI).
"""
from __future__ import annotations

import re
import sys
import threading

from ._core import Processor
from .model import MIDI_NAME, PortInfo, Route

OTHER_APPS = PortInfo("Other apps", MIDI_NAME, "Other apps", MIDI_NAME,
                      f"Other programs, through the port called “{MIDI_NAME}”")


def port_names(raw: list[str], windows: bool) -> list[str]:
    """Names that stay the same when other devices come and go. RtMidi puts each
    port's number at the end of its name on Windows, and that number changes; two
    devices with the same name become "Keys" and "Keys (2)"."""
    out: list[str] = []
    for name in raw:
        if windows:
            name = re.sub(r" \d+$", "", name)
        unique, n = name, 1
        while unique in out:
            n += 1
            unique = f"{name} ({n})"
        out.append(unique)
    return out


class _Output:
    def __init__(self, dev):
        self.dev = dev
        self.lock = threading.Lock()       # controllers send from their own threads

    def send(self, msg) -> None:
        with self.lock:
            if self.dev is not None:
                self.dev.send_message(msg)

    def close(self) -> None:
        with self.lock:
            dev, self.dev = self.dev, None
        if dev is not None:
            dev.close_port()
            dev.delete()


class _Live:
    """A route that's connected."""

    def __init__(self, route: Route, src: tuple, dst: tuple, out: _Output):
        self.route, self.src, self.dst, self.out = route, src, dst, out
        self.proc = Processor()


class Engine:
    def __init__(self, virtual: bool | None = None, windows: bool | None = None):
        import rtmidi            # here, so Linux packages don't need it
        self._rt = rtmidi
        self._windows = sys.platform == "win32" if windows is None else windows
        self._virtual = not self._windows if virtual is None else virtual
        # these two only list the ports (making new ones every time would leak)
        self._list_in, self._list_out = rtmidi.MidiIn(name=MIDI_NAME), rtmidi.MidiOut(name=MIDI_NAME)
        self._live: dict[str, _Live] = {}                   # route id -> connection
        self._by_src: dict[tuple, tuple[_Live, ...]] = {}   # what each input feeds
        self._inputs: dict[tuple, object] = {}              # open devices, by address
        self._outputs: dict[tuple, _Output] = {}
        self.activity: dict[tuple, int] = {}                # source addr -> count
        self._own_in = None
        if self._virtual:
            self._own_in = self._new_input(OTHER_APPS.addr)
            self._own_in.open_virtual_port(MIDI_NAME)
            own_out = rtmidi.MidiOut(name=MIDI_NAME)
            own_out.open_virtual_port(MIDI_NAME)
            self._outputs[OTHER_APPS.addr] = _Output(own_out)

    # ------------------------------------------------------------ ports
    def _names(self, lister) -> list[str]:
        return port_names(lister.get_ports(), self._windows)

    def list_ports(self) -> tuple[list[PortInfo], list[PortInfo]]:
        """Return (sources, destinations), with the app's own ports as "Other apps"."""
        def infos(kind, lister):
            own = [OTHER_APPS] if self._virtual else []
            return own + [PortInfo(kind, n, n, n, n) for n in self._names(lister)
                          if not (self._virtual and n == MIDI_NAME)]
        return infos("in", self._list_in), infos("out", self._list_out)

    def _new_input(self, addr):
        dev = self._rt.MidiIn(name=MIDI_NAME)
        dev.ignore_types(sysex=False, timing=False, active_sense=False)
        dev.set_callback(lambda event, _data=None: self._received(addr, event[0]))
        return dev

    def _open(self, dev, lister, addr) -> object:
        try:
            dev.open_port(self._names(lister).index(addr[1]), MIDI_NAME)
            return dev
        except Exception:
            dev.delete()
            raise

    def _input(self, addr) -> None:
        if addr not in self._inputs and addr != OTHER_APPS.addr:
            self._inputs[addr] = self._open(self._new_input(addr), self._list_in, addr)

    def _output(self, addr) -> _Output:
        if addr not in self._outputs:
            self._outputs[addr] = _Output(
                self._open(self._rt.MidiOut(name=MIDI_NAME), self._list_out, addr))
        return self._outputs[addr]

    # ----------------------------------------------------------- routes
    def apply(self, route: Route, src: PortInfo | None, dst: PortInfo | None) -> str:
        """Make the connections match `route`. Returns a status string:
        'live', 'waiting' (a device is missing), 'off' or 'error: ...'."""
        if not route.enabled or src is None or dst is None:
            self.remove(route.id)
            return "waiting" if route.enabled else "off"
        have = self._live.get(route.id)
        if have and (have.src, have.dst) == (src.addr, dst.addr):
            have.route = route
            return "live"
        self.remove(route.id)
        try:
            out = self._output(dst.addr)
            self._input(src.addr)
        except (self._rt.RtMidiError, OSError, ValueError):
            self._tidy()
            return ("error: another program is using it" if self._windows
                    else "error: couldn't open the port")
        self._live[route.id] = _Live(route, src.addr, dst.addr, out)
        self._index()
        return "live"

    def remove(self, route_id: str) -> None:
        if self._live.pop(route_id, None):
            self._index()
            self._tidy()

    def sync_monitors(self, active_sources: set) -> None:
        """Nothing to do: inputs are opened and closed with their routes."""

    def _index(self) -> None:
        by: dict[tuple, tuple[_Live, ...]] = {}
        for live in self._live.values():
            by[live.src] = by.get(live.src, ()) + (live,)
        self._by_src = by          # swapped whole; the MIDI threads only read it

    def _tidy(self) -> None:
        """Close devices that no route uses, so other programs can have them."""
        used = {a for live in self._live.values() for a in (live.src, live.dst)}
        used.add(OTHER_APPS.addr)
        for addr in [a for a in self._inputs if a not in used]:
            dev = self._inputs.pop(addr)
            dev.close_port()
            dev.delete()
        for addr in [a for a in self._outputs if a not in used]:
            self._outputs.pop(addr).close()

    # --------------------------------------------------------- messages
    def _received(self, addr, msg) -> None:
        """A message from an input (on that input's own thread)."""
        self.activity[addr] = self.activity.get(addr, 0) + 1
        for live in self._by_src.get(addr, ()):
            out = msg
            if live.route.mode != "direct":
                out = live.proc.process(bytes(msg), live.route.processing)
                if out is None:
                    continue
            try:
                live.out.send(list(out))
            except (self._rt.RtMidiError, OSError, ValueError):
                pass               # unplugged; the next look at the ports sorts it out

    def panic(self) -> None:
        """All Notes Off + Reset All Controllers on all 16 channels of every
        destination, and forget held notes."""
        for live in list(self._live.values()):
            live.proc.clear()
        for out in {live.out for live in self._live.values()}:
            try:
                for ch in range(16):
                    for cc in (123, 121, 120):
                        out.send([0xB0 | ch, cc, 0])
            except (self._rt.RtMidiError, OSError):
                pass

    def close(self) -> None:
        self._live.clear()
        self._index()
        self._tidy()
        if self._own_in is not None:
            self._own_in.close_port()
            self._own_in.delete()
            self._own_in = None
        for out in self._outputs.values():
            out.close()
        self._outputs.clear()
