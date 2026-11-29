"""Reading notes from a falling-notes video: keyboard, bars, alignment with the audio."""

import subprocess
from pathlib import Path

import numpy as np
import pytest

from pianoviz.audio import ffmpeg_exe
from pianoviz.cli import main
from pianoviz.instruments.piano import KeyboardLayout, is_black
from pianoviz.model import NoteEvent, Score
from pianoviz.render.video import FrameRenderer, RenderOptions
from pianoviz.vision import (
    Alignment, BarLanes, Keyboard, VideoNote, _keys_in, _pieces, align, combine, find_keyboard,
    fit_bar_lanes, hands_from_colours, read_bars, sample_frames,
)

W, H, FPS = 1280, 720, 30


def _frame(notes=(), t=0.0, duration=10.0) -> tuple[np.ndarray, FrameRenderer]:
    r = FrameRenderer(Score(source="x.wav", duration=duration, notes=list(notes)), RenderOptions(width=W, height=H))
    return r.draw(t).copy(), r


def _lane_centre(layout: KeyboardLayout, pitch: int) -> float:
    x0, x1 = layout.span(pitch)
    return (x0 + x1) / 2


def test_finds_all_88_keys():
    frame, r = _frame()
    kb = find_keyboard(frame)
    assert (kb.lowest, kb.highest, len(kb.centres)) == (21, 108, 88)
    assert abs(kb.top - r.kb_top) <= 5  # the red hit line sits just above the keys
    errors = [abs(x - _lane_centre(r.layout, p)) for p, x in kb.centres.items()]
    assert max(errors) < 1.0


def test_partial_keyboard_gets_its_octave_right():
    """61 keys, C2 to C7: no A0 to anchor on, so middle C must be placed a little left of centre."""
    frame, r = _frame()
    x0, x1 = r.layout.span(36)[0], r.layout.span(96)[1]
    kb = find_keyboard(np.ascontiguousarray(frame[:, x0:x1]))
    assert (kb.lowest, kb.highest) == (36, 96)


def test_touching_bars_split_at_their_outline():
    strip = np.zeros((2, 60, 3), np.uint8)
    strip[:, 5:31] = (60, 215, 60)
    strip[:, 17:19] = (40, 140, 40)  # the darker outline where two bars touch
    strip[:, 40:58] = (60, 215, 60)
    strip[:, 46:54] = (40, 150, 40)  # wider than an outline: a darker bar of its own
    assert _pieces(strip) == [(5, 17), (19, 31), (40, 46), (46, 54), (54, 58)]


def _lanes() -> BarLanes:
    # C, C#, D as an overlay might draw them: white bars touch, the black bar straddles them
    return BarLanes(np.array([60, 61, 62]), np.array([0.0, 16.0, 25.0]), np.array([26.0, 33.0, 51.0]), 1.0, 0.0)


@pytest.mark.parametrize("pieces, keys", [
    ([(0, 51)], {60, 62}),  # two touching white bars: not the black key between them
    ([(16, 33)], {61}),  # the black bar alone
    ([(0, 16), (16, 33)], {60, 61}),  # white bar partly hidden under the black one
    ([(0, 33)], {60, 61}),  # the same without an outline: the black bar sticks out of the white one
    ([(3, 23)], {60}),  # a white bar's rounded tip, narrower than the bar
])
def test_keys_from_bar_pieces(pieces, keys):
    lanes = _lanes()
    assert {int(lanes.pitches[k]) for k, _ in _keys_in(pieces, lanes)} == keys


def test_bar_lanes_fitted_to_an_offset_overlay():
    """The overlay's keyboard is 2% wider and 3 px to the right of the filmed one."""
    layout = KeyboardLayout(W)
    kb = Keyboard(0, 10, {p: _lane_centre(layout, p) for p in range(21, 109)}, W / 52, 0.6 * W / 52)
    rng = np.random.default_rng(1)
    pieces = []
    for p in rng.integers(36, 96, 600):
        c, half = 1.02 * kb.centres[int(p)] + 3, (8 if is_black(int(p)) else 13)
        pieces.append((round(c - half), round(c + half)))
    lanes = fit_bar_lanes(np.array(pieces), kb, 1400)
    assert lanes.scale == pytest.approx(1.02, abs=0.003)
    assert lanes.offset == pytest.approx(3.0, abs=1.0)
    white = ~np.array([is_black(int(p)) for p in lanes.pitches])
    assert np.median((lanes.right - lanes.left)[white]) == pytest.approx(26, abs=1.5)
    assert np.median((lanes.right - lanes.left)[~white]) == pytest.approx(16, abs=1.5)


def _audio_notes(n=60, seed=0) -> list[NoteEvent]:
    rng = np.random.default_rng(seed)
    onsets = np.cumsum(rng.uniform(0.15, 0.6, n)) + 1.0
    return [NoteEvent(int(p), round(float(t), 3), round(float(t) + 1.5, 3), 70)
            for p, t in zip(rng.integers(48, 84, n), onsets)]


def test_align_finds_time_shift_and_octave():
    audio = _audio_notes()
    video = [VideoNote(n.pitch + 12, n.onset - 0.4, n.onset - 0.1, (60, 215, 60)) for n in audio]
    al = align(video, audio)
    assert al.octave == -12
    assert al.shift == pytest.approx(0.4, abs=0.01)
    assert al.drift == pytest.approx(1.0, abs=0.001)
    assert len(al.pairs) == len(audio)


def test_combine_takes_lengths_from_the_video_and_loudness_from_the_audio():
    video = [VideoNote(60, 1.0, 1.3, (60, 215, 60)), VideoNote(64, 3.0, 3.4, (60, 215, 60))]
    audio = [
        NoteEvent(60, 1.02, 2.5, 75),  # matches the first bar: rings on under the pedal
        NoteEvent(66, 2.0, 3.5, 80),  # loud, not shown: added, its key press capped
        NoteEvent(65, 2.5, 3.0, 30),  # quiet and not shown: dropped
        NoteEvent(72, 1.03, 2.0, 60),  # an octave above a shown note at the same time: dropped
        NoteEvent(60, 1.45, 2.5, 60),  # the shown key heard again just after its release: dropped
    ]
    c = combine(video, audio, Alignment(0, 0.0, 1.0, [(0, 0)]))
    got = {(n.pitch, n.onset): n for n in c.notes}
    assert set(got) == {(60, 1.02), (64, 3.0), (66, 2.0)}
    assert got[60, 1.02].press == pytest.approx(1.32) and got[60, 1.02].velocity == 75  # the key lifts as the video shows
    assert got[60, 1.02].offset == pytest.approx(2.5), "and it sounds as long as the audio heard it"
    assert got[64, 3.0].velocity == 75  # unmatched video note: typical loudness
    assert got[64, 3.0].offset == pytest.approx(3.4) == got[64, 3.0].press, "not heard: sounds as long as it is held"
    assert got[66, 2.0].press - 2.0 == pytest.approx(0.35)  # median key press
    assert got[66, 2.0].offset == pytest.approx(3.5)
    assert c.audio_only == 1
    heard = {(n.pitch, n.onset): n.offset for n in c.heard}
    assert heard == {(60, 1.02): 2.5, (64, 3.0): 3.4, (66, 2.0): 3.5}


SONG = [  # (onset, offset, pitch, hand)
    (1.0, 1.5, 72, "R"), (1.0, 1.5, 74, "R"), (1.0, 1.5, 76, "R"),  # neighbouring white keys
    (2.0, 2.4, 78, "R"),  # a black key alone
    (3.0, 3.5, 72, "R"), (3.0, 3.5, 73, "R"),  # white and black neighbours together
    (4.0, 4.3, 67, "R"), (4.45, 4.8, 67, "R"),  # the same key twice
    (5.0, 5.2, 79, "R"), (5.2, 5.4, 81, "R"), (5.4, 5.6, 83, "R"), (5.6, 6.6, 84, "R"), (6.0, 6.5, 70, "R"),
    (1.0, 3.0, 48, "L"), (1.5, 1.9, 52, "L"), (2.0, 2.5, 55, "L"), (3.5, 4.0, 46, "L"), (4.0, 4.5, 43, "L"),
    (4.5, 5.0, 45, "L"), (5.0, 6.0, 41, "L"), (5.0, 6.0, 53, "L"), (6.0, 6.8, 49, "L"), (6.0, 6.8, 36, "L"),
]


def test_reads_back_a_rendered_falling_notes_video(tmp_path):
    notes = [NoteEvent(p, a, b, 80, h) for a, b, p, h in SONG]
    duration = 7.5
    r = FrameRenderer(Score(source="x.wav", duration=duration, notes=notes), RenderOptions(width=W, height=H, fps=FPS))
    path = tmp_path / "bars.mp4"
    enc = subprocess.Popen([ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-crf", "18", str(path)], stdin=subprocess.PIPE)
    for k in range(int(duration * FPS)):
        enc.stdin.write(r.draw(k / FPS).tobytes())
    enc.stdin.close()
    assert enc.wait() == 0

    kb = find_keyboard(np.median(np.stack(sample_frames(path, n=15)), axis=0).astype(np.uint8))
    reading = read_bars(path, kb, progress=False)
    assert reading.speed == pytest.approx(r.pps, rel=0.03)
    got = sorted(reading.notes, key=lambda n: (n.pitch, n.start))
    want = sorted(notes, key=lambda n: (n.pitch, n.onset))
    assert [n.pitch for n in got] == [n.pitch for n in want]
    for g, w in zip(got, want):
        assert g.start == pytest.approx(w.onset, abs=0.06)
        assert g.end - g.start == pytest.approx(w.duration, abs=0.07)
    hands = dict(zip(((n.pitch, n.start) for n in got), hands_from_colours(got)))
    assert [hands[g.pitch, g.start] for g in got] == [w.hand for w in want]


def test_notes_from_video_cannot_be_split_yet(tmp_path):
    src = tmp_path / "song.mp4"
    src.write_bytes(b"x")
    with pytest.raises(SystemExit):
        main([str(src), "--notes-from-video", "--split"])


class _Trials:
    """Stands in for read_bars: rows low on the screen sit in an effect (sparks) and give mostly false bars; rows
    higher up give the real ones. Honours `window` the way the real one does (times relative to its start)."""

    def __init__(self, audio, real_from=0.45):
        self.audio, self.real_from, self.calls = audio, real_from, []
        self.rng = np.random.default_rng(3)

    def __call__(self, path, keyboard, progress=True, read_fraction=0.23, speed_fraction=0.5, window=None):
        from pianoviz.vision import VideoReading

        self.calls.append((read_fraction, window))
        if read_fraction >= self.real_from:
            notes = [VideoNote(n.pitch, n.onset - 0.3, n.onset - 0.1, (60, 215, 60)) for n in self.audio]
        else:  # a few real bars, lost among sparks: short, at random places
            notes = [VideoNote(n.pitch, n.onset - 0.3, n.onset - 0.1, (60, 215, 60)) for n in self.audio[::8]]
            notes += [VideoNote(int(self.rng.integers(40, 90)), float(t), float(t) + 0.05, (60, 215, 60))
                      for t in self.rng.uniform(0, max(n.onset for n in self.audio), 4 * len(self.audio))]
        if window:
            lo, hi = window[0], window[0] + window[1]
            notes = [VideoNote(n.pitch, n.start - lo, n.end - lo, n.rgb) for n in notes if lo <= n.start < hi]
        return VideoReading(notes, 30.0, 100.0, None)


@pytest.mark.parametrize("seconds, windowed", [(30, False), (260, True)])
def test_rows_move_up_when_the_audio_does_not_confirm_the_bars(monkeypatch, seconds, windowed):
    from types import SimpleNamespace

    from pianoviz import vision

    audio = _audio_notes(int(seconds / 0.375))
    trials = _Trials(audio)
    monkeypatch.setattr(vision, "read_bars", trials)
    reading, rows = vision.read_bars_adaptive(Path("x.mp4"), SimpleNamespace(), audio, progress=False)
    assert rows == (0.45, 0.75), "the first higher rows already give bars the audio confirms"
    assert vision.agreement(reading.notes, audio) > 0.9
    assert trials.calls[0] == (0.23, None) and trials.calls[-1][0] == 0.45
    assert any(w for _, w in trials.calls) == windowed, "long videos are tried on a stretch, short ones whole"


def test_rows_stay_where_they_are_when_the_audio_confirms_the_bars(monkeypatch):
    from types import SimpleNamespace

    from pianoviz import vision

    audio = _audio_notes(60)
    trials = _Trials(audio, real_from=0.0)
    monkeypatch.setattr(vision, "read_bars", trials)
    _, rows = vision.read_bars_adaptive(Path("x.mp4"), SimpleNamespace(), audio, progress=False)
    assert rows == (0.23, 0.5) and len(trials.calls) == 1, "no trials, no extra reading"
