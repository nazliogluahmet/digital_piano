"""Compare a pianoviz score against ground truth from make_test_song.py.

    uv run python scripts/evaluate.py out/test_song/test_song.score.json songs/synthetic/test_song.truth.json
"""

from __future__ import annotations

import json
import sys

import mir_eval
import numpy as np

from pianoviz.model import Score


def _root(label: str) -> str:
    return label[:2] if len(label) > 1 and label[1] in "#b" else label[:1]


def _label_at(chords: list[dict], t: float) -> str | None:
    for c in chords:
        if c["start"] <= t < c["end"]:
            return c["label"]
    return None


def main() -> None:
    score = Score.load(sys.argv[1])
    truth = json.loads(open(sys.argv[2], encoding="utf-8").read())

    ref = truth["notes"]
    ref_iv = np.array([[n["onset"], n["offset"]] for n in ref])
    ref_hz = mir_eval.util.midi_to_hz(np.array([n["pitch"] for n in ref]))
    est_iv = np.array([[n.onset, n.offset] for n in score.notes])
    est_hz = mir_eval.util.midi_to_hz(np.array([n.pitch for n in score.notes]))
    p, r, f, _ = mir_eval.transcription.precision_recall_f1_overlap(
        ref_iv, ref_hz, est_iv, est_hz, onset_tolerance=0.05, offset_ratio=None
    )
    print(f"notes   ref {len(ref)}  est {len(score.notes)}  onset P {p:.3f}  R {r:.3f}  F1 {f:.3f}")

    est_chords = [{"start": c.start, "end": c.end, "label": c.label} for c in score.chords]
    times = np.arange(truth["chords"][0]["start"], truth["chords"][-1]["end"], 0.01)
    exact = root = 0
    for t in times:
        want, got = _label_at(truth["chords"], t), _label_at(est_chords, t)
        exact += want == got
        root += got is not None and want is not None and _root(want) == _root(got)
    print(f"chords  exact-label time accuracy {exact / len(times):.1%}  root accuracy {root / len(times):.1%}")
    print("\n  truth      estimated")
    for c in truth["chords"]:
        mid = (c["start"] + c["end"]) / 2
        segs = [e["label"] for e in est_chords if e["end"] > c["start"] + 0.05 and e["start"] < c["end"] - 0.05]
        mark = "ok" if _label_at(est_chords, mid) == c["label"] else "  "
        print(f"  {c['label']:<9} {mark} {' -> '.join(segs)}")


if __name__ == "__main__":
    main()
