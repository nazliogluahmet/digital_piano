"""The sound match of every song in out/: how closely each one's notes, played back, sound like its recording.

    uv run python scripts/match_library.py            # all of out/ (about half a minute a song; kept songs are skipped)
    uv run python scripts/match_library.py out/<set>  # one folder
    uv run python scripts/match_library.py --force --baseline out/match.csv
        # compare everything again (after changing the synthesizer or the analysis) and list the songs that got worse

Writes <name>.match.json beside each score (see pianoviz.match) and a table, <folder>/match.csv, worst first.
"""

from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

from pianoviz.match import match_file
from pianoviz.model import Score


def load_baseline(path: Path) -> dict[str, float]:
    with path.open(encoding="utf-8") as f:
        return {f"{r['folder']}/{r['song']}": float(r["match"]) for r in csv.DictReader(f)}


def main() -> None:
    args = sys.argv[1:]
    force = "--force" in args
    baseline = None
    if "--baseline" in args:
        baseline = load_baseline(Path(args[args.index("--baseline") + 1]))
    paths = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--baseline")]
    root = Path(paths[0] if paths else "out")
    scores = sorted(root.rglob("*.score.json"))
    rows = []
    for i, path in enumerate(scores, 1):
        started = time.time()
        try:
            m = match_file(path, force=force)
        except Exception as e:  # one bad file must not stop the rest
            print(f"[{i}/{len(scores)}] {path.name}: failed: {e}", flush=True)
            continue
        rows.append({"song": path.name.removesuffix(".score.json"), "folder": path.parent.parent.name if path.parent.parent != root else "",
                     "seconds": m["seconds"], "match": m["match"], "pitch": m["pitch"], "chroma": m["chroma"], "rhythm": m["rhythm"]})
        print(f"[{i}/{len(scores)}] {rows[-1]['song'][:40]:<40} match {m['match']:.2f}  ({time.time() - started:.0f} s)", flush=True)
    if baseline:
        worse = sorted(((r["match"] - baseline[k], k) for r in rows if (k := f"{r['folder']}/{r['song']}") in baseline))
        drops = [(d, k) for d, k in worse if d < -0.02]
        print(f"\nagainst the baseline: {len(drops)} of {len(worse)} songs worse by more than 0.02"
              + (f", median change {worse[len(worse) // 2][0]:+.3f}" if worse else ""))
        for d, k in drops[:15]:
            print(f"  {d:+.2f}  {k}")
    rows.sort(key=lambda r: r["match"])
    with (root / "match.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["song", "folder", "seconds", "match", "pitch", "chroma", "rhythm"])
        w.writeheader()
        w.writerows(rows)
    if rows:
        values = sorted(r["match"] for r in rows)
        print(f"\n{len(rows)} songs: match median {values[len(values) // 2]:.2f}, lowest {values[0]:.2f}, highest {values[-1]:.2f}; table in {root / 'match.csv'}")


if __name__ == "__main__":
    main()
