"""MIDI file input: exact notes and pedal (e.g. recorded from a digital piano), no transcription needed."""

from __future__ import annotations

from pathlib import Path

import pretty_midi

from .model import NoteEvent, PedalEvent

MIDI_SUFFIXES = {".mid", ".midi"}


def load_midi(path: Path) -> tuple[list[NoteEvent], list[PedalEvent]]:
    """Notes and sustain-pedal events from all non-drum tracks.

    Hands come from the tracks when the file has exactly two piano tracks (named left/right, or
    else the lower one is the left hand); otherwise they are left unset for the heuristic.
    """
    pm = pretty_midi.PrettyMIDI(str(path))
    tracks = [i for i in pm.instruments if not i.is_drum and i.notes]
    hands = _track_hands(tracks)
    notes = [
        NoteEvent(n.pitch, round(n.start, 4), round(n.end, 4), max(1, n.velocity), hand)
        for inst, hand in zip(tracks, hands)
        for n in inst.notes
        if n.end > n.start
    ]
    notes.sort(key=lambda n: (n.onset, n.pitch))
    return notes, _pedals([c for i in pm.instruments for c in i.control_changes if c.number == 64])


def _track_hands(tracks: list[pretty_midi.Instrument]) -> list[str | None]:
    if len(tracks) != 2:
        return [None] * len(tracks)
    names = [t.name.lower() for t in tracks]
    if any("left" in n for n in names) and any("right" in n for n in names):
        return ["L" if "left" in n else "R" for n in names]
    mean = [sum(n.pitch for n in t.notes) / len(t.notes) for t in tracks]
    return ["L", "R"] if mean[0] <= mean[1] else ["R", "L"]


def _pedals(changes: list[pretty_midi.ControlChange]) -> list[PedalEvent]:
    """Sustain pedal intervals from CC64 (value >= 64 is down), merged across tracks."""
    intervals, down_at = [], None
    for c in sorted(changes, key=lambda c: c.time):
        if c.value >= 64 and down_at is None:
            down_at = c.time
        elif c.value < 64 and down_at is not None:
            intervals.append((down_at, c.time))
            down_at = None
    merged: list[list[float]] = []
    for a, b in intervals:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [PedalEvent(round(a, 4), round(b, 4)) for a, b in merged if b > a]
