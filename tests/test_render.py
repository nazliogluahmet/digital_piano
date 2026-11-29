"""Video renderer tests: key lighting, encoding, and audio/video sync."""

import subprocess

import numpy as np
import pytest
import soundfile as sf

from pianoviz.audio import ffmpeg_exe, load_audio
from pianoviz.model import ChordEvent, NoteEvent, Score
from pianoviz.render.effects import mix
from pianoviz.render.video import (
    BG, HAND_COLORS, HIT_LINE, WHITE_KEY, FrameRenderer, RenderOptions, render_video, shown_ends,
)


def _score(tmp_path) -> Score:
    return Score(
        source=str(tmp_path / "missing.wav"), duration=1.0, tempo=120.0, key="C major",
        notes=[NoteEvent(60, 0.0, 1.0, 80, "R"), NoteEvent(48, 0.0, 1.0, 80, "L")],
        beats=[0.0, 0.5], downbeats=[0.0],
        chords=[ChordEvent(0.0, 1.0, "C", 0, "maj", 0)],
    )


def test_held_keys_light_in_hand_colour(tmp_path):
    r = FrameRenderer(_score(tmp_path), RenderOptions(width=640, height=360))
    frame = r.draw(0.5)
    y = r.kb_top + r.black_h + 3  # below the black keys
    for pitch, hand in ((60, "R"), (48, "L")):
        x0, x1 = r.layout.span(pitch)
        assert tuple(frame[y, (x0 + x1) // 2]) == HAND_COLORS[hand][0]
    x0, x1 = r.layout.span(72)
    assert tuple(frame[y, (x0 + x1) // 2]) == WHITE_KEY


def test_render_video_writes_mp4(tmp_path):
    out = tmp_path / "clip.mp4"
    opts = RenderOptions(width=320, height=180, fps=10, lead_in=0.0, tail=0.0)
    render_video(_score(tmp_path), out, opts)
    assert out.stat().st_size > 1000


def test_key_lights_when_its_note_sounds(tmp_path):
    """A burst at 0.5 s in the source, 0.5 s lead-in: sound and lit key must both land at 1.0 s."""
    sr, fps, W, H = 16000, 30, 640, 360
    audio = np.zeros(2 * sr, dtype=np.float32)
    t = np.arange(int(0.05 * sr)) / sr
    audio[sr // 2:sr // 2 + len(t)] = 0.8 * np.sin(2 * np.pi * 440 * t)
    wav = tmp_path / "burst.wav"
    sf.write(wav, audio, sr)
    score = Score(source=str(wav), duration=2.0, notes=[NoteEvent(60, 0.5, 1.0, 80, "R")])
    out = tmp_path / "sync.mp4"
    opts = RenderOptions(width=W, height=H, fps=fps, lead_in=0.5, tail=0.0)
    render_video(score, out, opts)

    decoded = load_audio(out, sr=8000)
    sound_at = np.flatnonzero(np.abs(decoded) > 0.1)[0] / 8000
    assert abs(sound_at - 1.0) < 1 / fps

    r = FrameRenderer(score, opts)
    x0, x1 = r.layout.span(60)
    x, y = (x0 + x1) // 2, r.kb_top + r.black_h + 5
    raw = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", str(out), "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    lit = [np.abs(f[y, x].astype(int) - HAND_COLORS["R"][0]).sum() < 60 for f in frames]
    assert lit.index(True) == round(1.0 * fps)


def test_windowed_lookup_draws_the_same_frames_as_a_full_scan():
    """The binary-search lookups (for hours-long scores) must not change a single pixel."""
    import json
    from pathlib import Path

    from pianoviz.model import PedalEvent

    data = json.loads((Path(__file__).parent / "data" / "test_song_transcribed.json").read_text())
    score = Score(source="x.wav", duration=data["duration"], beats=data["beats"],
                  notes=[NoteEvent(**n) for n in data["notes"]], pedals=[PedalEvent(**p) for p in data["pedals"]])

    class FullScan(FrameRenderer):  # the old way: every note, every frame
        def _sounding_from(self, t0, t1, t):
            return np.flatnonzero((self.on < t1) & (self.off > t))

    opts = RenderOptions(width=640, height=360)
    fast, slow = FrameRenderer(score, opts), FullScan(score, opts)
    for t in (0.0, 1.2, 3.75, 9.0, 17.9, 30.0, 36.0):
        assert np.array_equal(fast.draw(t).copy(), slow.draw(t).copy()), f"frame at {t}s differs"


def test_a_repeated_key_is_shown_lifted_before_it_is_struck_again():
    notes = [NoteEvent(60, 0.0, 1.0, 80, "R"), NoteEvent(60, 1.0, 2.0, 80, "R"),  # struck again the moment it ends
             NoteEvent(60, 3.0, 3.5, 80, "R"),  # a real gap of a second: as it is
             NoteEvent(64, 0.0, 5.0, 80, "R")]  # another key
    assert shown_ends(notes) == pytest.approx([0.92, 2.0, 3.5, 5.0])
    assert shown_ends(list(reversed(notes))) == pytest.approx([5.0, 3.5, 2.0, 0.92]), "the order given doesn't matter"
    fast = shown_ends([NoteEvent(60, 0.0, 0.1, 80), NoteEvent(60, 0.1, 0.2, 80), NoteEvent(60, 0.15, 0.3, 80)])
    assert fast[0] == pytest.approx(0.06), "quick repeats: a smaller gap (40 % of the time between), never most of the note"
    assert fast[1] == pytest.approx(0.14), "and a note is always drawn at least 0.04 s"
    assert shown_ends([NoteEvent(60, 0.0, 1.5, 80), NoteEvent(60, 1.0, 2.0, 80)])[0] == pytest.approx(0.92), "one still ringing"
    assert shown_ends([NoteEvent(60, 0.0, 0.03, 80), NoteEvent(60, 0.05, 0.2, 80)])[0] == pytest.approx(0.04), "never shorter than 0.04 s"


def test_the_key_goes_dark_for_a_moment_between_two_strikes_of_it():
    score = Score(source="x.wav", duration=3.0, notes=[NoteEvent(60, 0.0, 1.0, 80, "R"), NoteEvent(60, 1.0, 2.0, 80, "R")])
    r = FrameRenderer(score, RenderOptions(width=640, height=360))
    x0, x1 = r.layout.span(60)
    x, y = (x0 + x1) // 2, r.kb_top + r.black_h + 3
    colour = lambda t: tuple(r.draw(t)[y, x])
    assert colour(0.5) == HAND_COLORS["R"][0], "held"
    assert colour(0.96) == WHITE_KEY, "lifted: the notes touch in the transcription, but the key is shown released"
    assert colour(1.05) == HAND_COLORS["R"][0], "struck again"
    # and the two bars do not run together: a gap of background between them
    above = r.kb_top - 4 - round(0.5 * r.pps)  # 0.5 s above the keys: the first bar ended 0.08 s before the second began
    bar_rows = [tuple(r.draw(0.5)[row, x]) for row in range(r.kb_top - 4 - round(1.1 * r.pps), r.kb_top - 4)]
    background = tuple(r.bg[r.kb_top - 20, 5])
    assert background in bar_rows, "a visible gap between the bars"


def test_a_note_the_pedal_holds_is_bright_while_held_and_faint_while_ringing():
    score = Score(source="x.wav", duration=3.0, notes=[NoteEvent(60, 0.0, 2.0, 80, "R", press=0.5)])
    r = FrameRenderer(score, RenderOptions(width=640, height=360))
    x0, x1 = r.layout.span(60)
    x, y = (x0 + x1) // 2, r.kb_top + r.black_h + 3
    blue = HAND_COLORS["R"][0]
    assert tuple(r.draw(0.3)[y, x]) == blue, "the key is down"
    ringing = tuple(r.draw(1.0)[y, x])
    assert ringing == mix(blue, WHITE_KEY, 0.6), "key up, the pedal holds the sound: a faint tint"
    assert tuple(r.draw(1.0)[r.kb_top - 2, x]) == HIT_LINE, "the hit line stays red for a ringing key"
    assert tuple(r.draw(2.1)[y, x]) == WHITE_KEY
    tail_row = r._y(1.2, 0.3)  # above the bright bar (0 to 0.5 s), inside the tail (0.5 to 2 s)
    assert tuple(r.draw(0.3)[tail_row, x]) == mix(blue, BG, 0.7)
    plain = FrameRenderer(score, RenderOptions(width=640, height=360, ringing=False))
    assert tuple(plain.draw(1.0)[y, x]) == WHITE_KEY and tuple(plain.draw(0.3)[tail_row, x]) == BG
