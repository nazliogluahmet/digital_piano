"""The animation examples: a short clip of one song in each look, and a page to compare them.

The song is rendered once per look (plain, each effect alone, all together) over the same few
seconds, so the clips differ only in what the effect adds. Writes <out_dir>/examples.html.
"""

from __future__ import annotations

import html
import sys
from pathlib import Path

import numpy as np

from ..model import Score
from .effects import EFFECTS
from .video import RenderOptions, render_video

EXAMPLE_HEIGHT = 720  # enough to judge a look; a full-size render takes twice as long

# (file name, title, what it shows, effects)
LOOKS = [
    ("0-plain", "Plain", "How the videos look today.", ()),
    ("1-glow", "Glow", EFFECTS["glow"].capitalize() + ".", ("glow",)),
    ("2-key-press", "Key press", EFFECTS["press"].capitalize() + ".", ("press",)),
    ("3-sparks", "Sparks", EFFECTS["sparks"].capitalize() + ".", ("sparks",)),
    ("4-rounded-bars", "Rounded bars", EFFECTS["rounded"].capitalize() + ".", ("rounded",)),
    ("5-loudness-colour", "Loudness colour", EFFECTS["loudness"].capitalize() + ".", ("loudness",)),
    ("6-all-together", "All together", "Every look at once.", tuple(EFFECTS)),
]

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Animation examples · pianoviz</title>
<style>
:root {{ color-scheme: dark; --bg:#10121a; --panel:#0b0c12; --text:#eceef4; --dim:#868ca0; --rule:#282c3a; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:15px/1.45 "Segoe UI",system-ui,sans-serif; }}
main {{ max-width:1400px; margin:0 auto; padding:24px 16px 48px; }}
h1 {{ font-size:22px; margin:0 0 4px; }}
p.lead {{ color:var(--dim); margin:0 0 16px; max-width:70ch; }}
.bar {{ display:flex; gap:8px; margin:0 0 20px; }}
button {{ background:#1c1f2b; color:var(--text); border:1px solid var(--rule); border-radius:6px; padding:7px 12px; font:inherit; cursor:pointer; }}
button:hover {{ border-color:var(--dim); }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(420px,1fr)); gap:20px; }}
figure {{ margin:0; background:var(--panel); border:1px solid var(--rule); border-radius:8px; overflow:hidden; }}
video {{ display:block; width:100%; background:#000; }}
figcaption {{ padding:10px 12px; }}
figcaption b {{ font-size:16px; }}
figcaption span {{ display:block; color:var(--dim); }}
</style></head>
<body><main>
<h1>Animation examples</h1>
<p class="lead">{song}, {span}. The same moment in each look. Tell me which you like (one or several),
and what to change. The clips start muted; use a clip's own volume control to hear it.</p>
<div class="bar"><button id="play">▶ Play all together</button><button id="pause">❚❚ Pause all</button></div>
<div class="grid">
{figures}
</div>
<script>
const clips = [...document.querySelectorAll("video")];
document.getElementById("play").onclick = () => clips.forEach((v) => {{ v.currentTime = 0; v.play(); }});
document.getElementById("pause").onclick = () => clips.forEach((v) => v.pause());
</script>
</main></body></html>
"""


def busiest_window(score: Score, seconds: float) -> float:
    """Start of the stretch of `seconds` with the most notes, leaving out the first and last 5 % of the
    song (introductions and endings are quiet)."""
    onsets = np.sort(np.array([n.onset for n in score.notes]))
    if not len(onsets) or score.duration <= seconds:
        return 0.0
    lo, hi = score.duration * 0.05, score.duration * 0.95 - seconds
    if hi <= lo:
        return max(0.0, (score.duration - seconds) / 2)
    starts = np.arange(lo, hi, 0.5)
    counts = np.searchsorted(onsets, starts + seconds) - np.searchsorted(onsets, starts)
    return float(starts[int(np.argmax(counts))])


def _clock(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def write_examples(score: Score, out_dir: Path, start: float | None = None, seconds: float = 10.0,
                   height: int = EXAMPLE_HEIGHT, fps: int = 30) -> Path:
    """Render every look over [start, start + seconds) of the song and write the page that shows them.
    `start` defaults to the busiest stretch. Returns the page's path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    start = busiest_window(score, seconds) if start is None else start
    end = min(start + seconds, score.duration)
    width = round(height * 16 / 9 / 2) * 2
    title = Path(score.source).stem
    figures = []
    for name, label, what, effects in LOOKS:
        print(f"Rendering {name} ({width}x{height})...", file=sys.stderr)
        opts = RenderOptions(width=width, height=height, fps=fps, start=start, end=end, lead_in=0.0, tail=0.5,
                             effects=frozenset(effects), title=title)
        render_video(score, out_dir / f"{name}.mp4", opts)
        figures.append(
            f'<figure><video src="{name}.mp4" controls loop muted preload="metadata"></video>'
            f"<figcaption><b>{html.escape(label)}</b><span>{html.escape(what)}</span></figcaption></figure>"
        )
    page = out_dir / "examples.html"
    page.write_text(PAGE.format(song=html.escape(title), span=f"{_clock(start)} to {_clock(end)}",
                                figures="\n".join(figures)), encoding="utf-8")
    return page
