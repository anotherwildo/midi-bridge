"""MIDI processing for "processed" routes.

The processing itself (channel filter and remap, transpose, velocity, message
filters, matching note-offs) lives in midi-bridge-core, a Rust crate in this
repository's core/ folder. The app uses it through the compiled
``midibridge._core`` module, and Ouroboros Studio's MIDI page uses the same
crate, so both always route MIDI the same way.
"""
from __future__ import annotations

from alsa_midi import MidiBytesEvent

from ._core import Processor
from .model import Processing

__all__ = ["Processor", "process"]


def process(ev: MidiBytesEvent, p: Processing, proc: Processor) -> MidiBytesEvent | None:
    """Return the event to send, or None to drop it.

    ``proc`` belongs to one route and remembers which notes are held, so a
    note-off always matches its note-on even if the settings were changed while
    the key was down.
    """
    out = proc.process(ev.midi_bytes, p)
    return None if out is None else MidiBytesEvent(out)
