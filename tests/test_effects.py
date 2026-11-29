"""The video's optional looks: glow, key press, sparks, rounded gradient bars, loudness colour."""

import json
from pathlib import Path

import numpy as np
import pytest

from pianoviz import cli
from pianoviz.model import NoteEvent, Score
from pianoviz.render import examples
from pianoviz.render.effects import (
    EFFECTS, PRESS_SHADE, SPARK_LIFE, add_glow, bar_mask, draw_bar, draw_sparks, loudness_colour, loudness_scale,
    make_sparks, parse_effects,
)
from pianoviz.render.video import HAND_COLORS, WHITE_KEY_SHADE, FrameRenderer, RenderOptions


def _score(*notes, duration=4.0) -> Score:
    return Score(source="x.wav", duration=duration, notes=list(notes))


def _frames(score, t, size=(640, 360), **kw):
    """The frame at t without and with the given effects (as copies), and the renderer of the latter."""
    plain = FrameRenderer(score, RenderOptions(width=size[0], height=size[1])).draw(t).copy()
    r = FrameRenderer(score, RenderOptions(width=size[0], height=size[1], effects=frozenset(kw.get("effects", ()))))
    return plain, r.draw(t).copy(), r


def _changed(a, b):
    ys, xs = np.nonzero((a != b).any(axis=2))
    return ys, xs


# ------------------------------------------------------------------ helpers

def test_parse_effects():
    assert parse_effects("") == parse_effects(None) == frozenset()
    assert parse_effects("glow, Sparks") == {"glow", "sparks"}
    assert parse_effects("glow sparks,press") == {"glow", "sparks", "press"}
    assert parse_effects("all") == set(EFFECTS)
    with pytest.raises(ValueError, match="unknown effect sparkle.*glow"):
        parse_effects("glow,sparkle")


def test_loudness_is_relative_to_the_song_and_dims_soft_notes():
    k = loudness_scale(np.array([40.0, 60.0, 70.0, 80.0, 100.0]))
    assert list(np.argsort(k)) == [0, 1, 2, 3, 4] and k.min() == 0.0 and k.max() == 1.0
    flat = loudness_scale(np.full(50, 64.0))  # no dynamics: nothing blown up
    assert np.allclose(flat, 0.5)
    assert len(loudness_scale(np.zeros(0))) == 0
    base = HAND_COLORS["R"][0]
    soft, mid, loud = (loudness_colour(base, k) for k in (0.0, 0.6, 1.0))
    assert soft == tuple(round(c * 0.62) for c in base), "the softest at 62 % brightness"
    assert sum(soft) < sum(mid) < sum(base) < sum(loud)
    assert all(l >= b for l, b in zip(loud, base)), "the loudest are lifted toward white"


def test_bar_mask_rounds_corners_but_not_the_middle():
    m = bar_mask(40, 20, 5)
    assert m[0, 0] == 0 and m[0, -1] == 0 and m[-1, 0] == 0 and m[-1, -1] == 0
    assert m[20, 10] == 1 and m[0, 10] == 1 and m[20, 0] == 1
    top_only = bar_mask(40, 20, 5, top=True, bottom=False)
    assert top_only[0, 0] == 0 and top_only[-1, 0] == 1
    tiny = bar_mask(3, 20, 8)  # shorter than the radius: never a negative or overlapping corner
    assert tiny.shape == (3, 20) and tiny[1, 10] == 1


def test_draw_bar_runs_from_the_top_colour_to_the_bottom_colour_with_soft_corners():
    frame = np.zeros((60, 40, 3), np.uint8)
    draw_bar(frame, 10, 10, 30, 50, (100, 0, 0), (200, 0, 0), 6)
    assert tuple(frame[10, 10]) == (0, 0, 0), "the corner is cut away"
    top, bottom = frame[12, 20, 0], frame[47, 20, 0]
    assert 100 <= top < 110 and 190 < bottom <= 200 and top < frame[30, 20, 0] < bottom
    draw_bar(frame, -5, -5, 3, 3, (255, 255, 255), (255, 255, 255), 2)  # partly off the frame: fine
    draw_bar(frame, 100, 100, 120, 120, (255, 255, 255), (255, 255, 255), 2)  # wholly off it: fine
    assert tuple(frame[0, 0]) == (255, 255, 255)


def test_add_glow_lights_above_the_line_near_the_key_only():
    frame = np.zeros((100, 200, 3), np.uint8)
    add_glow(frame, 80, 100, 90, 40, 10, (255, 0, 0), 1.0)
    assert frame[89, 90, 0] > 240, "full strength at the line, over the key"
    assert 0 < frame[70, 90, 0] < frame[89, 90, 0] and frame[40, 90, 0] == 0, "fading upward, gone above its height"
    assert 0 < frame[89, 75, 0] < frame[89, 90, 0] and frame[89, 60, 0] == 0, "a margin either side, then nothing"
    assert not frame[90:].any(), "nothing at or below the line"
    assert not frame[:, :, 1:].any(), "only the glow's colour"
    before = frame.copy()
    add_glow(frame, 80, 100, 90, 40, 10, (255, 0, 0), 0.0)
    assert np.array_equal(frame, before)


def test_sparks_are_fixed_by_the_note_and_die_out():
    rand = make_sparks(3)
    assert rand.shape[0] == 3 and np.array_equal(rand, make_sparks(3))

    def burst(age, loud=1.0):
        frame = np.zeros((300, 300, 3), np.uint8)
        draw_sparks(frame, rand[1], 150, 250, age, (255, 255, 255), loud, 1.0, 270)
        return frame

    assert burst(0.2).any() and np.array_equal(burst(0.2), burst(0.2))
    assert not burst(SPARK_LIFE + 0.01).any()
    assert not burst(0.2)[270:].any(), "nothing below the floor"
    assert (burst(0.2, 1.0) > 0).sum() > (burst(0.2, 0.0) > 0).sum(), "louder: more sparks"


# ------------------------------------------------------------------ in the renderer

def test_no_effects_is_the_plain_frame():
    score = _score(NoteEvent(60, 1.0, 3.0, 80, "R"))
    plain, same, _ = _frames(score, 1.5, effects=())
    assert np.array_equal(plain, same)


def test_glow_adds_light_above_the_line_next_to_the_sounding_key():
    score = _score(NoteEvent(60, 1.0, 3.0, 80, "R"), NoteEvent(72, 3.5, 3.9, 80, "R"))
    plain, glow, r = _frames(score, 1.2, effects=("glow",))
    ys, xs = _changed(plain, glow)
    x0, x1 = r.layout.span(60)
    assert len(ys) and ys.max() < r.kb_top - 4, "above the red hit line; the line and the keys are untouched"
    assert xs.min() >= x0 - 20 and xs.max() <= x1 + 20, "around the sounding key (C4) and nowhere else"
    assert (glow[ys, xs].astype(int) >= plain[ys, xs]).all(), "it only adds light"
    _, later, _ = _frames(score, 2.9, effects=("glow",))
    assert (later[:r.kb_top - 4].astype(int).sum() - _frames(score, 2.9)[0][:r.kb_top - 4].astype(int).sum()) \
        < (glow[:r.kb_top - 4].astype(int).sum() - plain[:r.kb_top - 4].astype(int).sum()), "brightest as it starts"


def test_press_sinks_held_keys_and_shortens_held_black_keys():
    score = _score(NoteEvent(60, 0.5, 3.0, 80, "R"), NoteEvent(61, 0.5, 3.0, 80, "L"))
    plain, press, r = _frames(score, 1.0, effects=("press",))
    x0, x1 = r.layout.span(60)
    mid = (x0 + x1) // 2
    assert tuple(plain[r.kb_top + 1, mid]) == HAND_COLORS["R"][0]
    assert tuple(press[r.kb_top + 1, mid]) == PRESS_SHADE, "the key's top edge sinks, leaving a shadow"
    low = r.kb_top + r.black_h + 3
    assert tuple(press[low, mid]) == tuple(plain[low, mid]) == HAND_COLORS["R"][0], "the rest of the key is as before"
    bx0, bx1 = r.layout.span(61)
    assert tuple(press[r.kb_top + 1, (bx0 + bx1) // 2]) == WHITE_KEY_SHADE, "a held black key drops away"
    assert not np.array_equal(plain[r.kb_top + 1], press[r.kb_top + 1])
    assert np.array_equal(plain[:r.kb_top], press[:r.kb_top]), "nothing above the keyboard changes"


def test_sparks_burst_above_the_keys_after_the_note_starts_then_are_gone():
    score = _score(NoteEvent(60, 1.0, 3.5, 80, "R"))
    plain, sparks, r = _frames(score, 1.2, effects=("sparks",))
    ys, xs = _changed(plain, sparks)
    assert len(ys) > 5 and ys.max() < r.kb_top - 2 and ys.min() < r.kb_top - 12, "sparks above the hit line"
    _, again, _ = _frames(score, 1.2, effects=("sparks",))
    assert np.array_equal(sparks, again), "the same frame every time"
    plain2, late, _ = _frames(score, 1.0 + SPARK_LIFE + 0.1, effects=("sparks",))
    assert np.array_equal(plain2, late), "the sparks have faded out"
    plain3, before, _ = _frames(score, 0.5, effects=("sparks",))
    assert np.array_equal(plain3, before), "none before the note"


def test_rounded_bars_have_soft_corners_and_a_gradient():
    score = _score(NoteEvent(60, 1.0, 1.8, 80, "R"))
    size = (1280, 720)
    plain, rounded, r = _frames(score, 0.0, size=size, effects=("rounded",))
    x0, x1 = r.note_x[0]
    y_bot = r._y(1.0, 0.0) - 1  # the bar's lowest row
    y_top = r._y(1.8, 0.0)
    assert tuple(plain[y_bot, x0]) != tuple(r.bg[y_bot, x0])
    assert tuple(rounded[y_bot, x0]) == tuple(r.bg[y_bot, x0]), "the corner is cut away"
    assert tuple(rounded[y_top, x0]) == tuple(r.bg[y_top, x0])
    mid = (x0 + x1) // 2
    assert rounded[y_bot - 3, mid].astype(int).sum() > rounded[y_top + 3, mid].astype(int).sum(), "lighter at the bottom"


def test_a_bar_cut_off_by_the_header_keeps_square_top_corners():
    score = _score(NoteEvent(60, 1.0, 9.0, 80, "R"), duration=10.0)
    plain, rounded, r = _frames(score, 0.0, size=(1280, 720), effects=("rounded",))
    x0, _ = r.note_x[0]
    assert tuple(rounded[r.area_top, x0 + 2]) != tuple(r.bg[r.area_top, x0 + 2]), "it carries on above: no corner"


def test_loudness_colours_the_bars_and_the_keys_by_velocity():
    score = _score(NoteEvent(48, 0.5, 3.0, 30, "L"), NoteEvent(60, 0.5, 3.0, 64, "R"), NoteEvent(72, 0.5, 3.0, 120, "R"))
    plain, loud, r = _frames(score, 1.0, effects=("loudness",))
    soft_c, mid_c, loud_c = (np.array(r.note_color[i]) for i in range(3))
    assert soft_c.sum() < mid_c.sum() < loud_c.sum()
    y = r.kb_top + r.black_h + 3
    x_soft, x_loud = (sum(r.layout.span(p)) // 2 for p in (48, 72))
    assert tuple(loud[y, x_soft]) == tuple(soft_c) != tuple(plain[y, x_soft])
    assert tuple(loud[y, x_loud]) == tuple(loud_c)


def test_all_effects_draw_the_same_frames_from_a_windowed_lookup_as_from_a_full_scan():
    data = json.loads((Path(__file__).parent / "data" / "test_song_transcribed.json").read_text())
    from pianoviz.model import PedalEvent

    score = Score(source="x.wav", duration=data["duration"], beats=data["beats"],
                  notes=[NoteEvent(**n) for n in data["notes"]], pedals=[PedalEvent(**p) for p in data["pedals"]])

    class FullScan(FrameRenderer):
        def _sounding_from(self, t0, t1, t):
            return np.flatnonzero((self.on < t1) & (self.off > t))

    opts = RenderOptions(width=640, height=360, effects=frozenset(EFFECTS))
    fast, slow = FrameRenderer(score, opts), FullScan(score, opts)
    for t in (0.0, 1.2, 3.75, 9.0, 17.9, 30.0):
        assert np.array_equal(fast.draw(t).copy(), slow.draw(t).copy()), f"frame at {t}s differs"
    plain = FrameRenderer(score, RenderOptions(width=640, height=360))
    assert not np.array_equal(plain.draw(3.75).copy(), fast.draw(3.75).copy()), "and they do change the picture"


# ------------------------------------------------------------------ examples and the command line

def test_busiest_window_finds_the_dense_part():
    sparse = [NoteEvent(60, t, t + 0.3, 80, "R") for t in range(0, 60, 5)]
    dense = [NoteEvent(60 + i % 7, 30 + i * 0.25, 30.2 + i * 0.25, 80, "R") for i in range(40)]  # 30 s to 40 s
    score = _score(*sparse, *dense, duration=60.0)
    assert 29 <= examples.busiest_window(score, 10.0) <= 31
    assert examples.busiest_window(_score(duration=60.0), 10.0) == 0.0
    assert examples.busiest_window(_score(*sparse, duration=8.0), 10.0) == 0.0, "a clip longer than the song"


def test_write_examples_renders_every_look_and_a_page(tmp_path):
    score = _score(NoteEvent(60, 0.0, 0.8, 80, "R"), NoteEvent(48, 0.2, 0.9, 60, "L"), duration=1.0)
    page = examples.write_examples(score, tmp_path / "ex", start=0.0, seconds=0.5, height=90, fps=10)
    assert page == tmp_path / "ex" / "examples.html"
    text = page.read_text(encoding="utf-8")
    for name, label, _, _ in examples.LOOKS:
        assert (tmp_path / "ex" / f"{name}.mp4").stat().st_size > 500, name
        assert f'src="{name}.mp4"' in text and label in text
    assert "0:00 to 0:00" in text and "Animation examples" in text


def test_cli_checks_effect_names_and_the_examples_input(tmp_path, monkeypatch, capsys):
    score_file = tmp_path / "song.score.json"
    _score(NoteEvent(60, 0.0, 1.0, 80, "R"), duration=30.0).save(score_file)
    with pytest.raises(SystemExit):
        cli.main([str(score_file), "--effects", "sparkle"])
    assert "unknown effect sparkle" in capsys.readouterr().err
    other = tmp_path / "song.mp3"
    other.write_bytes(b"x")
    with pytest.raises(SystemExit):
        cli.main([str(other), "--effect-examples"])
    assert "takes one song's" in capsys.readouterr().err

    seen = {}

    def fake_write(score, out_dir, start=None, seconds=10.0, **kw):
        seen.update(duration=score.duration, out=out_dir, start=start, seconds=seconds)
        return Path(out_dir) / "examples.html"

    monkeypatch.setattr(examples, "write_examples", fake_write)
    cli.main([str(score_file), "--effect-examples", "--start", "5", "--end", "12", "-o", str(tmp_path / "ex")])
    assert seen == {"duration": 30.0, "out": tmp_path / "ex", "start": 5.0, "seconds": 7.0}
    assert "Examples: file:///" in capsys.readouterr().out
    cli.main([str(score_file), "--effect-examples"])
    assert seen["start"] is None and seen["seconds"] == 10.0 and seen["out"] == Path("out") / "animation-examples"
