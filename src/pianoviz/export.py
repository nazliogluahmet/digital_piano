"""File exports: MIDI (one track per hand, pedal, chord names as lyrics) and chord CSV."""

from __future__ import annotations

import csv
from pathlib import Path

import pretty_midi

from .model import Score

_TRACK_NAMES = {"R": "Right hand", "L": "Left hand", None: "Piano"}


def write_midi(score: Score, path: Path) -> None:
    pm = pretty_midi.PrettyMIDI(initial_tempo=score.tempo or 120.0)
    tracks: dict[str | None, pretty_midi.Instrument] = {}
    for hand in ("R", "L", None):
        notes = [n for n in score.notes if n.hand == hand]
        if not notes:
            continue
        inst = pretty_midi.Instrument(program=0, name=_TRACK_NAMES[hand])
        # the finger's release, with the pedal events below: a player or editor then sounds the same, and its
        # piano roll shows real key presses (a note the pedal holds is not drawn as a long key)
        inst.notes = [pretty_midi.Note(n.velocity, n.pitch, n.onset, max(n.released, n.onset + 0.01)) for n in notes]
        tracks[hand] = inst
    for inst in tracks.values():
        for p in score.pedals:
            inst.control_changes.append(pretty_midi.ControlChange(64, 127, p.onset))
            inst.control_changes.append(pretty_midi.ControlChange(64, 0, p.offset))
        pm.instruments.append(inst)
    pm.lyrics = [pretty_midi.Lyric(c.label, c.start) for c in score.chords]
    pm.write(str(path))


def write_chords_csv(score: Score, path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["start", "end", "label", "root", "quality", "bass"])
        for c in score.chords:
            w.writerow([f"{c.start:.3f}", f"{c.end:.3f}", c.label, c.root, c.quality, c.bass])
