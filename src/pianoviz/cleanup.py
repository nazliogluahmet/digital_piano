"""Post-transcription cleanup: drop ghost notes and repair overlapping same-pitch notes."""

from __future__ import annotations

from .model import NoteEvent

PIANO_LOW, PIANO_HIGH = 21, 108


def clean_notes(
    notes: list[NoteEvent],
    min_duration: float = 0.03,
    min_velocity: int = 10,
    pitch_range: tuple[int, int] = (PIANO_LOW, PIANO_HIGH),
) -> list[NoteEvent]:
    lo, hi = pitch_range
    kept = [
        n for n in notes
        if lo <= n.pitch <= hi and n.velocity >= min_velocity and n.duration >= min_duration
    ]
    kept.sort(key=lambda n: (n.pitch, n.onset))
    # A key cannot sound twice at once: cut each note at the next onset of the same pitch.
    for a, b in zip(kept, kept[1:]):
        if a.pitch == b.pitch and a.offset > b.onset:
            a.offset = max(a.onset + 0.01, b.onset - 0.005)
        if a.press is not None and a.press > a.offset:
            a.press = a.offset
    kept.sort(key=lambda n: (n.onset, n.pitch))
    return kept
