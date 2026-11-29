"""When fingers lift (`press`) as opposed to when notes stop sounding (`offset`): limits, model, five fingers."""

import json
import math
import os

import numpy as np
import pytest

from pianoviz import cli
from pianoviz.keypress import (
    FEATURES, MIN_PRESS, MODEL_FILE, Model, estimate_presses, features, limit_hands, limits, ring_through_pedal, sound_end,
)
from pianoviz.model import NoteEvent, PedalEvent, Score


def test_a_key_released_under_the_pedal_sounds_until_the_pedal_lifts():
    pedals = [PedalEvent(0.0, 2.0), PedalEvent(3.0, 4.0)]
    assert sound_end(0.0, 0.3, pedals) == 2.0
    assert sound_end(2.2, 2.5, pedals) == 2.5, "pedal up: it stops when the finger lifts"
    assert sound_end(0.0, 0.3, []) == 0.3


def test_midi_notes_keep_the_release_as_press_and_ring_on_with_the_pedal():
    notes = [NoteEvent(60, 0.0, 0.3, 80), NoteEvent(64, 2.2, 2.5, 80)]
    ring_through_pedal(notes, [PedalEvent(0.0, 2.0)])
    assert (notes[0].press, notes[0].offset) == (0.3, 2.0)
    assert (notes[1].press, notes[1].offset) == (2.5, 2.5)


def test_a_note_ending_with_the_pedal_up_was_lifted_then():
    lim = limits([NoteEvent(60, 0.0, 1.0, 80)], [])
    assert lim.observed[0] and lim.hi[0] == pytest.approx(1.0)


def test_the_pedal_going_down_after_the_strike_holds_the_key_until_then():
    lim = limits([NoteEvent(60, 0.0, 2.0, 80)], [PedalEvent(0.5, 2.0)])
    assert not lim.observed[0] and lim.held[0] and lim.lo[0] == pytest.approx(0.5)


def test_a_note_sounding_through_a_pedal_change_was_held_through_it():
    pedals = [PedalEvent(0.0, 1.0), PedalEvent(1.2, 3.0)]
    through, inside = limits([NoteEvent(60, 0.2, 2.5, 80), NoteEvent(64, 0.2, 0.9, 80)], pedals).lo
    assert through == pytest.approx(1.2), "the pedal was up from 1.0 to 1.2 s and the note kept sounding"
    assert inside == pytest.approx(0.2 + MIN_PRESS), "ended under one pedal press: nothing known"


def test_a_short_pedal_wobble_or_a_note_just_past_it_says_nothing():
    pedals = [PedalEvent(0.0, 1.0), PedalEvent(1.03, 3.0)]  # up for 30 ms: detection noise, not a change
    assert limits([NoteEvent(60, 0.2, 2.5, 80)], pedals).lo[0] == pytest.approx(0.25)
    late = [PedalEvent(0.5, 3.0)]
    assert limits([NoteEvent(60, 0.0, 0.55, 80)], late).lo[0] == pytest.approx(MIN_PRESS), "sounds only 50 ms past it"


def test_a_key_lifts_before_it_is_struck_again_and_is_held_a_moment_at_least():
    lim = limits([NoteEvent(60, 0.0, 1.0, 80), NoteEvent(60, 1.0, 2.0, 80), NoteEvent(62, 3.0, 3.01, 80)], [PedalEvent(0, 5)])
    assert lim.hi[0] == pytest.approx(0.92)
    assert lim.lo[2] == lim.hi[2] == pytest.approx(3.01), "a very short note: never shorter than it sounds"


def test_a_hand_holds_at_most_five_keys():
    notes = [NoteEvent(60 + 2 * i, 0.1 * i, 5.0, 80, "R", press=5.0) for i in range(7)]
    lo = np.array([n.onset + MIN_PRESS for n in notes])
    assert limit_hands(notes, lo) == 2
    for n in notes:
        down = sum(1 for m in notes if m.onset <= n.onset < m.press)
        assert down <= 5, n
    assert notes[0].press == pytest.approx(0.49) and notes[1].press == pytest.approx(0.59), "the longest-held lift first"
    stuck = [NoteEvent(60 + 2 * i, 0.1 * i, 5.0, 80, "L", press=5.0) for i in range(7)]
    assert limit_hands(stuck, np.full(7, 4.0)) == 0, "never below a note's lower limit"


def test_the_model_evaluator_reads_a_ratio_and_trees():
    X = np.zeros((2, len(FEATURES)))
    X[:, 0] = [0.5, 2.0]
    assert Model({"kind": "ratio", "ratio": 0.5}).predict(X) == pytest.approx([0.25, 1.0])
    tree = {"left": [1, -1, -1], "right": [2, -1, -1], "feature": [0, -2, -2], "threshold": [1.0, -2.0, -2.0],
            "value": [0.0, math.log(0.55), math.log(1.05)]}
    spec = {"kind": "trees", "init": 0.0, "rate": 1.0, "depth": 1, "trees": [tree]}
    assert Model(spec).predict(X) == pytest.approx([0.5, 1.0]), "sound <= 1 s goes left, else right"


def test_the_shipped_model_was_learned_from_a_video_and_gives_sensible_lengths():
    spec = json.loads(MODEL_FILE.read_text(encoding="utf-8"))
    assert spec["kind"] in ("trees", "ratio") and any("U.F.O" in s for s in spec["trained_on"])
    notes = [NoteEvent(48 + (i % 3) * 7, 0.5 * i, 0.5 * i + 2.0, 70, "L" if i % 2 else "R") for i in range(20)]
    X = features(notes, [PedalEvent(0.0, 12.0)])
    assert X.shape == (20, len(FEATURES))
    lengths = Model.load().predict(X)
    assert np.all(np.isfinite(lengths)) and lengths.min() >= MIN_PRESS and lengths.max() < 3.0


def _pedalled_song():
    notes = []
    for bar in range(4):
        t = 2.0 * bar
        notes.append(NoteEvent(36 + bar, t, t + 1.95, 70, "L"))
        notes += [NoteEvent(60 + k + bar, t + 0.5 * k, t + 1.95, 80, "R") for k in range(4)]
    return notes, [PedalEvent(2.0 * b + 0.05, 2.0 * b + 1.95) for b in range(4)]


def test_estimate_presses_stays_inside_the_limits_and_is_repeatable():
    notes, pedals = _pedalled_song()
    counts = estimate_presses(notes, pedals)
    assert set(counts) == {"observed", "held", "estimated", "hand_limited"} and counts["estimated"] == len(notes)
    assert all(n.onset + MIN_PRESS - 1e-9 <= n.press <= n.offset + 1e-9 for n in notes)
    assert np.mean([n.press - n.onset for n in notes]) < np.mean([n.offset - n.onset for n in notes]), "shorter than the sound"
    again, _ = _pedalled_song()
    estimate_presses(again, pedals)
    assert [n.press for n in again] == [n.press for n in notes]
    dry = [NoteEvent(60, 0.0, 1.0, 80, "R")]
    assert estimate_presses(dry, [])["observed"] == 1 and dry[0].press == pytest.approx(1.0), "no pedal: the sound says it"
    assert estimate_presses([], []) == {"observed": 0, "held": 0, "estimated": 0, "hand_limited": 0}


def test_presses_survive_saving_and_old_scores_load_without_them(tmp_path):
    path = tmp_path / "s.score.json"
    Score(source="x.wav", duration=2.0, notes=[NoteEvent(60, 0.0, 1.5, 80, "R", press=0.4)]).save(path)
    n = Score.load(path).notes[0]
    assert (n.press, n.released, n.offset) == (0.4, 0.4, 1.5)
    data = json.loads(path.read_text())
    del data["notes"][0]["press"]
    path.write_text(json.dumps(data))
    old = Score.load(path).notes[0]
    assert old.press is None and old.released == 1.5


def test_processing_an_old_score_adds_presses_and_keeps_its_time(tmp_path):
    notes, pedals = _pedalled_song()
    path = tmp_path / "song.score.json"
    Score(source=str(tmp_path / "gone.wav"), duration=9.0, transcriber="bytedance", notes=notes, pedals=pedals).save(path)
    os.utime(path, (1_700_000_000, 1_700_000_000))
    cli.main([str(path), "--no-video", "--no-hand-tracks", "--no-key-press"])
    assert all(n.press is None for n in Score.load(path).notes), "--no-key-press: left alone"
    cli.main([str(path), "--no-video", "--no-hand-tracks"])
    upgraded = Score.load(path)
    assert all(n.press is not None for n in upgraded.notes) and upgraded.presses.startswith("estimate:")
    assert path.stat().st_mtime == 1_700_000_000, "nothing that sounds changed: the file keeps its time"
    assert [n.offset for n in upgraded.notes] == [n.offset for n in notes]
    assert '"press":' in (tmp_path / "song.html").read_text(encoding="utf-8")


def test_presses_from_an_older_model_are_redone_and_true_ones_never(tmp_path, monkeypatch):
    notes, pedals = _pedalled_song()
    path = tmp_path / "song.score.json"
    old = Score(source=str(tmp_path / "gone.wav"), duration=9.0, transcriber="bytedance", notes=notes, pedals=pedals,
                presses="estimate:00000000")
    for n in old.notes:
        n.press = n.offset
    old.save(path)
    cli.main([str(path), "--no-video", "--no-hand-tracks"])
    redone = Score.load(path)
    assert redone.presses != "estimate:00000000" and any(n.press < n.offset for n in redone.notes)
    true = Score(source=str(tmp_path / "gone.wav"), duration=9.0, transcriber="bytedance", notes=notes, pedals=pedals, presses="video")
    for n in true.notes:
        n.press = n.onset + 0.3
    true.save(path)
    cli.main([str(path), "--no-video", "--no-hand-tracks"])
    assert all(n.press == pytest.approx(n.onset + 0.3) for n in Score.load(path).notes), "a video's presses are kept"


def test_hands_are_split_again_knowing_which_keys_are_down():
    """Two hands play: the right a melody of single notes over a held pedal, the left a low note each bar. With
    sounding lengths the pedal-held melody notes pile up in 'the right hand' and push notes to the left;
    knowing the fingers lifted, the split can follow the pitch."""
    from pianoviz.hands import assign_hands

    notes = []
    for bar in range(6):
        t = 2.0 * bar
        notes.append(NoteEvent(40 + bar % 3, t, t + 1.95, 70))
        notes += [NoteEvent(72 + (k * 2) % 7, t + 0.4 * k, t + 1.95, 80) for k in range(5)]
    pedals = [PedalEvent(0.05, 12.0)]
    assign_hands(notes)
    before = [n.hand for n in notes]
    cli.add_key_presses(notes, pedals)
    after = [n.hand for n in notes]
    assert all(n.press is not None and n.press <= n.offset for n in notes)
    wrong = lambda hands: sum(h != ("L" if n.pitch < 60 else "R") for h, n in zip(hands, notes))
    assert wrong(after) <= wrong(before), "never worse on an easy case"
    assert wrong(after) == 0
    cli.add_key_presses(notes, pedals, split_hands=False)  # hands left alone when asked
    assert [n.hand for n in notes] == after


def test_the_presses_stamp_changes_with_the_algorithm_version(monkeypatch):
    from pianoviz import keypress

    assert keypress.model_id().startswith(f"estimate:{keypress.ALGORITHM}-")
    old = keypress.model_id()
    monkeypatch.setattr(keypress, "ALGORITHM", keypress.ALGORITHM + 1)
    assert keypress.model_id() != old, "presses made by an older algorithm are redone"
