"""Tempo, beat, meter and downbeat estimation."""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np

from .audio import load_audio, probe
from .model import NoteEvent

SR = 22050
HOP = 512
METER_3_MARGIN = 1.5  # 3/4 needs this many times more gap votes than 4/4 to be chosen
BASS_PITCH = 55  # below G3 counts as bass for meter and downbeat finding
SLIP_PROB = 0.03  # chance per beat that the beat tracker inserted or dropped a beat
# Long recordings are beat-tracked block by block: librosa's whole-file spectrogram and
# tempogram would need many GB for hours of audio.
BLOCK_SECONDS = 600.0
BLOCK_CONTEXT = 10.0


def track_beats(
    y: np.ndarray, notes: list[NoteEvent], meter: int | None = None, sr: int = SR
) -> tuple[float, list[float], list[float], int]:
    """Return (tempo_bpm, beat_times, downbeat_times, meter) covering the whole of mono audio `y`.

    `meter=None` auto-detects 3 or 4 beats per bar.
    """
    duration = len(y) / sr
    tempo, beats = _beat_track(y, sr)
    beats = _extend_grid(beats, duration, tempo)
    downbeats, meter = downbeats_and_meter(beats, notes, meter)
    return tempo, [round(b, 4) for b in beats], [round(b, 4) for b in downbeats], meter


def track_beats_file(
    path: Path, notes: list[NoteEvent], meter: int | None = None, block: float = BLOCK_SECONDS
) -> tuple[float, list[float], list[float], int, float]:
    """track_beats for an audio file of any length; also returns its duration in seconds.

    Up to one block: decoded and tracked whole, as always. Longer: tracked block by block (each with
    some context), joined, and given one bar grid; the tempo is the overall median.
    """
    duration = probe(path).duration
    if duration <= block + BLOCK_CONTEXT:
        y = load_audio(path, sr=SR)
        return (*track_beats(y, notes, meter), len(y) / SR)
    found: list[np.ndarray] = []
    start = 0.0
    while start < duration:
        end = min(start + block, duration)
        view_start = max(0.0, start - BLOCK_CONTEXT)
        y = load_audio(path, sr=SR, start=view_start, duration=min(duration, end + BLOCK_CONTEXT) - view_start)
        _, beats = _beat_track(y, SR)
        beats = beats + view_start
        found.append(beats[(beats >= start) & (beats < end)])
        start = end
    beats = _join_beats(np.concatenate(found))
    period = float(np.median(np.diff(beats))) if len(beats) > 1 else 0.5
    tempo = 60.0 / period
    beats = _extend_grid(beats, duration, tempo)
    downbeats, meter = downbeats_and_meter(beats, notes, meter)
    return tempo, [round(b, 4) for b in beats], [round(b, 4) for b in downbeats], meter, duration


def display_tempo(tempo: float, chords: list, meter: int) -> float:
    """The tempo to show. In slow music the beat tracker often follows eighth notes (112 instead
    of 56 BPM); then chords typically last 8 or more of its beats. Halve the shown tempo in that case
    (4/4 only). The analysis keeps the finer beat grid, which it handles well."""
    if meter != 4 or tempo <= 100:
        return tempo
    lengths = [c.end - c.start for c in chords if c.label != "N.C."]
    if not lengths:
        return tempo
    beats_per_chord = float(np.median(lengths)) / (60.0 / tempo)
    return tempo / 2 if beats_per_chord >= 7.5 else tempo


def _beat_track(y: np.ndarray, sr: int) -> tuple[float, np.ndarray]:
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    tempo, beats = librosa.beat.beat_track(onset_envelope=env, sr=sr, hop_length=HOP, units="time", tightness=80)
    return float(np.atleast_1d(tempo)[0]), np.asarray(beats, dtype=float)


def _join_beats(beats: np.ndarray) -> np.ndarray:
    """Sorted beats with near-duplicates (the same beat found by two blocks) removed."""
    beats = np.sort(beats)
    if len(beats) < 3:
        return beats
    min_gap = 0.5 * float(np.median(np.diff(beats)))
    kept = [beats[0]]
    for b in beats[1:]:
        if b - kept[-1] >= min_gap:
            kept.append(b)
    return np.array(kept)


def downbeats_and_meter(
    beats: np.ndarray | list[float], notes: list[NoteEvent], meter: int | None = None
) -> tuple[list[float], int]:
    beats = np.asarray(beats, dtype=float)
    if meter is None:
        meter = estimate_meter(beats, notes)
    return _downbeats(beats, notes, meter), meter


def _extend_grid(beats: np.ndarray, duration: float, tempo: float) -> np.ndarray:
    """Extrapolate the beat grid to the start and end of the audio so every note falls in a beat."""
    if len(beats) < 2:
        period = 60.0 / tempo if tempo > 0 else 0.5
        return np.arange(0.0, duration, period)
    period = float(np.median(np.diff(beats)))
    head = np.arange(beats[0] - period, -1e-6, -period)[::-1]
    tail = np.arange(beats[-1] + period, duration, period)
    return np.concatenate([head, beats, tail])


def bass_entries(beats: np.ndarray, notes: list[NoteEvent]) -> np.ndarray:
    """True for beats where a bass note enters: the lowest note struck at the beat is below
    BASS_PITCH and lower than the previous beat's. Bass usually enters on beat 1 (and on beat 3 in 4/4)."""
    beats = np.asarray(beats, dtype=float)
    lowest = np.full(len(beats), np.inf)
    if len(beats) < 2:
        return np.zeros(len(beats), dtype=bool)
    for n in notes:
        if n.velocity < 20:
            continue
        i = int(np.clip(np.searchsorted(beats, n.onset), 1, len(beats) - 1))
        j = i if abs(beats[i] - n.onset) < abs(beats[i - 1] - n.onset) else i - 1
        lowest[j] = min(lowest[j], n.pitch)
    previous = np.concatenate([[np.inf], lowest[:-1]])
    return (lowest < BASS_PITCH) & (lowest < previous)


def estimate_meter(beats: np.ndarray, notes: list[NoteEvent]) -> int:
    """3 or 4 beats per bar, voted from the gaps (in beats) between bass entries.

    Gaps of 3 or 6 vote for 3/4; gaps of 2, 4 or 8 for 4/4. Voting on gaps rather than on one
    global bar phase survives the beat tracker inserting or dropping a beat during rubato.
    """
    gaps = np.diff(np.flatnonzero(bass_entries(beats, notes)))
    votes3 = int(np.isin(gaps, (3, 6)).sum())
    votes4 = int(np.isin(gaps, (2, 4, 8)).sum())
    return 3 if votes3 >= 4 and votes3 > METER_3_MARGIN * votes4 else 4


def _downbeats(beats: np.ndarray, notes: list[NoteEvent], meter: int) -> list[float]:
    """Downbeats from a beat-by-beat bar-position model that may slip a beat.

    Each beat advances the position in the bar by one; with probability SLIP_PROB it repeats or skips
    a position instead, so the bar phase re-locks to the bass after the beat tracker slips.
    """
    beats = np.asarray(beats, dtype=float)
    if len(beats) < meter or not notes:
        return list(beats[::meter])
    entries = bass_entries(beats, notes)
    # how likely a bass entry is at each bar position (4/4 bass often also enters on beat 3)
    entry_weight = np.full(meter, 0.1)
    entry_weight[0] = 1.0
    if meter == 4:
        entry_weight[2] = 0.5
    emit_entry = np.log(entry_weight / entry_weight.sum())
    pos = np.arange(meter)
    trans = np.full((meter, meter), -np.inf)  # trans[from, to]
    trans[pos, (pos + 1) % meter] = np.log(1 - 2 * SLIP_PROB)
    trans[pos, pos] = np.log(SLIP_PROB)
    trans[0, 0] = -np.inf  # an inserted beat lengthens the bar; it never repeats the downbeat
    trans[pos, (pos + 2) % meter] = np.logaddexp(trans[pos, (pos + 2) % meter], np.log(SLIP_PROB))
    delta = np.where(entries[0], emit_entry, 0.0)
    back = np.zeros((len(beats), meter), dtype=int)
    for i in range(1, len(beats)):
        cand = delta[:, None] + trans
        back[i] = np.argmax(cand, axis=0)
        delta = cand.max(axis=0) + (emit_entry if entries[i] else 0.0)
    path = np.zeros(len(beats), dtype=int)
    path[-1] = int(np.argmax(delta))
    for i in range(len(beats) - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    return list(beats[path == 0])
