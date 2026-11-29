"""Index page for a recording split into songs: one row per part, linking its player and video.

Rewritten after every part, so the songs already done can be opened while a long run continues.
"""

from __future__ import annotations

import html
import urllib.parse
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PartRow:
    number: int
    start: float
    end: float
    player: str | None = None  # path relative to the index page
    video: str | None = None
    key: str | None = None
    tempo: float | None = None
    meter: int | None = None
    notes: int | None = None
    first_chords: str = ""  # e.g. "Ab Fm Eb Db"
    title: str = ""  # the song's name, when a song list was given


def _clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _link(path: str | None, text: str) -> str:
    if not path:
        return '<span class="dim">–</span>'
    return f'<a href="{html.escape(urllib.parse.quote(path), quote=True)}">{text}</a>'


def write_index(root: Path, title: str, parts: list[PartRow], total: int) -> Path:
    named = any(p.title for p in parts)
    rows = []
    for p in parts:
        info = " · ".join(x for x in (p.key, f"{round(p.tempo)} BPM" if p.tempo else None,
                                       f"{p.meter}/4" if p.meter else None) if x)
        song = f"<td>{_link(p.player, html.escape(p.title))}</td>" if named else ""
        rows.append(
            f"<tr><td>{p.number}</td>{song}<td>{_clock(p.start)} – {_clock(p.end)}</td>"
            f"<td>{_clock(p.end - p.start)}</td><td>{html.escape(info) or '…'}</td>"
            f"<td>{p.notes if p.notes is not None else '…'}</td><td class=\"chords\">{html.escape(p.first_chords)}</td>"
            f"<td>{_link(p.player, 'Play')}</td><td>{_link(p.video, 'Video')}</td></tr>"
        )
    pending = total - len(parts)
    status = f"{len(parts)} of {total} songs done" + (f" · {pending} still processing" if pending else "")
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · pianoviz</title>
<style>
:root {{ color-scheme: dark; }}
body {{ margin: 0; padding: 24px 16px; background: #10121a; color: #eceef4;
       font: 15px/1.5 "DejaVu Sans", "Segoe UI", system-ui, sans-serif; }}
main {{ max-width: 1100px; margin: 0 auto; }}
h1 {{ font-size: 22px; margin: 0 0 4px; }}
.dim, .status {{ color: #868ca0; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #282c3a; }}
th {{ color: #868ca0; font-weight: normal; }}
td {{ font-variant-numeric: tabular-nums; }}
td.chords {{ color: #868ca0; }}
a {{ color: #56c4f8; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
.wrap {{ overflow-x: auto; }}
</style></head>
<body><main>
<h1>{html.escape(title)}</h1>
<div class="status">{status}</div>
<div class="wrap"><table>
<tr><th>#</th>{"<th>Song</th>" if named else ""}<th>Time in recording</th><th>Length</th><th>Key · tempo</th><th>Notes</th><th>Opening chords</th><th></th><th></th></tr>
{chr(10).join(rows)}
</table></div>
</main></body></html>
"""
    path = root / "index.html"
    path.write_text(page, encoding="utf-8")
    return path
