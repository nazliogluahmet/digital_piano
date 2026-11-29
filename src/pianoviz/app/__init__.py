"""The pianoviz app: a window with your song library (later: generating, practice history, theory).

`uv run pianoviz --app` or the desktop shortcut (`uv run pianoviz --app-shortcut`) opens it.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from .server import DEFAULT_PORT, App, make_server, serve_in_background

DATA_DIR = Path("data")


def run(out_root: Path = Path("out"), data_dir: Path = DATA_DIR, port: int = DEFAULT_PORT) -> None:
    """Start the local server and show the window; everything stops when the window closes."""
    from .window import open_window

    app = App(out_root, data_dir)
    server, url = make_server(app, port)
    serve_in_background(server)
    print(f"pianoviz app at {url} (library: {app.out_root})", file=sys.stderr)
    threading.Thread(target=_refresh_players, args=(app.out_root,), daemon=True).start()
    try:
        open_window(url, Path(data_dir), busy=app.jobs.busy)
    finally:
        server.shutdown()
        app.close()  # a running job stops here and continues next time


def _refresh_players(out_root: Path) -> None:
    """Songs' player pages written by an older player get the current one (each page carries its own code)."""
    from ..render.web import refresh_players

    try:
        written = refresh_players(out_root)
        if written:
            print(f"{len(written)} player pages brought up to date", file=sys.stderr)
    except Exception as e:  # never stop the app for it
        print(f"players not refreshed: {e}", file=sys.stderr)
