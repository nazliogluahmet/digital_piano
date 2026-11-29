"""Write every song's piano version (`<song>.piano.m4a`): the whole song re-played from its notes, both hands and
the pedal in one file. It is what the app's music bar plays first (the original recording only when a song has no
piano version), and the same sound as "Each hand" in a song's player. Nothing is transcribed again and a song
whose piano version is newer than its score is left alone, so it is safe to run again. About a minute for 86 songs.

    uv run python scripts/make_piano_versions.py [out-folder]
"""

import sys
import time
from pathlib import Path

from pianoviz.cli import SCORE_SUFFIX, write_piano_track_cached
from pianoviz.model import Score

for stream in (sys.stdout, sys.stderr):  # song titles hold characters a Windows console can't print
    stream.reconfigure(encoding="utf-8", errors="replace")

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("out")
scores = sorted(folder.rglob(f"*{SCORE_SUFFIX}"))
start, written, kept, failed = time.time(), 0, 0, []
for i, path in enumerate(scores, 1):
    stem = path.name[: -len(SCORE_SUFFIX)]
    try:
        did = write_piano_track_cached(Score.load(path), path.parent, stem)
    except Exception as e:  # noqa: BLE001 - one song must not stop the rest
        failed.append((path.as_posix(), repr(e)))
        print(f"[{i}/{len(scores)}] FAILED {path.as_posix()}: {e!r}", flush=True)
        continue
    written += did
    kept += not did
    print(f"[{i}/{len(scores)}] {'written' if did else 'already there'}: {stem}", flush=True)
print(f"\nDone in {time.time() - start:.0f} s: {written} written, {kept} already there, failed: {failed or 'none'}", flush=True)
sys.exit(1 if failed else 0)
