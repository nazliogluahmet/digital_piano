"""Learn when fingers lift, from songs whose falling-notes video shows the real key presses.

    uv run python scripts/train_keypress.py            # every song in out/ with a .video.json and .transcription.json
    uv run python scripts/train_keypress.py --dry-run  # compare the candidates, write nothing

For each such song: the audio transcription's notes (cleaned, hands assigned, as the pipeline has them) are
matched with the video's bars (vision.align); a matched bar's length is that note's true press. Three models
are compared on data they were not trained on (another song; with one song, the other half of it), with the
limits and the five-finger rule applied as in use (keypress.estimate_presses). The trees are kept unless the
plain ratio of the sound is better on that held-out data (presses within 0.2 s); the chosen one is trained on
everything and saved to src/pianoviz/data/keypress_model.json. More songs of different styles are what
improves it: with two, held-out accuracy is about 65 %, and it can only be as good as the styles it has seen.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge

from pianoviz.cleanup import clean_notes
from pianoviz.hands import assign_hands
from pianoviz.keypress import MODEL_FILE, Model, features, limits, place
from pianoviz.model import NoteEvent, PedalEvent
from pianoviz.vision import VideoNote, align

# small and regularized: across two very different songs (a slow ballad, a fast staccato piece) bigger trees
# were no better than a plain ratio, and these were (66 % against 64 % within 0.2 s, trained on one, tested on the other)
TREES = {"n_estimators": 80, "max_depth": 2, "learning_rate": 0.05, "subsample": 0.8, "min_samples_leaf": 40,
         "random_state": 0}


@dataclass
class Song:
    name: str
    notes: list[NoteEvent]
    pedals: list[PedalEvent]
    X: np.ndarray
    truth: dict[int, float]  # note index -> true press (s)


def load_songs(root: Path) -> list[Song]:
    songs = []
    for video_file in sorted(root.rglob("*.video.json")):
        stem = video_file.name.removesuffix(".video.json")
        t_file = video_file.with_name(f"{stem}.transcription.json")
        if not t_file.is_file():
            continue
        t = json.loads(t_file.read_text(encoding="utf-8"))
        notes = clean_notes([NoteEvent(**n) for n in t["notes"]])
        pedals = sorted((PedalEvent(**p) for p in t["pedals"]), key=lambda p: p.onset)
        assign_hands(notes)
        v = json.loads(video_file.read_text(encoding="utf-8"))
        video = [VideoNote(**{**n, "rgb": tuple(n["rgb"])}) for n in v["notes"]]
        al = align(video, notes)
        truth = {j: notes[j].onset + al.drift * (video[i].end - video[i].start) for i, j in al.pairs}
        songs.append(Song(stem, notes, pedals, features(notes, pedals), truth))
        print(f"{stem}: {len(notes)} notes, {len(truth)} with a true press", file=sys.stderr)
    return songs


def target(song: Song, idx) -> np.ndarray:
    return np.log(np.array([song.truth[i] - song.notes[i].onset for i in idx]) + 0.05)


def fit(kind: str, X: np.ndarray, y: np.ndarray, sound: np.ndarray):
    if kind == "ratio":
        return {"kind": "ratio", "ratio": float(np.median((np.exp(y) - 0.05) / np.maximum(sound, 1e-3)))}
    if kind == "linear":
        return Ridge(alpha=1.0).fit(X, y)
    return GradientBoostingRegressor(**TREES).fit(X, y)


def predict(model, X: np.ndarray) -> np.ndarray:
    if isinstance(model, dict):
        return Model(model).predict(X)
    return np.maximum(np.exp(model.predict(X)) - 0.05, 0.05)


def presses(song: Song, model) -> np.ndarray:
    """The presses estimate_presses would give with this model (limits and five fingers included)."""
    copies = [NoteEvent(n.pitch, n.onset, n.offset, n.velocity, n.hand) for n in song.notes]
    place(copies, limits(copies, song.pedals), predict(model, song.X))
    return np.array([n.press for n in copies])


def score(song: Song, press: np.ndarray, idx) -> dict:
    err = np.array([press[i] - song.truth[i] for i in idx])
    ae = np.abs(err)
    return {"n": len(idx), "median": float(np.median(ae)), "within_0.1": float(np.mean(ae <= 0.1)),
            "within_0.2": float(np.mean(ae <= 0.2)), "late": float(np.mean(err > 0.2)), "early": float(np.mean(err < -0.2))}


def held_six(song: Song, press: np.ndarray, t0: float, t1: float) -> float:
    """Share of the time in [t0, t1) with six or more keys down."""
    events = sorted([(n.onset, 1) for n in song.notes] + [(p, -1) for p in press])
    held, last, total, six = 0, t0, 0.0, 0.0
    for t, d in events:
        a, b = max(last, t0), min(t, t1)
        if b > a and held > 0:
            total += b - a
            six += (b - a) if held >= 6 else 0.0
        held += d
        last = t
    return six / total if total else 0.0


def folds(songs: list[Song]):
    """(train rows, test song, test note indices, test time range) for each fold."""
    if len(songs) > 1:
        for k, s in enumerate(songs):
            yield [(o, sorted(o.truth)) for i, o in enumerate(songs) if i != k], s, sorted(s.truth), (0.0, 1e9)
        return
    s = songs[0]
    idx = sorted(s.truth, key=lambda i: s.notes[i].onset)
    half = len(idx) // 2
    middle = s.notes[idx[half]].onset
    yield [(s, idx[:half])], s, idx[half:], (middle, 1e9)
    yield [(s, idx[half:])], s, idx[:half], (0.0, middle)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default="out", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    songs = load_songs(args.root)
    if not songs:
        sys.exit("no song with both a .video.json and a .transcription.json")
    print(f"\n{'model':<8} {'fold':<26} {'median':>7} {'<=0.1s':>7} {'<=0.2s':>7} {'late':>6} {'early':>6} {'6+ keys':>8}")
    results: dict[str, list[float]] = {}
    for kind in ("ratio", "linear", "trees"):
        for train, test, idx, (t0, t1) in folds(songs):
            X = np.vstack([s.X[rows] for s, rows in train])
            y = np.concatenate([target(s, rows) for s, rows in train])
            model = fit(kind, X, y, X[:, 0])
            press = presses(test, model)
            r = score(test, press, idx)
            results.setdefault(kind, []).append(r["within_0.2"])
            print(f"{kind:<8} {test.name[:16] + (' 2nd half' if t0 > 0 else ' 1st half' if t1 < 1e9 else ''):<26} "
                  f"{r['median']:>6.2f}s {r['within_0.1']:>7.0%} {r['within_0.2']:>7.0%} {r['late']:>6.0%} {r['early']:>6.0%} "
                  f"{held_six(test, press, t0, t1):>8.0%}")
    mean = {k: float(np.mean(v)) for k, v in results.items()}
    best = max(mean.values())
    chosen = "trees" if mean["trees"] >= mean["ratio"] else "ratio"  # (linear is only a reference: not kept as JSON)
    print("\nwithin 0.2 s, held out:", ", ".join(f"{k} {v:.0%}" for k, v in mean.items()), f"-> {chosen}")
    X = np.vstack([s.X[sorted(s.truth)] for s in songs])
    y = np.concatenate([target(s, sorted(s.truth)) for s in songs])
    model = fit(chosen, X, y, X[:, 0])
    if chosen == "ratio":
        spec = model
    else:
        trees = []
        for est in model.estimators_[:, 0]:
            t = est.tree_
            trees.append({"left": t.children_left.tolist(), "right": t.children_right.tolist(), "feature": t.feature.tolist(),
                          "threshold": [float(v) for v in t.threshold], "value": [float(v) for v in t.value[:, 0, 0]]})
        spec = {"kind": "trees", "init": float(model.init_.predict(X[:1])[0]), "rate": TREES["learning_rate"],
                "depth": TREES["max_depth"], "trees": trees}
        mine = Model(spec).predict(X)
        theirs = np.maximum(np.exp(model.predict(X)) - 0.05, 0.05)
        assert np.allclose(mine, theirs, atol=1e-4), "the JSON evaluator must match scikit-learn"
    spec["trained_on"] = [s.name for s in songs]
    spec["notes"] = int(len(y))
    spec["held_out_within_0.2"] = round(mean[chosen], 3)
    if args.dry_run:
        print("dry run: nothing written")
        return
    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    MODEL_FILE.write_text(json.dumps(spec, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {MODEL_FILE} ({MODEL_FILE.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
