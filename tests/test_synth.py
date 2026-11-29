"""The song re-played from its notes: one track per hand for the player's "Each hand" sound."""

import json
import re

import numpy as np

from pianoviz.model import NoteEvent, PedalEvent, Score
from pianoviz.cli import SCORE_SUFFIX
from pianoviz.render.web import write_player
from pianoviz.synth import SAMPLE_RATE, hand_of, piano_track_path, render_hands, write_hand_tracks, write_piano_track

NOTES = [NoteEvent(48, 0.0, 1.0, 100, "L"), NoteEvent(72, 0.5, 2.5, 60, "R"), NoteEvent(55, 1.0, 1.5, 80, None)]


def test_hand_of_guesses_from_pitch_when_the_split_did_not_say():
    assert [hand_of(n) for n in NOTES] == ["L", "R", "L"]
    assert hand_of(NoteEvent(60, 0, 1, 80, None)) == "R"


def test_hand_tracks_are_equally_long_and_scaled_together():
    tracks = render_hands(NOTES, [PedalEvent(0.0, 0.5)])
    left, right = tracks["L"], tracks["R"]
    assert left.shape == right.shape and left.shape[1] == 2 and left.dtype == np.float32
    assert len(left) >= 2.5 * SAMPLE_RATE  # the right hand's last note ends at 2.5 s
    # together they peak where one normalised track would; each keeps its share
    assert abs(float(np.abs(left + right).max()) - 0.9) < 1e-3
    assert 0 < np.abs(right).max() < 0.9 and 0 < np.abs(left).max() < 0.9
    assert np.abs(right[: int(0.4 * SAMPLE_RATE)]).max() == 0  # the right hand starts at 0.5 s


def test_a_hand_with_no_notes_is_silence():
    tracks = render_hands([NoteEvent(72, 0.0, 1.0, 80, "R")], [])
    assert tracks["L"].shape == tracks["R"].shape and not tracks["L"].any()


def _loudest_and_length(path):
    """(loudest dB, seconds) of an audio file, as ffmpeg hears it."""
    import subprocess

    from pianoviz.audio import ffmpeg_exe

    text = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text).groups()
    return float(re.search(r"max_volume: (-?[\d.]+) dB", text).group(1)), int(h) * 3600 + int(m) * 60 + float(s)


def test_the_piano_version_is_the_whole_song_in_one_file(tmp_path):
    path = write_piano_track(NOTES, [PedalEvent(0.0, 0.5)], tmp_path, "My Song")
    assert path == piano_track_path(tmp_path, "My Song") and path.name == "My Song.piano.m4a"
    loudest, seconds = _loudest_and_length(path)
    assert -3 < loudest <= 0, f"real, full-level piano audio, not silence ({loudest} dB)"
    assert 4.3 < seconds < 5.0, "the last note ends at 2.5 s, and the sound rings out for 2 s more"
    silent = write_piano_track([], [], tmp_path, "Empty")  # a song with no notes: a second of silence, not a failure
    assert silent.stat().st_size > 0


def test_the_piano_version_is_made_again_only_when_the_score_changes(tmp_path):
    import os
    import time

    from pianoviz.cli import write_piano_track_cached

    score = Score(source="x", duration=3.0, notes=NOTES, pedals=[PedalEvent(0.0, 0.5)])
    score.save(tmp_path / f"My Song{SCORE_SUFFIX}")
    assert write_piano_track_cached(score, tmp_path, "My Song") is True, "first time"
    assert write_piano_track_cached(score, tmp_path, "My Song") is False, "nothing changed: it stays"
    later = time.time() + 10
    os.utime(tmp_path / f"My Song{SCORE_SUFFIX}", (later, later))  # a new transcription or hand split
    assert write_piano_track_cached(score, tmp_path, "My Song") is True


def test_hand_tracks_written_and_found_by_the_player(tmp_path):
    audio = tmp_path / "Song.mp3"
    audio.write_bytes(b"fake audio")
    score = Score(source=str(audio), duration=3.0, notes=NOTES)

    def hands_json(page):
        return json.loads(re.search(r'id="hand-tracks">(.*?)</script>', page, re.S).group(1))

    assert hands_json(write_player(score, tmp_path, "My Song").read_text(encoding="utf-8")) == {}
    paths = write_hand_tracks(score.notes, score.pedals, tmp_path, "My Song")
    assert sorted(p.name for p in paths.values()) == ["My Song.left.m4a", "My Song.right.m4a"]
    assert all(p.stat().st_size > 1000 for p in paths.values())
    page = write_player(score, tmp_path, "My Song").read_text(encoding="utf-8")
    assert hands_json(page) == {"L": "My%20Song.left.m4a", "R": "My%20Song.right.m4a"}
    assert 'id="sound"' in page and "__HANDS_JSON__" not in page
