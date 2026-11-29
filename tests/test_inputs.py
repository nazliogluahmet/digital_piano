"""Non-audio inputs: MIDI files (exact notes, e.g. from a digital piano) and video files."""

import importlib.util
import subprocess
from pathlib import Path

import numpy as np
import pretty_midi
import soundfile as sf

from pianoviz.audio import ffmpeg_exe, load_audio
from pianoviz.cli import main
from pianoviz.midi import load_midi
from pianoviz.model import NoteEvent, Score
from pianoviz.render.web import write_player

ROOT = Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location("make_test_song", ROOT / "scripts" / "make_test_song.py")
song = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(song)


def test_load_midi_hands_from_named_tracks_and_merged_pedal(tmp_path):
    pm = pretty_midi.PrettyMIDI()
    right, left = pretty_midi.Instrument(0, name="Right hand"), pretty_midi.Instrument(0, name="Left hand")
    right.notes.append(pretty_midi.Note(80, 72, 0.0, 1.0))
    left.notes.append(pretty_midi.Note(70, 48, 0.0, 1.0))
    for inst in (right, left):  # the same pedal written to both tracks, as pianoviz exports it
        inst.control_changes += [pretty_midi.ControlChange(64, 127, 0.1), pretty_midi.ControlChange(64, 0, 0.9)]
    pm.instruments += [right, left]
    path = tmp_path / "two_hands.mid"
    pm.write(str(path))
    notes, pedals = load_midi(path)
    assert {(n.pitch, n.hand) for n in notes} == {(72, "R"), (48, "L")}
    assert [(p.onset, p.offset) for p in pedals] == [(0.1, 0.9)]


def test_midi_file_end_to_end(tmp_path, capsys):
    """MIDI in -> synthesized audio, chords, player. Exact notes, so every bar must be right."""
    pm, truth = song.build()
    midi = tmp_path / "played.mid"
    pm.write(str(midi))
    out = tmp_path / "out"
    main([str(midi), "-o", str(out), "--no-video"])
    score = Score.load(out / "played.score.json")
    assert score.transcriber == "midi" and score.meter == 4
    assert (out / "played.wav").is_file() and (out / "played.html").is_file()
    for bar in truth:
        labels = [c.label for c in score.chords if c.end > bar["start"] + 0.05 and c.start < bar["end"] - 0.05]
        assert labels == [bar["label"]], f"bar at {bar['start']:.1f}s"


def test_video_file_audio_is_extracted_for_player(tmp_path):
    sr = 16000
    t = np.arange(sr) / sr
    wav = tmp_path / "tone.wav"
    sf.write(wav, 0.5 * np.sin(2 * np.pi * 440 * t), sr)
    video = tmp_path / "cover.mp4"
    subprocess.run([ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x180:d=1",
                    "-i", str(wav), "-shortest", "-c:v", "libx264", "-c:a", "aac", str(video)], check=True)
    assert abs(len(load_audio(video, sr=sr)) - sr) < 0.05 * sr  # decodes the video's audio track
    out = tmp_path / "out"
    out.mkdir()
    score = Score(source=str(video), duration=1.0, notes=[NoteEvent(69, 0.0, 1.0, 80, "R")])
    text = write_player(score, out, "cover").read_text(encoding="utf-8")
    assert (out / "cover.m4a").is_file() and not (out / "cover.mp4").exists()
    assert 'src="cover.m4a"' in text
