import csv

import pretty_midi
import pytest

from pianoviz.export import write_chords_csv, write_midi
from pianoviz.model import ChordEvent, NoteEvent, PedalEvent, Score


def _score() -> Score:
    return Score(
        source="song.mp3", duration=4.0, tempo=100.0,
        notes=[NoteEvent(72, 0.0, 1.0, 80, "R"), NoteEvent(76, 1.0, 2.0, 80, "R"),
               NoteEvent(48, 0.0, 2.0, 70, "L")],
        pedals=[PedalEvent(0.1, 1.9)],
        chords=[ChordEvent(0.0, 2.0, "C", 0, "maj", 0), ChordEvent(2.0, 4.0, "G/B", 7, "maj", 11)],
    )


def test_midi_has_hand_tracks_pedal_and_chord_lyrics(tmp_path):
    path = tmp_path / "x.mid"
    write_midi(_score(), path)
    pm = pretty_midi.PrettyMIDI(str(path))
    tracks = {i.name: i for i in pm.instruments}
    assert set(tracks) == {"Right hand", "Left hand"}
    assert len(tracks["Right hand"].notes) == 2 and len(tracks["Left hand"].notes) == 1
    assert any(c.number == 64 for c in tracks["Right hand"].control_changes)
    assert [l.text for l in pm.lyrics] == ["C", "G/B"]


def test_chords_csv(tmp_path):
    path = tmp_path / "x.csv"
    write_chords_csv(_score(), path)
    rows = list(csv.reader(open(path, encoding="utf-8")))
    assert rows[0] == ["start", "end", "label", "root", "quality", "bass"]
    assert rows[2][:3] == ["2.000", "4.000", "G/B"]


def test_midi_notes_end_when_the_finger_lifts_and_the_pedal_events_hold_the_sound(tmp_path):
    score = _score()
    score.notes[0].press = 0.4  # lifted at 0.4 s; the pedal (0.1 to 1.9 s) rings it on
    score.notes[2].press = 0.9
    path = tmp_path / "x.mid"
    write_midi(score, path)
    pm = pretty_midi.PrettyMIDI(str(path))
    ends = {(n.pitch): n.end for i in pm.instruments for n in i.notes}
    assert ends == pytest.approx({72: 0.4, 76: 2.0, 48: 0.9}, abs=0.01), "the key release where it is known, the sound's end where not"
    pedal = [(round(c.time, 2), c.value) for c in pm.instruments[0].control_changes if c.number == 64]
    assert pedal == [(0.1, 127), (1.9, 0)]
    score.notes[1].press = score.notes[1].onset  # a degenerate press never makes a zero-length note
    write_midi(score, path)
    assert all(n.end > n.start for i in pretty_midi.PrettyMIDI(str(path)).instruments for n in i.notes)
