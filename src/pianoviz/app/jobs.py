"""Processing recordings from the app: a queue, one recording at a time.

Each job runs the pianoviz command line as a separate, windowless process, so the app stays
responsive and a crash can't take it down. Its `--progress json` lines give the progress bar and the
time left. A job that is stopped (the app closed) runs again next time with `--resume`: finished songs
are skipped and the transcription caches are reused, so it continues where it stopped.
"""

from __future__ import annotations

import collections
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .. import system
from .db import Store

PROJECT = Path(__file__).resolve().parents[3]
NO_WINDOW = system.NO_WINDOW
STAGES = ("transcribe", "read-video", "analyze", "player", "video")
# seconds of work per second of audio, roughly as measured on this laptop (transcription ~0.55-1.1x
# depending on load, video ~0.35x); they only shape the progress bar and the first time estimate
COST = {"transcribe": 0.6, "read-video": 0.07, "analyze": 0.06, "player": 0.005, "video": 0.35}
SAVE_EVERY = 2.0  # s between progress writes to the database


def pianoviz_command() -> list[str]:
    """Runs pianoviz's command line in this project's environment (also when the app itself was
    started by the base Python, as the desktop shortcut does)."""
    venv = Path(sys.prefix) if sys.prefix != sys.base_prefix else PROJECT / ".venv"
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return [str(python), "-m", "pianoviz"]


def stage_costs(video: bool, notes_from_video: bool, rerender: bool = False) -> dict[str, float]:
    """The stages a job goes through. A new video for a finished song only writes its player and the video."""
    return {s: c for s, c in COST.items()
            if (s != "video" or video) and (s != "read-video" or notes_from_video)
            and (not rerender or s in ("player", "video"))}


class Progress:
    """A job's progress, built from its JSON lines."""

    def __init__(self, video: bool, notes_from_video: bool, rerender: bool = False):
        self.rerender = rerender
        self.costs = stage_costs(video, notes_from_video, rerender)
        self.songs: list[dict] = []
        self.song: int | None = None
        self.stage: str | None = None
        self.fraction = 0.0
        self.done: set[int] = set()
        self.error: str | None = None
        self.samples: collections.deque[tuple[float, float]] = collections.deque()

    def apply(self, event: dict, now: float) -> None:
        kind = event.get("type")
        if kind == "plan":
            self.songs = event.get("songs", [])
            self.costs = stage_costs(bool(event.get("video")), bool(event.get("notes_from_video")), self.rerender)
        elif kind == "progress":
            self.song, self.stage, self.fraction = event.get("song"), event.get("stage"), float(event.get("fraction", 0))
        elif kind == "song-done":
            if event.get("song") is not None:
                self.done.add(int(event["song"]))
            if event.get("skipped"):
                self.samples.clear()  # finished earlier: says nothing about the speed now
            self.stage, self.fraction = None, 0.0
        elif kind == "error":
            self.error = event.get("message")
        self.samples.append((now, self.overall()))
        while len(self.samples) > 2 and now - self.samples[1][0] > 600:  # look back about 10 minutes
            self.samples.popleft()

    def _song_fraction(self) -> float:
        if self.stage not in self.costs:
            return 0.0
        total = sum(self.costs.values())
        order = [s for s in STAGES if s in self.costs]
        before = sum(self.costs[s] for s in order[:order.index(self.stage)])
        return (before + self.costs[self.stage] * self.fraction) / total

    def overall(self) -> float:
        if not self.songs:
            return 0.0
        durations = [max(1.0, float(s.get("duration") or 0)) for s in self.songs]
        finished = sum(d for i, d in enumerate(durations, 1) if i in self.done)
        current = 0.0
        if self.song and self.song not in self.done and 1 <= self.song <= len(durations):
            current = durations[self.song - 1] * self._song_fraction()
        return min(1.0, (finished + current) / sum(durations))

    def eta(self, now: float) -> float | None:
        """Seconds left: from the recent pace once there is one, else from the usual costs."""
        left = 1.0 - self.overall()
        if self.samples:
            t0, f0 = self.samples[0]
            if now - t0 > 60 and self.overall() - f0 > 0.002:
                return left * (now - t0) / (self.overall() - f0)
        audio = sum(float(s.get("duration") or 0) for s in self.songs)
        return left * audio * sum(self.costs.values()) if audio else None

    def view(self, now: float) -> dict:
        title = None
        if self.song and 1 <= self.song <= len(self.songs):
            title = self.songs[self.song - 1].get("title")
        eta = self.eta(now)
        return {"overall": round(self.overall(), 4), "eta": round(eta) if eta is not None else None,
                "song": self.song, "songs": len(self.songs), "title": title, "stage": self.stage,
                "fraction": round(self.fraction, 3), "done": len(self.done)}


class Jobs:
    def __init__(self, store: Store, logs: Path, out_root: Path, command: list[str] | None = None,
                 cwd: Path = Path(".")):
        self.store, self.logs, self.out_root, self.cwd = store, Path(logs), Path(out_root), Path(cwd)
        self.command = command or pianoviz_command()
        self.logs.mkdir(parents=True, exist_ok=True)
        self._live: dict[int, Progress] = {}
        self._proc: subprocess.Popen | None = None
        self._running: int | None = None
        self._cancelled: set[int] = set()
        self._wake = threading.Event()
        self._stopping = threading.Event()
        store.requeue_running()  # the app closed while one ran: it continues now
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # -- for the API

    def add(self, file: str, video: bool, notes_from_video: bool, timeline: str | None, effects: str = "",
            rerender: str | None = None) -> int:
        """`rerender`: the title of a finished song whose score is `file`: it gets a new video, nothing is listened to again."""
        job = self.store.add_job(file, {"video": video, "notes_from_video": notes_from_video, "timeline": timeline,
                                        "effects": effects, "rerender": rerender})
        self._wake.set()
        return job

    def list(self) -> list[dict]:
        now = time.time()
        out = []
        for job in self.store.jobs():
            live = self._live.get(job["id"])
            job["progress"] = live.view(now) if live else job["progress"]
            title = job["options"].get("rerender")
            job["name"] = f"{title} (new video)" if title else Path(job["file"]).name
            out.append(job)
        return out

    def cancel(self, job: int) -> bool:
        info = self.store.job(job)
        if info is None or info["status"] not in ("queued", "running"):
            return False
        if job == self._running:
            self._cancelled.add(job)
            self._kill()
        else:
            self.store.update_job(job, status="cancelled", finished=time.time())
        return True

    def busy(self) -> str | None:
        """What is being processed right now, for people (None if nothing)."""
        if self._running is None:
            return None
        info = self.store.job(self._running)
        live = self._live.get(self._running)
        name = Path(info["file"]).name if info else "a recording"
        if live and live.songs and live.song:
            return f"{name} (song {live.song} of {len(live.songs)})"
        return name

    def log(self, job: int, lines: int = 200) -> str:
        path = self.logs / f"job-{job}.log"
        if not path.is_file():
            return ""
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").replace("\r", "\n").splitlines()[-lines:])

    def stop(self) -> None:
        """The app is closing: stop the current job; it is queued again and continues next time."""
        self._stopping.set()
        self._wake.set()
        self._kill()
        self._thread.join(timeout=10)

    # -- the runner

    def _kill(self) -> None:
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        if os.name == "nt":  # the whole tree: the job's Python and the ffmpeg it started
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=NO_WINDOW)
        else:
            proc.kill()

    def _loop(self) -> None:
        while not self._stopping.is_set():
            job = self.store.next_job()
            if job is None:
                self._wake.wait(1.0)
                self._wake.clear()
            elif not self._stopping.is_set():
                self._execute(job)

    def _execute(self, job: dict) -> None:
        jid, opts = job["id"], job["options"]
        rerender = bool(opts.get("rerender"))
        if rerender:  # a song's own score: its player and a new video are written beside it
            args = [*self.command, job["file"], "--progress", "json"]
        else:
            args = [*self.command, job["file"], "-o", str(self.out_root / Path(job["file"]).stem),
                    "--progress", "json", "--resume"]
        if opts.get("timeline"):
            args += ["--timeline", opts["timeline"]]
        if not opts.get("video"):
            args.append("--no-video")
        elif opts.get("effects"):
            args += ["--effects", opts["effects"]]  # the video's look (glow, sparks...)
        if opts.get("notes_from_video"):
            args.append("--notes-from-video")
        live = self._live[jid] = Progress(bool(opts.get("video")), bool(opts.get("notes_from_video")), rerender)
        self.store.update_job(jid, status="running", started=job["started"] or time.time(), message=None)
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        with (self.logs / f"job-{jid}.log").open("a", encoding="utf-8") as log:
            log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}: {' '.join(args)}\n")
            log.flush()
            self._running = jid  # from here a cancel stops this process
            try:
                self._proc = subprocess.Popen(args, cwd=self.cwd, stdout=subprocess.PIPE, stderr=log,
                                              stdin=subprocess.DEVNULL, env=env, creationflags=NO_WINDOW,
                                              text=True, encoding="utf-8", errors="replace")
            except OSError as e:
                self._running = None
                self.store.update_job(jid, status="failed", message=str(e), finished=time.time())
                return
            if jid in self._cancelled or self._stopping.is_set():  # cancelled, or the app closed, while starting
                self._kill()
            saved = 0.0
            for line in self._proc.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                now = time.time()
                live.apply(event, now)
                if now - saved > SAVE_EVERY or event.get("type") != "progress":
                    self.store.update_job(jid, progress=live.view(now))
                    saved = now
            code = self._proc.wait()
        self._running, self._proc = None, None
        now = time.time()
        if jid in self._cancelled:
            self._cancelled.discard(jid)
            status, message = "cancelled", None
        elif self._stopping.is_set():
            status, message = "queued", None  # the app closed: continues next time
        elif code == 0:
            status, message = "done", None
        else:
            status, message = "failed", live.error or self.log(jid, 3) or f"stopped with code {code}"
        self.store.update_job(jid, status=status, message=message, progress=live.view(now),
                              finished=None if status == "queued" else now)
        self._live.pop(jid, None)
