"""What the browser tests share: reading a player page's geometry, canvas pixels and sounds."""

from __future__ import annotations

import math
from types import SimpleNamespace

AM = {45, 57, 60, 64}
F = {41, 57, 60, 65}
RIGHT_BLUE = (86, 196, 248)


def pitch_of(frequency: float) -> int:
    return round(12 * math.log2(frequency / 440) + 69)


def load(page, url: str) -> SimpleNamespace:
    """Open the player and describe where its keyboard and header are on screen."""
    page.goto(url)
    page.wait_for("document.body.dataset.audio === 'ready' || document.body.classList.contains('live-page')", 15, "the page")
    width, height = page.eval("(() => { const r = document.getElementById('stage').getBoundingClientRect(); return [r.width, r.height]; })()")
    whites = [p for p in range(21, 109) if p % 12 not in (1, 3, 6, 8, 10)]
    kb_top = height - round(height * 0.17)
    page.frames()
    return SimpleNamespace(
        width=width, height=height, kb_top=kb_top, header_h=round(height * 0.11), whites=whites,
        key_x=lambda pitch: (whites.index(pitch) + 0.5) * width / len(whites),
        key_y=kb_top + (height - kb_top) * 0.85, low_y=height - 8)


def pixel(page, x: float, y: float) -> tuple[int, int, int]:
    return tuple(page.eval(
        "(() => { const d = window.devicePixelRatio || 1; const g = document.getElementById('stage').getContext('2d');"
        f" return [...g.getImageData(Math.round({x} * d), Math.round({y} * d), 1, 1).data].slice(0, 3); }})()"))


def tones(page) -> list[dict]:
    return page.eval("window.__oscs")


def pitches(page, since: int = 0) -> set[int]:
    return {pitch_of(o["f"]) for o in tones(page)[since:]}


def strikes(page) -> dict[float, set[int]]:
    """The notes sounded through the laptop, grouped by the song time they begin at (to 0.1 s)."""
    out: dict[float, set[int]] = {}
    for o in tones(page):
        out.setdefault(round(o["song"] + o["when"] - o["now"], 1), set()).add(pitch_of(o["f"]))
    return out


def click_checkbox(page, element: str) -> None:
    page.eval(f"document.getElementById('{element}').click()")


def sent(page) -> list[dict]:
    return page.eval("window.__sent")


def region(page, x0: float, y0: float, x1: float, y1: float) -> str:
    """The canvas pixels of a rectangle as one string, to compare one frame with another."""
    return page.eval(
        "(() => { const d = window.devicePixelRatio || 1; const g = document.getElementById('stage').getContext('2d');"
        f" return Array.from(g.getImageData(Math.round({x0} * d), Math.round({y0} * d), Math.round({x1 - x0} * d),"
        f" Math.round({y1 - y0} * d)).data).join(','); }})()")


def brightness(rgb) -> int:
    return sum(rgb)
