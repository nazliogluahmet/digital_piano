"""Audio decoding through the ffmpeg binary bundled with imageio-ffmpeg.

Using ffmpeg instead of soundfile/audioread means any container a YouTube download
may come in (m4a, webm/opus, mp3, wav, flac, mp4) decodes the same way on every OS.
Long recordings are read in pieces (`start` / `duration`) so memory stays bounded.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from .system import NO_WINDOW


def ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


@dataclass
class MediaInfo:
    duration: float  # seconds
    audio_codec: str | None  # e.g. "aac", "mp3", "vorbis"; None if no audio stream


def probe(path: str | Path) -> MediaInfo:
    """Duration and audio codec from the file header (no decoding)."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(path)], capture_output=True,
                          creationflags=NO_WINDOW)
    info = proc.stderr.decode(errors="replace")
    codec = re.search(r"Stream #\S+.*?: Audio: (\w+)", info)
    duration = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", info)
    if duration:
        h, m, s = duration.groups()
        seconds = int(h) * 3600 + int(m) * 60 + float(s)
    else:  # some streams have no header duration: decode at a low rate and count
        seconds = len(load_audio(path, sr=4000)) / 4000
    return MediaInfo(seconds, codec.group(1) if codec else None)


def extract_audio(src: str | Path, dest: str | Path, start: float = 0.0, duration: float | None = None) -> None:
    """Write the audio track (or a part of it) of any media file to an .m4a file.

    AAC audio (as in mp4 videos) is copied without re-encoding: instant and lossless.
    """
    copy = probe(src).audio_codec == "aac"
    cmd = [ffmpeg_exe(), "-nostdin", "-v", "error", "-y"]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-i", str(src), "-vn"] + (["-c:a", "copy"] if copy else ["-c:a", "aac", "-b:a", "192k"]) + [str(dest)]
    proc = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg could not extract audio from {src}:\n{proc.stderr.decode(errors='replace')}")


def load_audio(
    path: str | Path, sr: int, mono: bool = True, start: float = 0.0, duration: float | None = None
) -> np.ndarray:
    """Decode `path` (or `duration` seconds of it from `start`) to float32 at sample rate `sr`.

    Shape (n,) if mono else (n, 2).
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    channels = 1 if mono else 2
    cmd = [ffmpeg_exe(), "-nostdin", "-v", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += [
        "-i", str(path),
        "-f", "f32le", "-acodec", "pcm_f32le",
        "-ac", str(channels), "-ar", str(sr),
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed to decode {path}:\n{proc.stderr.decode(errors='replace')}")
    audio = np.frombuffer(proc.stdout, dtype=np.float32)
    if not mono:
        audio = audio.reshape(-1, 2)
    return audio.copy()
