"""The tempo shown to the user: halved when the beat tracker followed eighth notes."""

from pianoviz.beats import display_tempo
from pianoviz.model import ChordEvent


def _chords(seconds: float, count: int = 12) -> list[ChordEvent]:
    return [ChordEvent(i * seconds, (i + 1) * seconds, "C" if i % 2 else "G") for i in range(count)]


def test_slow_piece_tracked_in_eighth_notes_is_halved():
    # Bach / Fly On: 112 BPM beats, one chord per 4.3 s = 8 beats -> really ~56 BPM
    assert display_tempo(112.3, _chords(4.3), meter=4) == 112.3 / 2


def test_normal_tempos_are_kept():
    assert display_tempo(99.4, _chords(2.4), meter=4) == 99.4, "test_song: 100 BPM or less, kept"
    assert display_tempo(128.0, _chords(1.9), meter=4) == 128.0, "fast pop, a chord per bar"
    assert display_tempo(140.0, _chords(5.0), meter=3) == 140.0, "only 4/4 is halved"
    assert display_tempo(120.0, [], meter=4) == 120.0, "no chords: nothing to judge by"
    assert display_tempo(120.0, [ChordEvent(0, 60, "N.C.")], meter=4) == 120.0
