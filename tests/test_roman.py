"""Roman numerals in a key, and the chord loops songs repeat."""

import pytest

from pianoviz.roman import (canonical, first_round, library_loops, loops, numeral, parse_key, progression,
                            progression_times, song_theory, triad_numeral)

C, D, E, F, G, A, B = 0, 2, 4, 5, 7, 9, 11


def test_parse_key():
    assert parse_key("Db major") == (1, "major")
    assert parse_key("G# minor") == (8, "minor")
    assert parse_key(None) is None and parse_key("nonsense") is None


@pytest.mark.parametrize("root, quality, key, expected", [
    (C, "maj", (C, "major"), "I"), (D, "min", (C, "major"), "ii"), (G, "7", (C, "major"), "V7"),
    (A, "m7", (C, "major"), "vi7"), (F, "maj7", (C, "major"), "IVmaj7"), (B, "dim", (C, "major"), "vii°"),
    (10, "maj", (C, "major"), "♭VII"), (D, "maj", (C, "major"), "II"),  # the D in Bach's prelude
    (6, "sus2", (1, "major"), "IVsus2"), (10, "m7", (1, "major"), "vi7"),  # Daddy, in D♭: G♭sus2, B♭m7
    (A, "min", (A, "minor"), "i"), (F, "maj", (A, "minor"), "VI"), (C, "maj", (A, "minor"), "III"),
    (G, "maj", (A, "minor"), "VII"), (E, "7", (A, "minor"), "V7"), (B, "m7b5", (A, "minor"), "iiø7"),
])
def test_numerals(root, quality, key, expected):
    assert numeral(root, quality, *key) == expected


def test_triad_numerals_ignore_colour_notes():
    assert triad_numeral(G, "add9", C, "major") == "V"
    assert triad_numeral(A, "m7", C, "major") == "vi"
    assert triad_numeral(G, "sus4", C, "major") == "V"


def _chords(*pairs, length=2.0):
    return [{"start": i * length, "end": (i + 1) * length, "label": "x", "root": r, "quality": q}
            for i, (r, q) in enumerate(pairs)]


def test_progression_skips_rests_short_chords_and_repeats():
    chords = _chords((C, "maj"), (C, "add9"), (G, "maj"), (A, "min"), (F, "maj"))
    chords.insert(1, {"start": 1.9, "end": 2.0, "label": "N.C.", "root": None, "quality": None})
    chords.insert(3, {"start": 4.0, "end": 4.2, "label": "Dm", "root": D, "quality": "min"})  # a passing chord
    assert progression(chords, C, "major") == ["I", "V", "vi", "IV"]


def test_loops_are_rotations_of_one_cycle_and_need_to_come_round():
    assert canonical(("vi", "IV", "I", "V")) == ("I", "V", "vi", "IV")
    pop = ["I", "V", "vi", "IV"] * 3 + ["ii"]
    assert loops(pop) == {("I", "V", "vi", "IV"): 3}
    assert loops(["I", "V", "vi", "IV", "I"]) == {}  # once round is not yet a loop
    assert loops(["I", "V"] * 6) == {}  # a vamp


def test_song_theory_and_library_loops():
    pop = _chords(*[(C, "maj"), (G, "add9"), (A, "m7"), (F, "maj7")] * 3)
    theory = song_theory({"key": "C major", "chords": pop})
    assert theory["loops"] == [{"loop": ["I", "V", "vi", "IV"], "times": 3, "at": 0.0}]
    assert [c["numeral"] for c in theory["chords"][:4]] == ["I", "Vadd9", "vi7", "IVmaj7"]
    assert theory["share"][0]["share"] == pytest.approx(0.25)
    other = song_theory({"key": "G major", "chords": _chords(*[(E, "min"), (C, "maj"), (G, "maj"), (D, "maj")] * 2)})
    assert other["loops"] == [{"loop": ["I", "V", "vi", "IV"], "times": 2, "at": 0.0}]  # vi–IV–I–V in G is the same loop
    minor = song_theory({"key": "A minor", "chords": _chords(*[(A, "min"), (E, "maj"), (F, "maj"), (D, "min")] * 2)})
    shared = library_loops({"a": theory, "b": other, "c": song_theory({"key": None, "chords": []}), "d": minor})
    assert shared == [{"loop": ["I", "V", "vi", "IV"], "mode": "major", "songs": ["a", "b"], "at": [0.0, 0.0]}]
    assert minor["loops"][0]["loop"] == ["i", "V", "VI", "iv"]  # minor numerals are a different loop
    assert [item["songs"] for item in library_loops({"a": theory, "d": minor}, min_songs=1)] == [["a"], ["d"]]


def test_a_loop_knows_when_it_first_comes_round():
    intro = _chords((F, "maj"), (D, "min"), length=4.0)  # 0–8 s: not yet the loop
    pop = [{**c, "start": c["start"] + 8, "end": c["end"] + 8} for c in _chords(*[(A, "min"), (F, "maj"), (C, "maj"), (G, "maj")] * 3)]
    theory = song_theory({"key": "C major", "chords": intro + pop})
    assert theory["loops"][0]["loop"] == ["I", "V", "vi", "IV"]
    assert theory["loops"][0]["at"] == 8.0, "from the Am that starts the first full round (vi–IV–I–V is the same loop)"
    assert first_round([("I", 0.0), ("V", 1.0)], ("I", "V", "vi", "IV")) is None
    assert progression_times(_chords((C, "maj"), (C, "add9"), (G, "maj")), C, "major") == [("I", 0.0), ("V", 4.0)]
