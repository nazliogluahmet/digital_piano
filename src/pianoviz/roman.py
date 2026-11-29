"""Chords as Roman numerals in their key, and the chord loops songs repeat.

In C major: C = I, Dm = ii, G7 = V7, Am7 = vi7, B♭ = ♭VII. Capitals are major-type chords, small
letters minor-type ones. For loops, chords are reduced to their triad (Gadd9 counts as V, Am7 as vi)
so the same progression is found whatever colour notes a pianist adds.
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from .chords import NO_CHORD

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = {"Db": 1, "Eb": 3, "Gb": 6, "Ab": 8, "Bb": 10}
# interval above the tonic -> numeral: the scale degrees, and the chromatic ones in between
MAJOR_DEGREES = {0: "I", 1: "♭II", 2: "II", 3: "♭III", 4: "III", 5: "IV", 6: "♯IV", 7: "V", 8: "♭VI", 9: "VI",
                 10: "♭VII", 11: "VII"}
MINOR_DEGREES = {0: "I", 1: "♭II", 2: "II", 3: "III", 4: "♯III", 5: "IV", 6: "♯IV", 7: "V", 8: "VI", 9: "♯VI",
                 10: "VII", 11: "♯VII"}
MINOR_TYPE = {"min", "m7", "m7b5", "dim", "dim7", "madd9"}
SUFFIX = {"maj": "", "min": "", "7": "7", "maj7": "maj7", "m7": "7", "sus2": "sus2", "sus4": "sus4", "dim": "°",
          "aug": "+", "m7b5": "ø7", "add9": "add9", "madd9": "(add9)", "dim7": "°7"}
MIN_CHORD_SECONDS = 0.5  # shorter chords are passing moments, not part of a loop
LOOP_LENGTH = 4


def parse_key(key: str | None) -> tuple[int, str] | None:
    """'Db major' -> (1, 'major')."""
    if not key or " " not in key:
        return None
    name, mode = key.split(" ", 1)
    pc = NAMES.index(name) if name in NAMES else FLATS.get(name)
    return (pc, mode) if pc is not None and mode in ("major", "minor") else None


def numeral(root: int, quality: str, tonic: int, mode: str) -> str:
    """The chord's Roman numeral in the key, with its colour: 'vi7', 'IVmaj7', 'Vsus4', 'vii°'."""
    degree = (MAJOR_DEGREES if mode == "major" else MINOR_DEGREES)[(root - tonic) % 12]
    if quality in MINOR_TYPE:
        degree = degree.lower()
    return degree + SUFFIX.get(quality, "")


def triad_numeral(root: int, quality: str, tonic: int, mode: str) -> str:
    """The numeral of the chord's triad, for finding loops: 'vi' for Am7, 'V' for Gadd9 or Gsus4."""
    base = {"min": "min", "m7": "min", "madd9": "min", "dim": "dim", "m7b5": "dim", "dim7": "dim",
            "aug": "aug"}.get(quality, "maj")
    return numeral(root, base, tonic, mode)


def progression_times(chords: Iterable[dict], tonic: int, mode: str,
                      min_seconds: float = MIN_CHORD_SECONDS) -> list[tuple[str, float]]:
    """The song's chords as triad numerals in order, each with when it starts: no rests, no passing chords,
    no repeats."""
    out: list[tuple[str, float]] = []
    for c in chords:
        if c.get("label") == NO_CHORD or c.get("root") is None or c["end"] - c["start"] < min_seconds:
            continue
        n = triad_numeral(c["root"], c["quality"], tonic, mode)
        if not out or out[-1][0] != n:
            out.append((n, c["start"]))
    return out


def progression(chords: Iterable[dict], tonic: int, mode: str, min_seconds: float = MIN_CHORD_SECONDS) -> list[str]:
    """The song's chords as triad numerals in order: no rests, no passing chords, no repeats."""
    return [n for n, _ in progression_times(chords, tonic, mode, min_seconds)]


def first_round(steps: list[tuple[str, float]], loop: tuple[str, ...]) -> float | None:
    """When a loop is first played and comes round again (from any of its chords): its first chord's start."""
    numerals = [n for n, _ in steps]
    for i in range(len(numerals) - len(loop)):
        window = tuple(numerals[i:i + len(loop)])
        if numerals[i + len(loop)] == window[0] and canonical(window) == loop:
            return steps[i][1]
    return None


def canonical(loop: tuple[str, ...]) -> tuple[str, ...]:
    """A loop played from any of its chords is the same loop: I–V–vi–IV = vi–IV–I–V. Its name starts
    on I when it has one, else on the first chord in sorted order."""
    rotations = [loop[i:] + loop[:i] for i in range(len(loop))]
    on_tonic = [r for r in rotations if r[0] in ("I", "i")]
    return min(on_tonic) if on_tonic else min(rotations)


def loops(numerals: list[str], length: int = LOOP_LENGTH) -> Counter:
    """How many times each loop of `length` chords is played in a row (as canonical loops), for the
    loops played at least twice. Each chord that continues the cycle adds 1/length of a round."""
    windows: Counter = Counter()
    for i in range(len(numerals) - length):
        window = tuple(numerals[i:i + length])
        if len(set(window)) < 3:  # I–V–I–V is a vamp, not a progression
            continue
        if numerals[i + length] == window[0]:  # it comes round again
            windows[canonical(window)] += 1
    return Counter({loop: n // length + 1 for loop, n in windows.items() if n >= length})


def song_theory(score: dict) -> dict:
    """What the app shows about one song: key, chords with numerals, how much each numeral sounds,
    and its repeating loops."""
    key = parse_key(score.get("key"))
    if key is None:
        return {"key": score.get("key"), "mode": None, "chords": [], "share": [], "loops": []}
    tonic, mode = key
    chords = [c for c in score.get("chords", []) if c.get("label") != NO_CHORD and c.get("root") is not None]
    rows = [{"start": c["start"], "end": c["end"], "label": c["label"],
             "numeral": numeral(c["root"], c["quality"], tonic, mode)} for c in chords]
    seconds: Counter = Counter()
    for c in chords:
        seconds[triad_numeral(c["root"], c["quality"], tonic, mode)] += c["end"] - c["start"]
    total = sum(seconds.values()) or 1
    share = [{"numeral": n, "share": round(s / total, 3)} for n, s in seconds.most_common()]
    steps = progression_times(chords, tonic, mode)
    found = loops([n for n, _ in steps])
    return {"key": score.get("key"), "mode": mode, "chords": rows, "share": share,
            "loops": [{"loop": list(loop), "times": n, "at": first_round(steps, loop)} for loop, n in found.most_common()]}


def library_loops(theories: dict[str, dict], min_songs: int = 2) -> list[dict]:
    """Loops shared by several songs: [{"loop": [...], "mode": ..., "songs": [song ids, most repeats
    first], "at": [when each song first plays it]}]. Major and minor are kept apart: the same numeral is a
    different chord in each."""
    by_loop: dict[tuple, list[tuple[int, str, float | None]]] = {}
    for song, theory in theories.items():
        for item in theory["loops"]:
            by_loop.setdefault((theory.get("mode"), tuple(item["loop"])), []).append((item["times"], song, item.get("at")))
    shared = []
    for (mode, loop), songs in by_loop.items():
        if len(songs) >= min_songs:
            ranked = sorted(songs, key=lambda x: -x[0])
            shared.append({"loop": list(loop), "mode": mode, "songs": [s for _, s, _ in ranked], "at": [a for _, _, a in ranked]})
    return sorted(shared, key=lambda x: -len(x["songs"]))
