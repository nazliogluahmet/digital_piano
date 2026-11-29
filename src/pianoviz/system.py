"""Keeping the computer awake through a long run (Windows; elsewhere nothing happens).

A 2-hour recording takes about as long to process; if Windows goes to sleep meanwhile, the run just
stops until someone wakes the laptop. While processing, pianoviz asks Windows not to sleep. The
screen may still turn off, and the request ends with the run.
"""

from __future__ import annotations

import contextlib
import subprocess
import sys

# The app has no console of its own (it runs under pythonw), so every console program it starts, such as
# ffmpeg, would open a command prompt window for the moment it runs. Start them with this flag.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _set_state(flags: int) -> None:
    import ctypes

    ctypes.windll.kernel32.SetThreadExecutionState(flags)


@contextlib.contextmanager
def keep_awake():
    """Inside, Windows doesn't put the computer to sleep for being idle."""
    if sys.platform != "win32":
        yield
        return
    _set_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield
    finally:
        _set_state(ES_CONTINUOUS)  # back to normal
