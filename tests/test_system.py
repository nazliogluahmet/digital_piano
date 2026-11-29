"""Keeping the computer awake through a long run."""

import sys

import numpy as np
import pytest
import soundfile as sf

from pianoviz import cli, system
from pianoviz.model import NoteEvent


def test_keep_awake_asks_and_then_lets_go(monkeypatch):
    calls = []
    monkeypatch.setattr(system, "_set_state", calls.append)
    monkeypatch.setattr(sys, "platform", "win32")
    with system.keep_awake():
        assert calls == [system.ES_CONTINUOUS | system.ES_SYSTEM_REQUIRED]
    assert calls[-1] == system.ES_CONTINUOUS
    with pytest.raises(RuntimeError), system.keep_awake():  # also when the run fails
        raise RuntimeError("boom")
    assert calls[-1] == system.ES_CONTINUOUS


def test_processing_runs_inside_keep_awake(monkeypatch, tmp_path):
    states = []
    monkeypatch.setattr(system, "_set_state", states.append)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(cli, "transcribe_cached", lambda *a, **k: (
        states.append("transcribing") or ([NoteEvent(60, 1.0, 2.0, 80), NoteEvent(64, 1.0, 2.0, 80), NoteEvent(67, 1.0, 2.0, 80)], [])))
    wav = tmp_path / "x.wav"
    sf.write(wav, np.zeros(16000 * 3), 16000)
    cli.main([str(wav), "-o", str(tmp_path / "out"), "--no-video", "--no-player"])
    assert states[0] == system.ES_CONTINUOUS | system.ES_SYSTEM_REQUIRED
    assert "transcribing" in states and states[-1] == system.ES_CONTINUOUS


def test_every_console_program_is_started_without_a_console_window():
    """The app runs without a console, so ffmpeg and the like would each flash a command prompt (seen when the
    Add recording panel listed the songs folder). Every subprocess call must say creationflags."""
    import ast
    from pathlib import Path

    src = Path(__file__).parents[1] / "src" / "pianoviz"
    missing = []
    for path in src.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(text)):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"
                    and node.func.attr in ("run", "Popen", "check_output", "check_call", "call")
                    and not any(k.arg == "creationflags" for k in node.keywords)
                    and "--app=" not in (ast.get_source_segment(text, node) or "")):  # the browser window is a window on purpose
                missing.append(f"{path.relative_to(src).as_posix()}:{node.lineno}")
    assert missing == [], missing


def test_the_songs_listing_probes_recordings_without_a_window(monkeypatch, tmp_path):
    import subprocess

    from pianoviz import audio
    from pianoviz.system import NO_WINDOW

    seen = []

    class Done:
        stderr = b"Duration: 00:01:00.00, start: 0.0\n  Stream #0:0: Audio: aac, 44100 Hz"
        stdout = b""
        returncode = 0

    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: (seen.append(kw), Done())[1])
    clip = tmp_path / "x.mp3"
    clip.write_bytes(b"x")
    audio.probe(clip)
    assert seen and seen[0].get("creationflags") == NO_WINDOW
