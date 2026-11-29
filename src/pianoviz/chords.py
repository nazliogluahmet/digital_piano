"""Chord recognition from transcribed notes (pop-level vocabulary).

Per beat, build a pitch-class vector from the notes sounding in it. Each beat's evidence is
mostly taken from its *unit* (strong beat to strong beat: a half-bar in 4/4, a bar in 3/4) so
a passing note cannot relabel a beat, then compressed so quiet chord tones (7ths) still count
next to a doubled bass. Templates are scored by cosine similarity plus a bass bonus, and Viterbi
picks the label sequence with chord changes cheap on strong beats and expensive on weak ones.
Inversions become slash chords (C/E).

Parameters were tuned in chunk 2 (see PLAN.md); song 1 stays at 0-1 wrong bars across
CONTEXT_WEIGHT 0.5-1.0, CHROMA_POWER 0.4-0.6 and CHANGE_PROB_WEAK 0.01-0.05.
"""

from __future__ import annotations

import numpy as np

from .model import ChordEvent, NoteEvent, PedalEvent

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# quality -> (label suffix, intervals, prior). Priors keep rare qualities from winning ties.
QUALITIES: dict[str, tuple[str, tuple[int, ...], float]] = {
    "maj": ("", (0, 4, 7), 0.0),
    "min": ("m", (0, 3, 7), 0.0),
    "7": ("7", (0, 4, 7, 10), -0.01),
    "maj7": ("maj7", (0, 4, 7, 11), -0.01),
    "m7": ("m7", (0, 3, 7, 10), -0.01),
    "sus2": ("sus2", (0, 2, 7), -0.03),
    "sus4": ("sus4", (0, 5, 7), -0.03),
    "dim": ("dim", (0, 3, 6), -0.04),
    "aug": ("aug", (0, 4, 8), -0.06),
    "m7b5": ("m7b5", (0, 3, 6, 10), -0.04),
    # added for pop/"relaxing" piano voicings (a 9th over a full triad) and classical diminished 7ths
    "add9": ("add9", (0, 2, 4, 7), -0.05),
    "madd9": ("m(add9)", (0, 2, 3, 7), -0.05),
    "dim7": ("dim7", (0, 3, 6, 9), -0.04),
}
NO_CHORD = "N.C."

BASS_ROOT_BONUS = 0.10
BASS_TONE_BONUS = 0.03
EMISSION_TEMPERATURE = 0.05
CONTEXT_WEIGHT = 0.7  # share of a beat's evidence taken from its whole unit
CHROMA_POWER = 0.5  # compresses loud/doubled pitch classes so quieter chord tones still count
CHANGE_PROB_STRONG = 0.4  # chord change probability on a strong beat
CHANGE_PROB_WEAK = 0.02  # on a weak beat: passing notes should not change the chord
BASS_ANTICIPATION = 0.08  # s; a bass struck this early belongs to the next unit
BASS_HELD_FRACTION = 0.5  # a held key counts as a later unit's bass only if down through this much of it
BASS_MIN_VELOCITY = 20

# Krumhansl-Kessler key profiles.
_MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_FLAT_MAJOR_ROOTS = {1, 3, 5, 8, 10}
_FLAT_MINOR_ROOTS = {0, 2, 3, 5, 7, 10}


def _templates() -> tuple[list[tuple[int, str]], np.ndarray, np.ndarray]:
    states, vectors, priors = [], [], []
    for quality, (_, intervals, prior) in QUALITIES.items():
        for root in range(12):
            v = np.zeros(12)
            v[[(root + i) % 12 for i in intervals]] = 1.0
            states.append((root, quality))
            vectors.append(v / np.linalg.norm(v))
            priors.append(prior)
    return states, np.array(vectors), np.array(priors)


STATES, TEMPLATES, PRIORS = _templates()


def chord_pcs(root: int, quality: str) -> set[int]:
    return {(root + i) % 12 for i in QUALITIES[quality][1]}


def chord_label(root: int | None, quality: str | None, bass: int | None = None, flats: bool = False) -> str:
    if root is None or quality is None:
        return NO_CHORD
    names = FLAT_NAMES if flats else SHARP_NAMES
    label = names[root] + QUALITIES[quality][0]
    if bass is not None and bass != root and bass in chord_pcs(root, quality):
        label += "/" + names[bass]
    return label


def _decay_tau(pitch: int) -> float:
    """Rough piano decay time constant: low strings ring longer than high ones."""
    return float(np.interp(pitch, [21, 108], [3.0, 0.6]))


def _sounding_end(notes: list[NoteEvent], pedals: list[PedalEvent]) -> np.ndarray:
    """Note end including sustain pedal: a note released while the pedal is down rings until pedal-up."""
    ends = np.array([n.offset for n in notes], dtype=float)
    if not pedals or not notes:
        return ends
    ordered = sorted(pedals, key=lambda p: p.onset)
    p_on = np.array([p.onset for p in ordered])
    p_off = np.array([p.offset for p in ordered])
    k = np.searchsorted(p_on, ends, side="right") - 1  # last pedal press at or before each release
    down = (k >= 0) & (p_off[np.maximum(k, 0)] > ends)
    return np.where(down, np.maximum(ends, p_off[np.maximum(k, 0)]), ends)


def window_features(
    notes: list[NoteEvent], pedals: list[PedalEvent], edges: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return chroma (W, 12) of mean decayed amplitude, energy (W,), and bass MIDI pitch (W,), -1 = none."""
    n_win = len(edges) - 1
    chroma = np.zeros((n_win, 12))
    bass = np.full(n_win, -1)
    if not notes:
        return chroma, chroma.sum(1), bass
    ends = _sounding_end(notes, pedals)
    lengths = np.diff(edges)
    contrib_by_win: list[list[tuple[int, float]]] = [[] for _ in range(n_win)]
    for n, end in zip(notes, ends):
        tau = _decay_tau(n.pitch)
        amp = n.velocity / 127.0
        first = max(0, int(np.searchsorted(edges, n.onset, side="right")) - 1)
        last = min(n_win - 1, int(np.searchsorted(edges, end, side="left")) - 1)
        for w in range(first, last + 1):
            s, e = max(edges[w], n.onset), min(edges[w + 1], end)
            if e <= s:
                continue
            # integral of amp * exp(-(t - onset) / tau) over [s, e], averaged over the window
            c = amp * tau * (np.exp(-(s - n.onset) / tau) - np.exp(-(e - n.onset) / tau)) / lengths[w]
            chroma[w, n.pitch % 12] += c
            contrib_by_win[w].append((n.pitch, c))
    for w, items in enumerate(contrib_by_win):
        if not items:
            continue
        top = max(c for _, c in items)
        bass[w] = min(p for p, c in items if c >= 0.15 * top)
    return chroma, chroma.sum(1), bass


def strong_windows(
    edges: np.ndarray, beats: list[float], downbeats: list[float] | None, meter: int
) -> np.ndarray:
    """True for windows starting on a strong beat (4/4: beats 1 and 3, otherwise beat 1) or off the beat grid.

    Positions count from the latest downbeat, so bars of irregular length (the downbeat tracker
    re-locking after a beat-tracker slip) stay aligned.
    """
    beats_arr = np.asarray(beats, dtype=float)
    starts = edges[:-1]
    if not len(beats_arr):
        return np.ones(len(starts), dtype=bool)
    idx = np.clip(np.searchsorted(beats_arr, starts), 0, len(beats_arr) - 1)
    on_beat = np.isclose(beats_arr[idx], starts, atol=1e-6)
    db_idx = _nearest_indices(beats_arr, downbeats) if downbeats else np.array([0])
    k = np.searchsorted(db_idx, idx, side="right") - 1  # latest downbeat at or before each beat
    position = np.where(k >= 0, idx - db_idx[np.maximum(k, 0)], (idx - db_idx[0]) % meter)
    strong_positions = (0, 2) if meter == 4 else (0,)
    return ~on_beat | np.isin(position, strong_positions)


def _nearest_indices(sorted_values: np.ndarray, targets: list[float]) -> np.ndarray:
    """Sorted unique indices of the values nearest to each target (binary search)."""
    t = np.asarray(targets, dtype=float)
    hi = np.clip(np.searchsorted(sorted_values, t), 1, len(sorted_values) - 1) if len(sorted_values) > 1 \
        else np.zeros(len(t), dtype=int)
    lo = np.maximum(hi - 1, 0)
    nearer_lo = np.abs(sorted_values[lo] - t) <= np.abs(sorted_values[hi] - t)
    return np.unique(np.where(nearer_lo, lo, hi))


def _runs(ids: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) index ranges of the runs of equal consecutive values."""
    cuts = np.flatnonzero(np.diff(ids)) + 1
    bounds = np.concatenate([[0], cuts, [len(ids)]])
    return list(zip(bounds[:-1].tolist(), bounds[1:].tolist()))


def score_windows(chroma: np.ndarray, energy: np.ndarray, bass: np.ndarray) -> np.ndarray:
    """Return (W, S+1) scores; the last column is N.C. `bass` is a MIDI pitch or pitch class, -1 = none."""
    norms = np.linalg.norm(chroma, axis=1, keepdims=True)
    unit = np.divide(chroma, norms, out=np.zeros_like(chroma), where=norms > 0)
    scores = unit @ TEMPLATES.T + PRIORS
    roots = np.array([r for r, _ in STATES])
    members = TEMPLATES > 0
    has_bass = bass >= 0
    b = np.where(has_bass, bass % 12, 0)
    scores += BASS_ROOT_BONUS * (has_bass[:, None] & (roots[None, :] == b[:, None]))
    scores += BASS_TONE_BONUS * (has_bass[:, None] & members[:, b].T)
    active = energy[energy > 0]
    silence = 0.05 * np.median(active) if len(active) else 1.0
    nc = np.where(energy < silence, 1.0, 0.0)
    return np.column_stack([scores, nc])


def viterbi(
    scores: np.ndarray,
    change_prob: float | np.ndarray = CHANGE_PROB_STRONG,
    temperature: float = EMISSION_TEMPERATURE,
) -> np.ndarray:
    """Best state path; `change_prob` is the chance of a change entering each window (scalar or per window)."""
    n_win, n_states = scores.shape
    p = np.broadcast_to(np.asarray(change_prob, dtype=float), (n_win,))
    emit = scores / temperature
    delta = emit[0].copy()
    back = np.zeros((n_win, n_states), dtype=int)
    for w in range(1, n_win):
        stay, move = np.log(1 - p[w]), np.log(p[w] / (n_states - 1))
        best_prev = int(np.argmax(delta))
        switch = delta[best_prev] + move
        keep = delta + stay
        back[w] = np.where(keep >= switch, np.arange(n_states), best_prev)
        delta = np.maximum(keep, switch) + emit[w]
    path = np.zeros(n_win, dtype=int)
    path[-1] = int(np.argmax(delta))
    for w in range(n_win - 1, 0, -1):
        path[w - 1] = back[w, path[w]]
    return path


def estimate_key(chroma_total: np.ndarray) -> tuple[int, str]:
    """Krumhansl-Schmuckler key finding. Returns (tonic pitch class, 'major'|'minor')."""
    best = (-np.inf, 0, "major")
    for mode, profile in (("major", _MAJOR_PROFILE), ("minor", _MINOR_PROFILE)):
        for tonic in range(12):
            r = np.corrcoef(chroma_total, np.roll(profile, tonic))[0, 1]
            if r > best[0]:
                best = (r, tonic, mode)
    return best[1], best[2]


def key_uses_flats(tonic: int, mode: str) -> bool:
    return tonic in (_FLAT_MAJOR_ROOTS if mode == "major" else _FLAT_MINOR_ROOTS)


def key_name(tonic: int, mode: str) -> str:
    names = FLAT_NAMES if key_uses_flats(tonic, mode) else SHARP_NAMES
    return f"{names[tonic]} {mode}"


def analyze_chords(
    notes: list[NoteEvent],
    pedals: list[PedalEvent],
    beats: list[float],
    duration: float,
    downbeats: list[float] | None = None,
    meter: int = 4,
    per_beat: bool = False,
) -> tuple[list[ChordEvent], str | None]:
    """Return (chord events covering 0..duration, key name).

    `per_beat=True` treats every beat as strong: no unit context and cheap changes everywhere,
    for music whose chords change on every beat.
    """
    edges = np.unique(np.clip(np.concatenate([[0.0], beats, [duration]]), 0.0, duration))
    if len(edges) < 2 or not notes:
        return [], None
    chroma, energy, bass = window_features(notes, pedals, edges)
    lengths = np.diff(edges)
    tonic, mode = estimate_key((chroma * lengths[:, None]).sum(0))
    flats = key_uses_flats(tonic, mode)

    strong = np.ones(len(lengths), dtype=bool) if per_beat else strong_windows(edges, beats, downbeats, meter)
    unit_id = np.cumsum(strong)
    played = _lowest_played_per_unit(notes, edges, unit_id)
    context = chroma.copy()
    unit_bass = bass.copy()
    for a, b in _runs(unit_id):  # units are contiguous runs of windows
        unit_mean = (chroma[a:b] * lengths[a:b, None]).sum(0) / lengths[a:b].sum()
        context[a:b] = CONTEXT_WEIGHT * unit_mean + (1 - CONTEXT_WEIGHT) * chroma[a:b]
        present = bass[a:b][bass[a:b] >= 0]
        unit_bass[a:b] = played.get(int(unit_id[a]), present.min() if len(present) else -1)
    context **= CHROMA_POWER

    change = np.where(strong, CHANGE_PROB_STRONG, CHANGE_PROB_WEAK)
    path = viterbi(score_windows(context, energy, unit_bass), change)

    events: list[ChordEvent] = []
    start = 0
    for w in range(1, len(path) + 1):
        if w < len(path) and path[w] == path[start]:
            continue
        state = path[start]
        t0, t1 = round(float(edges[start]), 4), round(float(edges[w]), 4)
        if state == len(STATES):
            events.append(ChordEvent(t0, t1, NO_CHORD))
        else:
            root, quality = STATES[state]
            seg_bass = _segment_bass(unit_bass[start:w], lengths[start:w])
            events.append(ChordEvent(t0, t1, chord_label(root, quality, seg_bass, flats), root, quality, seg_bass))
        start = w
    return _start_at_first_onset(events, notes), key_name(tonic, mode)


def _lowest_played_per_unit(notes: list[NoteEvent], edges: np.ndarray, unit_id: np.ndarray) -> dict[int, int]:
    """Lowest pitch played in each unit: struck in it, or with its note held through most of it.

    A note struck up to BASS_ANTICIPATION early counts for the unit it anticipates. A previous bass
    ringing on only through the sustain pedal does not count (the pedal is not added to note
    offsets here), and neither does a short legato overlap; a pedal point held through later units does.
    """
    ids, first = np.unique(unit_id, return_index=True)
    starts = edges[first]
    ends = np.append(starts[1:], edges[-1])
    held_until = starts + BASS_HELD_FRACTION * (ends - starts)  # note must last past this point
    lowest: dict[int, int] = {}
    for n in notes:
        if n.velocity < BASS_MIN_VELOCITY:
            continue
        first = int(np.searchsorted(starts, n.onset + BASS_ANTICIPATION, side="right")) - 1
        k = first
        while k < len(ids) and (k == first or held_until[k] <= n.offset):
            if k >= 0:
                u = int(ids[k])
                lowest[u] = min(lowest.get(u, n.pitch), n.pitch)
            k += 1
    return lowest


def _segment_bass(unit_bass: np.ndarray, lengths: np.ndarray) -> int | None:
    """Bass pitch class held for most of a segment's duration."""
    votes = np.zeros(12)
    for b, length in zip(unit_bass, lengths):
        if b >= 0:
            votes[b % 12] += length
    return int(np.argmax(votes)) if votes.any() else None


def _start_at_first_onset(events: list[ChordEvent], notes: list[NoteEvent]) -> list[ChordEvent]:
    """A chord after silence starts at its first note, not at the beat grid.

    The first note may come after the chord's first beat (move the start later) or be struck just
    before it, inside the preceding N.C. (move the start earlier).
    """
    if not notes:
        return events
    ordered = sorted(notes, key=lambda n: n.onset)
    on = np.array([n.onset for n in ordered])
    off = np.array([n.offset for n in ordered])
    out: list[ChordEvent] = []
    for ev in events:
        if ev.label != NO_CHORD and (not out or out[-1].label == NO_CHORD):
            lower = out[-1].start if out else ev.start
            # the earliest note starting in [lower, end) that still sounds when the chord starts
            a, b = np.searchsorted(on, [lower, ev.end])
            sounding = np.flatnonzero(off[a:b] > ev.start)
            first = round(float(on[a + sounding[0]]), 4) if len(sounding) else ev.start
            if abs(first - ev.start) > 0.05:
                if not out:
                    out.append(ChordEvent(ev.start, first, NO_CHORD))
                elif first <= out[-1].start + 0.05:
                    first = out.pop().start
                else:
                    out[-1].end = first
                ev.start = first
        out.append(ev)
    return out
