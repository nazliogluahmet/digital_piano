import numpy as np
import pytest

from pianoviz.beats import _downbeats, _extend_grid, estimate_meter
from pianoviz.model import NoteEvent


def test_extend_grid_covers_whole_duration():
    out = _extend_grid(np.array([1.0, 1.5, 2.0, 2.5]), duration=4.0, tempo=120)
    assert np.allclose(out, np.arange(0.0, 4.0, 0.5))


def test_extend_grid_without_beats_uses_tempo():
    assert np.allclose(_extend_grid(np.array([]), duration=2.0, tempo=120), [0.0, 0.5, 1.0, 1.5])


@pytest.mark.parametrize(
    "bass_every, bass_offsets, expected",
    [(4, (0,), 4), (4, (0, 2), 4), (3, (0,), 3)],
    ids=["4/4 bass on 1", "4/4 bass on 1 and 3", "3/4 bass on 1"],
)
def test_estimate_meter(bass_every, bass_offsets, expected):
    beats = np.arange(0.0, 24 * 0.5, 0.5)
    notes = [NoteEvent(64, b, b + 0.4, 60) for b in beats]
    notes += [NoteEvent(40, b, b + 0.4, 90) for i, b in enumerate(beats) if i % bass_every in bass_offsets]
    assert estimate_meter(beats, notes) == expected


def _waltz_with_slip():
    """3/4 bass pattern where the beat tracker inserted one extra beat after bar 4."""
    beats = np.arange(0.0, 40 * 0.5, 0.5)
    bass_idx = [0, 3, 6, 9, 13, 16, 19, 22, 25, 28, 31, 34, 37]  # 9 -> 13: one inserted beat
    notes = [NoteEvent(64, b, b + 0.4, 60) for b in beats]
    notes += [NoteEvent(40, beats[i], beats[i] + 0.4, 90) for i in bass_idx]
    return beats, notes, bass_idx


def test_meter_survives_beat_tracker_slip():
    beats, notes, _ = _waltz_with_slip()
    assert estimate_meter(beats, notes) == 3


def test_downbeats_relock_after_slip():
    beats, notes, bass_idx = _waltz_with_slip()
    assert np.allclose(_downbeats(beats, notes, 3), beats[bass_idx])


def test_downbeats_follow_bass_onsets():
    beats = np.arange(0.0, 8.0, 0.5)
    notes = [NoteEvent(72, b, b + 0.4, 70) for b in beats]
    notes += [NoteEvent(36, b, b + 1.5, 90) for b in beats[1::4]]  # bass on beat index 1, 5, 9, 13
    assert np.allclose(_downbeats(beats, notes, meter=4), beats[1::4])
