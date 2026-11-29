"""Falling-notes keyboard video: frames drawn with numpy, encoded by ffmpeg with the original audio.

Layout (top to bottom): header with current/next chord and song info, the falling-notes
area (notes hit the keyboard exactly at their onset), and an 88-key keyboard whose keys
light up in the hand's colour while held.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .. import progress as report
from ..audio import ffmpeg_exe
from ..chords import NO_CHORD
from ..instruments.piano import KeyboardLayout, is_black
from ..model import Score
from ..system import NO_WINDOW
from .effects import (
    BLACK, PRESS_SHADE, SPARK_LIFE, WHITE, add_glow, draw_bar, draw_sparks, loudness_colour, loudness_scale,
    make_sparks, mix,
)

RGB = tuple[int, int, int]

BG: RGB = (16, 18, 26)
HEADER_BG: RGB = (11, 12, 18)
RULE: RGB = (40, 44, 58)
OCTAVE_LINE: RGB = (30, 33, 45)
BEAT_LINE: RGB = (34, 37, 50)
DOWNBEAT_LINE: RGB = (58, 64, 84)
HIT_LINE: RGB = (214, 48, 72)
TEXT: RGB = (236, 238, 244)
TEXT_DIM: RGB = (134, 140, 160)
WHITE_KEY: RGB = (240, 240, 236)
WHITE_KEY_SHADE: RGB = (205, 205, 200)
KEY_GAP: RGB = (70, 70, 74)
BLACK_KEY: RGB = (22, 22, 26)
BLACK_KEY_EDGE: RGB = (64, 64, 70)
# (white-key colour, black-key colour) per hand
HAND_COLORS: dict[str | None, tuple[RGB, RGB]] = {
    "R": ((86, 196, 248), (24, 128, 200)),
    "L": ((255, 170, 60), (214, 112, 10)),
    None: ((150, 120, 255), (98, 68, 210)),
}


REPEAT_GAP = 0.08  # s: the least time a key is shown lifted between two strikes of it
MIN_SHOWN = 0.04  # s: a note is always drawn at least this long


def shown_ends(notes: list, released: bool = False) -> list[float]:
    """When each note's key is drawn as released. Audio hears a note ring until the next strike of the
    same key (and the pedal stretches it), so a repeated key can seem never to lift. Keep a visible gap
    before the next strike: REPEAT_GAP, or at most 40 % of the time between the strikes. The player's
    liftOf (web/player.js) does the same. `released`: from when the key lifts (`press`) rather than from
    when the note stops sounding (`offset`)."""
    next_onset: dict[int, float] = {}
    ends = [0.0] * len(notes)
    for i in sorted(range(len(notes)), key=lambda i: (notes[i].onset, notes[i].pitch), reverse=True):
        n = notes[i]
        end = n.released if released else n.offset
        nxt = next_onset.get(n.pitch, math.inf)
        if nxt < end + REPEAT_GAP:
            gap = min(REPEAT_GAP, 0.4 * (nxt - n.onset))
            ends[i] = max(min(end, nxt - gap), n.onset + MIN_SHOWN)
        else:
            ends[i] = end
        next_onset[n.pitch] = n.onset
    return ends


@dataclass
class RenderOptions:
    width: int = 1920
    height: int = 1080
    fps: int = 30
    lookahead: float = 2.5  # seconds of music visible above the keyboard
    lead_in: float = 2.0  # seconds of silence before the music so the first notes can fall
    tail: float = 2.0
    start: float | None = None  # music-time clip start (seconds)
    end: float | None = None
    hands: bool = True
    crf: int = 20
    preset: str = "veryfast"
    title: str | None = None
    effects: frozenset[str] = frozenset()  # optional looks, names from effects.EFFECTS
    ringing: bool = True  # show notes the pedal keeps sounding after the key lifts, faint


# ---------------------------------------------------------------- text sprites

def _font_file(bold: bool) -> str | None:
    try:
        import matplotlib

        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        path = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / name
        return str(path) if path.is_file() else None
    except ImportError:
        return None


@lru_cache(maxsize=None)
def _font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    path = _font_file(bold)
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)


@lru_cache(maxsize=4096)
def text_sprite(text: str, size: int, color: RGB, bold: bool = True) -> np.ndarray:
    """RGBA sprite of `text`; height is the font's line height so baselines line up."""
    font = _font(size, bold)
    ascent, descent = font.getmetrics()
    w = max(1, math.ceil(font.getlength(text)) + 2)
    img = Image.new("RGBA", (w, ascent + descent), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((1, 0), text, font=font, fill=(*color, 255))
    return np.asarray(img)


def blit(frame: np.ndarray, sprite: np.ndarray, x: int, y: int) -> None:
    h, w = sprite.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, frame.shape[1]), min(y + h, frame.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    src = sprite[y0 - y:y1 - y, x0 - x:x1 - x]
    alpha = src[..., 3:4].astype(np.float32) / 255.0
    dst = frame[y0:y1, x0:x1]
    dst[:] = (dst * (1.0 - alpha) + src[..., :3] * alpha).astype(np.uint8)


def fill(frame: np.ndarray, x0: int, y0: int, x1: int, y1: int, color: RGB) -> None:
    if x1 > x0 and y1 > y0:
        frame[max(y0, 0):y1, max(x0, 0):x1] = color


def fmt_time(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 60)}:{int(t % 60):02d}"


# ---------------------------------------------------------------- renderer

class FrameRenderer:
    def __init__(self, score: Score, opts: RenderOptions):
        self.score, self.opts = score, opts
        W, H = opts.width, opts.height
        self.W, self.H = W, H
        self.header_h = round(H * 0.11)
        self.kb_h = round(H * 0.17)
        self.kb_top = H - self.kb_h
        self.black_h = round(self.kb_h * 0.62)
        self.area_top = self.header_h
        self.pps = (self.kb_top - self.area_top) / opts.lookahead
        self.layout = KeyboardLayout(W)

        notes = [n for n in score.notes if self.layout.lowest <= n.pitch <= self.layout.highest]
        # sorted by onset so each frame finds its notes by binary search (hours-long scores)
        notes.sort(key=lambda n: n.onset)
        self.notes = notes
        self.on = np.array([n.onset for n in notes], dtype=float)
        self.off = np.array(shown_ends(notes, released=True), dtype=float)  # key lifted (as drawn: a repeated key lifts first)
        self.ring = np.maximum(self.off, np.array(shown_ends(notes), dtype=float))  # stops sounding (the pedal)
        self.ringing = opts.ringing and bool((self.ring > self.off + 1e-6).any())
        self.black = np.array([is_black(n.pitch) for n in notes], dtype=bool)
        self.max_len = float((self.ring - self.on).max()) if notes else 0.0
        self.fx = frozenset(opts.effects)
        self.scale = H / 1080  # sizes in effects are given for a 1080-pixel-high video
        self.loud = loudness_scale(np.array([n.velocity for n in notes], dtype=float))
        self.spark_rand = make_sparks(len(notes)) if "sparks" in self.fx else None
        self.note_x = []
        self.note_color = []
        for i, n in enumerate(notes):
            x0, x1 = self.layout.span(n.pitch)
            inset = 2 if is_black(n.pitch) else 3
            self.note_x.append((x0 + inset, x1 - inset))
            hand = n.hand if opts.hands else None
            color = HAND_COLORS[hand][1 if is_black(n.pitch) else 0]
            self.note_color.append(loudness_colour(color, self.loud[i]) if "loudness" in self.fx else color)

        self.beats = np.array(score.beats)
        self.downbeats = set(np.round(score.downbeats, 4))
        self.chords = [c for c in score.chords]
        self.chord_starts = np.array([c.start for c in self.chords])
        pedals = sorted(score.pedals, key=lambda p: p.onset)
        self.ped_on = np.array([p.onset for p in pedals], dtype=float)
        self.ped_off = np.array([p.offset for p in pedals], dtype=float)

        self.title = (opts.title or Path(score.source).stem)[:48]
        info = [score.key, f"{score.tempo:.0f} BPM" if score.tempo else None]
        self.info = "  ·  ".join(i for i in info if i)
        self.bg = self._background()
        self.frame = np.empty_like(self.bg)

    # -- static layers

    def _background(self) -> np.ndarray:
        W, H = self.W, self.H
        bg = np.empty((H, W, 3), dtype=np.uint8)
        bg[:] = BG
        bg[:self.header_h] = HEADER_BG
        bg[self.header_h - 1] = RULE
        for p in self.layout.white_keys():
            if p % 12 == 0:
                x = self.layout.span(p)[0]
                bg[self.area_top:self.kb_top, x] = OCTAVE_LINE
        kb = bg[self.kb_top:]
        kb[:] = WHITE_KEY
        kb[-round(self.kb_h * 0.06):] = WHITE_KEY_SHADE
        for p in self.layout.white_keys():
            x0, _ = self.layout.span(p)
            kb[:, x0:x0 + 2] = KEY_GAP
            if p % 12 == 0:
                label = text_sprite(f"C{p // 12 - 1}", max(10, round(self.H * 0.014)), TEXT_DIM, bold=False)
                kx0, kx1 = self.layout.span(p)
                blit(kb, label, (kx0 + kx1 - label.shape[1]) // 2, self.kb_h - label.shape[0] - round(self.kb_h * 0.08))
        for p in self.layout.black_keys():
            self._draw_black_key(kb, p, BLACK_KEY, BLACK_KEY_EDGE)
        bg[self.kb_top - 4:self.kb_top] = HIT_LINE
        return bg

    def _draw_black_key(self, kb: np.ndarray, pitch: int, body: RGB, edge: RGB) -> None:
        x0, x1 = self.layout.span(pitch)
        kb[:self.black_h, x0:x1] = edge
        kb[:self.black_h - 4, x0 + 2:x1 - 2] = body

    # -- per frame

    def draw(self, t: float) -> np.ndarray:
        f = self.frame
        np.copyto(f, self.bg)
        self._draw_beats(f, t)
        self._draw_notes(f, t)
        self._draw_keys(f, t)
        if "glow" in self.fx:
            self._draw_glow(f, t)
        if "sparks" in self.fx:
            self._draw_sparks(f, t)
        self._draw_chord_markers(f, t)
        self._draw_header(f, t)
        return f

    def _y(self, time: float, t: float) -> int:
        return round(self.kb_top - (time - t) * self.pps)

    def _draw_beats(self, f: np.ndarray, t: float) -> None:
        if not len(self.beats):
            return
        lo, hi = np.searchsorted(self.beats, [t, t + self.opts.lookahead])
        for b in self.beats[lo:hi]:
            y = self._y(b, t)
            if self.area_top <= y < self.kb_top - 4:
                if round(b, 4) in self.downbeats:
                    f[y:y + 2, :] = DOWNBEAT_LINE
                else:
                    f[y, :] = BEAT_LINE

    def _sounding_from(self, t0: float, t1: float, t: float) -> np.ndarray:
        """Indices of notes starting in [t0, t1) that still sound at t (binary search on onsets)."""
        lo, hi = np.searchsorted(self.on, [t0 - self.max_len, t1])
        idx = np.arange(lo, hi)
        return idx[self.off[idx] > t]

    def _ringing_from(self, t0: float, t1: float, t: float) -> np.ndarray:
        """Like _sounding_from, for notes still ringing at t (key up or down)."""
        lo, hi = np.searchsorted(self.on, [t0 - self.max_len, t1])
        idx = np.arange(lo, hi)
        return idx[self.ring[idx] > t]

    def _draw_notes(self, f: np.ndarray, t: float) -> None:
        if self.ringing:  # the pedal holds a note on after the key lifts: a faint, narrower tail
            for i in self._ringing_from(t, t + self.opts.lookahead, t):
                if self.ring[i] <= self.off[i]:
                    continue
                top = max(self.area_top, self._y(self.ring[i], t))
                bottom = min(self.kb_top - 4, self._y(self.off[i], t))
                if bottom > top and bottom > self.area_top:
                    x0, x1 = self.note_x[i]
                    fill(f, x0 + 2, top, x1 - 2, bottom, mix(self.note_color[i], BG, 0.7))
        idx = self._sounding_from(t, t + self.opts.lookahead, t)
        visible = np.concatenate([idx[~self.black[idx]], idx[self.black[idx]]])  # black-key bars on top
        for i in visible:
            y_top = max(self.area_top, self._y(self.off[i], t))
            y_bot = min(self.kb_top - 4, self._y(self.on[i], t))
            if y_bot - y_top < 3:
                y_top = y_bot - 3
            if y_bot <= self.area_top:
                continue
            x0, x1 = self.note_x[i]
            color = self.note_color[i]
            edge = tuple(c // 2 for c in color)
            if "rounded" in self.fx:
                # a bar cut off by the header or the keyboard keeps square ends there
                r = max(2, round(self.H * 0.006))
                cut_top, cut_bottom = self._y(self.off[i], t) < self.area_top, self._y(self.on[i], t) > self.kb_top - 4
                draw_bar(f, x0, y_top, x1, y_bot, edge, edge, r, not cut_top, not cut_bottom)
                draw_bar(f, x0 + 1, y_top + 1, x1 - 1, y_bot - 1, mix(color, BLACK, 0.12), mix(color, WHITE, 0.25),
                         max(r - 1, 1), not cut_top, not cut_bottom)
            else:
                fill(f, x0, y_top, x1, y_bot, edge)
                fill(f, x0 + 1, y_top + 1, x1 - 1, y_bot - 1, color)

    def _draw_keys(self, f: np.ndarray, t: float) -> None:
        pressed = self._sounding_from(t, np.nextafter(t, np.inf), t)  # started at or before t, key still down
        ringing = []
        if self.ringing:
            down = {self.notes[i].pitch for i in pressed}
            ringing = [i for i in self._ringing_from(t, np.nextafter(t, np.inf), t)
                       if self.off[i] <= t and self.notes[i].pitch not in down]
        if not len(pressed) and not ringing:
            return
        kb = f[self.kb_top:]
        for i in ringing:  # key up, the pedal keeps it sounding: a faint tint
            x0, x1 = self.layout.span(self.notes[i].pitch)
            if not self.black[i]:
                kb[:, x0 + 2:x1] = mix(self.note_color[i], WHITE_KEY, 0.6)
        base = self.bg[self.kb_top:]
        press = max(4, round(self.kb_h * 0.05)) if "press" in self.fx else 0  # how far a held key sinks
        whites = [i for i in pressed if not self.black[i]]
        blacks = [i for i in pressed if self.black[i]]
        for i in whites:
            x0, x1 = self.layout.span(self.notes[i].pitch)
            kb[:, x0 + 2:x1] = self.note_color[i]
            if press:  # the key sinks: a shadow where its top edge was, fading into the key's colour
                kb[:press, x0 + 2:x1] = PRESS_SHADE
                kb[press:2 * press, x0 + 2:x1] = mix(PRESS_SHADE, self.note_color[i], 0.5)
            # glow where the bar meets the keyboard
            f[self.kb_top - 4:self.kb_top, x0 + 2:x1] = self.note_color[i]
        if whites or any(not self.black[i] for i in ringing):
            # restore black keys painted over by lit white keys
            for p in self.layout.black_keys():
                bx0, bx1 = self.layout.span(p)
                kb[:self.black_h, bx0:bx1] = base[:self.black_h, bx0:bx1]
        for i in ringing:
            if self.black[i]:
                self._draw_black_key(kb, self.notes[i].pitch, mix(self.note_color[i], BLACK_KEY, 0.5), BLACK_KEY_EDGE)
        for i in blacks:
            self._draw_black_key(kb, self.notes[i].pitch, self.note_color[i], BLACK_KEY_EDGE)
            if press:  # the key sinks: its back end drops out of sight, showing the white keys behind
                bx0, bx1 = self.layout.span(self.notes[i].pitch)
                kb[:press, bx0:bx1] = WHITE_KEY_SHADE

    def _draw_glow(self, f: np.ndarray, t: float) -> None:
        """Light above the keyboard at each sounding key: a flash as the note starts, then a steady
        glow that dies away just before it ends."""
        height, margin = round(self.H * 0.12), max(4, round(self.W / 52 * 0.9))  # a bit under a white key either side
        for i in self._sounding_from(t, np.nextafter(t, np.inf), t):
            x0, x1 = self.layout.span(self.notes[i].pitch)
            strength = (0.35 + 0.85 * math.exp(-(t - self.on[i]) / 0.25)) * min(1.0, (self.off[i] - t) / 0.15)
            add_glow(f, x0, x1, self.kb_top - 4, height, margin, self.note_color[i], strength)

    def _draw_sparks(self, f: np.ndarray, t: float) -> None:
        """Each note throws sparks up from the keyboard as it starts; louder notes throw more."""
        lo, hi = np.searchsorted(self.on, [t - SPARK_LIFE, np.nextafter(t, np.inf)])
        for i in range(lo, hi):
            x0, x1 = self.layout.span(self.notes[i].pitch)
            colour = mix(self.note_color[i], WHITE, 0.7)
            draw_sparks(f, self.spark_rand[i], (x0 + x1) / 2, self.kb_top - 4, t - self.on[i], colour,
                        self.loud[i], self.scale, self.kb_top - 2)

    def _draw_chord_markers(self, f: np.ndarray, t: float) -> None:
        size = max(12, round(self.H * 0.026))
        lo, hi = np.searchsorted(self.chord_starts, [t, t + self.opts.lookahead], side="right")
        for c in self.chords[lo:hi]:
            if c.label == NO_CHORD:
                continue
            y = self._y(c.start, t)
            if not (self.area_top < y < self.kb_top - 4):
                continue
            f[y, :round(self.W * 0.02)] = TEXT_DIM
            sprite = text_sprite(c.label, size, TEXT)
            pad = 6
            y0 = y - sprite.shape[0] - 4
            if y0 < self.area_top:
                continue
            pill = f[y0:y0 + sprite.shape[0], 8:8 + sprite.shape[1] + 2 * pad]
            pill[:] = (pill * 0.35).astype(np.uint8)
            blit(f, sprite, 8 + pad, y0)

    def _current_chord(self, t: float) -> tuple[str | None, str | None]:
        if not self.chords:
            return None, None
        i = int(np.searchsorted(self.chord_starts, t, side="right")) - 1
        cur = self.chords[i].label if 0 <= i < len(self.chords) and t < self.chords[i].end else None
        nxt = next((c.label for c in self.chords[i + 1:] if c.label != NO_CHORD), None)
        return cur, nxt

    def _draw_header(self, f: np.ndarray, t: float) -> None:
        H, W, hh = self.H, self.W, self.header_h
        margin = round(W * 0.0125)
        cur, nxt = self._current_chord(t)
        big = text_sprite(cur if cur and cur != NO_CHORD else "–", round(H * 0.07), TEXT if cur and cur != NO_CHORD else TEXT_DIM)
        blit(f, big, margin, (hh - big.shape[0]) // 2)
        x = margin + max(big.shape[1], round(H * 0.26)) + round(W * 0.01)
        if nxt:
            lab = text_sprite("next", round(H * 0.018), TEXT_DIM, bold=False)
            nx = text_sprite(nxt, round(H * 0.038), TEXT_DIM)
            top = (hh - lab.shape[0] - nx.shape[0]) // 2
            blit(f, lab, x, top)
            blit(f, nx, x, top + lab.shape[0])

        k = int(np.searchsorted(self.ped_on, t, side="right")) - 1  # last pedal press at or before t
        pedal_down = k >= 0 and bool(self.ped_off[k] > t)
        ped = text_sprite("PEDAL", round(H * 0.02), HIT_LINE if pedal_down else RULE)
        blit(f, ped, round(W * 0.42), (hh - ped.shape[0]) // 2)

        title = text_sprite(self.title, round(H * 0.026), TEXT)
        line2 = "  ·  ".join(s for s in (self.info, f"{fmt_time(t)} / {fmt_time(self.score.duration)}") if s)
        info = text_sprite(line2, round(H * 0.021), TEXT_DIM, bold=False)
        top = (hh - title.shape[0] - info.shape[0]) // 2
        blit(f, title, W - margin - title.shape[1], top)
        blit(f, info, W - margin - info.shape[1], top + title.shape[0])


# ---------------------------------------------------------------- encoding

def render_video(score: Score, out_path: Path, opts: RenderOptions) -> None:
    """Encode the video. It is written under a temporary name and renamed when complete, so an
    interrupted run never leaves a half-written video that looks finished."""
    out_path = Path(out_path)
    partial = out_path.with_name(f"{out_path.stem}.partial{out_path.suffix}")
    renderer = FrameRenderer(score, opts)
    t_begin = (opts.start or 0.0) - opts.lead_in
    t_end = (opts.end if opts.end is not None else score.duration) + opts.tail
    n_frames = max(1, math.ceil((t_end - t_begin) * opts.fps))
    video_seconds = n_frames / opts.fps

    cmd = [
        ffmpeg_exe(), "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{opts.width}x{opts.height}",
        "-framerate", str(opts.fps), "-i", "-",
    ]
    audio = Path(score.source)
    if audio.is_file():
        if t_begin < 0:
            cmd += ["-i", str(audio), "-af", f"adelay=delays={round(-t_begin * 1000)}:all=1"]
        else:
            cmd += ["-ss", f"{t_begin:.3f}", "-i", str(audio)]
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k"]
    else:
        print(f"warning: audio {audio} not found, rendering without sound", file=sys.stderr)
    cmd += [
        "-c:v", "libx264", "-preset", opts.preset, "-crf", str(opts.crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-t", f"{video_seconds:.3f}", str(partial),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    try:
        for i in range(n_frames):
            frame = renderer.draw(t_begin + i / opts.fps)
            proc.stdin.write(frame.tobytes())
            if i % (opts.fps * 5) == 0:
                print(f"\r  rendering video: {i / n_frames:5.1%}", end="", file=sys.stderr, flush=True)
                report.stage("video", i / n_frames)
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg failed:\n{err}")
    os.replace(partial, out_path)
    print("\r  rendering video: 100.0%", file=sys.stderr)
