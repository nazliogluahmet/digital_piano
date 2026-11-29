"""ByteDance high-resolution piano transcription (Kong et al. 2020).

Piano-specific CRNN that predicts note onsets/offsets/velocities and sustain pedal.
Default backend: the most accurate option for solo piano, and pedal output matters
for pedal-heavy covers.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from .. import progress as report
from ..audio import load_audio, probe
from ..model import NoteEvent, PedalEvent

CHECKPOINT_URL = (
    "https://zenodo.org/record/4034264/files/"
    "CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth?download=1"
)
# Same location the library itself uses, so an existing download is reused.
CHECKPOINT_PATH = (
    Path.home() / "piano_transcription_inference_data" / "note_F1=0.9677_pedal_F1=0.9186.pth"
)
_MIN_CHECKPOINT_BYTES = 160_000_000
SAMPLE_RATE = 16000
FRAMES_PER_SECOND = 100
HOP_SAMPLES = SAMPLE_RATE // FRAMES_PER_SECOND
SEGMENT_SECONDS = 10  # the model's training segment length
SEGMENT_SAMPLES = SEGMENT_SECONDS * SAMPLE_RATE
# Recordings longer than one block are transcribed block by block: bounded memory, and each
# finished block is cached so a stopped run resumes.
BLOCK_SECONDS = 600.0
BLOCK_CONTEXT = 15.0  # audio decoded beyond each block edge, so notes near an edge have context
DUPLICATE_GAP = 0.05  # same pitch starting this close in two neighbouring blocks: one note seen twice
BLOCK_CACHE_VERSION = 1


def ensure_checkpoint(path: Path = CHECKPOINT_PATH) -> Path:
    """Download the ~165 MB model weights once (the library's own downloader needs wget)."""
    if path.is_file() and path.stat().st_size >= _MIN_CHECKPOINT_BYTES:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    print(f"Downloading piano transcription model (~165 MB) to {path}", file=sys.stderr)
    with urllib.request.urlopen(CHECKPOINT_URL) as resp, open(tmp, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while chunk := resp.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done / total:6.1%}", end="", file=sys.stderr)
    print(file=sys.stderr)
    if tmp.stat().st_size < _MIN_CHECKPOINT_BYTES:
        raise RuntimeError(f"model download looks truncated ({tmp.stat().st_size} bytes)")
    tmp.replace(path)
    return path


@dataclass
class InferenceSettings:
    """Defaults chosen in chunk 1 (see PLAN.md): margin 1.0 s keeps note F1 at baseline while
    computing each second of audio 1.25x instead of the library's 2x; channels-last is ~1.2x faster.
    """

    margin: float = 1.0  # seconds dropped at each end of every 10-s segment; hop = 10 - 2 * margin
    threads: int | None = None  # torch default (physical cores); 12 threads measured slower
    channels_last: bool = True
    flush_denormal: bool = False  # no measurable gain


DEFAULT_SETTINGS = InferenceSettings()


def run_segments(
    forward: Callable[[np.ndarray], dict[str, np.ndarray]],
    audio: np.ndarray,
    margin: float,
    progress: bool = False,
) -> dict[str, np.ndarray]:
    """Run `forward` on overlapping 10-s segments and stitch the centre frames together.

    `forward` takes (1, SEGMENT_SAMPLES) float32 audio and returns arrays shaped
    (1, SEGMENT_FRAMES + 1, classes). The audio is front-padded by the margin so the kept
    centre of segment k covers exactly audio [k * hop, (k + 1) * hop).
    """
    margin_frames = round(margin * FRAMES_PER_SECOND)
    margin_samples = margin_frames * HOP_SAMPLES
    hop = SEGMENT_SAMPLES - 2 * margin_samples
    if hop <= 0:
        raise ValueError(f"margin {margin}s leaves no hop in a {SEGMENT_SECONDS}s segment")
    keep_frames = hop // HOP_SAMPLES
    n = len(audio)
    n_segments = max(1, math.ceil(n / hop))
    padded = np.zeros((n_segments - 1) * hop + SEGMENT_SAMPLES, dtype=np.float32)
    padded[margin_samples:margin_samples + n] = audio

    stitched: dict[str, list[np.ndarray]] = {}
    for k in range(n_segments):
        if progress:
            print(f"\r  transcribing: segment {k + 1}/{n_segments}", end="", file=sys.stderr, flush=True)
        report.stage("transcribe", k / n_segments)
        out = forward(padded[None, k * hop:k * hop + SEGMENT_SAMPLES])
        for key, value in out.items():
            stitched.setdefault(key, []).append(value[0, margin_frames:margin_frames + keep_frames])
    if progress:
        print(file=sys.stderr)
    n_frames = n // HOP_SAMPLES + 1
    return {key: np.concatenate(parts)[:n_frames] for key, parts in stitched.items()}


def load_model(settings: InferenceSettings = DEFAULT_SETTINGS):
    import torch
    from piano_transcription_inference import PianoTranscription

    if settings.threads:
        torch.set_num_threads(settings.threads)
    torch.set_flush_denormal(settings.flush_denormal)
    with contextlib.redirect_stdout(io.StringIO()):
        wrapper = PianoTranscription(checkpoint_path=str(ensure_checkpoint()), device=torch.device("cpu"))
    model = wrapper.model.eval()
    if settings.channels_last:
        model = model.to(memory_format=torch.channels_last)
    return model


def transcribe_array(
    audio: np.ndarray,
    settings: InferenceSettings = DEFAULT_SETTINGS,
    model=None,
    progress: bool = True,
) -> tuple[list[NoteEvent], list[PedalEvent]]:
    """Transcribe 16 kHz mono float32 audio."""
    import torch
    from piano_transcription_inference.utilities import RegressionPostProcessor

    model = model if model is not None else load_model(settings)

    def forward(segment: np.ndarray) -> dict[str, np.ndarray]:
        with torch.inference_mode():
            out = model(torch.from_numpy(segment))
        return {key: value.numpy() for key, value in out.items()}

    output = run_segments(forward, audio.astype(np.float32, copy=False), settings.margin, progress)
    post = RegressionPostProcessor(
        FRAMES_PER_SECOND, classes_num=88, onset_threshold=0.3, offset_threshold=0.3,
        frame_threshold=0.1, pedal_offset_threshold=0.2,
    )
    note_events, pedal_events = post.output_dict_to_midi_events(output)
    return _to_events(note_events, pedal_events)


def _to_events(note_events: list[dict], pedal_events: list[dict]) -> tuple[list[NoteEvent], list[PedalEvent]]:
    notes = [
        NoteEvent(
            pitch=int(e["midi_note"]),
            onset=round(float(e["onset_time"]), 4),
            offset=round(float(e["offset_time"]), 4),
            velocity=max(1, min(127, int(e["velocity"]))),
        )
        for e in note_events
    ]
    pedals = [
        PedalEvent(onset=round(float(e["onset_time"]), 4), offset=round(float(e["offset_time"]), 4))
        for e in pedal_events
    ]
    notes.sort(key=lambda n: (n.onset, n.pitch))
    pedals.sort(key=lambda p: p.onset)
    return notes, pedals


def block_plan(duration: float, block: float = BLOCK_SECONDS, context: float = BLOCK_CONTEXT
               ) -> list[tuple[float, float, float, float]]:
    """(start, end, view_start, view_end) per block. A block owns the notes starting in
    [start, end); its view adds `context` seconds of audio on each side."""
    n = max(1, math.ceil(duration / block))
    plan = []
    for k in range(n):
        start, end = k * block, min((k + 1) * block, duration)
        plan.append((start, end, max(0.0, start - context), min(duration, end + context)))
    return plan


def merge_blocks(blocks: list[tuple[list[NoteEvent], list[PedalEvent]]]) -> tuple[list[NoteEvent], list[PedalEvent]]:
    """Join per-block results: drop a note seen from both sides of a block edge, join pedal presses."""
    notes = sorted((n for b in blocks for n in b[0]), key=lambda n: (n.pitch, n.onset))
    kept: list[NoteEvent] = []
    for n in notes:
        prev = kept[-1] if kept else None
        if prev and prev.pitch == n.pitch and n.onset - prev.onset < DUPLICATE_GAP:
            if n.offset - n.onset > prev.offset - prev.onset:  # keep the longer reading
                kept[-1] = n
            continue
        kept.append(n)
    kept.sort(key=lambda n: (n.onset, n.pitch))
    pedals: list[PedalEvent] = []
    for p in sorted((p for b in blocks for p in b[1]), key=lambda p: p.onset):
        if pedals and p.onset <= pedals[-1].offset:
            pedals[-1] = PedalEvent(pedals[-1].onset, max(pedals[-1].offset, p.offset))
        else:
            pedals.append(p)
    return kept, pedals


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def transcribe_file(
    audio_path: Path,
    settings: InferenceSettings = DEFAULT_SETTINGS,
    cache_dir: Path | None = None,
    block: float = BLOCK_SECONDS,
) -> tuple[list[NoteEvent], list[PedalEvent]]:
    """Transcribe a recording of any length. Up to one block: in one go, as always. Longer: block by
    block, each finished block cached in `cache_dir` so an interrupted run picks up where it stopped."""
    audio_path = Path(audio_path)
    duration = probe(audio_path).duration
    if duration <= block + BLOCK_CONTEXT:
        return transcribe_array(load_audio(audio_path, sr=SAMPLE_RATE, mono=True), settings)

    plan = block_plan(duration, block)
    st = audio_path.stat()
    signature = {"version": BLOCK_CACHE_VERSION, "size": st.st_size, "mtime": int(st.st_mtime),
                 "block": block, "context": BLOCK_CONTEXT, "settings": asdict(settings)}
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
    model = None
    results, spent, computed = [], 0.0, 0
    print(f"  {_clock(duration)} of audio in {len(plan)} blocks of {_clock(block)}", file=sys.stderr)
    for k, (start, end, view_start, view_end) in enumerate(plan):
        cache = cache_dir / f"block_{k:04d}.json" if cache_dir else None
        if cache and cache.is_file():
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("signature") == {**signature, "start": start, "end": end}:
                results.append(([NoteEvent(**n) for n in data["notes"]], [PedalEvent(**p) for p in data["pedals"]]))
                print(f"  block {k + 1}/{len(plan)} ({_clock(start)}-{_clock(end)}): cached", file=sys.stderr)
                report.stage("transcribe", (k + 1) / len(plan))
                continue
        t0 = time.perf_counter()
        model = model if model is not None else load_model(settings)
        audio = load_audio(audio_path, sr=SAMPLE_RATE, start=view_start, duration=view_end - view_start)
        with report.span(k / len(plan), (k + 1) / len(plan)):
            notes, pedals = transcribe_array(audio, settings, model, progress=False)
        last = k == len(plan) - 1
        owns = lambda onset: start <= onset < end or (last and onset >= start)  # noqa: E731
        notes = [NoteEvent(n.pitch, round(n.onset + view_start, 4), round(n.offset + view_start, 4), n.velocity)
                 for n in notes if owns(n.onset + view_start)]
        pedals = [PedalEvent(round(p.onset + view_start, 4), round(p.offset + view_start, 4))
                  for p in pedals if owns(p.onset + view_start)]
        if cache:
            cache.write_text(json.dumps({"signature": {**signature, "start": start, "end": end},
                                         "notes": [asdict(n) for n in notes],
                                         "pedals": [asdict(p) for p in pedals]}), encoding="utf-8")
        results.append((notes, pedals))
        spent += time.perf_counter() - t0
        computed += 1
        left = sum(1 for j in range(k + 1, len(plan)) if not (cache_dir and (cache_dir / f"block_{j:04d}.json").is_file()))
        eta = f" · about {_clock(spent / computed * left)} left" if left else ""
        print(f"  block {k + 1}/{len(plan)} ({_clock(start)}-{_clock(end)}): {len(notes)} notes in "
              f"{time.perf_counter() - t0:.0f}s{eta}", file=sys.stderr)
    return merge_blocks(results)


class ByteDancePianoTranscriber:
    name = "bytedance"

    def transcribe(self, audio_path: Path, cache_dir: Path | None = None) -> tuple[list[NoteEvent], list[PedalEvent]]:
        return transcribe_file(audio_path, cache_dir=cache_dir)
