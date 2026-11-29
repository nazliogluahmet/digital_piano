"""Interactive web player: one self-contained HTML page per song.

The page inlines src/pianoviz/web/{player.html,player.css} plus the JS modules and the score, and
plays a copy of the audio placed next to it, so it opens from the file system with no server or
build. Pages opened from file:// cannot load separate module files, so the modules are bundled:
concatenated into one module script with their relative imports removed.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

from ..audio import extract_audio
from ..model import Score

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
BROWSER_AUDIO = {".mp3", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac"}
# dependencies first; top-level names must be unique across these files
JS_BUNDLE = ("theory.js", "midi.js", "practice.js", "take.js", "metronome.js", "reference.js", "transpose.js", "player.js")
# Each page carries a fingerprint of the player it was written by: a page with another one is refreshed (refresh_players)
_BUILD = re.compile(r'<meta name="pianoviz-build" content="([0-9a-f]*)">')
_AUDIO = re.compile(r'<audio id="audio" src="([^"]*)"')
SCORE_SUFFIX = ".score.json"
_RELATIVE_IMPORT = re.compile(r"^import\s[^;]*?\sfrom\s*[\"']\./[^\"']+[\"'];?[ \t]*\n?", re.M | re.S)


def bundle_js() -> str:
    parts = []
    for name in JS_BUNDLE:
        code = _RELATIVE_IMPORT.sub("", (WEB_DIR / name).read_text(encoding="utf-8"))
        parts.append(f"// ---- {name} ----\n{code}")
    return "\n".join(parts)


def player_build() -> str:
    """A fingerprint of the player's code (page, style, scripts): a page carrying another was written by an older player."""
    digest = hashlib.sha1()
    for name in ("player.html", "player.css", *JS_BUNDLE):
        digest.update((WEB_DIR / name).read_bytes())
    return digest.hexdigest()[:12]


def build_player_html(score: Score, audio_src: str, title: str, hand_tracks: dict[str, str] | None = None) -> str:
    template = (WEB_DIR / "player.html").read_text(encoding="utf-8")
    template = template.replace("<head>", f'<head>\n<meta name="pianoviz-build" content="{player_build()}">', 1)
    data = json.dumps(score.to_dict(), separators=(",", ":")).replace("</", "<\\/")
    # Filled in this order, and none of the inserted texts contains a later placeholder.
    for token, value in (
        ("/*__CSS__*/", (WEB_DIR / "player.css").read_text(encoding="utf-8")),
        ("__TITLE__", html.escape(title)),
        ("__AUDIO_SRC__", html.escape(audio_src, quote=True)),
        ("__SCORE_JSON__", data),
        ("__HANDS_JSON__", json.dumps(hand_tracks or {}).replace("</", "<\\/")),
        ("/*__JS__*/", bundle_js()),
    ):
        template = template.replace(token, value, 1)
    return template


def write_live_page(out_dir: Path) -> Path:
    """The player with no song: your keys, your chord and notes rising as you play."""
    path = out_dir / "live.html"
    path.write_text(build_player_html(Score(source="live", duration=0.0), "", "live"), encoding="utf-8")
    return path


def write_player(score: Score, out_dir: Path, stem: str) -> Path:
    """Write <stem>.html into out_dir with the song's audio beside it.

    Browser-playable audio files are copied as they are; anything else (a video, an odd container)
    has its audio track extracted to <stem>.m4a, so a 200 MB video becomes a few MB of audio.
    """
    src = Path(score.source)
    audio_name = ""
    if not src.is_file():
        print(f"warning: audio {src} not found; the player will run silently", file=sys.stderr)
    elif src.suffix.lower() in BROWSER_AUDIO:
        audio_name = f"{stem}{src.suffix.lower()}"
        dest = out_dir / audio_name
        if not dest.exists() or (not dest.samefile(src) and dest.stat().st_size != src.stat().st_size):
            shutil.copy2(src, dest)
    else:
        audio_name = f"{stem}.m4a"
        dest = out_dir / audio_name
        if not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime:
            extract_audio(src, dest)
    path = out_dir / f"{stem}.html"
    path.write_text(build_player_html(score, urllib.parse.quote(audio_name), stem, _hand_tracks(out_dir, stem)),
                    encoding="utf-8")
    return path


def _hand_tracks(out_dir: Path, stem: str) -> dict[str, str] | None:
    """The song re-played per hand, if rendered (see synth.write_hand_tracks): both, or none."""
    from ..synth import HAND_TRACKS

    hands = {h: f"{stem}.{name}.m4a" for h, name in HAND_TRACKS.items()}
    hands = {h: urllib.parse.quote(f) for h, f in hands.items() if (out_dir / f).is_file()}
    return hands if len(hands) == 2 else None


def refresh_players(out_root: Path) -> list[Path]:
    """Write again every player page under `out_root` that an older player wrote (the code is inside each page, so
    a change to the player reaches a song only this way), from the score beside it, keeping the audio it plays.
    Nothing is transcribed or rendered. Returns the pages written."""
    build = player_build()
    written = []

    def stale(page: Path) -> str | None:  # the page's text, if it needs writing again
        text = page.read_text(encoding="utf-8")
        m = _BUILD.search(text)
        return None if m and m.group(1) == build else text

    for score_path in sorted(Path(out_root).rglob(f"*{SCORE_SUFFIX}")):
        stem = score_path.name[: -len(SCORE_SUFFIX)]
        page = score_path.with_name(f"{stem}.html")
        try:
            if not page.is_file() or (text := stale(page)) is None:
                continue
            audio = _AUDIO.search(text)
            new = build_player_html(Score.load(score_path), html.unescape(audio.group(1)) if audio else "", stem,
                                    _hand_tracks(page.parent, stem))
            _write_atomically(page, new)
            written.append(page)
        except (OSError, ValueError, TypeError) as e:  # one song must not stop the rest
            print(f"player not refreshed: {page}: {e}", file=sys.stderr)
    live = Path(out_root) / "live" / "live.html"
    try:
        if live.is_file() and stale(live) is not None:
            _write_atomically(live, build_player_html(Score(source="live", duration=0.0), "", "live"))
            written.append(live)
    except OSError as e:
        print(f"player not refreshed: {live}: {e}", file=sys.stderr)
    return written


def _write_atomically(path: Path, text: str) -> None:
    """So a page opened while it is being written is the old one or the new one, never half of it."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
