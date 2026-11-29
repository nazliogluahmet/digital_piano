"""The app's own data (favourites, notes, setlists...) in one SQLite file. Songs themselves stay as
files in the output folder; this only refers to them by their library id."""

from __future__ import annotations

import datetime
import json
import sqlite3
import threading
import time
from pathlib import Path

# Each entry upgrades the database by one version; never edit an entry once released, add a new one.
MIGRATIONS: list[list[str]] = [
    [
        "CREATE TABLE favourites (song TEXT PRIMARY KEY, added REAL NOT NULL)",
        "CREATE TABLE notes (song TEXT PRIMARY KEY, text TEXT NOT NULL, updated REAL NOT NULL)",
        "CREATE TABLE setlists (id INTEGER PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL)",
        """CREATE TABLE setlist_songs (
               setlist INTEGER NOT NULL REFERENCES setlists(id) ON DELETE CASCADE,
               song TEXT NOT NULL,
               position INTEGER NOT NULL,
               PRIMARY KEY (setlist, song))""",
    ],
    [
        """CREATE TABLE jobs (
               id INTEGER PRIMARY KEY,
               created REAL NOT NULL,
               file TEXT NOT NULL,
               options TEXT NOT NULL,
               status TEXT NOT NULL,
               progress TEXT,
               message TEXT,
               started REAL,
               finished REAL)""",
    ],
    [
        """CREATE TABLE practice (
               id TEXT PRIMARY KEY,
               song TEXT NOT NULL,
               hand TEXT NOT NULL,
               started REAL NOT NULL,
               seconds REAL NOT NULL,
               speed REAL,
               loop_start REAL,
               loop_end REAL,
               steps INTEGER NOT NULL,
               played INTEGER NOT NULL,
               wrong INTEGER NOT NULL,
               skipped INTEGER NOT NULL,
               updated REAL NOT NULL)""",
        "CREATE INDEX practice_song ON practice (song, started)",
    ],
    [
        """CREATE TABLE recordings (
               id INTEGER PRIMARY KEY,
               song TEXT NOT NULL,
               started REAL NOT NULL,
               seconds REAL NOT NULL,
               file TEXT NOT NULL,
               notes INTEGER NOT NULL,
               targets INTEGER,
               hit INTEGER,
               on_time INTEGER,
               extra INTEGER,
               mean_offset REAL,
               spread REAL)""",
        "CREATE INDEX recordings_song ON recordings (song, started)",
    ],
    [
        "CREATE TABLE lessons (lesson TEXT PRIMARY KEY, done TEXT NOT NULL, updated REAL NOT NULL)",
    ],
    [
        """CREATE TABLE ear (
               kind TEXT PRIMARY KEY,
               level INTEGER NOT NULL,
               recent TEXT NOT NULL,
               asked INTEGER NOT NULL,
               correct INTEGER NOT NULL,
               updated REAL NOT NULL)""",
    ],
]
EAR_KINDS = ("intervals", "chords")
RECORDING_FIELDS = ("id", "song", "started", "seconds", "file", "notes", "targets", "hit", "on_time", "extra",
                    "mean_offset", "spread")
JOB_FIELDS = ("id", "created", "file", "options", "status", "progress", "message", "started", "finished")
PRACTICE_FIELDS = ("id", "song", "hand", "started", "seconds", "speed", "loop_start", "loop_end", "steps",
                   "played", "wrong", "skipped")
MIN_STEPS_FOR_BEST = 10  # a session counts towards your best accuracy once you played this many steps


def accuracy(played: int, wrong: int) -> float | None:
    """Share of key presses that were right: steps played against wrong keys pressed on the way."""
    return played / (played + wrong) if played + wrong else None


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.Lock()  # the web server answers requests on several threads
        self._migrate()

    def _migrate(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        for number, steps in enumerate(MIGRATIONS[version:], start=version + 1):
            with self._db:
                for sql in steps:
                    self._db.execute(sql)
                self._db.execute(f"PRAGMA user_version = {number}")

    def _run(self, sql: str, args: tuple = ()) -> list[tuple]:
        with self._lock, self._db:
            return self._db.execute(sql, args).fetchall()

    def close(self) -> None:
        self._db.close()

    # -- favourites and notes

    def favourites(self) -> set[str]:
        return {song for song, in self._run("SELECT song FROM favourites")}

    def set_favourite(self, song: str, on: bool) -> None:
        if on:
            self._run("INSERT OR IGNORE INTO favourites VALUES (?, ?)", (song, time.time()))
        else:
            self._run("DELETE FROM favourites WHERE song = ?", (song,))

    def notes(self) -> dict[str, str]:
        return dict(self._run("SELECT song, text FROM notes"))

    def set_note(self, song: str, text: str) -> None:
        if text.strip():
            self._run("INSERT OR REPLACE INTO notes VALUES (?, ?, ?)", (song, text, time.time()))
        else:
            self._run("DELETE FROM notes WHERE song = ?", (song,))

    # -- setlists

    def setlists(self) -> list[dict]:
        lists = self._run("SELECT id, name FROM setlists ORDER BY created, id")
        songs = self._run("SELECT setlist, song FROM setlist_songs ORDER BY setlist, position")
        return [{"id": i, "name": name, "songs": [s for sl, s in songs if sl == i]} for i, name in lists]

    def create_setlist(self, name: str) -> int:
        with self._lock, self._db:
            return self._db.execute("INSERT INTO setlists (name, created) VALUES (?, ?)",
                                    (name.strip() or "New setlist", time.time())).lastrowid

    def update_setlist(self, setlist: int, name: str | None = None, songs: list[str] | None = None) -> bool:
        """Rename, and/or replace its songs (in this order). False if there is no such setlist."""
        with self._lock, self._db:
            if not self._db.execute("SELECT 1 FROM setlists WHERE id = ?", (setlist,)).fetchone():
                return False
            if name is not None:
                self._db.execute("UPDATE setlists SET name = ? WHERE id = ?", (name.strip() or "Setlist", setlist))
            if songs is not None:
                self._db.execute("DELETE FROM setlist_songs WHERE setlist = ?", (setlist,))
                unique = list(dict.fromkeys(songs))
                self._db.executemany("INSERT INTO setlist_songs VALUES (?, ?, ?)",
                                     [(setlist, s, i) for i, s in enumerate(unique)])
            return True

    def delete_setlist(self, setlist: int) -> None:
        self._run("DELETE FROM setlists WHERE id = ?", (setlist,))

    # -- processing jobs (options and progress are JSON)

    def add_job(self, file: str, options: dict) -> int:
        with self._lock, self._db:
            return self._db.execute("INSERT INTO jobs (created, file, options, status) VALUES (?, ?, ?, 'queued')",
                                    (time.time(), file, json.dumps(options))).lastrowid

    def jobs(self, limit: int = 30) -> list[dict]:
        rows = self._run(f"SELECT {', '.join(JOB_FIELDS)} FROM jobs ORDER BY id DESC LIMIT ?", (limit,))
        return [self._job(r) for r in rows]

    def job(self, job: int) -> dict | None:
        rows = self._run(f"SELECT {', '.join(JOB_FIELDS)} FROM jobs WHERE id = ?", (job,))
        return self._job(rows[0]) if rows else None

    def next_job(self) -> dict | None:
        rows = self._run(f"SELECT {', '.join(JOB_FIELDS)} FROM jobs WHERE status = 'queued' ORDER BY id LIMIT 1")
        return self._job(rows[0]) if rows else None

    def update_job(self, job: int, **fields) -> None:
        if "progress" in fields:
            fields["progress"] = json.dumps(fields["progress"])
        sets = ", ".join(f"{k} = ?" for k in fields)
        self._run(f"UPDATE jobs SET {sets} WHERE id = ?", (*fields.values(), job))

    def requeue_running(self) -> int:
        """Jobs left 'running' when the app last closed run again (they continue where they stopped)."""
        with self._lock, self._db:
            return self._db.execute("UPDATE jobs SET status = 'queued' WHERE status = 'running'").rowcount

    def delete_job(self, job: int) -> None:
        self._run("DELETE FROM jobs WHERE id = ? AND status NOT IN ('queued', 'running')", (job,))

    # -- practice history

    def save_practice(self, s: dict) -> None:
        """Insert or update a session (the player saves the same session again as it goes)."""
        loop = s.get("loop") or [None, None]
        row = (str(s["id"]), str(s["song"]), str(s["hand"]), float(s["started"]), float(s["seconds"]),
               float(s["speed"]) if s.get("speed") is not None else None,
               loop[0], loop[1], int(s["steps"]), int(s["played"]), int(s["wrong"]), int(s.get("skipped", 0)),
               time.time())
        self._run(f"INSERT OR REPLACE INTO practice ({', '.join(PRACTICE_FIELDS)}, updated) "
                  f"VALUES ({', '.join('?' * (len(PRACTICE_FIELDS) + 1))})", row)

    def practice(self, song: str, limit: int = 200) -> list[dict]:
        """A song's sessions, oldest first."""
        rows = self._run(f"SELECT {', '.join(PRACTICE_FIELDS)} FROM practice WHERE song = ? "
                         "ORDER BY started DESC LIMIT ?", (song, limit))
        sessions = [dict(zip(PRACTICE_FIELDS, r)) for r in reversed(rows)]
        for s in sessions:
            s["accuracy"] = accuracy(s["played"], s["wrong"])
        return sessions

    def practice_summary(self) -> dict[str, dict]:
        """Per song: sessions, minutes practised, last time, best accuracy (sessions of 10+ steps)."""
        rows = self._run("SELECT song, COUNT(*), SUM(seconds), MAX(started), "
                         "MAX(CASE WHEN played >= ? THEN 1.0 * played / (played + wrong) END) "
                         "FROM practice GROUP BY song", (MIN_STEPS_FOR_BEST,))
        return {song: {"sessions": n, "minutes": round((secs or 0) / 60, 1), "last": last, "best": best}
                for song, n, secs, last, best in rows}

    def activity(self, now: float | None = None, days: int = 14, recent: int = 8) -> dict:
        """What you practised, for the Home and Practice pages: minutes per day over the last `days` days
        (local dates, today last), this week's totals, the streak of days in a row, and the songs you
        practised most recently with the hand you used."""
        now = time.time() if now is None else now
        today = datetime.date.fromtimestamp(now)
        per_day: dict[datetime.date, list[float]] = {}
        latest: dict[str, tuple[float, str]] = {}
        for song, hand, started, seconds in self._run(
                "SELECT song, hand, started, seconds FROM practice ORDER BY started DESC"):
            day = per_day.setdefault(datetime.date.fromtimestamp(started), [0.0, 0])
            day[0] += seconds
            day[1] += 1
            latest.setdefault(song, (started, hand))  # the newest session comes first
        span = [today - datetime.timedelta(days=days - 1 - i) for i in range(days)]
        chart = [{"date": d.isoformat(), "minutes": round(per_day.get(d, [0, 0])[0] / 60, 1),
                  "sessions": per_day.get(d, [0, 0])[1]} for d in span]
        week = chart[-7:]
        streak, day = 0, today if today in per_day else today - datetime.timedelta(days=1)
        while day in per_day:  # today may simply not have happened yet
            streak, day = streak + 1, day - datetime.timedelta(days=1)
        newest = sorted(latest.items(), key=lambda kv: -kv[1][0])[:recent]
        return {"days": chart,
                "week": {"minutes": round(sum(d["minutes"] for d in week), 1), "sessions": sum(d["sessions"] for d in week)},
                "streak": streak,
                "recent": [{"song": song, "last": started, "hand": hand} for song, (started, hand) in newest]}

    # -- recordings of your playing (the .mid files live next to the song)

    def add_recording(self, **r) -> int:
        fields = RECORDING_FIELDS[1:]
        with self._lock, self._db:
            return self._db.execute(f"INSERT INTO recordings ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})",
                                    tuple(r.get(f) for f in fields)).lastrowid

    # -- lessons: which exercises of each lesson you've done

    def lesson_progress(self) -> dict[str, list[int]]:
        return {lesson: json.loads(done) for lesson, done in self._run("SELECT lesson, done FROM lessons")}

    def save_lesson(self, lesson: str, done: list[int]) -> None:
        self._run("INSERT OR REPLACE INTO lessons VALUES (?, ?, ?)",
                  (lesson, json.dumps(sorted({int(i) for i in done})), time.time()))

    # -- ear training: level, recent answers and totals per kind

    def ear(self) -> dict[str, dict]:
        rows = self._run("SELECT kind, level, recent, asked, correct FROM ear")
        return {kind: {"level": level, "recent": json.loads(recent), "asked": asked, "right": correct}
                for kind, level, recent, asked, correct in rows}

    def save_ear(self, kind: str, level: int, recent: list[bool], asked: int, right: int) -> None:
        if kind not in EAR_KINDS:
            raise ValueError(f"unknown ear-training kind {kind!r}")
        self._run("INSERT OR REPLACE INTO ear VALUES (?, ?, ?, ?, ?, ?)",
                  (kind, int(level), json.dumps([bool(r) for r in recent][-10:]), int(asked), int(right), time.time()))

    def recording_counts(self) -> dict[str, int]:
        return dict(self._run("SELECT song, COUNT(*) FROM recordings GROUP BY song"))

    def recordings(self, song: str) -> list[dict]:
        rows = self._run(f"SELECT {', '.join(RECORDING_FIELDS)} FROM recordings WHERE song = ? ORDER BY started",
                         (song,))
        return [dict(zip(RECORDING_FIELDS, r)) for r in rows]

    @staticmethod
    def _job(row: tuple) -> dict:
        job = dict(zip(JOB_FIELDS, row))
        job["options"] = json.loads(job["options"])
        job["progress"] = json.loads(job["progress"]) if job["progress"] else None
        return job
