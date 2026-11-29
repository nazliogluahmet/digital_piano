"""Heuristic left/right hand assignment.

Notes struck together (within CLUSTER_GAP) form a cluster. For each cluster every
split "lowest k notes -> left hand" is scored by distance to each hand's running
position, hand span (including notes the hand is still holding), and notes per hand.
Greedy, so a crossover passage can be misassigned, but it is stable and fast.
"""

from __future__ import annotations

from .model import NoteEvent

CLUSTER_GAP = 0.035
MAX_SPAN = 15  # semitones one hand can comfortably hold (about a minor 10th)
MAX_NOTES = 5
CENTER_SMOOTHING = 0.3


def assign_hands(notes: list[NoteEvent], left_start: float = 48.0, right_start: float = 72.0) -> None:
    """Set `hand` to "L" or "R" on every note in place."""
    order = sorted(range(len(notes)), key=lambda i: (notes[i].onset, notes[i].pitch))
    center = {"L": left_start, "R": right_start}
    held: dict[str, list[NoteEvent]] = {"L": [], "R": []}

    i = 0
    while i < len(order):
        t0 = notes[order[i]].onset
        j = i
        while j < len(order) and notes[order[j]].onset - t0 <= CLUSTER_GAP:
            j += 1
        cluster = sorted((notes[k] for k in order[i:j]), key=lambda n: n.pitch)
        i = j

        for hand in held:
            held[hand] = [n for n in held[hand] if n.released > t0 + 0.01]  # keys still down (not just ringing)

        best_k, best_cost = 0, float("inf")
        for k in range(len(cluster) + 1):
            groups = {"L": cluster[:k], "R": cluster[k:]}
            cost = 0.0
            for hand, new in groups.items():
                cost += sum(abs(n.pitch - center[hand]) for n in new)
                pitches = [n.pitch for n in new + held[hand]]
                if pitches:
                    cost += 10.0 * max(0, max(pitches) - min(pitches) - MAX_SPAN)
                    cost += 15.0 * max(0, len(pitches) - MAX_NOTES)
            left_all = [n.pitch for n in groups["L"] + held["L"]]
            right_all = [n.pitch for n in groups["R"] + held["R"]]
            if left_all and right_all and max(left_all) > min(right_all):
                cost += 8.0 * (max(left_all) - min(right_all))
            if cost < best_cost:
                best_k, best_cost = k, cost

        for hand, new in (("L", cluster[:best_k]), ("R", cluster[best_k:])):
            if not new:
                continue
            for n in new:
                n.hand = hand
            mean = sum(n.pitch for n in new) / len(new)
            center[hand] += CENTER_SMOOTHING * (mean - center[hand])
            held[hand].extend(new)
        # Keep the hands from drifting onto each other.
        if center["R"] - center["L"] < 7:
            mid = (center["R"] + center["L"]) / 2
            center["L"], center["R"] = mid - 3.5, mid + 3.5
