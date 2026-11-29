"""Long recordings: block planning, joining blocks, resuming, and the linear-time rewrites."""

import json

import numpy as np
import pytest

from pianoviz import chords
from pianoviz.beats import _join_beats
from pianoviz.model import NoteEvent, PedalEvent
from pianoviz.transcribe import bytedance
from pianoviz.transcribe.bytedance import block_plan, merge_blocks


def test_block_plan_covers_the_recording_with_context():
    plan = block_plan(1500.0, block=600.0, context=15.0)
    assert [(s, e) for s, e, _, _ in plan] == [(0.0, 600.0), (600.0, 1200.0), (1200.0, 1500.0)]
    assert [(vs, ve) for _, _, vs, ve in plan] == [(0.0, 615.0), (585.0, 1215.0), (1185.0, 1500.0)]
    assert block_plan(100.0, block=600.0) == [(0.0, 100.0, 0.0, 100.0)]


def test_merge_blocks_drops_edge_duplicates_and_joins_pedals():
    block0 = ([NoteEvent(60, 599.98, 600.5, 80), NoteEvent(64, 300.0, 301.0, 70)], [PedalEvent(598.0, 610.0)])
    block1 = ([NoteEvent(60, 600.01, 600.9, 82), NoteEvent(60, 600.5, 601.0, 60)], [PedalEvent(605.0, 620.0)])
    notes, pedals = merge_blocks([block0, block1])
    assert [(n.pitch, n.onset) for n in notes] == [(64, 300.0), (60, 600.01), (60, 600.5)]
    assert notes[1].offset == 600.9, "of a note seen twice, the longer reading is kept"
    assert [(p.onset, p.offset) for p in pedals] == [(598.0, 620.0)]


def _fake_transcription(monkeypatch, duration, calls):
    """Replace decoding and the model: each view 'contains' a note every 10 s of absolute time,
    plus a note seen from both sides of a block edge."""
    monkeypatch.setattr(bytedance, "probe", lambda path: type("I", (), {"duration": duration})())
    monkeypatch.setattr(bytedance, "load_model", lambda settings: "model")

    def fake_load(path, sr, mono=True, start=0.0, duration=None):
        calls.append((start, duration))
        return np.full(int(duration * 10), start, dtype=np.float32)  # carries its own start time

    def fake_transcribe(audio, settings, model, progress=False):
        view_start, length = float(audio[0]), len(audio) / 10
        notes = [NoteEvent(60, t - view_start, t - view_start + 1.0, 80)
                 for t in np.arange(0, duration, 10.0) if view_start <= t < view_start + length]
        notes += [NoteEvent(72, 600.0 - view_start + (0.01 if view_start > 0 else -0.01),
                            600.5 - view_start, 70)] if view_start <= 600 <= view_start + length else []
        return sorted(notes, key=lambda n: n.onset), []

    monkeypatch.setattr(bytedance, "load_audio", fake_load)
    monkeypatch.setattr(bytedance, "transcribe_array", fake_transcribe)


def test_transcribe_file_in_blocks_resumes_from_cache(monkeypatch, tmp_path):
    audio = tmp_path / "long.wav"
    audio.write_bytes(b"x")
    calls = []
    _fake_transcription(monkeypatch, 1500.0, calls)
    cache = tmp_path / "blocks"
    notes, _ = bytedance.transcribe_file(audio, cache_dir=cache, block=600.0)
    assert [round(n.onset, 2) for n in notes if n.pitch == 60] == [float(t) for t in range(0, 1500, 10)]
    assert len([n for n in notes if n.pitch == 72]) == 1, "the edge note is kept once"
    assert len(calls) == 3 and len(list(cache.glob("block_*.json"))) == 3

    calls.clear()
    (cache / "block_0001.json").unlink()  # as if the run stopped during block 2
    again, _ = bytedance.transcribe_file(audio, cache_dir=cache, block=600.0)
    assert len(calls) == 1, "only the missing block is transcribed again"
    assert [(n.pitch, n.onset) for n in again] == [(n.pitch, n.onset) for n in notes]
    data = json.loads((cache / "block_0000.json").read_text())
    assert data["signature"]["start"] == 0.0 and data["signature"]["end"] == 600.0


def test_join_beats_removes_a_beat_found_by_two_blocks():
    beats = np.array([0.0, 0.5, 1.0, 1.02, 1.5, 2.0])
    assert np.allclose(_join_beats(beats), [0.0, 0.5, 1.0, 1.5, 2.0])


def _sounding_end_reference(notes, pedals):
    ends = np.array([n.offset for n in notes], dtype=float)
    for i, n in enumerate(notes):
        for p in pedals:
            if p.onset <= n.offset < p.offset:
                ends[i] = max(ends[i], p.offset)
                break
    return ends


def test_sounding_end_matches_the_simple_definition():
    rng = np.random.default_rng(1)
    starts = np.sort(rng.uniform(0, 100, 40))
    pedals = [PedalEvent(float(a), float(a + d)) for a, d in zip(starts[::2], rng.uniform(0.2, 1.5, 20))]
    notes = [NoteEvent(60, float(t), float(t + d), 80) for t, d in zip(rng.uniform(0, 100, 300), rng.uniform(0.05, 2, 300))]
    assert np.allclose(chords._sounding_end(notes, pedals), _sounding_end_reference(notes, pedals))


def test_nearest_indices_and_runs():
    values = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    assert list(chords._nearest_indices(values, [0.1, 1.9, 2.4, 3.6, 9.0, 1.95])) == [0, 2, 4]
    assert chords._runs(np.array([1, 1, 2, 2, 2, 3])) == [(0, 2), (2, 5), (5, 6)]


@pytest.mark.parametrize("n_notes", [20000])
def test_chord_analysis_scales_to_long_recordings(n_notes):
    """~1 hour of dense playing must analyse in seconds, not hours."""
    import time

    rng = np.random.default_rng(0)
    onsets = np.sort(rng.uniform(0, 3600, n_notes))
    notes = [NoteEvent(int(p), float(t), float(t + 0.5), 70) for p, t in zip(rng.integers(36, 84, n_notes), onsets)]
    pedals = [PedalEvent(float(t), float(t + 2.0)) for t in np.arange(0, 3600, 4.0)]
    beats = list(np.arange(0, 3600, 0.5))
    t0 = time.perf_counter()
    events, _ = chords.analyze_chords(notes, pedals, beats, 3600.0, beats[::4], 4)
    assert time.perf_counter() - t0 < 60
    assert events
