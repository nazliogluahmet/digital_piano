"""Synthesize piano test songs with known notes and chords (ground truth for evaluation).

    uv run python scripts/make_test_song.py songs/synthetic

Writes <name>.wav, <name>.mid and <name>.truth.json for:
- test_song: 4/4, 100 BPM, C major, block and arpeggio bars, passing notes on beat 4
- waltz_song: 3/4, 76 BPM, Eb major, bass on beat 1 only, passing notes on beat 3
Uses the small GM soundfont bundled with pretty_midi and the tinysoundfont synth (dev dependency).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pretty_midi
import soundfile as sf

from pianoviz.model import NoteEvent, PedalEvent
from pianoviz.synth import render

SR = 44100
BPM = 100
BEAT = 60 / BPM
BAR = 4 * BEAT
LEAD = 1.0  # seconds of silence before the music

# (label, bass midi, left-hand beat-3 upper note, right-hand chord tones (midi), texture)
PROGRESSION = [
    ("C", 36, 43, [60, 64, 67], "block"),
    ("Am", 45, 52, [60, 64, 69], "arp"),
    ("F", 41, 48, [60, 65, 69], "block"),
    ("G", 43, 50, [59, 62, 67], "arp"),
    ("C/E", 40, 43, [60, 64, 67], "block"),
    ("Dm7", 38, 45, [60, 62, 65, 69], "arp"),
    ("G7", 43, 50, [59, 62, 65, 67], "block"),
    ("Cmaj7", 36, 43, [59, 64, 67, 72], "arp"),
    ("Am7", 45, 52, [60, 64, 67, 69], "block"),
    ("Em", 40, 47, [59, 64, 67], "arp"),
    ("F", 41, 48, [60, 65, 69], "block"),
    ("G/B", 47, 50, [62, 67, 71], "arp"),
    ("Csus4", 36, 43, [60, 65, 67], "block"),
    ("C", 36, 43, [60, 64, 67, 72], "block"),
]
# melody passing tones on beat 4 of some bars (non-chord tones on purpose)
PASSING = {0: 74, 2: 79, 4: 74, 8: 71, 10: 76}

# Second song: 3/4 waltz in Eb major (flat spelling), slower, bass only on beat 1.
WALTZ_BPM = 76
WALTZ_BEAT = 60 / WALTZ_BPM
WALTZ_BAR = 3 * WALTZ_BEAT
# (label, bass midi, chord tones played on beats 2 and 3)
WALTZ_PROGRESSION = [
    ("Eb", 39, [55, 58, 63]), ("Cm", 36, [55, 60, 63]), ("Ab", 44, [56, 60, 63]), ("Bb7", 46, [56, 62, 65]),
    ("Eb/G", 43, [55, 58, 63]), ("Fm7", 41, [56, 60, 63]), ("Bb", 46, [58, 62, 65]), ("Eb", 39, [55, 58, 63]),
    ("Ab", 44, [56, 60, 63]), ("Abm", 44, [56, 59, 63]), ("Eb/Bb", 46, [55, 58, 63]), ("Bb7", 46, [56, 62, 65]),
    ("Cm", 36, [55, 60, 63]), ("Ab", 44, [56, 60, 63]), ("Bb", 46, [58, 62, 65]), ("Eb", 39, [55, 58, 63]),
]
# melody passing tones on beat 3 (non-chord tones on purpose)
WALTZ_PASSING = {0: 77, 2: 82, 5: 79, 8: 82, 12: 77}


def build() -> tuple[pretty_midi.PrettyMIDI, list[dict]]:
    pm = pretty_midi.PrettyMIDI(initial_tempo=BPM)
    piano = pretty_midi.Instrument(program=0, name="Piano")
    chords = []
    for bar, (label, bass, lh_upper, rh, texture) in enumerate(PROGRESSION):
        t = LEAD + bar * BAR
        chords.append({"start": t, "end": t + BAR, "label": label})
        # left hand: bass on 1, bass + a chord tone above it on 3
        piano.notes.append(pretty_midi.Note(88, bass, t, t + 2 * BEAT - 0.05))
        piano.notes.append(pretty_midi.Note(72, bass, t + 2 * BEAT, t + 4 * BEAT - 0.05))
        piano.notes.append(pretty_midi.Note(68, lh_upper, t + 2 * BEAT, t + 4 * BEAT - 0.05))
        if texture == "block":
            for p in rh:
                piano.notes.append(pretty_midi.Note(78, p, t, t + 2 * BEAT - 0.05))
                piano.notes.append(pretty_midi.Note(70, p, t + 2 * BEAT, t + 3 * BEAT - 0.05))
        else:  # eighth-note arpeggio up and down
            pattern = rh + rh[-2:0:-1]
            for k in range(8):
                p = pattern[k % len(pattern)]
                piano.notes.append(pretty_midi.Note(74, p, t + k * BEAT / 2, t + (k + 1) * BEAT / 2 - 0.02))
        top = max(rh) + 12 if max(rh) < 72 else max(rh)
        if bar in PASSING:
            piano.notes.append(pretty_midi.Note(84, top, t, t + 3 * BEAT - 0.05))
            piano.notes.append(pretty_midi.Note(80, PASSING[bar], t + 3 * BEAT, t + 4 * BEAT - 0.05))
        # sustain pedal for most of each bar
        piano.control_changes.append(pretty_midi.ControlChange(64, 127, t + 0.05))
        piano.control_changes.append(pretty_midi.ControlChange(64, 0, t + BAR - 0.1))
    pm.instruments.append(piano)
    return pm, chords


def build_waltz() -> tuple[pretty_midi.PrettyMIDI, list[dict]]:
    pm = pretty_midi.PrettyMIDI(initial_tempo=WALTZ_BPM)
    piano = pretty_midi.Instrument(program=0, name="Piano")
    chords = []
    B = WALTZ_BEAT
    for bar, (label, bass, chord) in enumerate(WALTZ_PROGRESSION):
        t = LEAD + bar * WALTZ_BAR
        chords.append({"start": t, "end": t + WALTZ_BAR, "label": label})
        # oom-pah-pah: bass on 1, chord on 2 and 3
        piano.notes.append(pretty_midi.Note(85, bass, t, t + B - 0.05))
        for beat in (1, 2):
            for p in chord:
                piano.notes.append(pretty_midi.Note(65, p, t + beat * B, t + (beat + 1) * B - 0.05))
        top = max(chord) + 12
        if bar in WALTZ_PASSING:
            piano.notes.append(pretty_midi.Note(80, top, t, t + 2 * B - 0.05))
            piano.notes.append(pretty_midi.Note(78, WALTZ_PASSING[bar], t + 2 * B, t + 3 * B - 0.05))
        else:
            piano.notes.append(pretty_midi.Note(80, top, t, t + 3 * B - 0.05))
        piano.control_changes.append(pretty_midi.ControlChange(64, 127, t + 0.05))
        piano.control_changes.append(pretty_midi.ControlChange(64, 0, t + WALTZ_BAR - 0.1))
    pm.instruments.append(piano)
    return pm, chords


def synthesize(pm: pretty_midi.PrettyMIDI, tail: float = 2.0) -> np.ndarray:
    notes, pedals = load_midi_object(pm)
    return render(notes, pedals, sr=SR, tail=tail)


def load_midi_object(pm: pretty_midi.PrettyMIDI) -> tuple[list[NoteEvent], list[PedalEvent]]:
    inst = pm.instruments[0]
    notes = [NoteEvent(n.pitch, n.start, n.end, n.velocity) for n in inst.notes]
    cc = sorted((c.time, c.value) for c in inst.control_changes if c.number == 64)
    pedals = [PedalEvent(on, off) for (on, _), (off, _) in zip(cc[::2], cc[1::2])]
    return notes, pedals


def write_song(out: Path, name: str, pm: pretty_midi.PrettyMIDI, chords: list[dict], meter: int) -> None:
    notes = [
        {"pitch": n.pitch, "onset": n.start, "offset": n.end, "velocity": n.velocity}
        for n in sorted(pm.instruments[0].notes, key=lambda n: (n.start, n.pitch))
    ]
    truth = json.dumps({"meter": meter, "notes": notes, "chords": chords}, indent=1)
    truth_path, wav_path = out / f"{name}.truth.json", out / f"{name}.wav"
    if wav_path.is_file() and truth_path.is_file() and truth_path.read_text() == truth:
        print(f"{wav_path} unchanged")  # keeps its mtime, so pianoviz's transcription cache stays valid
        return
    pm.write(str(out / f"{name}.mid"))
    sf.write(wav_path, synthesize(pm), SR)
    truth_path.write_text(truth)
    print(f"wrote {wav_path} ({len(notes)} notes, {len(chords)} chords)")


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "songs/synthetic")
    out.mkdir(parents=True, exist_ok=True)
    write_song(out, "test_song", *build(), meter=4)
    write_song(out, "waltz_song", *build_waltz(), meter=3)


if __name__ == "__main__":
    main()
