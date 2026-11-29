"""Splitting a long recording into songs."""

import numpy as np
import pytest
import soundfile as sf

from pianoviz import cli
from pianoviz.model import NoteEvent
from pianoviz.split import (
    LEAD_IN, TAIL, clock_for_filename, detect_silences, parse_time, parse_timeline, plan_parts, safe_name, snap_cut,
)


def test_parse_time_and_file_clock():
    assert [parse_time(t) for t in ("549", "549.5", "9:09", "1:02:03")] == [549, 549.5, 549, 3723]
    assert clock_for_filename(549) == "9-09"
    assert clock_for_filename(3723) == "1-02-03"


def test_parts_are_the_sound_between_long_silences():
    # the Coldplay medley: one 7.9 s gap between the two songs
    parts = plan_parts(1064.0, [(541.47, 549.42)])
    assert parts == [(0.0, 541.47 + TAIL), (549.42 - LEAD_IN, 1064.0)]


def test_short_parts_join_a_neighbour():
    silences = [(100.0, 110.0), (130.0, 140.0), (400.0, 406.0)]  # a 20 s fragment at 110-130 s
    parts = plan_parts(420.0, silences, min_part=60.0)
    assert [(round(a, 1), round(b, 1)) for a, b in parts] == [(0.0, 100.5), (109.7, 420.0)]


def test_cut_times_given_by_hand():
    assert plan_parts(1000.0, cut_times=[549.0, 300.0]) == [(0.0, 300.0), (300.0, 549.0), (549.0, 1000.0)]


def _tone_with_gap(path, sr=16000):
    t = np.arange(int(7 * sr)) / sr
    tone = 0.4 * np.sin(2 * np.pi * 440 * t)
    sf.write(path, np.concatenate([tone, np.zeros(6 * sr), tone]), sr)


def test_detect_silences_finds_the_gap(tmp_path):
    wav = tmp_path / "two.wav"
    _tone_with_gap(wav)
    (start, end), = detect_silences(wav, min_gap=5.0)
    assert abs(start - 7.0) < 0.1 and abs(end - 13.0) < 0.1


def test_split_run_writes_each_song_and_an_index(tmp_path, monkeypatch):
    wav = tmp_path / "medley.wav"
    _tone_with_gap(wav)
    monkeypatch.setattr(cli, "transcribe_cached", lambda *a, **k: (
        [NoteEvent(57, 1.0, 2.0, 80), NoteEvent(60, 1.0, 2.0, 80), NoteEvent(64, 1.0, 2.0, 80)], []))
    out = tmp_path / "out"
    cli.main([str(wav), "--split-at", "0:10", "-o", str(out), "--no-video"])
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "2 of 2 songs done" in index
    for i, clock in ((1, "0-00"), (2, "0-10")):
        page = out / f"part0{i}" / f"medley - part 0{i} ({clock}).html"
        assert page.is_file()
        assert f"part0{i}/medley%20-%20part%200{i}%20%28{clock}%29.html" in index
    assert len(list((out / "parts").glob("*.m4a"))) == 2


def test_timeline_as_in_a_video_description():
    text = """Tracklist:
1. Daddy 00:00
2. A L I E N 09:58

10. Hymn For The Weekend 57:37
11) The Scientist 1:00:48
1:06:25 Something Just Like This
2000 Miles - 1:10:54
"""
    assert parse_timeline(text) == [
        (0, "Daddy"), (598, "A L I E N"), (3457, "Hymn For The Weekend"), (3648, "The Scientist"),
        (3985, "Something Just Like This"), (4254, "2000 Miles"),
    ]


def test_safe_names_for_windows():
    assert safe_name('What If? / "Live": Part 2.') == "What If - Live Part 2"
    assert safe_name("Birds/The Scientist") == "Birds - The Scientist"  # a medley keeps both names
    assert safe_name("X & Y/Magic") == "X & Y - Magic"


def test_cut_moves_to_the_quiet_moment_nearest_the_given_time(tmp_path):
    sr = 16000
    tone = 0.4 * np.sin(2 * np.pi * 440 * np.arange(7 * sr) / sr)
    wav = tmp_path / "two.wav"
    sf.write(wav, np.concatenate([tone, np.zeros(int(1.2 * sr)), tone]), sr)  # quiet from 7.0 to 8.2 s
    assert snap_cut(wav, 7.6) == pytest.approx(7.6, abs=0.03)  # already quiet: stays
    assert 8.0 <= snap_cut(wav, 8.7) <= 8.2  # half a second into the next song: back to the gap
    assert 7.0 <= snap_cut(wav, 6.5) <= 7.2  # just before the end of the last one: on to the gap
    assert snap_cut(wav, 11.0) == pytest.approx(11.0, abs=0.03)  # no quiet moment nearby: as given


def test_timeline_run_names_each_song(tmp_path, monkeypatch):
    wav = tmp_path / "set.wav"
    _tone_with_gap(wav)
    monkeypatch.setattr(cli, "transcribe_cached", lambda *a, **k: (
        [NoteEvent(57, 1.0, 2.0, 80), NoteEvent(60, 1.0, 2.0, 80), NoteEvent(64, 1.0, 2.0, 80)], []))
    timeline = tmp_path / "songs.txt"
    timeline.write_text("1. Opening 0:00\n2. Second: Reprise 0:12\n", encoding="utf-8")
    out = tmp_path / "out"
    cli.main([str(wav), "--timeline", str(timeline), "-o", str(out), "--no-video"])
    for folder, name in (("01 Opening", "Opening"), ("02 Second Reprise", "Second Reprise")):
        assert (out / folder / f"{name}.html").is_file()
        assert (out / folder / f"{name}.m4a").is_file()
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "2 of 2 songs done" in index and ">Second: Reprise</a>" in index
    assert not (out / "parts").exists()
