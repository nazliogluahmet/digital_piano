"""Instrument interface: where the instrument-agnostic notes land on a drawn instrument.

Piano maps pitch -> key directly. A future guitar implementation will map each note to a
(string, fret) position with a fingering optimizer and provide its own fretboard renderer.
"""

from __future__ import annotations

from typing import Protocol


class Layout(Protocol):
    width: int

    def span(self, pitch: int) -> tuple[int, int]:
        """Horizontal pixel span [x0, x1) of the lane for `pitch`."""
        ...


class Instrument(Protocol):
    name: str
    lowest: int
    highest: int

    def layout(self, width: int) -> Layout: ...
