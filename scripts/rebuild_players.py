"""Write every song's player page again from its own score, so old players get the current player code.

A player is one self-contained file (the code is inside it), so a change to the player reaches a song only
when its page is written again. This does that for every song in out/ (or the folder given): no videos, nothing
transcribed again, the sound match and hand tracks as they are. About 10 seconds for 86 songs.

    uv run python scripts/rebuild_players.py [out-folder]
"""

import sys
import time
from pathlib import Path

from pianoviz.cli import SCORE_SUFFIX, main

for stream in (sys.stdout, sys.stderr):  # song titles hold characters a Windows console can't print
    stream.reconfigure(encoding="utf-8", errors="replace")

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("out")
scores = sorted(folder.rglob(f"*{SCORE_SUFFIX}"))
start, failed = time.time(), []
for i, score in enumerate(scores, 1):
    print(f"== [{i}/{len(scores)}] {score.as_posix()}", flush=True)
    try:
        main([str(score), "--no-video"])
    except SystemExit as e:
        if e.code not in (0, None):
            failed.append((score.as_posix(), e.code))
    except Exception as e:  # noqa: BLE001 - one song must not stop the rest
        failed.append((score.as_posix(), repr(e)))
print(f"\nDone: {len(scores) - len(failed)} of {len(scores)} players in {time.time() - start:.0f} s; failed: {failed or 'none'}", flush=True)
sys.exit(1 if failed else 0)
