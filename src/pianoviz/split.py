"""Split a long recording (a compilation, a medley) into its songs.

Songs are separated where the audio goes quiet for longer than a pause inside a song usually
lasts (default 5 s; in the Coldplay medley the gap between songs is 7.9 s and pauses within a song
are at most 3.4 s). Times can also be given by hand, or as a song list with titles (a timeline).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np

from .audio import ffmpeg_exe, load_audio
from .system import NO_WINDOW

SPLIT_GAP = 5.0  # seconds of quiet that separate two songs
MIN_PART = 60.0  # shorter parts are joined to a neighbour (an intro, applause...)
SILENCE_DB = -40.0
LEAD_IN = 0.3  # keep a little before a song's first sound so its attack is not cut
TAIL = 0.5  # and a little after its last


def parse_time(text: str) -> float:
    """'549', '549.5', '9:09', '1:02:03' -> seconds."""
    parts = [float(p) for p in text.strip().split(":")]
    seconds = 0.0
    for p in parts:
        seconds = seconds * 60 + p
    return seconds


def detect_silences(path: Path, min_gap: float = SPLIT_GAP, noise_db: float = SILENCE_DB,
                    duration: float | None = None) -> list[tuple[float, float]]:
    """(start, end) of every stretch quieter than `noise_db` for at least `min_gap` seconds."""
    cmd = [ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(path), "-vn",
           "-af", f"silencedetect=noise={noise_db}dB:d={min_gap}", "-f", "null", "-"]
    log = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW).stderr.decode(errors="replace")
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    if len(ends) < len(starts):  # quiet until the very end
        ends.append(duration if duration is not None else starts[-1] + min_gap)
    return [(max(0.0, s), e) for s, e in zip(starts, ends)]


def plan_parts(duration: float, silences: list[tuple[float, float]] | None = None,
               cut_times: list[float] | None = None, min_part: float = MIN_PART) -> list[tuple[float, float]]:
    """[(start, end)] of each song. Given cut times win; otherwise the sound between long silences."""
    if cut_times:
        bounds = [0.0] + sorted(t for t in cut_times if 0 < t < duration) + [duration]
        return [(a, b) for a, b in zip(bounds, bounds[1:]) if b > a]
    parts, start = [], 0.0
    for s, e in sorted(silences or []):
        if s > start:
            parts.append((start, s))
        start = max(start, e)
    if start < duration:
        parts.append((start, duration))
    # join parts that are too short to be a song to the following part (the last one to the previous)
    merged: list[list[float]] = []
    for a, b in parts:
        if merged and merged[-1][1] - merged[-1][0] < min_part:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    if len(merged) > 1 and merged[-1][1] - merged[-1][0] < min_part:
        last = merged.pop()
        merged[-1][1] = last[1]
    return [(max(0.0, a - LEAD_IN), min(duration, b + TAIL)) for a, b in merged]


_CLOCK = re.compile(r"(?<![\d:])(?:\d{1,2}:)?\d{1,2}:\d{2}(?![\d:])")


def parse_timeline(text: str) -> list[tuple[float, str]]:
    """A song list as in a video description, one song per line with its start time:
    '1. Daddy 00:00', '00:00 Daddy' or 'Daddy - 1:02:03'. Returns [(start s, title)] in time order;
    lines without a time are skipped."""
    songs = []
    for line in text.splitlines():
        m = _CLOCK.search(line)
        if not m:
            continue
        title = re.sub(r"^\s*\d+\s*[.)]\s*", "", line[:m.start()] + " " + line[m.end():])  # numbering
        title = " ".join(title.split()).strip(" -–—|:·")
        songs.append((parse_time(m.group()), title or f"Song {len(songs) + 1}"))
    return sorted(songs, key=lambda s: s[0])


def safe_name(title: str) -> str:
    """A title usable as a file or folder name on Windows ('Birds/The Scientist' keeps both names: 'Birds - The Scientist')."""
    name = re.sub(r"\s*[/\\]\s*", " - ", title)
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "", name)
    return " ".join(name.split()).rstrip(". ")[:80]


SNAP = 1.0  # s: a song start given to the second may move this far to avoid cutting through a note


def snap_cut(path: Path, t: float, reach: float = SNAP) -> float:
    """Where to cut for a song start given to the second (as in a song list): the quietest moment
    within `reach` of `t`, the one nearest `t` if several are about as quiet.

    Deliberately local: between songs that run on without a gap, or after an outro of soft notes,
    a wider search finds quiet moments that aren't the boundary."""
    sr, hop, win = 8000, 160, 800  # 20 ms steps, 100 ms windows
    start = max(0.0, t - reach)
    y = load_audio(path, sr, start=start, duration=t + reach - start)
    if len(y) < win:
        return t
    frames = np.lib.stride_tricks.sliding_window_view(y, win)[::hop]
    level = 10 * np.log10(np.mean(frames ** 2, axis=1) + 1e-12)
    centres = start + (np.arange(len(level)) * hop + win / 2) / sr
    quiet = np.flatnonzero(level <= level.min() + 3.0)
    return round(float(centres[quiet[np.argmin(np.abs(centres[quiet] - t))]]), 2)


def clock_for_filename(seconds: float) -> str:
    """'9-09' or '1-02-03': a time usable in file names (no colons on Windows)."""
    s = int(round(seconds))
    return f"{s // 3600}-{s % 3600 // 60:02d}-{s % 60:02d}" if s >= 3600 else f"{s // 60}-{s % 60:02d}"
