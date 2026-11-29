"""Render notes to audio with a SoundFont, for inputs that have no audio of their own (MIDI files).

The default SoundFont is the small General MIDI one bundled with pretty_midi: fine for previews,
not a concert piano. Pass any .sf2 (e.g. a Salamander Grand Piano conversion) for better sound.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pretty_midi
import tinysoundfont

from .model import NoteEvent, PedalEvent
from .system import NO_WINDOW

SAMPLE_RATE = 44100
DEFAULT_SOUNDFONT = Path(pretty_midi.__file__).parent / "TimGM6mb.sf2"


def render(
    notes: list[NoteEvent],
    pedals: list[PedalEvent],
    soundfont: Path | None = None,
    sr: int = SAMPLE_RATE,
    tail: float = 2.0,
    normalise: bool = True,
) -> np.ndarray:
    """Stereo float32 audio (n, 2), peak-normalised to 0.9 (or as the synth made it)."""
    synth = tinysoundfont.Synth(samplerate=sr)
    sfid = synth.sfload(str(soundfont or DEFAULT_SOUNDFONT))
    synth.program_select(0, sfid, 0, 0)
    # (time, order, kind, a, b): at equal times note-offs go first, then note-ons, then pedal
    events = []
    for n in notes:
        events.append((n.onset, 1, "on", n.pitch, n.velocity))
        events.append((n.offset, 0, "off", n.pitch, 0))
    for p in pedals:
        events.append((p.onset, 2, "cc", 64, 127))
        events.append((p.offset, 2, "cc", 64, 0))
    events.sort(key=lambda e: (e[0], e[1]))
    chunks, now = [], 0
    for time, _, kind, a, b in events:
        target = round(time * sr)
        if target > now:
            chunks.append(np.frombuffer(synth.generate(target - now), dtype=np.float32).copy())
            now = target
        if kind == "on":
            synth.noteon(0, a, b)
        elif kind == "off":
            synth.noteoff(0, a)
        else:
            synth.control_change(0, a, b)
    chunks.append(np.frombuffer(synth.generate(round(tail * sr)), dtype=np.float32).copy())
    audio = np.concatenate(chunks).reshape(-1, 2)
    return audio / max(1e-6, float(np.abs(audio).max())) * 0.9 if normalise else audio


HAND_TRACKS = {"L": "left", "R": "right"}


def hand_of(n: NoteEvent) -> str:
    """The note's hand, or a guess from its pitch when the split didn't say."""
    return n.hand or ("L" if n.pitch < 60 else "R")


def render_hands(notes: list[NoteEvent], pedals: list[PedalEvent], soundfont: Path | None = None,
                 sr: int = SAMPLE_RATE) -> dict[str, np.ndarray]:
    """One track per hand ({"L": audio, "R": audio}), equally long, scaled together so their balance
    stays as played (each alone would be normalised to full loudness)."""
    raw = {}
    for hand in HAND_TRACKS:
        mine = [n for n in notes if hand_of(n) == hand]
        raw[hand] = render(mine, pedals, soundfont, sr, normalise=False) if mine else np.zeros((sr, 2), np.float32)
    length = max(len(a) for a in raw.values())
    peak = 1e-6  # of the two together, found 10 s at a time: a long song's audio is hundreds of MB
    for start in range(0, length, sr * 10):
        mix = np.zeros((min(sr * 10, length - start), 2), np.float32)
        for a in raw.values():
            part = a[start:start + sr * 10]
            mix[:len(part)] += part
        peak = max(peak, float(np.abs(mix).max()))
    tracks = {}
    for hand, a in raw.items():
        a *= 0.9 / peak  # in place
        tracks[hand] = a if len(a) == length else np.pad(a, ((0, length - len(a)), (0, 0)))
    return tracks


PIANO_TRACK = "piano"  # <stem>.piano.m4a: both hands together, the "piano version" the music bar plays first


def piano_track_path(out_dir: Path, stem: str) -> Path:
    return out_dir / f"{stem}.{PIANO_TRACK}.m4a"


def write_piano_track(notes: list[NoteEvent], pedals: list[PedalEvent], out_dir: Path, stem: str,
                      soundfont: Path | None = None) -> Path:
    """<stem>.piano.m4a: the whole song re-played from its notes (both hands, with the pedal), as one file. It
    is what the two per-hand tracks add up to, so listening to it is listening to "Each hand" in the player."""
    import subprocess

    from .audio import ffmpeg_exe

    path = piano_track_path(out_dir, stem)
    audio = render(notes, pedals, soundfont) if notes else np.zeros((SAMPLE_RATE, 2), np.float32)
    cmd = [ffmpeg_exe(), "-y", "-v", "error", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "2", "-i", "-",
           "-c:a", "aac", "-b:a", "96k", str(path)]
    subprocess.run(cmd, input=audio.tobytes(), check=True, creationflags=NO_WINDOW)
    return path


def write_hand_tracks(notes: list[NoteEvent], pedals: list[PedalEvent], out_dir: Path, stem: str,
                      soundfont: Path | None = None) -> dict[str, Path]:
    """<stem>.left.m4a and <stem>.right.m4a: the song re-played from its notes, one track per hand."""
    import subprocess

    from .audio import ffmpeg_exe

    paths = {}
    for hand, audio in render_hands(notes, pedals, soundfont).items():
        path = out_dir / f"{stem}.{HAND_TRACKS[hand]}.m4a"
        cmd = [ffmpeg_exe(), "-y", "-v", "error", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "2", "-i", "-",
               "-c:a", "aac", "-b:a", "128k", str(path)]
        subprocess.run(cmd, input=audio.tobytes(), check=True, creationflags=NO_WINDOW)
        paths[hand] = path
    return paths
