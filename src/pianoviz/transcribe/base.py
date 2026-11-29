"""Transcriber plugin interface and registry."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Protocol

from ..model import NoteEvent, PedalEvent


class Transcriber(Protocol):
    name: str

    def transcribe(self, audio_path: Path, cache_dir: Path | None = None
                   ) -> tuple[list[NoteEvent], list[PedalEvent]]:
        """`cache_dir`: where a backend may keep partial results of long recordings (resume)."""
        ...


def _bytedance() -> Transcriber:
    from .bytedance import ByteDancePianoTranscriber

    return ByteDancePianoTranscriber()


def _basic_pitch() -> Transcriber:
    from .basic_pitch import BasicPitchTranscriber

    return BasicPitchTranscriber()


# Imports are lazy so that a missing optional backend only fails when selected.
BACKENDS: dict[str, Callable[[], Transcriber]] = {
    "bytedance": _bytedance,
    "basic-pitch": _basic_pitch,
}


def get_transcriber(name: str) -> Transcriber:
    try:
        return BACKENDS[name]()
    except KeyError:
        raise ValueError(f"unknown backend {name!r}; choose from {sorted(BACKENDS)}") from None
