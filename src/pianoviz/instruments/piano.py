"""88-key piano geometry."""

from __future__ import annotations

from dataclasses import dataclass, field

BLACK_PCS = frozenset({1, 3, 6, 8, 10})
# Real black keys are not centred on the white-key gap; offsets in white-key widths.
_BLACK_OFFSET = {1: -0.10, 3: 0.10, 6: -0.12, 8: 0.0, 10: 0.12}
BLACK_WIDTH = 0.58  # fraction of a white key


def is_black(pitch: int) -> bool:
    return pitch % 12 in BLACK_PCS


@dataclass
class KeyboardLayout:
    width: int
    lowest: int = 21
    highest: int = 108
    white_width: float = field(init=False)
    _spans: dict[int, tuple[int, int]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        whites = [p for p in range(self.lowest, self.highest + 1) if not is_black(p)]
        self.white_width = self.width / len(whites)
        ww = self.white_width
        self._spans = {}
        index = {p: i for i, p in enumerate(whites)}
        for p in range(self.lowest, self.highest + 1):
            if not is_black(p):
                i = index[p]
                self._spans[p] = (round(i * ww), round((i + 1) * ww))
            else:
                # sits on the boundary after the white key below it
                centre = (index[p - 1] + 1 + _BLACK_OFFSET[p % 12]) * ww
                half = BLACK_WIDTH * ww / 2
                self._spans[p] = (round(centre - half), round(centre + half))

    def span(self, pitch: int) -> tuple[int, int]:
        return self._spans[pitch]

    def white_keys(self) -> list[int]:
        return [p for p in range(self.lowest, self.highest + 1) if not is_black(p)]

    def black_keys(self) -> list[int]:
        return [p for p in range(self.lowest, self.highest + 1) if is_black(p)]


@dataclass
class Piano:
    name: str = "piano"
    lowest: int = 21
    highest: int = 108

    def layout(self, width: int) -> KeyboardLayout:
        return KeyboardLayout(width, self.lowest, self.highest)
