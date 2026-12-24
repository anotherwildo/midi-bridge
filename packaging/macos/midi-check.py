"""Sends real MIDI through the engine on a Mac, between ports made for the test
(the build runs this; a stand-in for a keyboard, a synth and a DAW)."""
import time

import rtmidi

from midibridge.engine_portable import OTHER_APPS, Engine
from midibridge.model import PortRef, Processing, Route


def listener(name):
    dev, got = rtmidi.MidiIn(name=name), []
    dev.ignore_types(sysex=False, timing=False)
    dev.set_callback(lambda ev, _: got.append(ev[0]))
    return dev, got


def keyboard():
    dev = rtmidi.MidiOut(name="Test")
    dev.open_virtual_port("Test keys")
    time.sleep(0.5)
    return dev


keys = keyboard()
synth, heard = listener("Test synth")
synth.open_virtual_port("Test synth")
engine = Engine()
KEYS, SYNTH = PortRef("Test keys", "Test keys"), PortRef("Test synth", "Test synth")
routes = [Route(KEYS, SYNTH, mode="processed", processing=Processing(transpose=12)),
          Route(KEYS, OTHER_APPS.ref)]


def poll():
    ins, outs = engine.list_ports()
    print([p.ref.label for p in ins], [p.ref.label for p in outs])
    return [engine.apply(r, next((p for p in ins if p.ref == r.source), None),
                         next((p for p in outs if p.ref == r.dest), None)) for r in routes]


assert poll() == ["live", "live"]
daw, daw_heard = listener("Test DAW")
daw.open_port(daw.get_ports().index("MIDI Bridge"))
sysex = [0xF0, *([1] * 600), 0xF7]
for m in ([0x90, 60, 100], [0xF8], sysex, [0x80, 60, 0]):
    keys.send_message(m)
    time.sleep(0.1)
time.sleep(0.5)
assert daw_heard == [[0x90, 60, 100], [0xF8], sysex, [0x80, 60, 0]], daw_heard
assert heard == [[0x90, 72, 100], [0xF8], sysex, [0x80, 72, 0]], heard

keys.close_port()               # unplugged...
keys.delete()
time.sleep(0.5)
assert poll() == ["waiting", "waiting"]
keys = keyboard()               # ...and back
assert poll() == ["live", "live"]
heard.clear()
keys.send_message([0xB0, 1, 2])
time.sleep(0.5)
assert heard == [[0xB0, 1, 2]], heard
engine.close()
print("MIDI works")
