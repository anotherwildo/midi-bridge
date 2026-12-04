"""Pure MIDI event processing for "processed" routes (no ALSA calls here)."""
from __future__ import annotations

import copy

from alsa_midi import EventType

from .model import Processing

NOTE_TYPES = {EventType.NOTEON, EventType.NOTEOFF, EventType.NOTE}
CC_TYPES = {EventType.CONTROLLER, EventType.CONTROL14,
            EventType.NONREGPARAM, EventType.REGPARAM}
AFTERTOUCH_TYPES = {EventType.KEYPRESS, EventType.CHANPRESS}
CLOCK_TYPES = {EventType.CLOCK, EventType.START, EventType.STOP,
               EventType.CONTINUE, EventType.SONGPOS, EventType.SONGSEL,
               EventType.TICK, EventType.QFRAME}
CHANNEL_TYPES = (NOTE_TYPES | CC_TYPES | AFTERTOUCH_TYPES |
                 {EventType.PITCHBEND, EventType.PGMCHANGE})


def _clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


def _fresh(ev):
    """Copy an incoming event and strip its routing/timing so it can be
    re-sent from our own output port to that port's subscribers."""
    out = copy.copy(ev)
    out.source = None
    out.dest = None
    out.queue_id = None
    out.time = None
    out.tick = None
    out.relative = None
    return out


def passes_filter(ev, p: Processing) -> bool:
    t = ev.type
    if t in NOTE_TYPES:
        return p.pass_notes
    if t in CC_TYPES:
        return p.pass_cc
    if t == EventType.PITCHBEND:
        return p.pass_pitchbend
    if t == EventType.PGMCHANGE:
        return p.pass_program
    if t in AFTERTOUCH_TYPES:
        return p.pass_aftertouch
    if t in CLOCK_TYPES:
        return p.pass_clock
    if t == EventType.SYSEX:
        return p.pass_sysex
    return True


def process(ev, p: Processing, held: dict) -> object | None:
    """Return the event to send, or None to drop it.

    `held` maps (in_channel, in_note) -> (out_channel, out_note) for notes that
    are currently down, so a note-off always matches its note-on even if the
    settings were changed while the key was held.
    """
    t = ev.type
    if t in CHANNEL_TYPES and p.in_channel and ev.channel != p.in_channel - 1:
        return None
    if not passes_filter(ev, p):
        return None

    out = _fresh(ev)

    if t in CHANNEL_TYPES and p.out_channel:
        out.channel = p.out_channel - 1

    if t in NOTE_TYPES:
        key = (ev.channel, ev.note)
        is_off = t == EventType.NOTEOFF or (t == EventType.NOTEON and ev.velocity == 0)
        if is_off:
            mapped = held.pop(key, None)
            if mapped is not None:
                out.channel, out.note = mapped
                return out
            # Unknown note-off: transpose it anyway, best effort.
        new_note = ev.note + p.transpose
        if not 0 <= new_note <= 127:
            return None
        out.note = new_note
        if t == EventType.NOTEON and not is_off:
            if p.fixed_velocity:
                vel = p.fixed_velocity
            else:
                vel = round(ev.velocity * p.velocity_scale / 100)
            out.velocity = _clamp(vel, 1, 127)
            held[key] = (out.channel, out.note)
        return out

    if t == EventType.KEYPRESS:
        new_note = ev.note + p.transpose
        if not 0 <= new_note <= 127:
            return None
        out.note = new_note

    return out
