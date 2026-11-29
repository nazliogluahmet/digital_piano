"""How closely does the re-played song sound like the recording? (analysis by synthesis)

The notes are played through the synthesizer and compared with the recording in a way that ignores
the timbre of the two pianos, which differ: frame by frame, do the same pitches sound? Three numbers,
each from 0 (nothing in common) to 1 (the same):

- pitch:  the 88 piano keys' energy in each frame (constant-Q, in dB): are the same notes sounding?
- chroma: the same folded into 12 pitch classes: right notes, octave aside
- rhythm: the beats of the two (onset strength) line up

Each is scaled between a baseline and 1. The baseline is the same comparison against the generated
audio played backwards: the same notes in the wrong order, which is what a score that only got the key
and the busy moments right would still earn. The match is the mean of the three.

It needs no ground truth, so it works on any recording. It cannot see when a finger lifts under the
pedal (that changes no sound), and a synthesizer is not a piano: expect good transcriptions in the
0.8s and a flat, noisy recording lower.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np

from .audio import load_audio
from .model import Score
from .synth import render

SR = 22050
HOP = 1024  # 46 ms
TOP_DB = 50.0
SILENCE = 1e-3  # a frame this much quieter than the loudest isn't compared
A0_PITCH_CLASS = 9


@dataclass
class Match:
    pitch: float
    chroma: float
    rhythm: float

    @property
    def score(self) -> float:
        return float(np.mean([self.pitch, self.chroma, self.rhythm]))

    def to_dict(self) -> dict:
        return {"match": round(self.score, 3), "pitch": round(self.pitch, 3), "chroma": round(self.chroma, 3),
                "rhythm": round(self.rhythm, 3)}


def _cqt(y: np.ndarray) -> np.ndarray:
    return np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=librosa.note_to_hz("A0"), n_bins=88, bins_per_octave=12))


def _db(c: np.ndarray) -> np.ndarray:
    """Each frame's 88 keys in dB above a floor TOP_DB below the loudest, so 0 is silence."""
    return librosa.amplitude_to_db(c, ref=np.max, top_db=TOP_DB) + TOP_DB


def _chroma(c: np.ndarray) -> np.ndarray:
    """The 88 keys folded into 12 pitch classes (square-rooted first: loud bass notes don't swamp the rest)."""
    folded = np.zeros((12, c.shape[1]))
    for k in range(c.shape[0]):
        folded[(A0_PITCH_CLASS + k) % 12] += np.sqrt(c[k])
    return folded


def _cosine(a: np.ndarray, b: np.ndarray, weights: np.ndarray) -> float:
    """The weighted mean over frames of the cosine of the angle between a's and b's columns."""
    dot = (a * b).sum(0)
    norm = np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0)
    cos = np.where(norm > 0, dot / np.maximum(norm, 1e-12), 0.0)
    return float((cos * weights).sum() / max(weights.sum(), 1e-12))


def _onsets(db: np.ndarray) -> np.ndarray:
    return librosa.onset.onset_strength(S=db, sr=SR, hop_length=HOP)


def _correlation(a: np.ndarray, b: np.ndarray, slack: int = 2) -> float:
    """Pearson correlation of two onset curves, at the best offset of up to `slack` frames (92 ms)."""
    best = 0.0
    for lag in range(-slack, slack + 1):
        x, y = (a[lag:], b[:len(b) - lag]) if lag >= 0 else (a[:lag], b[-lag:])
        n = min(len(x), len(y))
        if n > 2 and x[:n].std() > 0 and y[:n].std() > 0:
            best = max(best, float(np.corrcoef(x[:n], y[:n])[0, 1]))
    return best


def _scores(original: np.ndarray, generated: np.ndarray) -> tuple[float, float, float]:
    """Raw pitch, chroma and rhythm similarity of two equally long CQTs."""
    n = min(original.shape[1], generated.shape[1])
    o, g = original[:, :n], generated[:, :n]
    energy = o.sum(0)
    weights = np.where(energy > SILENCE * energy.max(), energy, 0.0) if n else energy
    o_db, g_db = _db(o), _db(g)
    return (_cosine(o_db, g_db, weights), _cosine(_chroma(o), _chroma(g), weights),
            _correlation(_onsets(o_db), _onsets(g_db)))


def compare(original: np.ndarray, generated: np.ndarray) -> Match:
    """How well `generated` (mono, at SR) matches `original`, each number scaled against the same
    comparison with `generated` played backwards."""
    o, g = _cqt(original), _cqt(generated)
    n = min(o.shape[1], g.shape[1])
    o, g = o[:, :n], g[:, :n]
    raw = _scores(o, g)
    floor = _scores(o, g[:, ::-1])
    pitch, chroma, rhythm = (float(np.clip((r - b) / (1 - b), 0.0, 1.0)) for r, b in zip(raw, floor))
    return Match(pitch, chroma, rhythm)


def generated_audio(score: Score) -> np.ndarray:
    """The score played through the synthesizer: mono, at SR."""
    stereo = render(score.notes, score.pedals, None, SR)
    return stereo.mean(axis=1).astype(np.float32)


def match_score(score: Score, original: np.ndarray | None = None) -> Match:
    """How closely the score, played back, sounds like the recording it was made from."""
    if original is None:
        original = load_audio(score.source, sr=SR)
    return compare(original, generated_audio(score))


def match_file(score_path: Path, force: bool = False) -> dict:
    """match_score for a saved score, kept in <name>.match.json beside it and reused while neither the
    score nor the recording is newer. Returns the numbers (see Match.to_dict) plus the song's length."""
    score_path = Path(score_path)
    kept = score_path.with_name(score_path.name.removesuffix(".score.json") + ".match.json")
    audio = Path(Score.load(score_path).source)
    newest = max(score_path.stat().st_mtime, audio.stat().st_mtime if audio.is_file() else 0.0)
    if not force and kept.is_file() and kept.stat().st_mtime >= newest:
        return json.loads(kept.read_text(encoding="utf-8"))
    score = Score.load(score_path)
    result = {**match_score(score).to_dict(), "seconds": round(score.duration)}
    kept.write_text(json.dumps(result), encoding="utf-8")
    return result
