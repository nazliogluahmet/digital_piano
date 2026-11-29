"""Spotify Basic Pitch: lightweight, instrument-agnostic polyphonic transcription.

Less accurate than the piano-specific model and has no pedal output, but works for guitar, voice
and other instruments, so it is the starting point for non-piano work.

Basic Pitch needs TensorFlow 2.15 and numpy 1.x, which would downgrade numpy in this environment.
So it runs isolated through `uv tool run` (its own cached environment; the first run downloads
about 600 MB) and hands back a MIDI file, which is read with pianoviz.midi.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..midi import load_midi
from ..model import NoteEvent, PedalEvent
from ..system import NO_WINDOW


class BasicPitchTranscriber:
    name = "basic-pitch"

    def transcribe(self, audio_path: Path, cache_dir: Path | None = None) -> tuple[list[NoteEvent], list[PedalEvent]]:
        uv = shutil.which("uv")
        if uv is None:
            raise RuntimeError("the basic-pitch backend needs `uv` on PATH (https://docs.astral.sh/uv/)")
        with tempfile.TemporaryDirectory() as tmp:
            cmd = [uv, "tool", "run", "--python", "3.11", "--from", "basic-pitch",
                   "basic-pitch", tmp, str(Path(audio_path).resolve())]
            print("Running Basic Pitch in its own environment (first run downloads ~600 MB)...", file=sys.stderr)
            proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
            midis = list(Path(tmp).glob("*.mid"))
            if proc.returncode != 0 or not midis:
                raise RuntimeError(f"basic-pitch failed:\n{proc.stdout}\n{proc.stderr}")
            notes, _ = load_midi(midis[0])
        for n in notes:
            n.hand = None
        return notes, []
