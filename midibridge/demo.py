"""Fake engine for trying the interface without MIDI hardware (`--demo`)."""
from __future__ import annotations

import random

from .engine import PortInfo


class DemoEngine:
    def __init__(self):
        self.activity: dict = {}
        self._src = [
            PortInfo(14, 0, "Midi Through", "Midi Through Port-0"),
            PortInfo(24, 0, "MPK mini 3", "MPK mini 3 MIDI 1"),
            PortInfo(28, 0, "MIDI Mix", "MIDI Mix MIDI 1"),
            PortInfo(32, 0, "MPD218", "MPD218 MIDI 1"),
        ]
        self._dst = [
            PortInfo(14, 0, "Midi Through", "Midi Through Port-0"),
            PortInfo(128, 0, "FLUID Synth (Qsynth1)", "Synth input port (Qsynth1:0)"),
            PortInfo(129, 0, "Surge XT", "Surge XT MIDI In"),
            PortInfo(36, 0, "Minilogue", "Minilogue MIDI 1"),
        ]

    def list_ports(self):
        return list(self._src), list(self._dst)

    def apply(self, route, src, dst):
        if not route.enabled:
            return "off"
        return "live" if src and dst else "waiting"

    def remove(self, route_id):
        pass

    def sync_monitors(self, active):
        for a in active:
            if random.random() < 0.3:
                self.activity[a] = self.activity.get(a, 0) + 1

    def panic(self):
        pass

    def close(self):
        pass
