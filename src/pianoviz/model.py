"""Instrument-agnostic data model shared by every pipeline stage.

`Score` is the single interchange format: transcription fills `notes`/`pedals`,
analysis fills `beats`/`chords`/`hand`, and renderers (video, web player) only read it.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

SCORE_VERSION = 1


@dataclass
class NoteEvent:
    pitch: int  # MIDI pitch, 21 (A0) .. 108 (C8) for piano
    onset: float  # seconds
    offset: float  # seconds, when the note stops sounding (the sustain pedal can hold it on after the key lifts)
    velocity: int  # 1..127
    hand: str | None = None  # "L" | "R" | None
    press: float | None = None  # seconds, when the finger lifts the key (<= offset); None: not known apart from offset

    @property
    def released(self) -> float:
        """When the key is lifted: `press`, or `offset` when that isn't known separately."""
        return self.offset if self.press is None else self.press

    @property
    def duration(self) -> float:
        return self.offset - self.onset


@dataclass
class PedalEvent:
    onset: float
    offset: float


@dataclass
class ChordEvent:
    start: float
    end: float
    label: str  # display name, e.g. "Am7", "C/E", "N.C."
    root: int | None = None  # pitch class 0..11, None for N.C.
    quality: str | None = None  # key into chords.QUALITIES
    bass: int | None = None  # pitch class of the bass note


@dataclass
class Score:
    source: str  # audio path the score was made from
    duration: float  # seconds of audio
    instrument: str = "piano"
    transcriber: str = ""
    notes: list[NoteEvent] = field(default_factory=list)
    pedals: list[PedalEvent] = field(default_factory=list)
    beats: list[float] = field(default_factory=list)
    downbeats: list[float] = field(default_factory=list)
    tempo: float | None = None
    meter: int | None = None  # beats per bar
    key: str | None = None
    chords: list[ChordEvent] = field(default_factory=list)
    presses: str | None = None  # where the notes' `press` came from: "video", "midi", "estimate:<model>"; None: not known
    version: int = SCORE_VERSION

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Score:
        d = dict(d)
        d["notes"] = [NoteEvent(**n) for n in d.get("notes", [])]
        d["pedals"] = [PedalEvent(**p) for p in d.get("pedals", [])]
        d["chords"] = [ChordEvent(**c) for c in d.get("chords", [])]
        return cls(**d)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> Score:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
