from alsa_midi import (ClockEvent, ControlChangeEvent, NoteOffEvent,
                       NoteOnEvent, PitchBendEvent, SysExEvent)

from midibridge.model import Processing, Route, PortRef, Settings
from midibridge.transform import process


def test_default_passes_everything_unchanged():
    p = Processing()
    ev = NoteOnEvent(note=60, channel=2, velocity=90, dest=(129, 1), source=(20, 0))
    out = process(ev, p, {})
    assert (out.note, out.channel, out.velocity) == (60, 2, 90)
    assert out.dest is None and out.source is None  # re-routable
    assert ev.dest is not None  # original untouched


def test_channel_filter_and_remap():
    p = Processing(in_channel=1, out_channel=10)
    assert process(NoteOnEvent(60, channel=3), p, {}) is None
    out = process(ControlChangeEvent(channel=0, param=7, value=100), p, {})
    assert out.channel == 9 and out.value == 100


def test_transpose_and_matching_note_off_after_settings_change():
    held = {}
    p = Processing(transpose=12)
    on = process(NoteOnEvent(60, channel=0, velocity=100), p, held)
    assert on.note == 72
    p2 = Processing(transpose=-5)  # user changes setting while key is down
    off = process(NoteOffEvent(60, channel=0, velocity=0), p2, held)
    assert off.note == 72 and held == {}


def test_note_on_zero_velocity_is_note_off():
    held = {}
    p = Processing(transpose=2)
    process(NoteOnEvent(60, velocity=80), p, held)
    off = process(NoteOnEvent(60, velocity=0), p, held)
    assert off.note == 62 and off.velocity == 0 and not held


def test_out_of_range_transpose_dropped():
    assert process(NoteOnEvent(120), Processing(transpose=12), {}) is None


def test_velocity():
    assert process(NoteOnEvent(60, velocity=100), Processing(velocity_scale=200), {}).velocity == 127
    assert process(NoteOnEvent(60, velocity=5), Processing(velocity_scale=10), {}).velocity == 1
    assert process(NoteOnEvent(60, velocity=5), Processing(fixed_velocity=100), {}).velocity == 100


def test_type_filters():
    p = Processing(pass_clock=False, pass_sysex=False, pass_pitchbend=False)
    assert process(ClockEvent(), p, {}) is None
    assert process(SysExEvent(b"\xf0\x7e\x7f\x06\x01\xf7"), p, {}) is None
    assert process(PitchBendEvent(channel=0, value=100), p, {}) is None
    assert process(NoteOnEvent(60), p, {}) is not None


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    s = Settings(routes=[Route(PortRef("MPK mini 3", "MPK mini 3 MIDI 1"),
                               PortRef("Surge XT", "Surge XT MIDI In"),
                               mode="processed", processing=Processing(transpose=-12))])
    s.save()
    s2 = Settings.load()
    assert s2.routes[0] == s.routes[0]
