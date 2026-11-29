"""Progress for whoever runs pianoviz. People see the usual lines on the terminal; with
`--progress json` the app also gets one JSON object per line on stdout:

    {"type": "plan", "songs": [{"title": ..., "duration": ...}, ...], "video": true}
    {"type": "progress", "song": 3, "stage": "transcribe", "fraction": 0.42}
    {"type": "song-done", "song": 3, "title": ..., "player": ..., "skipped": false}
    {"type": "done"}   or   {"type": "error", "message": ...}

Stages of a song, in order: transcribe, read-video, analyze, player, video. Nested work (a block of a
long transcription) reports through `span`, which maps its 0..1 onto a part of the stage.
"""

from __future__ import annotations

import contextlib
import json
from typing import TextIO

_out: TextIO | None = None  # where JSON lines go; None: JSON progress is off
_song: int | None = None
_spans: list[tuple[float, float]] = []


def enable_json(stream: TextIO) -> None:
    global _out
    _out = stream


def enabled() -> bool:
    return _out is not None


def emit(kind: str, **fields) -> None:
    if _out is not None:
        _out.write(json.dumps({"type": kind, **fields}) + "\n")
        _out.flush()


def set_song(number: int | None) -> None:
    """The song (1-based, in the plan) the following stages belong to."""
    global _song
    _song = number


def song_done(skipped: bool = False) -> None:
    """The current song is finished (or was already, when resuming)."""
    emit("song-done", song=_song, skipped=skipped)


def stage(name: str, fraction: float = 0.0) -> None:
    for lo, hi in reversed(_spans):
        fraction = lo + (hi - lo) * fraction
    emit("progress", song=_song, stage=name, fraction=round(min(1.0, max(0.0, fraction)), 4))


@contextlib.contextmanager
def span(lo: float, hi: float):
    """Inside, a stage's fraction 0..1 means lo..hi of the enclosing one."""
    _spans.append((lo, hi))
    try:
        yield
    finally:
        _spans.pop()


def reset() -> None:
    """Back to off (tests)."""
    global _out, _song
    _out, _song = None, None
    _spans.clear()
