"""The app's local web server: the library page, the song files (players, audio, video) and a small
JSON API. It listens on 127.0.0.1 only, so nothing outside this computer can reach it."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import __version__
from ..cli import SCORE_SUFFIX
from ..model import Score
from ..roman import library_loops, song_theory
from ..sheet import musicxml
from ..split import parse_timeline
from .db import Store
from .jobs import Jobs
from .library import Inputs, Library

WEB = Path(__file__).parent / "web"
PLAYER_WEB = Path(__file__).parent.parent / "web"
DEFAULT_PORT = 8765
CHUNK = 1 << 16
MAX_BODY = 20_000_000  # bytes; the biggest request is a recording of your playing (a few hundred KB)
# changes must carry this header: a web page elsewhere can't add it to a request to this server
# without the browser asking first, which this server never allows
CHANGE_HEADER = "X-Pianoviz"
TYPES = {".m4a": "audio/mp4", ".mp4": "video/mp4", ".js": "text/javascript", ".mid": "audio/midi",
         ".json": "application/json", ".ico": "image/x-icon", ".md": "text/markdown"}  # .md: the Book's chapters


class App:
    """What the request handler needs: the song library, recordings to process, jobs and the app's data."""

    def __init__(self, out_root: Path, data_dir: Path, songs_dir: Path = Path("songs"),
                 job_command: list[str] | None = None):
        self.out_root = Path(out_root).resolve()
        self.songs_dir = Path(songs_dir).resolve()
        self.data_dir = Path(data_dir)
        self.library = Library(self.out_root)
        self.inputs = Inputs(self.songs_dir, self.out_root)
        self.store = Store(Path(data_dir) / "pianoviz.db")
        self.jobs = Jobs(self.store, Path(data_dir) / "jobs", self.out_root, command=job_command)
        self._theories: dict[Path, tuple[float, dict]] = {}
        self._sheets: dict[Path, tuple[float, str]] = {}

    def close(self) -> None:
        self.jobs.stop()
        self.store.close()

    def _effects(self, body: dict) -> str:
        effects = str(body.get("effects") or "").strip()
        if effects:
            from ..render.effects import parse_effects  # imported when used: the video code is not needed to list songs

            effects = ",".join(sorted(parse_effects(effects)))  # a bad name is a ValueError: the form shows it
        return effects

    def add_job(self, body: dict) -> dict:
        """A job for a recording in the songs folder; a song list given with it is saved next to it.
        With "song" instead: a new video for a song you already have (from its score, nothing listened to again)."""
        if body.get("song"):
            song = self.library.get(str(body["song"]))
            if song is None:
                raise ValueError("choose a song from your library")
            return {"id": self.jobs.add(str((self.out_root / song.id).resolve()), True, False, None,
                                        self._effects(body), rerender=song.title)}
        path = self.inputs.resolve(str(body.get("file", "")))
        if path is None:
            raise ValueError("choose a recording from the songs folder")
        timeline_text = str(body.get("timeline") or "").strip()
        notes_from_video = bool(body.get("notes_from_video"))
        timeline = None
        if timeline_text:
            if notes_from_video:
                raise ValueError("reading notes from a video doesn't work with a song list yet")
            if not parse_timeline(timeline_text):
                raise ValueError("the song list has no start times (e.g. '1. Daddy 00:00')")
            saved = path.with_suffix(".txt")
            saved.write_text(timeline_text + "\n", encoding="utf-8")
            timeline = str(saved)
        job = self.jobs.add(str(path), bool(body.get("video")), notes_from_video, timeline, self._effects(body))
        return {"id": job}

    def save_recording(self, body: dict) -> dict:
        """Keep a recording of your playing: the .mid next to its song (recordings/), the summary in the database."""
        song = str(body["song"])
        score = (self.out_root / song).resolve()
        if not (song.endswith(SCORE_SUFFIX) and score.is_file() and score.is_relative_to(self.out_root)):
            raise ValueError("unknown song")
        midi = base64.b64decode(str(body["midi"]), validate=True)
        if not midi.startswith(b"MThd"):
            raise ValueError("not a MIDI file")
        started = float(body["started"])
        folder = score.parent / "recordings"
        folder.mkdir(exist_ok=True)
        stem = score.name[: -len(SCORE_SUFFIX)]
        base = f"{stem} {time.strftime('%Y-%m-%d %H-%M-%S', time.localtime(started))}"
        path = folder / f"{base}.mid"
        n = 2
        while path.exists():
            path, n = folder / f"{base} ({n}).mid", n + 1
        path.write_bytes(midi)
        rel = path.relative_to(self.out_root).as_posix()
        number = lambda k: float(body[k]) if body.get(k) is not None else None  # noqa: E731
        whole = lambda k: int(body[k]) if body.get(k) is not None else None  # noqa: E731
        rid = self.store.add_recording(
            song=song, started=started, seconds=float(body.get("seconds") or 0), file=rel, notes=int(body["notes"]),
            targets=whole("targets"), hit=whole("hit"), on_time=whole("on_time"), extra=whole("extra"),
            mean_offset=number("mean_offset"), spread=number("spread"))
        return {"id": rid, "url": "/out/" + urllib.parse.quote(rel)}

    def theory(self, song: str) -> dict | None:
        """A song's chords as Roman numerals, what it uses most, its loops (re-read only when changed)."""
        score = (self.out_root / song).resolve()
        if not (song.endswith(SCORE_SUFFIX) and score.is_file() and score.is_relative_to(self.out_root)):
            return None
        stamp = score.stat().st_mtime
        cached = self._theories.get(score)
        if cached is None or cached[0] != stamp:
            cached = (stamp, song_theory(json.loads(score.read_text(encoding="utf-8"))))
            self._theories[score] = cached
        return cached[1]

    def sheet(self, song: str) -> str | None:
        """A song as MusicXML (written when first asked for, again only after the song changes)."""
        score = (self.out_root / song).resolve()
        if not (song.endswith(SCORE_SUFFIX) and score.is_file() and score.is_relative_to(self.out_root)):
            return None
        stamp = score.stat().st_mtime
        cached = self._sheets.get(score)
        if cached is None or cached[0] != stamp:
            found = self.library.get(song)
            cached = (stamp, musicxml(Score.load(score), title=found.title if found else score.name[: -len(SCORE_SUFFIX)]))
            self._sheets[score] = cached
        return cached[1]

    def progressions(self, min_songs: int = 2) -> list[dict]:
        """Loops several of your songs share (or any song, with min_songs=1), with those songs (title, set,
        player, and when the loop first comes round in it)."""
        songs = {s.id: s for s in self.library.songs()}
        theories = {sid: t for sid in songs if (t := self.theory(sid)) is not None}
        return [{"loop": item["loop"], "mode": item["mode"],
                 "songs": [{"id": sid, "title": songs[sid].title, "set": songs[sid].set, "player": songs[sid].player,
                            "at": at} for sid, at in zip(item["songs"], item["at"])]}
                for item in library_loops(theories, min_songs)]

    def recordings(self, song: str) -> list[dict]:
        out = []
        for r in self.store.recordings(song):
            out.append({**r, "url": "/out/" + urllib.parse.quote(r["file"]) if (self.out_root / r["file"]).is_file() else None})
        return out


def _inside(root: Path, rel: str) -> Path | None:
    """root/rel if it is a file inside root (no '..' escapes), else None."""
    path = (root / urllib.parse.unquote(rel)).resolve()
    return path if path.is_file() and path.is_relative_to(root) else None


class Handler(BaseHTTPRequestHandler):
    app: App  # set on the subclass made by make_server
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:  # quiet
        pass

    # -- plumbing

    def _host_ok(self) -> bool:
        """Only requests addressed to this computer (guards against DNS-rebinding pages)."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, status: int, body: bytes = b"", ctype: str = "text/plain; charset=utf-8",
              headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data).encode(), "application/json")

    @staticmethod
    def _parse(raw: bytes) -> dict:
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        return data

    def _file(self, path: Path) -> None:
        """Send a file, honouring Range requests (seeking in audio and video needs them)."""
        size = path.stat().st_size
        ctype = TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") and "charset" not in ctype:
            ctype += "; charset=utf-8"
        start, end, status = 0, size - 1, HTTPStatus.OK
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        if m and size and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:  # the last N bytes
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                return self._send(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, headers={"Content-Range": f"bytes */{size}"})
            status = HTTPStatus.PARTIAL_CONTENT
        length = end - start + 1 if size else 0
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD" or not length:
            return
        with path.open("rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(CHUNK, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                    return  # the player jumped elsewhere and dropped this request
                left -= len(chunk)

    # -- routes

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        if not self._host_ok():
            return self._send(HTTPStatus.FORBIDDEN, b"forbidden")
        path = urllib.parse.urlsplit(self.path).path
        if path in ("/", "/index.html"):
            return self._file(WEB / "home.html")
        if path == "/live":  # the live page is made fresh each time: it follows the player's code
            from ..render.web import write_live_page

            folder = self.app.out_root / "live"
            folder.mkdir(parents=True, exist_ok=True)
            write_live_page(folder)
            return self._send(HTTPStatus.FOUND, headers={"Location": "/out/live/live.html?app=1"})
        if path == "/favicon.ico" and (self.app.data_dir / "pianoviz.ico").is_file():
            return self._file(self.app.data_dir / "pianoviz.ico")
        if path.startswith("/app/"):
            f = _inside(WEB, path[len("/app/"):])
            return self._file(f) if f else self._send(HTTPStatus.NOT_FOUND, b"not found")
        if path.startswith("/web/"):  # the player's modules (theory, MIDI), shared with the app's pages
            f = _inside(PLAYER_WEB, path[len("/web/"):])
            return self._file(f) if f else self._send(HTTPStatus.NOT_FOUND, b"not found")
        if path == "/api/lessons":
            return self._json({"progress": self.app.store.lesson_progress()})
        if path == "/api/ear":
            return self._json({"stats": self.app.store.ear()})
        if path.startswith("/out/"):
            f = _inside(self.app.out_root, path[len("/out/"):])
            return self._file(f) if f else self._send(HTTPStatus.NOT_FOUND, b"not found")
        if path == "/api/songs":
            fav, notes = self.app.store.favourites(), self.app.store.notes()
            practice = self.app.store.practice_summary()
            takes = self.app.store.recording_counts()
            songs = [{**s.to_json(), "favourite": s.id in fav, "note": notes.get(s.id, ""),
                      "practice": practice.get(s.id), "recordings": takes.get(s.id, 0)}
                     for s in self.app.library.songs()]
            live = self.app.out_root / "live" / "live.html"
            return self._json({"songs": songs, "live": "/out/live/live.html" if live.is_file() else None})
        if path == "/api/setlists":
            return self._json({"setlists": self.app.store.setlists()})
        if path == "/api/activity":
            return self._json(self.app.store.activity())
        if path == "/api/about":
            return self._json({"songs": str(self.app.songs_dir), "out": str(self.app.out_root),
                               "data": str(self.app.data_dir.resolve()), "count": len(self.app.library.songs()),
                               "version": __version__})
        if path == "/api/files":
            return self._json({"files": self.app.inputs.files()})
        if path in ("/api/practice", "/api/recordings", "/api/theory"):
            song = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("song", [""])[0]
            if path == "/api/practice":
                return self._json({"sessions": self.app.store.practice(song)})
            if path == "/api/theory":
                theory = self.app.theory(song)
                return self._json(theory) if theory is not None else self._send(HTTPStatus.NOT_FOUND, b"not found")
            return self._json({"recordings": self.app.recordings(song)})
        if path == "/api/progressions":  # ?min=1: also loops only one song plays (the Book's loop boxes)
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            least = 1 if query.get("min", ["2"])[0] == "1" else 2
            return self._json({"progressions": self.app.progressions(least)})
        if path == "/api/sheet":
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            song = query.get("song", [""])[0]
            xml = self.app.sheet(song)
            if xml is None:
                return self._send(HTTPStatus.NOT_FOUND, b"not found")
            headers = {}
            if query.get("download"):
                name = Path(song).name[: -len(SCORE_SUFFIX)] + ".musicxml"
                headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{urllib.parse.quote(name)}"
            return self._send(HTTPStatus.OK, xml.encode(), "application/vnd.recordare.musicxml+xml", headers)
        if path == "/api/jobs":
            return self._json({"jobs": self.app.jobs.list()})
        m = re.fullmatch(r"/api/jobs/(\d+)/log", path)
        if m:
            return self._send(HTTPStatus.OK, self.app.jobs.log(int(m.group(1))).encode())
        self._send(HTTPStatus.NOT_FOUND, b"not found")

    def _change(self, handle) -> None:
        size = int(self.headers.get("Content-Length") or 0)
        if size > MAX_BODY:
            self.close_connection = True  # don't read it: hang up instead
            return self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, b"too large")
        raw = self.rfile.read(size)  # always, to keep the connection clean
        if not self._host_ok() or self.headers.get(CHANGE_HEADER) != "1":
            return self._send(HTTPStatus.FORBIDDEN, b"forbidden")
        try:
            result = handle(urllib.parse.urlsplit(self.path).path, self._parse(raw))
        except (ValueError, KeyError, TypeError) as e:
            return self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
        if result is None:
            return self._send(HTTPStatus.NOT_FOUND, b"not found")
        self._json(result)

    def do_POST(self) -> None:
        store = self.app.store

        def handle(path: str, body: dict):
            if path == "/api/favourite":
                store.set_favourite(str(body["song"]), bool(body["on"]))
                return {"ok": True}
            if path == "/api/note":
                store.set_note(str(body["song"]), str(body.get("text", "")))
                return {"ok": True}
            if path == "/api/setlists":
                return {"id": store.create_setlist(str(body.get("name", "")))}
            m = re.fullmatch(r"/api/setlists/(\d+)", path)
            if m:
                songs = body.get("songs")
                ok = store.update_setlist(int(m.group(1)), body.get("name"),
                                          [str(s) for s in songs] if songs is not None else None)
                return {"ok": True} if ok else None
            if path == "/api/jobs":
                return self.app.add_job(body)
            if path == "/api/practice":
                store.save_practice(body)
                return {"ok": True}
            if path == "/api/recordings":
                return self.app.save_recording(body)
            if path == "/api/lessons":
                store.save_lesson(str(body["lesson"]), list(body["done"]))
                return {"ok": True}
            if path == "/api/ear":
                store.save_ear(str(body["kind"]), body["level"], list(body["recent"]), body["asked"], body["right"])
                return {"ok": True}
            m = re.fullmatch(r"/api/jobs/(\d+)/cancel", path)
            if m:
                return {"ok": True} if self.app.jobs.cancel(int(m.group(1))) else None
            if path == "/api/open-folder":
                folders = {"songs": self.app.songs_dir, "out": self.app.out_root, "data": self.app.data_dir.resolve()}
                folder = folders[str(body.get("folder"))]
                folder.mkdir(parents=True, exist_ok=True)
                if hasattr(os, "startfile"):
                    os.startfile(folder)  # File Explorer, to drop new recordings in
                return {"ok": True, "path": str(folder)}
            return None

        self._change(handle)

    def do_DELETE(self) -> None:
        def handle(path: str, body: dict):
            m = re.fullmatch(r"/api/setlists/(\d+)", path)
            if m:
                self.app.store.delete_setlist(int(m.group(1)))
                return {"ok": True}
            m = re.fullmatch(r"/api/jobs/(\d+)", path)
            if m:
                self.app.store.delete_job(int(m.group(1)))
                return {"ok": True}
            return None

        self._change(handle)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # on Windows, address reuse would let a second server bind the same port and steal requests
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):  # the page dropping a connection is normal
            super().handle_error(request, client_address)


def make_server(app: App, port: int = DEFAULT_PORT) -> tuple[ThreadingHTTPServer, str]:
    """A server for `app` on 127.0.0.1 (the given port, or any free one if taken); returns it and its URL."""
    handler = type("AppHandler", (Handler,), {"app": app})
    try:
        server = _Server(("127.0.0.1", port), handler)
    except OSError:
        server = _Server(("127.0.0.1", 0), handler)
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def serve_in_background(server: ThreadingHTTPServer) -> threading.Thread:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return thread
