"""Read the notes of a falling-notes piano video (bars falling onto a keyboard) from its pixels.

Such videos are made from the pianist's own MIDI, so they show exact key presses: which key, when,
and for how long the key is held. Audio transcription instead hears how long a note *sounds*,
which the sustain pedal stretches. Reading the video gives the key-press lengths; the audio still
gives loudness and the pedal.

Steps: find the keyboard in a median frame (bars and hands move, keys don't); stream two thin rows
above the keys from every frame; a key lane is pressed while a coloured bar covers it; the lag
between the two rows gives the scroll speed; finally align to the audio transcription (time
shift, drift, octave) and combine.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from array import array
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from . import progress as report
from .audio import ffmpeg_exe, probe
from .instruments.piano import _BLACK_OFFSET, is_black
from .model import NoteEvent
from .system import NO_WINDOW

VISION_VERSION = 3
WHITE_PCS = (0, 2, 4, 5, 7, 9, 11)
# black key pitch class -> the white-key boundary (within its octave, C = 0) it sits on
_BLACK_BOUNDARY = {1: 1, 3: 2, 6: 4, 8: 5, 10: 6}
_BLACK_ORDER = (1, 3, 6, 8, 10)
MATCH_TOLERANCE = 0.08  # s, video and audio onsets of the same note


# ------------------------------------------------------------------------------------- video io

def probe_video(path: Path) -> tuple[int, int, float]:
    """(width, height, frames per second) of the first video stream."""
    info = subprocess.run([ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(path)],
                          capture_output=True, creationflags=NO_WINDOW).stderr.decode(errors="replace")
    m = re.search(r"Video: .*?(\d{2,5})x(\d{2,5}).*?([\d.]+) fps", info)
    if not m:
        raise ValueError(f"{path} has no video stream")
    w, h, fps = int(m.group(1)), int(m.group(2)), float(m.group(3))
    for exact in (24000 / 1001, 30000 / 1001, 60000 / 1001):  # NTSC rates are printed rounded
        if abs(fps - exact) < 0.01:
            fps = exact
    return w, h, fps


def sample_frames(path: Path, n: int = 40) -> list[np.ndarray]:
    """n RGB frames spread over the video."""
    w, h, _ = probe_video(path)
    duration = probe(path).duration
    frames = []
    for t in np.linspace(min(5.0, duration * 0.1), duration * 0.97, n):
        raw = subprocess.run([ffmpeg_exe(), "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True,
                             creationflags=NO_WINDOW).stdout
        if len(raw) == w * h * 3:
            frames.append(np.frombuffer(raw, np.uint8).reshape(h, w, 3))
    if not frames:
        raise RuntimeError(f"could not read frames from {path}")
    return frames


# ------------------------------------------------------------------------------------- keyboard

@dataclass
class Keyboard:
    """A keyboard found in a video frame."""

    top: int  # first row of the keys
    bottom: int  # last row of the keys
    centres: dict[int, float]  # MIDI pitch -> x of the middle of its lane
    white_width: float
    black_width: float

    @property
    def lowest(self) -> int:
        return min(self.centres)

    @property
    def highest(self) -> int:
        return max(self.centres)

    def shifted(self, semitones: int) -> Keyboard:
        """The same keyboard read an octave (or more) higher or lower."""
        return Keyboard(self.top, self.bottom, {p + semitones: x for p, x in self.centres.items()},
                        self.white_width, self.black_width)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) of each run of True."""
    edges = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist()))


def _two_clusters(values: np.ndarray) -> float:
    """Threshold between the low and high group of 1-D values (k-means with k=2)."""
    lo, hi = float(values.min()), float(values.max())
    for _ in range(20):
        cut = (lo + hi) / 2
        a, b = values[values <= cut], values[values > cut]
        if not len(a) or not len(b):
            break
        lo, hi = float(a.mean()), float(b.mean())
    return (lo + hi) / 2


def find_keyboard(frame: np.ndarray) -> Keyboard:
    """Locate the keys in a frame without moving bars or hands (e.g. a median of many frames)."""
    gray = frame.astype(float).mean(axis=2)
    rows = gray.mean(axis=1)
    bands = _runs(rows > 0.3 * rows.max())
    top, bottom = max(bands, key=lambda r: r[1] - r[0])
    height = bottom - top
    # horizontal extent, on a row through the white keys only (below the black keys)
    y_white = top + int(0.85 * height)
    white_row = gray[y_white - 1:y_white + 2].mean(axis=0)
    lit = np.flatnonzero(white_row > 0.5 * np.percentile(white_row, 90))
    x0, x1 = int(lit[0]), int(lit[-1]) + 1
    # black keys: wide dark runs on a row through their upper part
    y_black = top + int(0.35 * height)
    black_row = gray[y_black - 1:y_black + 2].mean(axis=0)
    dark = black_row < 0.5 * np.percentile(black_row[x0:x1], 90)
    dark[:x0] = dark[x1:] = False  # a black key at the very edge must not merge with the border
    runs = _runs(dark)
    widths = np.array([b - a for a, b in runs], dtype=float)
    if len(widths) < 5:
        raise ValueError("no keyboard found: fewer than 5 black keys")
    runs = [r for r, wd in zip(runs, widths) if wd >= max(3.0, 0.5 * np.percentile(widths, 90))]
    centres = np.array([(a + b - 1) / 2 for a, b in runs])
    black_width = float(np.median([b - a for a, b in runs]))
    if len(centres) < 5:
        raise ValueError("no keyboard found: fewer than 5 black keys")

    # which black key is which: the gaps (E-F, B-C) between groups of 2 and 3
    gaps = np.diff(centres)
    is_gap = gaps > _two_clusters(gaps)
    phase = max(range(5), key=lambda k: sum(
        (_BLACK_ORDER[(k + i) % 5] in (3, 10)) == bool(g) for i, g in enumerate(is_gap)))
    pcs, boundary, octave = [], [], 0
    for i in range(len(centres)):
        pc = _BLACK_ORDER[(phase + i) % 5]
        if i and pc == 1:
            octave += 1
        pcs.append(pc)
        boundary.append(octave * 7 + _BLACK_BOUNDARY[pc])

    # x = a + w * (boundary + offset): one straight line through all black keys
    u = np.array(boundary, dtype=float) + np.array([_BLACK_OFFSET[pc] for pc in pcs])
    fit = np.polyfit(u, centres, 1)
    if np.sqrt(np.mean((np.polyval(fit, u) - centres) ** 2)) > 0.08 * fit[0]:
        fit = np.polyfit(u, centres, 2)  # a lens bends the keyboard a little
    white_width = float(np.polyval(fit, 1.0) - np.polyval(fit, 0.0))
    # white keys left..right-1; a key cut by the frame edge counts if a quarter of it shows
    left = int(np.floor(_solve(fit, x0) + 0.25))
    right = int(np.ceil(_solve(fit, x1) - 0.25))

    # absolute octave: a full 88-key board starts at A0; otherwise middle C is about three white
    # keys left of the middle, as on 61- and 76-key boards. (The audio alignment can still move it.)
    if right - left == 52 and WHITE_PCS[left % 7] == 9:
        c_octave = -(left // 7)  # makes the leftmost white key A0 (MIDI 21)
    else:
        c_octave = round(4 - ((left + right) / 2 - 3) / 7)

    def white_pitch(j: int) -> int:
        return 12 * (c_octave + j // 7 + 1) + WHITE_PCS[j % 7]

    lanes: dict[int, float] = {}
    for j in range(left, right):
        lanes[white_pitch(j)] = float(np.polyval(fit, j + 0.5))
    measured = {b: float(x) for b, x in zip(boundary, centres)}
    for j in range(left, right - 1):  # every black key: measured, or from the line if hidden
        pc = (WHITE_PCS[j % 7] + 1) % 12
        if pc in _BLACK_BOUNDARY:
            b = j + 1
            x = measured.get(b, float(np.polyval(fit, b + _BLACK_OFFSET[pc])))
            lanes[white_pitch(j) + 1] = x
    return Keyboard(int(top), int(bottom), dict(sorted(lanes.items())), white_width, black_width)


def _solve(fit: np.ndarray, x: float) -> float:
    """u where the fitted line (or gentle curve) passes x."""
    roots = np.roots(np.poly1d(fit) - x)
    roots = roots[np.isreal(roots)].real
    guess = (x - fit[-1]) / fit[-2]
    return float(roots[np.argmin(np.abs(roots - guess))])


# ------------------------------------------------------------------------------------- bars

@dataclass
class VideoNote:
    pitch: int
    start: float  # s, when the bar reaches the keys
    end: float
    rgb: tuple[int, int, int]


@dataclass
class VideoReading:
    notes: list[VideoNote]
    fps: float
    speed: float  # px/s the bars fall
    keyboard: Keyboard
    lanes: BarLanes | None = None


def _bar_pixels(row: np.ndarray) -> np.ndarray:
    """Coloured (saturated, not dark) pixels: bars, not black background, white keys or grey lines."""
    mx = row.max(axis=-1).astype(int)
    mn = row.min(axis=-1).astype(int)
    return (mx > 80) & ((mx - mn) > 0.35 * np.maximum(mx, 1))


OUTLINE_MAX = 4  # px; a darker stripe at most this wide between two touching bars is their outline


def _pieces(strip: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) of each bar crossing a 2-row strip. Touching bars are split at the darker outline
    between them; a wider darker part is a bar of its own (e.g. a darker black-key bar)."""
    on = _bar_pixels(strip).all(axis=0)  # covered in both rows
    v = strip[0].max(axis=-1).astype(float)
    out = []
    for a, b in _runs(on):
        if b - a < 8:
            out.append((a, b))
            continue
        dark = v[a + 3:b - 3] < 0.8 * np.median(v[a:b])  # the run's own edges are always darker
        start = a
        for da, db in _runs(dark):
            if db - da <= OUTLINE_MAX:
                out.append((start, a + 3 + da))
            else:
                out += [(start, a + 3 + da), (a + 3 + da, a + 3 + db)]
            start = a + 3 + db
        out.append((start, b))
    return [(s, e) for s, e in out if e > s]


@dataclass
class BarLanes:
    """Where the video draws each key's bar. The bars are an overlay, so they can sit a few pixels
    off the filmed keys and be a little wider or narrower; this is fitted to the bars themselves."""

    pitches: np.ndarray  # sorted, left to right
    left: np.ndarray  # x where each key's bar starts...
    right: np.ndarray  # ...and ends
    scale: float  # bar x = scale * key x + offset
    offset: float

    @property
    def centre(self) -> np.ndarray:
        return (self.left + self.right) / 2


def fit_bar_lanes(pieces: np.ndarray, keyboard: Keyboard, width: int) -> BarLanes:
    """Fit bar positions and widths to the observed pieces ((n, 2) array of [start, end))."""
    pitches = np.array(sorted(keyboard.centres))
    lane = np.array([keyboard.centres[p] for p in pitches])
    black = np.array([is_black(p) for p in pitches])
    ww = keyboard.white_width
    if len(pieces):
        wid = (pieces[:, 1] - pieces[:, 0]).astype(float)
        pieces, wid = pieces[wid >= 0.35 * ww], wid[wid >= 0.35 * ww]
        step = max(1, len(pieces) // 50000)
        pieces, wid = pieces[::step], wid[::step]
    cen = (pieces[:, 0] + pieces[:, 1] - 1) / 2 if len(pieces) else np.zeros(0)

    def nearest(mapped: np.ndarray, c: np.ndarray = cen) -> tuple[np.ndarray, np.ndarray]:
        k = np.clip(np.searchsorted(mapped, c), 1, len(mapped) - 1)
        k -= (np.abs(c - mapped[k - 1]) < np.abs(c - mapped[k]))
        return k, np.abs(c - mapped[k])

    scale, offset = 1.0, 0.0
    if len(cen) >= 20:
        # coarse: the stretch (about the middle) and shift that put the most bar centres on some key's lane
        mid = float(np.median(lane))
        few = cen[::max(1, len(cen) // 5000)]
        on_lane = lambda s, d: int((nearest(lane + s * (lane - mid) + d, few)[1] < 0.15 * ww).sum())  # noqa: E731
        best = max(((s, d) for s in np.arange(-0.03, 0.031, 0.0025) for d in np.arange(-0.5 * ww, 0.5 * ww, 0.5)),
                   key=lambda sd: on_lane(*sd))
        scale, offset = 1.0 + best[0], best[1] - best[0] * mid
        for _ in range(3):  # fine: straight line through the bars that sit on a lane
            k, d = nearest(scale * lane + offset)
            ok = d < 0.25 * ww
            if ok.sum() < 20:
                break
            x = lane[k[ok]]
            if x.max() - x.min() > 8 * ww:
                scale, offset = (float(v) for v in np.polyfit(x, cen[ok], 1))
            else:  # too narrow a range to measure a scale
                scale, offset = 1.0, float(np.median(cen[ok] - x))
        k, d = nearest(scale * lane + offset)
        ok = d < 0.25 * ww
    else:
        k, ok = np.zeros(0, int), np.zeros(0, bool)
    on_white, on_black = ok & ~black[k], ok & black[k]
    white_w = float(np.median(wid[on_white])) if on_white.sum() >= 10 else 0.8 * ww
    black_w = float(np.median(wid[on_black])) if on_black.sum() >= 10 else white_w * keyboard.black_width / ww
    centre = scale * lane + offset
    half = np.where(black, black_w, white_w) / 2
    return BarLanes(pitches, np.clip(centre - half, 0, width), np.clip(centre + half, 0, width), scale, offset)


def _keys_in(pieces: list[tuple[int, int]], lanes: BarLanes) -> list[tuple[int, int]]:
    """(lane index, piece index) of every key whose bar the pieces show.

    A white key: its bar is mostly covered, or the piece lies within its bar (a bar partly hidden
    under a black-key bar, or a bar's rounded tip). A black key: only the part of a piece the white
    bars can't explain counts, so two touching white bars don't make the black key between them."""
    lo, hi, cen = lanes.left, lanes.right, lanes.centre
    size = hi - lo
    black = np.array([is_black(p) for p in lanes.pitches])
    found = []
    for j, (a, b) in enumerate(pieces):
        i0, i1 = np.searchsorted(cen, [a - 2 * size.max(), b + 2 * size.max()])
        idx = np.arange(i0, i1)
        ov = np.clip(np.minimum(hi[idx], b) - np.maximum(lo[idx], a), 0, None)
        whites = idx[~black[idx] & ((ov >= 0.6 * size[idx]) | ((ov >= 0.9 * (b - a)) & (ov >= 0.35 * size[idx])))]
        found += [(int(i), j) for i in whites]
        # what the white bars leave unexplained
        free = np.ones(b - a, bool)
        for i in whites:
            free[max(0, int(np.ceil(lo[i])) - a):max(0, int(hi[i]) - a)] = False
        for fa, fb in _runs(free):
            fa, fb = fa + a, fb + a
            blacks = idx[black[idx]]
            if not len(blacks):
                continue
            part = np.clip(np.minimum(hi[blacks], fb) - np.maximum(lo[blacks], fa), 0, None)
            whole = np.clip(np.minimum(hi[blacks], b) - np.maximum(lo[blacks], a), 0, None)
            best = int(np.argmax(part))
            if part[best] >= 0.3 * size[blacks[best]] and whole[best] >= 0.6 * size[blacks[best]]:
                found.append((int(blacks[best]), j))
    return found


def _lag(upper: np.ndarray, lower: np.ndarray, max_lag: int = 120) -> float | None:
    """Frames a bar takes from the upper row to the lower one: median over keys of the
    cross-correlation peak of their pressed series (with a sub-frame parabola fit)."""
    lags = []
    for k in range(upper.shape[1]):
        a, b = upper[:, k].astype(float), lower[:, k].astype(float)
        if a.sum() > 10 and b.sum() > 10:
            corr = np.array([np.dot(a[:len(a) - lag], b[lag:]) for lag in range(0, max_lag)])
            peak = int(np.argmax(corr))
            if 0 < peak < len(corr) - 1:
                den = corr[peak - 1] - 2 * corr[peak] + corr[peak + 1]
                lags.append(peak + (0.5 * (corr[peak - 1] - corr[peak + 1]) / den if den else 0.0))
    return float(np.median(lags)) if lags else None


SPEED_FRAMES = 30000  # frames used to measure the scroll speed (plenty; bounds memory for long videos)


READ_FRACTION = 0.23  # the reading row sits this far above the keys, as a fraction of the keyboard's height from the top
SPEED_FRACTION = 0.5  # and the upper row, for the scroll speed
MIN_AGREEMENT = 0.6  # of the bars read, the share the audio also hears; below it the rows may sit in an effect
ROW_TRIALS = ((0.45, 0.75), (0.35, 0.65), (0.55, 0.85))  # higher rows to try then: (reading, speed) fractions
TRIAL_SECONDS = 90.0  # how much of the video a trial reads


def read_bars(path: Path, keyboard: Keyboard, progress: bool = True, read_fraction: float = READ_FRACTION,
              speed_fraction: float = SPEED_FRACTION, window: tuple[float, float] | None = None) -> VideoReading:
    """Follow the bars through the video: a key is pressed while its bar crosses the reading row.
    `window`: only this (start, length) in seconds of the video, for trying other rows quickly."""
    w, h, fps = probe_video(path)
    top = keyboard.top
    y_read = top - max(10, round(read_fraction * top))
    y_speed = top - max(20, round(speed_fraction * top))
    y0 = y_speed - y_speed % 2
    band = (y_read + 2) - y0
    band += band % 2
    r_read = y_read - y0

    seek = ["-ss", f"{window[0]:.3f}", "-t", f"{window[1]:.3f}"] if window else []
    cmd = [ffmpeg_exe(), "-v", "error", *seek, "-i", str(path), "-vf", f"crop={w}:{band}:0:{y0}",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    size = w * band * 3
    expected_frames = (window[1] if window else probe(path).duration) * fps
    flat = array("i")  # per piece on the reading row: frame, start, end, r, g, b
    upper: list[list[tuple[int, int]]] = []  # pieces on the upper row, first SPEED_FRAMES frames
    frames = 0
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        img = np.frombuffer(buf, np.uint8).reshape(band, w, 3)
        strip = img[r_read:r_read + 2]
        for a, b in _pieces(strip):
            rgb = np.median(strip[0, a + 1:b - 1] if b - a > 2 else strip[0, a:b], axis=0)
            flat.extend((frames, a, b, int(rgb[0]), int(rgb[1]), int(rgb[2])))
        if frames < SPEED_FRAMES:
            upper.append(_pieces(img[0:2]))
        frames += 1
        if progress and frames % 2000 == 0:
            print(f"\r  reading video: {frames / fps / 60:.1f} min", end="", file=sys.stderr, flush=True)
        if frames % 500 == 0:
            report.stage("read-video", frames / max(1.0, expected_frames))
    proc.wait()
    if progress:
        print(file=sys.stderr)
    table = np.frombuffer(flat, dtype=np.int32).reshape(-1, 6) if len(flat) else np.zeros((0, 6), np.int32)
    lanes = fit_bar_lanes(table[:, 1:3], keyboard, w)

    # key presses, frame by frame; a note runs while its key stays pressed
    starts = np.searchsorted(table[:, 0], np.arange(frames + 1))
    n_keys = len(lanes.pitches)
    pressed_early = np.zeros((min(frames, SPEED_FRAMES), n_keys), bool)
    open_since: dict[int, int] = {}
    colours: dict[int, list[np.ndarray]] = {}
    notes = []

    def close(k: int, end: int) -> None:
        s = open_since.pop(k)
        rgb = tuple(int(c) for c in np.median(colours.pop(k), axis=0))
        notes.append((int(lanes.pitches[k]), s, end, rgb))

    for f in range(frames + 1):
        rows = table[starts[f]:starts[f + 1]] if f < frames else table[:0]
        now = {}
        for k, j in _keys_in([(int(r[1]), int(r[2])) for r in rows], lanes):
            now.setdefault(k, rows[j, 3:6])
        for k in [k for k in open_since if k not in now]:
            close(k, f)
        for k, rgb in now.items():
            open_since.setdefault(k, f)
            colours.setdefault(k, []).append(rgb)
        if f < len(pressed_early):
            pressed_early[f, list(now)] = True

    # scroll speed: how many frames a bar takes from the upper row to the reading row
    upper_pressed = np.zeros_like(pressed_early)
    for f, pieces in enumerate(upper):
        upper_pressed[f, [k for k, _ in _keys_in(pieces, lanes)]] = True
    lag = _lag(upper_pressed, pressed_early)
    if lag is None:
        raise RuntimeError("no falling bars found above the keyboard")
    speed = (y_read - y_speed) / (lag / fps)
    delay = (top - y_read) / speed  # from the reading row down to the keys

    out = [VideoNote(p, round(s / fps + delay, 4), round(e / fps + delay, 4), rgb) for p, s, e, rgb in notes]
    out.sort(key=lambda n: (n.start, n.pitch))
    return VideoReading(out, fps, speed, keyboard, lanes)


def agreement(video: list[VideoNote], audio: list[NoteEvent]) -> float:
    """The share of the video's bars that match a note of the audio (after the best time shift and octave)."""
    if not video or not audio:
        return 0.0
    return len(align(video, audio).pairs) / len(video)


def read_bars_adaptive(path: Path, keyboard: Keyboard, audio: list[NoteEvent], progress: bool = True
                       ) -> tuple[VideoReading, tuple[float, float]]:
    """read_bars at the usual rows; if the audio hardly confirms what it found, try rows higher up. Sparks,
    glow and the like around the keyboard make bars out of nothing at the usual height (a Matrix-style
    video read 2985 bars, 18 % confirmed, where 649 were real). Returns the reading and the rows used."""
    reading = read_bars(path, keyboard, progress)
    rows = (READ_FRACTION, SPEED_FRACTION)
    if agreement(reading.notes, audio) >= MIN_AGREEMENT or not audio:
        return reading, rows
    print("  the audio hardly confirms the bars read; trying rows higher above the keys...", file=sys.stderr)
    duration = max(n.offset for n in audio)
    length = min(TRIAL_SECONDS, duration)
    onsets = np.array(sorted(n.onset for n in audio))
    starts = np.arange(0.0, max(duration - length, 0.0) + 1e-9, 10.0)
    start = float(starts[int(np.argmax(np.searchsorted(onsets, starts + length) - np.searchsorted(onsets, starts)))])
    window = None if length >= duration - 1.0 else (start, length)
    heard = [NoteEvent(n.pitch, n.onset - start, n.offset - start, n.velocity) for n in audio
             if start - 5 <= n.onset <= start + length + 5] if window else audio
    best = (agreement(read_bars(path, keyboard, False, window=window).notes, heard) if window else agreement(reading.notes, audio),
            (READ_FRACTION, SPEED_FRACTION))
    for read, speed in ROW_TRIALS:
        trial = read_bars(path, keyboard, False, read, speed, window)
        score = agreement(trial.notes, heard)
        if score > best[0]:
            best = (score, (read, speed))
        if score >= MIN_AGREEMENT:
            break
    rows = best[1]
    if rows == (READ_FRACTION, SPEED_FRACTION):
        return reading, rows
    print(f"  reading again with the rows {rows[0]:.0%} and {rows[1]:.0%} of the way up ({best[0]:.0%} of the bars confirmed)",
          file=sys.stderr)
    return read_bars(path, keyboard, progress, *rows), rows


def hands_from_colours(notes: list[VideoNote]) -> list[str | None]:
    """'L'/'R' per note when the bars use two colours (one per hand), else None."""
    if len(notes) < 20:
        return [None] * len(notes)
    rgb = np.array([n.rgb for n in notes], dtype=float) / 255
    mx, mn = rgb.max(axis=1), rgb.min(axis=1)
    d = np.where(mx - mn == 0, 1, mx - mn)
    r, g, b = rgb.T
    hue = np.where(mx == r, (g - b) / d % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    # two hue groups at least 30 degrees apart, each with 10%+ of the notes
    angles = np.deg2rad(hue)
    best = None
    for split in np.arange(0, 180, 5):
        side = np.cos(angles - np.deg2rad(split)) >= 0
        if 0.1 < side.mean() < 0.9:
            a, b2 = hue[side], hue[~side]
            gap = abs(((np.median(a) - np.median(b2)) + 180) % 360 - 180)
            if best is None or gap > best[0]:
                best = (gap, side)
    if best is None or best[0] < 30:
        return [None] * len(notes)
    side = best[1]
    pitch = np.array([n.pitch for n in notes])
    left_side = pitch[side].mean() < pitch[~side].mean()
    return ["L" if s == left_side else "R" for s in side]


# ------------------------------------------------------------------------------------- with audio

def _by_pitch(items: list[tuple[int, float]]) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """pitch -> (sorted times, their indices in `items`)."""
    groups: dict[int, list[tuple[float, int]]] = {}
    for j, (p, t) in enumerate(items):
        groups.setdefault(p, []).append((t, j))
    return {p: (np.array([t for t, _ in g]), np.array([j for _, j in g])) for p, g in
            ((p, sorted(g)) for p, g in groups.items())}


def _match(video: list[tuple[int, float]], audio: list[tuple[int, float]], tol: float = MATCH_TOLERANCE
           ) -> list[tuple[int, int]]:
    """Pairs (video index, audio index) of the same pitch starting within tol, nearest first."""
    by_pitch = _by_pitch(audio)
    candidates = []
    for i, (p, t) in enumerate(video):
        if p not in by_pitch:
            continue
        times, idx = by_pitch[p]
        k = int(np.searchsorted(times, t))
        for kk in (k - 1, k):
            if 0 <= kk < len(times) and abs(times[kk] - t) <= tol:
                candidates.append((abs(times[kk] - t), i, int(idx[kk])))
    pairs, used_v, used_a = [], set(), set()
    for _, i, j in sorted(candidates):
        if i not in used_v and j not in used_a:
            used_v.add(i)
            used_a.add(j)
            pairs.append((i, j))
    return pairs


def _coarse_score(video: dict[int, np.ndarray], audio: dict[int, np.ndarray], shift: float, octave: int,
                  tol: float) -> int:
    """How many video onsets (shifted) have an audio onset of the same pitch within tol (fast, not 1:1)."""
    total = 0
    for p, v in video.items():
        a = audio.get(p + octave)
        if a is None:
            continue
        t = v + shift
        k = np.clip(np.searchsorted(a, t), 1, max(1, len(a) - 1))
        d = np.abs(a[np.minimum(k, len(a) - 1)] - t)
        if len(a) > 1:
            d = np.minimum(d, np.abs(a[k - 1] - t))
        total += int((d <= tol).sum())
    return total


@dataclass
class Alignment:
    octave: int  # semitones added to the video's pitches
    shift: float  # audio time = shift + drift * video time
    drift: float
    pairs: list[tuple[int, int]]


def align(video: list[VideoNote], audio: list[NoteEvent]) -> Alignment:
    """Find the octave, time shift and drift that make the video's notes meet the audio's."""
    a = [(n.pitch, n.onset) for n in audio]
    v_by = {p: t for p, (t, _) in _by_pitch([(n.pitch, n.start) for n in video]).items()}
    a_by = {p: t for p, (t, _) in _by_pitch(a).items()}
    best = None
    for octave in (0, -12, 12, -24, 24):
        for shift in np.arange(-3.0, 3.0, 0.01):
            score = _coarse_score(v_by, a_by, float(shift), octave, 0.05)
            if best is None or score > best[0]:
                best = (score, octave, float(shift))
    _, octave, shift = best
    drift = 1.0
    for _ in range(2):  # refine: straight-line fit through the matched onsets
        v = [(n.pitch + octave, shift + drift * n.start) for n in video]
        pairs = _match(v, a)
        if len(pairs) >= 10:
            tv = np.array([video[i].start for i, _ in pairs])
            ta = np.array([audio[j].onset for _, j in pairs])
            drift, shift = (float(x) for x in np.polyfit(tv, ta, 1))
    v = [(n.pitch + octave, shift + drift * n.start) for n in video]
    return Alignment(octave, shift, drift, _match(v, a))


AUDIO_ONLY_MIN_VELOCITY = 50  # a note heard but not shown is kept only if it's this loud


def _explained(a: NoteEvent, shown: list[NoteEvent]) -> bool:
    """Is a heard note just another view of a shown one: the same key still held or just released
    (a re-detection), or the same note an octave away starting together (octave error, overtone)?"""
    for n in shown:
        if n.pitch == a.pitch and n.onset - MATCH_TOLERANCE <= a.onset <= n.released + 0.25:
            return True
        if abs(n.pitch - a.pitch) in (12, 24) and abs(n.onset - a.onset) <= 0.1:
            return True
    return False


@dataclass
class Combined:
    notes: list[NoteEvent]  # the notes: `press` when the video shows the key lifted, `offset` when the audio stops hearing it
    heard: list[NoteEvent]  # the same notes without `press`: for beats and chords
    audio_only: int  # notes heard but not shown in the video


def combine(video: list[VideoNote], audio: list[NoteEvent], al: Alignment) -> Combined:
    """Notes from the video (pitch, key-press length, hand colour) with the audio's precise onsets
    and loudness where they match; unmatched video notes get the typical loudness.

    Loud notes the audio hears but the video doesn't show are added too (an overlay can leave notes
    out), with their key-press length capped at the typical one, since the audio's length includes
    the pedal."""
    matched = dict(al.pairs)
    velocities = [audio[j].velocity for j in matched.values()]
    typical = int(np.median(velocities)) if velocities else 64
    hands = hands_from_colours(video)
    out, heard = [], []
    for i, n in enumerate(video):
        length = al.drift * (n.end - n.start)
        if i in matched:
            src = audio[matched[i]]
            onset, velocity, sounding = src.onset, src.velocity, src.offset
        else:
            onset, velocity, sounding = al.shift + al.drift * n.start, typical, 0.0
        lift = round(onset + length, 4)
        note = NoteEvent(n.pitch + al.octave, round(onset, 4), max(lift, round(sounding, 4)), velocity, hands[i], press=lift)
        out.append(note)
        heard.append(NoteEvent(note.pitch, note.onset, note.offset, velocity, note.hand))
    press = float(np.median([n.released - n.onset for n in out])) if out else 0.3
    out.sort(key=lambda n: n.onset)
    starts = np.array([n.onset for n in out])
    longest = max((n.released - n.onset for n in out), default=0.0)
    used = set(matched.values())
    extra = []
    for j, a in enumerate(audio):
        if j in used or a.velocity < AUDIO_ONLY_MIN_VELOCITY:
            continue
        lo, hi = np.searchsorted(starts, [a.onset - longest - 0.25, a.onset + 0.1])
        if not _explained(a, out[lo:hi]):
            extra.append(NoteEvent(a.pitch, a.onset, a.offset, a.velocity, None, press=round(a.onset + min(a.duration, press), 4)))
            heard.append(NoteEvent(a.pitch, a.onset, a.offset, a.velocity, None))
    out += extra
    out.sort(key=lambda n: (n.onset, n.pitch))
    heard.sort(key=lambda n: (n.onset, n.pitch))
    return Combined(out, heard, len(extra))


def max_held(notes: list[NoteEvent]) -> int:
    """Most keys held down at the same moment."""
    events = sorted([(n.onset, 1) for n in notes] + [(n.released, -1) for n in notes])
    held = most = 0
    for _, d in events:
        held += d
        most = max(most, held)
    return most


def notes_from_video(path: Path, audio_notes: list[NoteEvent], cache: Path) -> tuple[Combined, dict]:
    """Key presses read from a falling-notes video, combined with the audio transcription.
    Returns (the combined notes, a report of how well video and audio agree). The video reading is
    cached in `cache`."""
    st = Path(path).stat()
    signature = {"version": VISION_VERSION, "size": st.st_size, "mtime": int(st.st_mtime)}
    reading = None
    if cache.is_file():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("signature") == signature:
            kb = Keyboard(**{**data["keyboard"], "centres": {int(k): v for k, v in data["keyboard"]["centres"].items()}})
            reading = VideoReading([VideoNote(**{**n, "rgb": tuple(n["rgb"])}) for n in data["notes"]],
                                   data["fps"], data["speed"], kb)
            print(f"Using cached video reading {cache}", file=sys.stderr)
    if reading is None:
        print("Finding the keyboard in the video...", file=sys.stderr)
        keyboard = find_keyboard(np.median(np.stack(sample_frames(path)), axis=0).astype(np.uint8))
        print(f"  keys {keyboard.lowest}-{keyboard.highest} (MIDI), rows {keyboard.top}-{keyboard.bottom}, "
              f"white key {keyboard.white_width:.1f} px", file=sys.stderr)
        reading, rows = read_bars_adaptive(path, keyboard, audio_notes)
        cache.write_text(json.dumps({"signature": signature, "fps": reading.fps, "speed": reading.speed,
                                     "keyboard": asdict(reading.keyboard), "rows": list(rows),
                                     "notes": [asdict(n) for n in reading.notes]}), encoding="utf-8")
    al = align(reading.notes, audio_notes)
    combined = combine(reading.notes, audio_notes, al)
    video_len = np.array([n.end - n.start for n in reading.notes]) if reading.notes else np.zeros(1)
    audio_len = np.array([n.offset - n.onset for n in audio_notes]) if audio_notes else np.zeros(1)
    report = {
        "video_notes": len(reading.notes),
        "audio_notes": len(audio_notes),
        "matched": len(al.pairs),
        "video_found_by_audio": len(al.pairs) / max(1, len(reading.notes)),
        "audio_confirmed_by_video": len(al.pairs) / max(1, len(audio_notes)),
        "added_from_audio": combined.audio_only,
        "octave_shift": al.octave,
        "time_shift": round(al.shift, 3),
        "drift": round(al.drift, 5),
        "scroll_speed": round(reading.speed, 1),
        "median_length_video": round(float(np.median(video_len)), 3),
        "median_length_audio": round(float(np.median(audio_len)), 3),
        "max_keys_pressed": max_held(combined.notes),
        "max_keys_sounding_audio": max_held(audio_notes),
        "hands_from_colours": any(n.hand for n in combined.notes),
    }
    return combined, report
