"""Key presses and ringing: when a finger lifts (`NoteEvent.press`) and when the note stops sounding (`offset`).

With the sustain pedal down a released key keeps sounding until the pedal lifts, so the two differ. A
falling-notes video or a MIDI file says when the finger lifted; audio transcription only hears the sound,
and under the pedal a finger lifting changes nothing in it. So for audio the press is *estimated*:

1. limits the audio gives: a note the pedal never touched stopped sounding when the finger lifted (the
   damper stopped it); one still sounding when the pedal went down after the strike, or through a pedal
   change, was probably held until then (right for 84 % on U.F.O.: a preference, not a rule); a key lifts
   before it is struck again;
2. inside those limits, a small model learned from songs whose falling-notes video shows the real presses
   (scripts/train_keypress.py, data/keypress_model.json);
3. a hand has five fingers: at each strike a hand holds at most five keys down. This is certain, so it
   may overrule the pedal's preference.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .model import NoteEvent, PedalEvent

MODEL_FILE = Path(__file__).parent / "data" / "keypress_model.json"
REPEAT_GAP = 0.08  # s: a key lifts at least this long before it is struck again (or 40 % of the time between)
MIN_PRESS = 0.05  # s: the shortest key press
MARGIN = 0.1  # s: a note must sound this far past a pedal event before the event says anything (pedal timing is rough)
PEDAL_CHANGE = 0.06  # s: the pedal up at least this long between two presses is a pedal change
MAX_KEYS = 5  # per hand
CAP = 6.0  # s: longer times count as this long, for the model


def sound_end(onset: float, press: float, pedals: list[PedalEvent]) -> float:
    """When a note released at `press` stops sounding: at once, or when the pedal lifts if it is down then.
    `pedals` must be sorted by onset and not overlap."""
    starts = [p.onset for p in pedals]
    k = bisect.bisect_right(starts, press) - 1
    if k >= 0 and pedals[k].offset > press:
        return pedals[k].offset
    return press


def ring_through_pedal(notes: list[NoteEvent], pedals: list[PedalEvent]) -> None:
    """For notes whose `offset` is the key release (MIDI): keep that as `press`, and make `offset` the
    sound's end, held on by the pedal. In place."""
    ordered = sorted(pedals, key=lambda p: p.onset)
    for n in notes:
        if n.press is None:
            n.press = n.offset
        n.offset = max(n.offset, sound_end(n.onset, n.press, ordered))


ALGORITHM = 2  # 1: limits and model; 2: and the hands split again with keys counted only while down


def model_id(path: Path = MODEL_FILE) -> str:
    """"estimate:", the algorithm's version and a fingerprint of the model, so presses made by an older
    model or algorithm can be redone."""
    return f"estimate:{ALGORITHM}-" + hashlib.sha1(Path(path).read_bytes()).hexdigest()[:8]


# ------------------------------------------------------------------ the pedal, as arrays

@dataclass
class _Pedal:
    on: np.ndarray
    off: np.ndarray

    @classmethod
    def of(cls, pedals: list[PedalEvent]) -> _Pedal:
        """Presses less than PEDAL_CHANGE apart are one: a flicker that short is detection noise."""
        merged: list[list[float]] = []
        for p in sorted(pedals, key=lambda p: p.onset):
            if merged and p.onset - merged[-1][1] < PEDAL_CHANGE:
                merged[-1][1] = max(merged[-1][1], p.offset)
            else:
                merged.append([p.onset, p.offset])
        return cls(np.array([m[0] for m in merged], float), np.array([m[1] for m in merged], float))

    def press_at(self, t: np.ndarray) -> np.ndarray:
        """Index of the pedal press covering each time, or -1."""
        if not len(self.on):
            return np.full(len(t), -1)
        k = np.searchsorted(self.on, t, side="right") - 1
        inside = (k >= 0) & (self.off[np.maximum(k, 0)] > t)
        return np.where(inside, k, -1)


# ------------------------------------------------------------------ 1. limits

@dataclass
class Limits:
    lo: np.ndarray  # the press is at least this (the pedal's preference included)
    hi: np.ndarray  # and at most this
    observed: np.ndarray  # True: the pedal never touched the note, so its sound ended with the press (= hi)
    held: np.ndarray  # True: the pedal says the key was probably held at least until lo
    floor: np.ndarray  # the press is certainly at least this (held a moment): what five fingers may not go below


def limits(notes: list[NoteEvent], pedals: list[PedalEvent]) -> Limits:
    """What the audio and the keyboard say about each note's press (notes in any order)."""
    n = len(notes)
    on = np.array([x.onset for x in notes], float)
    off = np.array([x.offset for x in notes], float)
    pedal = _Pedal.of(pedals)
    # a key lifts before it is struck again
    nxt = np.full(n, np.inf)
    last: dict[int, float] = {}
    for i in sorted(range(n), key=lambda i: (notes[i].onset, notes[i].pitch), reverse=True):
        nxt[i] = last.get(notes[i].pitch, math.inf)
        last[notes[i].pitch] = notes[i].onset
    gap = np.minimum(REPEAT_GAP, 0.4 * (nxt - on))
    hi = np.minimum(off, np.where(np.isfinite(nxt), nxt - gap, np.inf))
    lo = np.minimum(on + MIN_PRESS, off)  # held a moment at least, never past the sound
    hi = np.maximum(hi, lo)
    floor = lo.copy()
    # the pedal never touched the note: the damper stopped it when the finger lifted. (Only then: a note
    # merely ending with the pedal up was right within 0.1 s for 6 % on U.F.O.; pedal timing is too rough.)
    if len(pedal.on):
        k = np.searchsorted(pedal.on, off, side="left") - 1
        observed = ~((k >= 0) & (pedal.off[np.maximum(k, 0)] > on))
    else:
        observed = np.ones(n, bool)
    at_end = pedal.press_at(off - 0.02)
    held = np.zeros(n, bool)
    if len(pedal.on):
        k = np.maximum(at_end, 0)
        # the pedal went down after the strike and the note was still sounding: held until then
        late = (at_end >= 0) & (pedal.on[k] > on + MARGIN) & (off > pedal.on[k] + MARGIN)
        lo = np.where(late, np.maximum(lo, pedal.on[k]), lo)
        held |= late
        # sounding through a pedal change (the pedal up for a moment): held through it
        for u, d in zip(pedal.off[:-1], pedal.on[1:]):
            if d - u < PEDAL_CHANGE:
                continue
            through = (on < u) & (off > d + MARGIN)
            lo = np.where(through, np.maximum(lo, d), lo)
            held |= through
    lo = np.minimum(lo, hi)
    return Limits(lo, hi, observed, held & ~observed, np.minimum(floor, hi))


def place(notes: list[NoteEvent], lim: Limits, lengths: np.ndarray) -> int:
    """Set each note's press: the sound's end where the pedal never touched it, else `lengths` (from the
    model) kept inside the limits; then five fingers a hand. Returns how many the hands shortened."""
    onset = np.array([n.onset for n in notes])
    press = np.where(lim.observed, lim.hi, np.clip(onset + lengths, lim.lo, lim.hi))
    for n, p in zip(notes, press):
        n.press = round(float(p), 4)
    return limit_hands(notes, lim.floor)


# ------------------------------------------------------------------ 2. the model

FEATURES = ["sound", "next_in_hand", "next_any", "pitch", "velocity", "right_hand", "chord", "held_in_hand",
            "pedal_at_end", "to_pedal_up", "since_pedal_down"]


def features(notes: list[NoteEvent], pedals: list[PedalEvent]) -> np.ndarray:
    """One row per note (in the order given) of what the model may know: see FEATURES."""
    n = len(notes)
    on = np.array([x.onset for x in notes], float)
    off = np.array([x.offset for x in notes], float)
    hand = np.array([x.hand or "R" for x in notes])
    order = np.argsort(on, kind="stable")
    sorted_on = on[order]
    nxt_any = np.full(n, CAP)
    j = np.searchsorted(sorted_on, on + 1e-6, side="left")
    has = j < n
    nxt_any[has] = np.minimum(sorted_on[np.minimum(j, n - 1)][has] - on[has], CAP)
    nxt_hand = np.full(n, CAP)
    chord = np.ones(n)
    held = np.zeros(n)
    for h in ("L", "R"):
        idx = np.flatnonzero(hand == h)
        if not len(idx):
            continue
        h_on = np.sort(on[idx])
        h_off = np.sort(off[idx])
        k = np.searchsorted(h_on, on[idx] + 1e-6, side="left")
        ok = k < len(h_on)
        nxt_hand[idx[ok]] = np.minimum(h_on[np.minimum(k, len(h_on) - 1)][ok] - on[idx][ok], CAP)
        chord[idx] = np.searchsorted(h_on, on[idx] + 0.06) - np.searchsorted(h_on, on[idx] - 0.06)
        held[idx] = np.searchsorted(h_on, on[idx], side="right") - np.searchsorted(h_off, on[idx], side="right")
    pedal = _Pedal.of(pedals)
    at_end = pedal.press_at(off - 0.02)
    down_at_end = at_end >= 0
    since_down = np.where(down_at_end, off - pedal.on[np.maximum(at_end, 0)] if len(pedal.on) else 0.0, 0.0)
    if len(pedal.off):
        k = np.searchsorted(pedal.off, on + 0.02, side="left")
        to_up = np.where(k < len(pedal.off), pedal.off[np.minimum(k, len(pedal.off) - 1)] - on, CAP)
    else:
        to_up = np.full(n, CAP)
    return np.column_stack([
        np.minimum(off - on, CAP), nxt_hand, nxt_any, [x.pitch for x in notes], [x.velocity for x in notes],
        hand == "R", chord, held, down_at_end, np.minimum(to_up, CAP), np.minimum(since_down, CAP),
    ]).astype(float)


class Model:
    """Press length from FEATURES: either a ratio of the sound (`ratio`), or boosted trees (`trees`), both
    predicting log(length + 0.05). Kept as JSON so no machine-learning library is needed to use it."""

    def __init__(self, spec: dict):
        self.spec = spec

    @classmethod
    def load(cls, path: Path = MODEL_FILE) -> Model:
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def predict(self, X: np.ndarray) -> np.ndarray:
        s = self.spec
        if s["kind"] == "ratio":
            return np.maximum(X[:, 0] * s["ratio"], MIN_PRESS)
        out = np.full(len(X), s["init"])
        X = X.astype(np.float32).astype(np.float64)  # the trees were grown comparing float32 features
        for tree in s["trees"]:
            node = np.zeros(len(X), int)
            left, right, feat, thr, value = (np.array(tree[k]) for k in ("left", "right", "feature", "threshold", "value"))
            for _ in range(s["depth"] + 1):
                leaf = left[node] < 0
                if leaf.all():
                    break
                go_left = X[np.arange(len(X)), np.maximum(feat[node], 0)] <= thr[node]
                node = np.where(leaf, node, np.where(go_left, left[node], right[node]))
            out += s["rate"] * value[node]
        return np.maximum(np.exp(out) - 0.05, MIN_PRESS)


# ------------------------------------------------------------------ 3. five fingers per hand

def limit_hands(notes: list[NoteEvent], lo: np.ndarray, max_keys: int = MAX_KEYS) -> int:
    """At each strike a hand holds at most `max_keys` keys down: lift the longest-held ones that may lift
    (not below their lower limit `lo`, given in the notes' order). Returns how many presses it shortened."""
    shortened = 0
    for h in ("L", "R", None):
        idx = sorted((i for i, n in enumerate(notes) if n.hand == h), key=lambda i: notes[i].onset)
        down: list[int] = []
        for i in idx:
            t = notes[i].onset
            down = [k for k in down if notes[k].released > t + 1e-6]
            down.append(i)
            excess = len(down) - max_keys
            for k in sorted(down, key=lambda k: notes[k].onset):
                if excess <= 0:
                    break
                if notes[k].onset < t - 1e-6 and lo[k] <= t:
                    notes[k].press = max(lo[k], t - 0.01)
                    shortened += 1
                    excess -= 1
            down = [k for k in down if notes[k].released > t + 1e-6]
    return shortened


# ------------------------------------------------------------------ all together

def estimate_presses(notes: list[NoteEvent], pedals: list[PedalEvent], model: Model | None = None) -> dict:
    """Set `press` on every note from the audio's notes and pedal (hands should be assigned). In place.
    Returns counts: how many presses were observed, bounded by the pedal, estimated, and shortened for a hand."""
    if not notes:
        return {"observed": 0, "held": 0, "estimated": 0, "hand_limited": 0}
    model = model or Model.load()
    lim = limits(notes, pedals)
    shortened = place(notes, lim, model.predict(features(notes, pedals)))
    return {"observed": int(lim.observed.sum()), "held": int(lim.held.sum()),
            "estimated": int((~lim.observed).sum()), "hand_limited": shortened}
