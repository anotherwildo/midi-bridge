"""The app's processed routes, through midi-bridge-core (the compiled
midibridge._core module). The same cases are tested in Rust in core/src/lib.rs."""
import pytest

pytest.importorskip("alsa_midi")          # Linux only; test_portable.py has the others
from alsa_midi import MidiBytesEvent  # noqa: E402

from midibridge.model import PortRef, Processing, Route, Settings  # noqa: E402
from midibridge.transform import Processor, process  # noqa: E402


def run(msg, p, proc=None):
    out = process(MidiBytesEvent(bytes(msg)), p, proc or Processor())
    return None if out is None else list(out.midi_bytes)


def test_default_passes_everything_unchanged():
    ev = MidiBytesEvent(bytes([0x92, 60, 90]), dest=(129, 1), source=(20, 0))
    out = process(ev, Processing(), Processor())
    assert list(out.midi_bytes) == [0x92, 60, 90]
    assert out.dest is None and out.source is None  # re-routable
    assert ev.dest is not None  # original untouched


def test_channel_filter_and_remap():
    p = Processing(in_channel=1, out_channel=10)
    assert run([0x93, 60, 100], p) is None
    assert run([0xB0, 7, 100], p) == [0xB9, 7, 100]


def test_transpose_and_matching_note_off_after_settings_change():
    proc = Processor()
    assert run([0x90, 60, 100], Processing(transpose=12), proc)[1] == 72
    # the user changes the setting while the key is down
    assert run([0x80, 60, 0], Processing(transpose=-5), proc)[1] == 72
    assert proc.held_count == 0


def test_note_on_zero_velocity_is_note_off():
    proc = Processor()
    p = Processing(transpose=2)
    run([0x90, 60, 80], p, proc)
    assert run([0x90, 60, 0], p, proc) == [0x90, 62, 0]
    assert proc.held_count == 0


def test_out_of_range_transpose_dropped():
    assert run([0x90, 120, 64], Processing(transpose=12)) is None


def test_velocity():
    assert run([0x90, 60, 100], Processing(velocity_scale=200))[2] == 127
    assert run([0x90, 60, 5], Processing(velocity_scale=10))[2] == 1
    assert run([0x90, 60, 5], Processing(fixed_velocity=100))[2] == 100


def test_type_filters():
    p = Processing(pass_clock=False, pass_sysex=False, pass_pitchbend=False)
    assert run([0xF8], p) is None
    assert run([0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7], p) is None
    assert run([0xE0, 100, 64], p) is None
    assert run([0x90, 60, 64], p) is not None


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    s = Settings(routes=[Route(PortRef("MPK mini 3", "MPK mini 3 MIDI 1"),
                               PortRef("Surge XT", "Surge XT MIDI In"),
                               mode="processed", processing=Processing(transpose=-12))])
    s.save()
    s2 = Settings.load()
    assert s2.routes[0] == s.routes[0]
