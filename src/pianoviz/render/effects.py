"""Optional looks for the keyboard video: glow, key press, sparks, rounded gradient bars, loudness colour.

Each is a name in EFFECTS; FrameRenderer (video.py) draws it when the name is in RenderOptions.effects.
Everything here is a pure function of the frame time and fixed random numbers, so any frame can be
drawn on its own, as the renderer's tests and long-score lookups need.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

RGB = tuple[int, int, int]

EFFECTS = {
    "glow": "light blooms above the keys while their notes sound",
    "press": "keys sink when they are held",
    "sparks": "sparks fly up from the keys at each note",
    "rounded": "rounded note bars with a gradient",
    "loudness": "louder notes are brighter, softer ones dimmer",
}

BLACK: RGB = (0, 0, 0)
WHITE: RGB = (255, 255, 255)
PRESS_SHADE: RGB = (52, 52, 58)  # the dark line above a held white key
SPARKS = 14  # at most, per note
SPARK_LIFE = 0.9  # s: the longest a spark lives


def parse_effects(text: str | None) -> frozenset[str]:
    """'glow,sparks' or 'all' -> the effect names. Anything unknown is an error naming the valid ones."""
    names = [n for n in (text or "").lower().replace(",", " ").split() if n]
    if "all" in names:
        return frozenset(EFFECTS)
    unknown = [n for n in names if n not in EFFECTS]
    if unknown:
        raise ValueError(f"unknown effect {', '.join(unknown)}: choose from {', '.join(EFFECTS)}, or all")
    return frozenset(names)


def mix(a: RGB, b: RGB, k: float) -> RGB:
    """a, moving toward b by the fraction k."""
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


# ------------------------------------------------------------------ loudness

def loudness_scale(velocities: np.ndarray) -> np.ndarray:
    """Each note's loudness 0..1 against its own song: the 5th percentile is 0, the 95th is 1.
    A song with almost no dynamics gets a narrow middle band rather than blown-up noise."""
    if not len(velocities):
        return np.zeros(0)
    lo, hi = np.percentile(velocities, [5, 95])
    if hi - lo < 10:
        lo, hi = (lo + hi) / 2 - 5, (lo + hi) / 2 + 5
    return np.clip((velocities - lo) / (hi - lo), 0.0, 1.0)


def loudness_colour(base: RGB, k: float) -> RGB:
    """base at 62 % brightness for the softest notes (k=0) up to full at k=1, and the loudest lifted toward white."""
    return mix(mix(BLACK, base, 0.62 + 0.38 * k), WHITE, 0.40 * max(0.0, (k - 0.6) / 0.4))


# ------------------------------------------------------------------ rounded gradient bars

@lru_cache(maxsize=64)
def _quarter(r: int) -> np.ndarray:
    """Coverage 0..1 of a quarter circle of radius r, in the r x r block of a bar's top-left corner."""
    i = np.arange(r) + 0.5
    d = np.hypot(r - i[None, :], r - i[:, None])  # from each pixel centre to the circle's centre (r, r)
    return np.clip(r - d + 0.5, 0.0, 1.0).astype(np.float32)


def bar_mask(h: int, w: int, radius: int, top: bool = True, bottom: bool = True) -> np.ndarray:
    """Coverage of an h x w bar with rounded corners (only the top or bottom pair if asked)."""
    r = min(radius, h // 2, w // 2)
    mask = np.ones((h, w), np.float32)
    if r >= 1:
        q = _quarter(r)
        if top:
            mask[:r, :r] = q
            mask[:r, w - r:] = q[:, ::-1]
        if bottom:
            mask[h - r:, :r] = q[::-1, :]
            mask[h - r:, w - r:] = q[::-1, ::-1]
    return mask


def draw_bar(frame: np.ndarray, x0: int, y0: int, x1: int, y1: int, top_colour: RGB, bottom_colour: RGB,
             radius: int, round_top: bool = True, round_bottom: bool = True) -> None:
    """A bar whose colour runs from top_colour to bottom_colour, corners rounded and smooth-edged."""
    h, w = y1 - y0, x1 - x0
    cy0, cy1 = max(y0, 0), min(y1, frame.shape[0])
    cx0, cx1 = max(x0, 0), min(x1, frame.shape[1])
    if h < 1 or w < 1 or cy1 <= cy0 or cx1 <= cx0:
        return
    mask = bar_mask(h, w, radius, round_top, round_bottom)[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0, None]
    ramp = ((np.arange(cy0, cy1) - y0 + 0.5) / h)[:, None, None]  # 0 at the top edge, 1 at the bottom
    colour = np.asarray(top_colour, np.float32) * (1 - ramp) + np.asarray(bottom_colour, np.float32) * ramp
    region = frame[cy0:cy1, cx0:cx1]
    region[:] = (region * (1 - mask) + colour * mask + 0.5).astype(np.uint8)


# ------------------------------------------------------------------ glow

def add_glow(frame: np.ndarray, x0: int, x1: int, y_line: int, height: int, margin: int, colour: RGB,
             strength: float) -> None:
    """Light in `colour` above y_line: full strength at the line, fading upward over `height` px, and
    spread `margin` px to either side of the key [x0, x1). It adds to what is there."""
    ya, xa, xb = max(y_line - height, 0), max(x0 - margin, 0), min(x1 + margin, frame.shape[1])
    if y_line <= ya or xb <= xa or strength <= 0:
        return
    rows = (np.arange(ya, y_line) - (y_line - height) + 1) / height  # 1/height at the top, 1 at the line
    xs = np.arange(xa, xb) + 0.5
    away = np.maximum(np.maximum(x0 - xs, xs - x1), 0.0)  # px outside the key
    across = np.clip(1.0 - away / max(margin, 1), 0.0, 1.0) ** 1.5
    alpha = (strength * rows[:, None] ** 1.6 * across[None, :]).astype(np.float32)
    region = frame[ya:y_line, xa:xb]
    region[:] = np.minimum(255.0, region + alpha[..., None] * np.asarray(colour, np.float32)).astype(np.uint8)


# ------------------------------------------------------------------ sparks

def make_sparks(count: int, seed: int = 7) -> np.ndarray:
    """The random numbers for every note's sparks, fixed up front so any frame can be drawn alone:
    (count, SPARKS, 4) of sideways speed, upward speed, life and size, each 0..1."""
    return np.random.default_rng(seed).random((count, SPARKS, 4), dtype=np.float32)


@lru_cache(maxsize=16)
def _dot(size: int) -> np.ndarray:
    """Soft round coverage 0..1 of a spark `size` px across."""
    c = (np.arange(size) + 0.5 - size / 2) / (size / 2)
    return np.clip(1.0 - np.hypot(c[None, :], c[:, None]), 0.0, 1.0).astype(np.float32) ** 0.6


def draw_sparks(frame: np.ndarray, rand: np.ndarray, cx: float, y0: float, age: float, colour: RGB,
                loud: float, scale: float, floor: int) -> None:
    """The sparks of one note `age` seconds after it began, bursting up from (cx, y0). `rand` is the
    note's row of make_sparks, `loud` (0..1) how many sparks there are, `scale` the video height / 1080,
    `floor` the row where sparks stop (the keyboard)."""
    count = 3 + round((SPARKS - 3) * loud)
    for row in rand[:count]:
        side, rise, life_r, size_r = (float(v) for v in row)
        life = 0.35 + (SPARK_LIFE - 0.35) * life_r
        if age >= life:
            continue
        x = cx + (side - 0.5) * 2 * 170 * scale * age
        y = y0 - (200 + 420 * rise) * scale * age + 0.5 * 900 * scale * age * age  # up, then gravity
        if y >= floor:
            continue
        size = max(3, round((3 + 4 * size_r) * scale))
        left, top = round(x - size / 2), round(y - size / 2)
        xa, ya, xb, yb = max(left, 0), max(top, 0), min(left + size, frame.shape[1]), min(top + size, floor)
        if xb <= xa or yb <= ya:
            continue
        alpha = (1 - age / life) ** 1.2 * _dot(size)[ya - top:yb - top, xa - left:xb - left, None]
        region = frame[ya:yb, xa:xb]
        region[:] = (region * (1 - alpha) + np.asarray(colour, np.float32) * alpha).astype(np.uint8)
