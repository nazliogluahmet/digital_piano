"""Machine-readable progress (--progress json) and continuing an interrupted run (--resume)."""

import io
import json

import numpy as np
import pytest
import soundfile as sf

from pianoviz import cli, progress
from pianoviz.model import NoteEvent

NOTES = [NoteEvent(57, 1.0, 2.0, 80), NoteEvent(60, 1.0, 2.0, 80), NoteEvent(64, 1.0, 2.0, 80)]


@pytest.fixture
def recording(tmp_path, monkeypatch):
    """Two 'songs' (7 s tones) with a gap, a song list for them, and a transcriber that counts calls."""
    sr = 16000
    tone = 0.4 * np.sin(2 * np.pi * 440 * np.arange(7 * sr) / sr)
    wav = tmp_path / "set.wav"
    sf.write(wav, np.concatenate([tone, np.zeros(6 * sr), tone]), sr)
    timeline = tmp_path / "songs.txt"
    timeline.write_text("1. Opening 0:00\n2. Closing 0:12\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr(cli, "transcribe_cached", lambda *a, **k: calls.append(a[0]) or (list(NOTES), []))
    return wav, timeline, tmp_path / "out", calls


def _events(text: str) -> list[dict]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def test_json_progress_reports_plan_stages_songs_and_done(recording, capsys):
    wav, timeline, out, _ = recording
    cli.main([str(wav), "--timeline", str(timeline), "-o", str(out), "--no-video", "--progress", "json"])
    events = _events(capsys.readouterr().out)  # stdout holds nothing but the JSON lines
    assert events[0]["type"] == "plan"
    assert [s["title"] for s in events[0]["songs"]] == ["Opening", "Closing"]
    assert events[0]["songs"][0]["duration"] == pytest.approx(12, abs=1.1) and events[0]["video"] is False
    stages = [(e["song"], e["stage"]) for e in events if e["type"] == "progress"]
    assert stages == [(1, "transcribe"), (1, "analyze"), (1, "player"), (2, "transcribe"), (2, "analyze"), (2, "player")]
    assert [(e["song"], e["skipped"]) for e in events if e["type"] == "song-done"] == [(1, False), (2, False)]
    assert events[-1] == {"type": "done"}


def test_resume_skips_finished_songs(recording, capsys):
    wav, timeline, out, calls = recording
    args = [str(wav), "--timeline", str(timeline), "-o", str(out), "--no-video"]
    cli.main(args)
    assert len(calls) == 2
    (out / "02 Closing" / "Closing.html").unlink()  # as if the run had stopped before song 2's player
    capsys.readouterr()
    cli.main(args + ["--resume", "--progress", "json"])
    assert len(calls) == 3  # only song 2 again
    done = [(e["song"], e["skipped"]) for e in _events(capsys.readouterr().out) if e["type"] == "song-done"]
    assert done == [(1, True), (2, False)]
    assert (out / "02 Closing" / "Closing.html").is_file()
    assert "2 of 2 songs done" in (out / "index.html").read_text(encoding="utf-8")


def test_errors_are_reported_before_the_run_stops(recording, capsys):
    wav, timeline, out, _ = recording
    timeline.write_text("no times in here\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main([str(wav), "--timeline", str(timeline), "-o", str(out), "--progress", "json"])
    events = _events(capsys.readouterr().out)
    assert events[-1]["type"] == "error" and "no song start times" in events[-1]["message"]


def test_span_maps_a_nested_fraction_onto_part_of_the_stage():
    stream = io.StringIO()
    progress.enable_json(stream)
    try:
        progress.set_song(3)
        with progress.span(0.5, 1.0):  # e.g. the second of two transcription blocks
            progress.stage("transcribe", 0.5)
        progress.stage("transcribe", 0.2)
    finally:
        progress.reset()
    lines = _events(stream.getvalue())
    assert lines == [{"type": "progress", "song": 3, "stage": "transcribe", "fraction": 0.75},
                     {"type": "progress", "song": 3, "stage": "transcribe", "fraction": 0.2}]


def test_without_json_nothing_extra_is_printed(recording, capsys):
    wav, timeline, out, _ = recording
    cli.main([str(wav), "--timeline", str(timeline), "-o", str(out), "--no-video"])
    assert "{" not in capsys.readouterr().out
