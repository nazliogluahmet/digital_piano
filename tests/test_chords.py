import numpy as np
import pytest

from pianoviz.chords import (
    _MINOR_PROFILE,
    analyze_chords,
    chord_label,
    estimate_key,
    key_name,
    key_uses_flats,
    strong_windows,
    viterbi,
)
from pianoviz.model import NoteEvent, PedalEvent

BEAT = 0.5
BAR = 4 * BEAT


def block_bar(bar: int, bass: int, rh: list[int], vel: int = 80) -> list[NoteEvent]:
    """Bass held for the bar, right-hand chord struck on beats 1 and 3."""
    t = bar * BAR
    notes = [NoteEvent(bass, t, t + BAR - 0.02, vel)]
    for beat in (0, 2):
        s = t + beat * BEAT
        notes += [NoteEvent(p, s, s + 2 * BEAT - 0.02, vel) for p in rh]
    return notes


def chord_at(start_beat: int, n_beats: int, bass: int, rh: list[int], vel: int = 80) -> list[NoteEvent]:
    """A chord held for n_beats, struck again on every beat (no pedal)."""
    t = start_beat * BEAT
    notes = [NoteEvent(bass, t, t + n_beats * BEAT - 0.02, vel)]
    for k in range(n_beats):
        s = t + k * BEAT
        notes += [NoteEvent(p, s, s + BEAT - 0.02, vel) for p in rh]
    return notes


def labels(notes: list[NoteEvent], n_bars: int, per_beat: bool = False) -> list[str]:
    beats = [i * BEAT for i in range(n_bars * 4)]
    chords, _ = analyze_chords(notes, [], beats, n_bars * BAR, beats[::4], 4, per_beat)
    return [c.label for c in chords]


@pytest.mark.parametrize(
    "root, quality, bass, flats, expected",
    [
        (0, "maj", None, False, "C"),
        (9, "min", None, False, "Am"),
        (7, "7", None, False, "G7"),
        (0, "maj7", None, False, "Cmaj7"),
        (2, "m7", None, False, "Dm7"),
        (1, "min", None, False, "C#m"),
        (10, "maj", None, True, "Bb"),
        (0, "maj", 4, False, "C/E"),
        (7, "maj", 11, False, "G/B"),
        (0, "maj", 2, False, "C"),  # D is not in C major: no slash
        (None, None, None, False, "N.C."),
    ],
)
def test_chord_label(root, quality, bass, flats, expected):
    assert chord_label(root, quality, bass, flats) == expected


def test_key_spelling():
    assert key_name(3, "major") == "Eb major"
    assert key_name(7, "major") == "G major"
    assert key_name(6, "major") == "F# major"
    assert key_name(9, "minor") == "A minor"
    assert key_name(2, "minor") == "D minor"
    assert key_uses_flats(5, "major") and not key_uses_flats(4, "major")


def test_estimate_key():
    assert estimate_key(np.roll(_MINOR_PROFILE, 9)) == (9, "minor")
    c_major_scale = np.array([3, 0, 1, 0, 2, 1, 0, 2.5, 0, 1, 0, 1], dtype=float)
    assert estimate_key(c_major_scale) == (0, "major")


def test_viterbi_ignores_one_window_blip_but_follows_real_change():
    scores = np.full((8, 3), 0.2)
    scores[:, 0] = 0.9
    scores[3, 1] = 0.95  # one-window blip, barely better
    assert list(viterbi(scores)) == [0] * 8
    scores[5:, 1] = 1.2  # sustained, clearly better
    assert list(viterbi(scores)) == [0] * 5 + [1] * 3


def test_viterbi_weak_windows_resist_change():
    scores = np.full((6, 3), 0.2)
    scores[:, 0] = 0.9
    scores[3, 1] = 1.05  # clearly better for one window
    assert viterbi(scores)[3] == 1
    weak = np.array([0.4, 0.4, 0.4, 0.02, 0.02, 0.4])
    assert list(viterbi(scores, weak)) == [0] * 6


def test_block_progression():
    notes = (block_bar(0, 36, [60, 64, 67]) + block_bar(1, 45, [60, 64, 69])
             + block_bar(2, 41, [60, 65, 69]) + block_bar(3, 43, [59, 62, 67]))
    assert labels(notes, 4) == ["C", "Am", "F", "G"]


def test_inversion_becomes_slash_chord():
    assert labels(block_bar(0, 40, [60, 64, 67]), 1) == ["C/E"]


def test_block_dominant_seventh():
    assert labels(block_bar(0, 43, [59, 62, 65, 67]), 1) == ["G7"]


def test_two_chords_per_bar_change_on_beat_three():
    notes = (chord_at(0, 2, 36, [60, 64, 67]) + chord_at(2, 2, 43, [59, 62, 67])
             + chord_at(4, 2, 45, [60, 64, 69]) + chord_at(6, 2, 41, [60, 65, 69]))
    assert labels(notes, 2) == ["C", "G", "Am", "F"]


def test_chord_per_beat_needs_per_beat_mode():
    prog = [(36, [60, 64, 67]), (41, [60, 65, 69]), (43, [59, 62, 67]), (45, [60, 64, 69]),
            (41, [60, 65, 69]), (43, [59, 62, 67]), (40, [59, 64, 67]), (45, [60, 64, 69])]
    notes = [n for i, (bass, rh) in enumerate(prog) for n in chord_at(i, 1, bass, rh)]
    assert labels(notes, 2, per_beat=True) == ["C", "F", "G", "Am", "F", "G", "Em", "Am"]


def test_strong_beats_follow_irregular_downbeats():
    beats = [float(i) for i in range(10)]
    edges = np.array(beats + [10.0])
    # 3/4 bars of 3, 4 (tracker inserted a beat), 3 beats
    strong = strong_windows(edges, beats, [0.0, 3.0, 7.0], meter=3)
    assert list(np.flatnonzero(strong)) == [0, 3, 7]


def test_bass_ringing_only_under_pedal_is_not_the_next_chords_bass():
    # bar 1: D7 with D3 bass, released before bar 2 but sustained by the pedal; bar 2: G with G3 lowest
    notes = [NoteEvent(50, 0.0, 1.0, 80)] + [NoteEvent(p, 0.0, 1.9, 70) for p in (57, 60, 66)]
    notes += [NoteEvent(55, 2.0, 3.9, 80)] + [NoteEvent(p, 2.0, 3.9, 70) for p in (59, 62, 67)]
    pedals = [PedalEvent(0.05, 2.6)]
    beats = [i * 0.5 for i in range(8)]
    chords, _ = analyze_chords(notes, pedals, beats, 4.0, beats[::4], 4)
    assert [c.label for c in chords] == ["D7", "G"]


def test_held_pedal_point_bass_counts():
    # C2 held down through both bars; C chord then F chord above it -> C, F/C
    notes = [NoteEvent(36, 0.0, 3.9, 80)]
    notes += [NoteEvent(p, 0.0, 1.9, 70) for p in (60, 64, 67)] + [NoteEvent(p, 2.0, 3.9, 70) for p in (60, 65, 69)]
    beats = [i * 0.5 for i in range(8)]
    chords, _ = analyze_chords(notes, [], beats, 4.0, beats[::4], 4)
    assert [c.label for c in chords] == ["C", "F/C"]


def test_first_chord_starts_at_first_note():
    notes = [NoteEvent(p, 0.7, 2.0, 80) for p in (48, 60, 64, 67)]
    chords, _ = analyze_chords(notes, [], [0.0, 0.5, 1.0, 1.5], 2.0)
    assert [(c.start, c.label) for c in chords] == [(0.0, "N.C."), (0.7, "C")]


def test_first_chord_struck_just_before_the_beat():
    notes = [NoteEvent(p, 0.98, 3.0, 80) for p in (48, 60, 64, 67)]
    chords, _ = analyze_chords(notes, [], [0.0, 0.5, 1.0, 1.5, 2.0, 2.5], 3.0)
    assert [(c.start, c.label) for c in chords] == [(0.0, "N.C."), (0.98, "C")]


@pytest.mark.parametrize(
    "root, quality, bass, flats, expected",
    [(0, "add9", None, False, "Cadd9"), (9, "madd9", None, False, "Am(add9)"),
     (1, "dim7", None, False, "C#dim7"), (5, "add9", 9, True, "Fadd9/A")],
)
def test_new_chord_labels(root, quality, bass, flats, expected):
    assert chord_label(root, quality, bass, flats) == expected


def test_added_ninth_held_through_the_bar():
    assert labels(block_bar(0, 36, [62, 64, 67, 72]), 1) == ["Cadd9"]


def test_diminished_seventh():
    assert labels(block_bar(0, 49, [52, 55, 58, 61]), 1) == ["C#dim7"]
