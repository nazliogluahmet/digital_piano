"""How plausible are the key presses across the library? (There is no truth for most songs; a hand has
five fingers, so this looks at how many keys are down at once, against how many are sounding.)

    uv run python scripts/keypress_eval.py          # every song in out/; writes out/keypress.csv
    uv run python scripts/keypress_eval.py out/<set>

For each song: the share of the time with 6 or more keys down (pressed) and sounding, the most keys down in
one hand, and where the presses came from (seen: the pedal was up; estimated; and how many the pedal bounds).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from pianoviz.keypress import limits
from pianoviz.model import NoteEvent, Score


def share_at_least(notes: list[NoteEvent], end, k: int) -> float:
    events = sorted([(n.onset, 1) for n in notes] + [(end(n), -1) for n in notes])
    held, last, total, many = 0, events[0][0] if events else 0.0, 0.0, 0.0
    for t, d in events:
        if held > 0:
            total += t - last
            many += (t - last) if held >= k else 0.0
        held += d
        last = t
    return many / total if total else 0.0


def most_in_a_hand(notes: list[NoteEvent]) -> int:
    best = 0
    for h in ("L", "R"):
        mine = [n for n in notes if n.hand == h]
        events = sorted([(n.onset, 1) for n in mine] + [(n.released, -1) for n in mine])
        held = 0
        for _, d in events:
            held += d
            best = max(best, held)
    return best


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
    rows = []
    for path in sorted(root.rglob("*.score.json")):
        s = Score.load(path)
        if not s.notes:
            continue
        lim = limits(s.notes, s.pedals)
        known = sum(n.press is not None for n in s.notes)
        rows.append({
            "song": path.name.removesuffix(".score.json"), "notes": len(s.notes), "with_press": known,
            "pressed_6plus": round(share_at_least(s.notes, lambda n: n.released, 6), 3),
            "sounding_6plus": round(share_at_least(s.notes, lambda n: n.offset, 6), 3),
            "most_in_a_hand": most_in_a_hand(s.notes),
            "seen": int(lim.observed.sum()), "pedal_bounds": int(lim.held.sum()),
            "pedal_down": round(sum(p.offset - p.onset for p in s.pedals) / max(s.duration, 1e-9), 2),
        })
    rows.sort(key=lambda r: -r["pressed_6plus"])
    with (root / "keypress.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    pressed = sorted(r["pressed_6plus"] for r in rows)
    sounding = sorted(r["sounding_6plus"] for r in rows)
    m = len(rows) // 2
    print(f"{len(rows)} songs ({sum(r['with_press'] == r['notes'] for r in rows)} with presses for every note)")
    print(f"time with 6+ keys: pressed median {pressed[m]:.0%} (worst {pressed[-1]:.0%}), sounding median {sounding[m]:.0%} (worst {sounding[-1]:.0%})")
    print(f"most keys down in one hand: median {sorted(r['most_in_a_hand'] for r in rows)[m]}, worst {max(r['most_in_a_hand'] for r in rows)}")
    print("most keys at once (worst 5):")
    for r in rows[:5]:
        print(f"  {r['song'][:40]:<40} pressed 6+ {r['pressed_6plus']:.0%}  sounding 6+ {r['sounding_6plus']:.0%}  hand max {r['most_in_a_hand']}  pedal down {r['pedal_down']:.0%}")
    print(f"table: {root / 'keypress.csv'}")


if __name__ == "__main__":
    main()
