"""Sheet music (MusicXML) from a score."""

import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from pianoviz.model import ChordEvent, NoteEvent, Score
from pianoviz.sheet import beat_positions, key_fifths, musicxml, spell, split_value

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("key, fifths", [("C major", 0), ("G major", 1), ("Ab major", -4), ("Db major", -5),
                                         ("C# minor", 4), ("Bb minor", -5), ("D minor", -1), ("F# major", 6), (None, 0)])
def test_key_signatures(key, fifths):
    assert key_fifths(key) == fifths


def test_spelling_follows_the_key():
    assert spell(68, -4) == ("A", -1, 4)  # A flat in A flat major
    assert spell(68, 4) == ("G", 1, 4)  # G sharp in E major
    assert spell(60, 0) == ("C", 0, 4)


def test_lengths_that_need_ties():
    assert split_value(5) == [4, 1]
    assert split_value(7) == [6, 1]
    assert split_value(11) == [8, 3]
    assert split_value(16) == [16]


def test_beat_positions_follow_uneven_beats():
    pos = beat_positions(np.array([1.75, 2.75, 0.5, 4.25]), [1.0, 2.0, 3.5])
    assert pos.tolist() == pytest.approx([0.75, 1.5, -0.5, 2.5])


def _measures(xml: str):
    root = ET.fromstring(xml.split("\n", 2)[2])  # past the XML declaration and DOCTYPE
    return root.findall("./part/measure")


def _staff_lengths(measure):
    lengths = {}
    for note in measure.findall("note"):
        if note.find("chord") is None:
            staff = note.findtext("staff")
            lengths[staff] = lengths.get(staff, 0) + int(note.findtext("duration"))
    return lengths


def test_a_small_score():
    beats = [i * 0.5 for i in range(12)]  # 120 BPM
    score = Score(source="x.wav", duration=6.0, key="C major", meter=4, tempo=120.0, beats=beats, downbeats=[0.0, 2.0, 4.0],
                  notes=[NoteEvent(72, 0.0, 0.5, 80, "R"), NoteEvent(76, 0.5, 1.5, 80, "R"),
                         NoteEvent(79, 1.5, 2.5, 80, "R"),  # beat 3 to 5: across the bar line
                         NoteEvent(48, 0.0, 2.0, 70, "L"), NoteEvent(52, 0.0, 2.0, 70, "L"), NoteEvent(55, 0.0, 2.0, 70, "L")],
                  chords=[ChordEvent(0.0, 2.0, "C", 0, "maj", 0), ChordEvent(2.0, 2.5, "Am7/G", 9, "m7", 7)])
    xml = musicxml(score, title="Small")
    measures = _measures(xml)
    assert len(measures) == 2
    for m in measures:
        assert _staff_lengths(m) == {"1": 16, "2": 16}  # every bar adds up, on both staves
    first, second = measures
    assert first.findtext("attributes/key/fifths") == "0" and first.findtext("attributes/time/beats") == "4"
    assert [c.findtext("sign") for c in first.findall("attributes/clef")] == ["G", "F"]
    treble = [(n.findtext("pitch/step"), n.findtext("type"), [t.get("type") for t in n.findall("tie")])
              for n in first.findall("note") if n.findtext("staff") == "1"]
    assert treble == [("C", "quarter", []), ("E", "half", []), ("G", "quarter", ["start"])]
    assert [t.get("type") for t in second.find("note").findall("tie")] == ["stop"]  # the G goes on, tied
    bass = [n for n in first.findall("note") if n.findtext("staff") == "2"]
    assert len(bass) == 3 and sum(n.find("chord") is not None for n in bass) == 2  # one C major chord
    names = [(h.findtext("root/root-step"), h.find("kind").get("text"), h.findtext("bass/bass-step")) for h in measures[0].iter("harmony")]
    names += [(h.findtext("root/root-step"), h.find("kind").get("text"), h.findtext("bass/bass-step")) for h in measures[1].iter("harmony")]
    assert names == [("C", "", None), ("A", "m7", "G")]


def test_a_pickup_bar_before_the_first_downbeat():
    beats = [i * 0.5 for i in range(10)]
    score = Score(source="x.wav", duration=5.0, key="G major", meter=3, beats=beats, downbeats=[0.5, 2.0, 3.5],
                  notes=[NoteEvent(67, 0.0, 0.5, 80, "R"), NoteEvent(71, 0.5, 2.0, 80, "R")])
    measures = _measures(musicxml(score))
    assert measures[0].get("implicit") == "yes" and measures[0].get("number") == "0"
    assert _staff_lengths(measures[0]) == {"1": 4, "2": 4}  # one beat of pickup
    assert _staff_lengths(measures[1]) == {"1": 12, "2": 12}  # then 3/4 bars


@pytest.mark.parametrize("song", ["out/test_song/test_song.score.json", "out/waltz_song/waltz_song.score.json",
                                  "out/Coldplay Vol. 2 _ Full Relaxing Piano (No A.I)/13 Lost/Lost.score.json"])
def test_real_songs_give_complete_bars(song):
    path = ROOT / song
    if not path.is_file():
        pytest.skip(f"{song} not processed on this machine")
    score = Score.load(path)
    measures = _measures(musicxml(score, title=path.stem))
    bar = (score.meter or 4) * 4
    for m in measures:
        lengths = _staff_lengths(m)
        expected = lengths["1"] if m.get("implicit") == "yes" else bar
        assert lengths == {"1": expected, "2": expected}, f"bar {m.get('number')}"
    notes = sum(1 for m in measures for n in m.findall("note") if n.find("rest") is None)
    assert notes >= 0.8 * len(score.notes)  # most notes are there (cut chords merge, ties add)
