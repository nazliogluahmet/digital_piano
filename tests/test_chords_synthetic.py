"""Per-bar chord detection on the synthetic test songs (4/4 test_song, 3/4 waltz_song).

Two inputs per song:
- perfect: the generator's own notes, pedal and beat grid. Isolates the chord algorithm.
- transcribed: what the real pipeline produced (tests/data fixtures), with downbeats and meter
  estimated exactly as the pipeline does.
KNOWN_FAILURES holds (song, bar) pairs that are expected to fail (strict xfail); empty since chunk 2.
"""

import importlib.util
import json
from pathlib import Path

import pytest

from pianoviz.beats import downbeats_and_meter
from pianoviz.chords import analyze_chords
from pianoviz.cleanup import clean_notes
from pianoviz.model import ChordEvent, NoteEvent, PedalEvent

ROOT = Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location("make_test_song", ROOT / "scripts" / "make_test_song.py")
song = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(song)

SONGS = {
    "test_song": dict(build=song.build, beat=song.BEAT, bar=song.BAR, bars=len(song.PROGRESSION), meter=4),
    "waltz_song": dict(build=song.build_waltz, beat=song.WALTZ_BEAT, bar=song.WALTZ_BAR,
                       bars=len(song.WALTZ_PROGRESSION), meter=3),
}
KNOWN_FAILURES: dict[tuple[str, int], str] = {}


def _perfect(name: str) -> tuple[list[dict], list[ChordEvent]]:
    cfg = SONGS[name]
    pm, truth = cfg["build"]()
    inst = pm.instruments[0]
    notes = sorted((NoteEvent(n.pitch, n.start, n.end, n.velocity) for n in inst.notes),
                   key=lambda n: (n.onset, n.pitch))
    cc = sorted((c.time, c.value) for c in inst.control_changes if c.number == 64)
    pedals = [PedalEvent(on, off) for (on, _), (off, _) in zip(cc[::2], cc[1::2])]
    beats = [song.LEAD + i * cfg["beat"] for i in range(cfg["bars"] * cfg["meter"])]
    duration = song.LEAD + cfg["bars"] * cfg["bar"] + 1.0
    return truth, analyze_chords(notes, pedals, beats, duration, beats[::cfg["meter"]], cfg["meter"])[0]


def _transcribed(name: str) -> tuple[list[ChordEvent], int]:
    data = json.loads((ROOT / "tests" / "data" / f"{name}_transcribed.json").read_text())
    notes = clean_notes([NoteEvent(**n) for n in data["notes"]])
    pedals = [PedalEvent(**p) for p in data["pedals"]]
    downbeats, meter = downbeats_and_meter(data["beats"], notes)
    return analyze_chords(notes, pedals, data["beats"], data["duration"], downbeats, meter)[0], meter


TRUTH, PERFECT, TRANSCRIBED, METER = {}, {}, {}, {}
for _name in SONGS:
    TRUTH[_name], PERFECT[_name] = _perfect(_name)
    TRANSCRIBED[_name], METER[_name] = _transcribed(_name)


def _labels_in_bar(chords: list[ChordEvent], bar: dict) -> list[str]:
    return [c.label for c in chords if c.end > bar["start"] + 0.05 and c.start < bar["end"] - 0.05]


def _cases():
    for name, truth in TRUTH.items():
        for i, bar in enumerate(truth):
            marks = ([pytest.mark.xfail(strict=True, reason=KNOWN_FAILURES[name, i])]
                     if (name, i) in KNOWN_FAILURES else [])
            yield pytest.param(name, i, marks=marks, id=f"{name}-bar{i}-{bar['label']}")


@pytest.mark.parametrize("name, index", list(_cases()))
def test_perfect_input(name, index):
    assert _labels_in_bar(PERFECT[name], TRUTH[name][index]) == [TRUTH[name][index]["label"]]


@pytest.mark.parametrize("name, index", list(_cases()))
def test_transcribed_input(name, index):
    assert _labels_in_bar(TRANSCRIBED[name], TRUTH[name][index]) == [TRUTH[name][index]["label"]]


@pytest.mark.parametrize("name", SONGS)
def test_transcribed_meter_detected(name):
    assert METER[name] == SONGS[name]["meter"]
