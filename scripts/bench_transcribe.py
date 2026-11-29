"""Benchmark ByteDance transcription speed and accuracy under different settings.

    uv run python scripts/bench_transcribe.py --library            # baseline: the library's own loop
    uv run python scripts/bench_transcribe.py                      # current defaults (margin 1.0, channels-last)
    uv run python scripts/bench_transcribe.py --margin 0.5 --f1     # also score note F1 on the test song

Speed is measured on the synthetic test song tiled to --minutes (default 3) so segment padding
does not distort the ratio. F1 is measured on the original 36.5 s song against its ground truth.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import statistics
import sys
import time
from pathlib import Path

import mir_eval
import numpy as np

from pianoviz.audio import load_audio
from pianoviz.cleanup import clean_notes
from pianoviz.transcribe.bytedance import (
    SAMPLE_RATE,
    InferenceSettings,
    _to_events,
    ensure_checkpoint,
    load_model,
    transcribe_array,
)

SONG = Path("songs/synthetic/test_song.wav")
TRUTH = Path("songs/synthetic/test_song.truth.json")


def library_transcribe(audio: np.ndarray):
    import torch
    from piano_transcription_inference import PianoTranscription

    with contextlib.redirect_stdout(io.StringIO()):
        pt = PianoTranscription(checkpoint_path=str(ensure_checkpoint()), device=torch.device("cpu"))
        result = pt.transcribe(audio, midi_path=None)
    return _to_events(result["est_note_events"], result["est_pedal_events"])


def note_f1(notes) -> float:
    truth = json.loads(TRUTH.read_text())["notes"]
    ref_iv = np.array([[n["onset"], n["offset"]] for n in truth])
    ref_hz = mir_eval.util.midi_to_hz(np.array([n["pitch"] for n in truth]))
    notes = clean_notes(notes)
    est_iv = np.array([[n.onset, n.offset] for n in notes])
    est_hz = mir_eval.util.midi_to_hz(np.array([n.pitch for n in notes]))
    return mir_eval.transcription.precision_recall_f1_overlap(
        ref_iv, ref_hz, est_iv, est_hz, onset_tolerance=0.05, offset_ratio=None
    )[2]


def segment_benchmark(settings: InferenceSettings, song: np.ndarray, n: int) -> None:
    """Median seconds per 10-s model segment; ratio to song length = that / hop seconds."""
    import torch

    from pianoviz.transcribe.bytedance import SEGMENT_SAMPLES

    model = load_model(settings)
    segment = torch.from_numpy(np.ascontiguousarray(song[None, :SEGMENT_SAMPLES]))
    with torch.inference_mode():
        model(segment)  # warm-up
        times = []
        for _ in range(n):
            t0 = time.perf_counter()
            model(segment)
            times.append(time.perf_counter() - t0)
    per_seg = statistics.median(times)
    hop = 10 - 2 * settings.margin
    print(f"{settings}  threads={torch.get_num_threads()}\n"
          f"  {per_seg:.2f}s per segment (runs: {', '.join(f'{t:.1f}' for t in times)})"
          f" -> {per_seg / hop:.2f}x song length at margin {settings.margin}s")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--library", action="store_true", help="use the library's transcribe() (baseline)")
    p.add_argument("--margin", type=float, default=1.0)
    p.add_argument("--threads", type=int)
    p.add_argument("--no-channels-last", dest="channels_last", action="store_false")
    p.add_argument("--flush-denormal", action="store_true")
    p.add_argument("--minutes", type=float, default=3.0)
    p.add_argument("--repeat", type=int, default=2)
    p.add_argument("--f1", action="store_true", help="also report note F1 on the test song")
    p.add_argument("--segments", type=int, help="quick mode: time N model segments instead of a full run")
    args = p.parse_args()

    settings = InferenceSettings(args.margin, args.threads, args.channels_last, args.flush_denormal)
    song = load_audio(SONG, sr=SAMPLE_RATE)
    if args.segments:
        segment_benchmark(settings, song, args.segments)
        return
    reps = int(np.ceil(args.minutes * 60 * SAMPLE_RATE / len(song)))
    long_audio = np.tile(song, reps)[: int(args.minutes * 60 * SAMPLE_RATE)]
    seconds = len(long_audio) / SAMPLE_RATE

    if args.library:
        run = library_transcribe
        label = "library"
    else:
        model = load_model(settings)
        transcribe_array(song[: SAMPLE_RATE * 2], settings, model, progress=False)  # warm-up
        run = lambda audio: transcribe_array(audio, settings, model, progress=False)  # noqa: E731
        label = str(settings)

    times = []
    for _ in range(args.repeat):
        t0 = time.perf_counter()
        notes, _ = run(long_audio)
        times.append(time.perf_counter() - t0)
        print(f"  run: {times[-1]:.1f}s", file=sys.stderr)
    med = statistics.median(times)
    line = f"{label}\n  {seconds:.0f}s audio: median {med:.1f}s = {med / seconds:.2f}x song length ({len(notes)} notes)"
    if args.f1:
        line += f"\n  note F1 on test song: {note_f1(run(song)[0]):.3f}"
    print(line)


if __name__ == "__main__":
    main()
