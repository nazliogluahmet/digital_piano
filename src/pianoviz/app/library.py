"""The song library: every processed song found in the output folder.

Nothing is registered anywhere: a song is a `<name>.score.json` with its player beside it. Songs cut
from one long recording sit in folders next to that recording's `index.html`, which makes them a set.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path

from ..cli import SCORE_SUFFIX

FIRST_CHORDS = 6


@dataclass
class Song:
    id: str  # the score's path relative to the output folder, with forward slashes
    title: str
    set: str | None  # the recording the song was cut from
    number: int | None  # its place in that recording
    duration: float
    key: str | None
    tempo: float | None
    meter: int | None
    notes: int
    chords: str  # the first few chord names
    player: str | None  # URL path of the player page
    video: str | None
    modified: float
    match: float | None = None  # how closely the notes, played back, sound like the recording (0..1): see match.py
    midi: str | None = None  # URL path of the song as a MIDI file
    audio: str | None = None  # URL path of the song's audio (what the player plays; None: the song has none)
    piano: str | None = None  # URL path of the piano version: the song re-played from its notes (synth.write_piano_track)

    def to_json(self) -> dict:
        return asdict(self)


MEDIA = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wma", ".mp4", ".m4v", ".mov",
         ".mkv", ".webm", ".avi", ".mid", ".midi"}


class Inputs:
    """Recordings waiting in the songs folder, with a song list saved next to them if there is one."""

    def __init__(self, songs: Path, out_root: Path):
        self.songs, self.out_root = Path(songs), Path(out_root)
        self._durations: dict[Path, tuple[float, float]] = {}

    def resolve(self, rel: str) -> Path | None:
        """The file for a path relative to the songs folder, if it is a recording inside it."""
        path = (self.songs / rel).resolve()
        ok = path.is_file() and path.is_relative_to(self.songs.resolve()) and path.suffix.lower() in MEDIA
        return path if ok else None

    def _duration(self, path: Path) -> float:
        from ..audio import probe

        mtime = path.stat().st_mtime
        cached = self._durations.get(path)
        if cached is None or cached[0] != mtime:
            try:
                cached = (mtime, round(probe(path).duration, 1))
            except Exception:  # a file ffmpeg can't read: still listed
                cached = (mtime, 0.0)
            self._durations[path] = cached
        return cached[1]

    def files(self) -> list[dict]:
        found = []
        if not self.songs.is_dir():
            return found
        for path in sorted(self.songs.rglob("*"), key=lambda p: p.as_posix().lower()):
            if not path.is_file() or path.suffix.lower() not in MEDIA or path.name.startswith("."):
                continue
            timeline = path.with_suffix(".txt")
            found.append({
                "path": path.relative_to(self.songs).as_posix(),
                "name": path.name,
                "size": path.stat().st_size,
                "duration": self._duration(path) if path.suffix.lower() not in (".mid", ".midi") else 0.0,
                "video": path.suffix.lower() in {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi"},
                "timeline": timeline.read_text(encoding="utf-8", errors="replace") if timeline.is_file() else "",
                "processed": (self.out_root / path.stem).is_dir(),
            })
        return found


def _url(root: Path, path: Path) -> str | None:
    return "/out/" + urllib.parse.quote(path.relative_to(root).as_posix()) if path.is_file() else None


# the formats a player can use as its audio (render.web.BROWSER_AUDIO), the usual one first
AUDIO_SUFFIXES = (".m4a", ".mp3", ".wav", ".ogg", ".opus", ".aac", ".flac", ".oga")


def _audio_url(root: Path, folder: Path, stem: str) -> str | None:
    """The song's audio file, written beside its player as <stem><suffix> (render.web.write_player)."""
    for suffix in AUDIO_SUFFIXES:
        url = _url(root, folder / f"{stem}{suffix}")
        if url:
            return url
    return None


class Library:
    """Scans the output folder; a score is only read again when its file changes."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[Path, tuple[tuple, Song]] = {}

    def songs(self) -> list[Song]:
        found = []
        for score in sorted(self.root.rglob(f"*{SCORE_SUFFIX}")):
            st = score.stat()
            kept = score.with_name(score.name.removesuffix(SCORE_SUFFIX) + ".match.json")
            ks = kept.stat() if kept.is_file() else None
            # the audio files are written beside the score a moment later (or, the piano version, by a later run):
            # their arrival counts as a change
            stem = score.name.removesuffix(SCORE_SUFFIX)
            audio = _audio_url(self.root, score.parent, stem)
            piano = _url(self.root, score.parent / f"{stem}.piano.m4a")
            stamp = (st.st_mtime, st.st_size, ks.st_mtime if ks else 0.0, ks.st_size if ks else 0, audio, piano)
            cached = self._cache.get(score)
            if cached is None or cached[0] != stamp:
                try:
                    cached = (stamp, self._read(score, st.st_mtime))
                except (OSError, ValueError, KeyError):
                    continue  # half-written or foreign file: skip it this time
                self._cache[score] = cached
            found.append(cached[1])
        found.sort(key=lambda s: (s.set or s.title.lower(), s.number or 0, s.title.lower()))
        return found

    def get(self, song_id: str) -> Song | None:
        return next((s for s in self.songs() if s.id == song_id), None)

    def _read(self, score: Path, modified: float) -> Song:
        data = json.loads(score.read_text(encoding="utf-8"))
        stem = score.name[: -len(SCORE_SUFFIX)]
        match = None
        try:
            match = float(json.loads(score.with_name(f"{stem}.match.json").read_text(encoding="utf-8"))["match"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        folder = score.parent
        in_set = folder != self.root and (folder.parent / "index.html").is_file()
        set_name = folder.parent.name if in_set else None
        number = None
        if in_set:
            m = re.match(r"(?:part)?(\d+)", folder.name)
            number = int(m.group(1)) if m else None
        title = stem
        if set_name and title.startswith(set_name + " - "):  # parts named after the recording
            title = title[len(set_name) + 3:]
        chords = [c["label"] for c in data.get("chords", []) if c.get("label") != "N.C."][:FIRST_CHORDS]
        return Song(
            id=score.relative_to(self.root).as_posix(), title=title, set=set_name, number=number,
            duration=float(data.get("duration", 0.0)), key=data.get("key"), tempo=data.get("tempo"),
            meter=data.get("meter"), notes=len(data.get("notes", [])), chords=" ".join(chords),
            player=_url(self.root, folder / f"{stem}.html"), video=_url(self.root, folder / f"{stem}.mp4"),
            modified=modified, match=match, midi=_url(self.root, folder / f"{stem}.mid"),
            audio=_audio_url(self.root, folder, stem), piano=_url(self.root, folder / f"{stem}.piano.m4a"),
        )
