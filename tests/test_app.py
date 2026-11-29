"""The app: song library, its own data, and the local server."""

import base64
import http.client
import json
import os
import time
from pathlib import Path

import pytest

from pianoviz import cli
from pianoviz.app.db import MIGRATIONS, Store
from pianoviz.app.library import Library
from pianoviz.app.server import App, make_server, serve_in_background
from pianoviz.model import ChordEvent, NoteEvent, Score


def _song(folder, stem, chords=("N.C.", "C", "G", "Am"), player=True, video=False):
    folder.mkdir(parents=True, exist_ok=True)
    score = Score(source=f"{stem}.m4a", duration=120.0, key="C major", tempo=90.0, meter=4,
                  notes=[NoteEvent(60, 1.0, 2.0, 80)],
                  chords=[ChordEvent(i, i + 1, c) for i, c in enumerate(chords)])
    score.save(folder / f"{stem}.score.json")
    if player:
        (folder / f"{stem}.html").write_text("<!doctype html><title>player</title>", encoding="utf-8")
    if video:
        (folder / f"{stem}.mp4").write_bytes(b"\0" * 10)


@pytest.fixture
def out(tmp_path):
    root = tmp_path / "out"
    _song(root / "solo", "solo", video=True)
    for folder, stem in (("01 First", "First"), ("02 Second Reprise", "Second Reprise")):
        _song(root / "Vol 2" / folder, stem)
    (root / "Vol 2" / "index.html").write_text("index", encoding="utf-8")
    _song(root / "Med" / "part01", "Med - part 01 (0-00)")
    (root / "Med" / "index.html").write_text("index", encoding="utf-8")
    (root / "solo" / "solo.m4a").write_bytes(bytes(range(256)) * 4)  # 1024 bytes
    (tmp_path / "secret.txt").write_text("not for the app", encoding="utf-8")
    return root


def test_library_finds_songs_sets_and_their_files(out):
    songs = {s.title: s for s in Library(out).songs()}
    assert set(songs) == {"solo", "First", "Second Reprise", "part 01 (0-00)"}
    first = songs["First"]
    assert (first.set, first.number, first.key, first.tempo, first.notes) == ("Vol 2", 1, "C major", 90.0, 1)
    assert first.chords == "C G Am"
    assert first.player == "/out/Vol%202/01%20First/First.html" and first.video is None
    assert songs["Second Reprise"].number == 2
    assert (songs["part 01 (0-00)"].set, songs["part 01 (0-00)"].number) == ("Med", 1)
    assert songs["solo"].set is None and songs["solo"].video == "/out/solo/solo.mp4"


def test_library_knows_each_songs_audio_file_and_notices_it_arriving(out):
    lib = Library(out)
    assert lib.get("solo/solo.score.json").audio == "/out/solo/solo.m4a"
    first = "Vol 2/01 First/First.score.json"
    assert lib.get(first).audio is None, "a song without audio is still listed (it just can't be listened to)"
    (out / "Vol 2" / "01 First" / "First.mp3").write_bytes(b"ID3")  # written beside the player a moment after the score
    assert lib.get(first).audio == "/out/Vol%202/01%20First/First.mp3"
    (out / "Vol 2" / "01 First" / "First.m4a").write_bytes(b"x")
    assert lib.get(first).audio == "/out/Vol%202/01%20First/First.m4a", "the usual format wins"


def test_library_knows_each_songs_piano_version_and_notices_it_arriving(out):
    lib = Library(out)
    first = "Vol 2/01 First/First.score.json"
    assert lib.get(first).piano is None, "not made yet: the song can still be listened to as its recording"
    (out / "Vol 2" / "01 First" / "First.piano.m4a").write_bytes(b"x")  # made later (scripts/make_piano_versions.py)
    assert lib.get(first).piano == "/out/Vol%202/01%20First/First.piano.m4a"
    assert lib.get(first).audio is None, "the piano version is not the song's audio file"
    assert "piano" in lib.get(first).to_json(), "the app's pages see the field (a page without it knows its app is old)"


def test_library_rereads_a_changed_score(out):
    lib = Library(out)
    assert lib.get("solo/solo.score.json").key == "C major"
    path = out / "solo" / "solo.score.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["key"] = "A minor"
    path.write_text(json.dumps(data), encoding="utf-8")
    os.utime(path, (time.time() + 5, time.time() + 5))
    assert lib.get("solo/solo.score.json").key == "A minor"


def test_store_keeps_favourites_notes_and_setlists(tmp_path):
    db = tmp_path / "data" / "pianoviz.db"
    store = Store(db)
    store.set_favourite("a", True)
    store.set_favourite("b", True)
    store.set_favourite("b", False)
    store.set_note("a", "slow left hand")
    store.set_note("c", "x")
    store.set_note("c", "  ")  # an empty note is removed
    first = store.create_setlist("Evening")
    store.create_setlist("")
    assert store.update_setlist(first, songs=["b", "a", "b"])  # duplicates dropped, order kept
    assert store.update_setlist(first, name="Sunday")
    assert not store.update_setlist(999, name="nope")
    store.close()

    store = Store(db)  # reopened: everything is still there, no migration rerun
    assert store.favourites() == {"a"}
    assert store.notes() == {"a": "slow left hand"}
    lists = store.setlists()
    assert [(l["name"], l["songs"]) for l in lists] == [("Sunday", ["b", "a"]), ("New setlist", [])]
    store.delete_setlist(first)
    assert [l["name"] for l in store.setlists()] == ["New setlist"]
    assert store._db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
    store.close()


@pytest.fixture
def server(out, tmp_path):
    app = App(out, tmp_path / "data", songs_dir=tmp_path / "songs")
    srv, url = make_server(app, port=0)
    serve_in_background(srv)
    yield srv.server_address[1]
    srv.shutdown()
    app.close()


def _request(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
    res = conn.getresponse()
    data = res.read()
    conn.close()
    return res, data


def _change(port, method, path, body):
    res, data = _request(port, method, path, body, {"X-Pianoviz": "1", "Content-Type": "application/json"})
    is_json = (res.getheader("Content-Type") or "").startswith("application/json")
    return res.status, json.loads(data) if is_json else None


def test_api_lists_songs_and_keeps_changes(server):
    res, data = _request(server, "GET", "/api/songs")
    songs = {s["title"]: s for s in json.loads(data)["songs"]}
    assert res.status == 200 and len(songs) == 4
    first = songs["First"]["id"]
    assert _change(server, "POST", "/api/favourite", {"song": first, "on": True}) == (200, {"ok": True})
    assert _change(server, "POST", "/api/note", {"song": first, "text": "bar 12"})[0] == 200
    songs = {s["title"]: s for s in json.loads(_request(server, "GET", "/api/songs")[1])["songs"]}
    assert songs["First"]["favourite"] and songs["First"]["note"] == "bar 12"

    status, made = _change(server, "POST", "/api/setlists", {"name": "Evening"})
    assert status == 200
    assert _change(server, "POST", f"/api/setlists/{made['id']}", {"songs": [first]})[0] == 200
    assert json.loads(_request(server, "GET", "/api/setlists")[1])["setlists"] == [
        {"id": made["id"], "name": "Evening", "songs": [first]}]
    assert _change(server, "POST", "/api/setlists/999", {"name": "x"})[0] == 404
    assert _change(server, "DELETE", f"/api/setlists/{made['id']}", {})[0] == 200
    assert _change(server, "POST", "/api/favourite", {"song": first})[0] == 400  # missing "on"


def test_changes_need_the_app_header_and_a_local_host(server):
    res, _ = _request(server, "POST", "/api/favourite", {"song": "x", "on": True})  # e.g. a form on a website
    assert res.status == 403
    res, _ = _request(server, "GET", "/api/songs", headers={"Host": "evil.example:80"})
    assert res.status == 403
    # a refused request still leaves the connection usable (its body was read)
    conn = http.client.HTTPConnection("127.0.0.1", server, timeout=5)
    conn.request("POST", "/api/note", body=json.dumps({"song": "x", "text": "y"}))
    assert conn.getresponse().read() and True
    conn.request("GET", "/api/setlists")
    assert conn.getresponse().status == 200
    conn.close()


def test_serves_pages_and_song_files_with_ranges(server):
    res, data = _request(server, "GET", "/")
    assert res.status == 200 and b"pianoviz" in data
    res, data = _request(server, "GET", "/app/app.js")
    assert res.status == 200 and res.getheader("Content-Type").startswith("text/javascript")
    res, data = _request(server, "GET", "/out/solo/solo.html")
    assert res.status == 200 and res.getheader("Content-Type").startswith("text/html")

    res, data = _request(server, "GET", "/out/solo/solo.m4a", headers={"Range": "bytes=100-199"})
    assert res.status == 206 and res.getheader("Content-Range") == "bytes 100-199/1024"
    assert data == (bytes(range(256)) * 4)[100:200] and res.getheader("Content-Type") == "audio/mp4"
    res, data = _request(server, "GET", "/out/solo/solo.m4a", headers={"Range": "bytes=-10"})
    assert res.status == 206 and data == (bytes(range(256)) * 4)[-10:]
    res, _ = _request(server, "GET", "/out/solo/solo.m4a", headers={"Range": "bytes=5000-"})
    assert res.status == 416
    res, data = _request(server, "GET", "/out/solo/solo.m4a")
    assert res.status == 200 and len(data) == 1024 and res.getheader("Accept-Ranges") == "bytes"


@pytest.mark.parametrize("path", ["/out/../secret.txt", "/out/%2e%2e/secret.txt", "/app/../../server.py",
                                  "/out/solo", "/out/missing.html"])
def test_nothing_outside_the_song_folder(server, path):
    res, data = _request(server, "GET", path)
    assert res.status == 404 and b"not for the app" not in data


def test_cli_app_flag_opens_the_app(monkeypatch, tmp_path):
    import pianoviz.app as app

    seen = {}
    monkeypatch.setattr(app, "run", lambda out_root: seen.setdefault("out", out_root))
    cli.main(["--app", "-o", str(tmp_path)])
    assert seen["out"] == tmp_path


def test_window_is_restored_only_if_it_fits_above_the_taskbar():
    from pianoviz.app.window import fits

    usable = (0, 0, 1536, 816)  # a 1536 x 864 screen (1920 x 1080 at 125%) minus the taskbar
    assert fits({"width": 1200, "height": 760, "x": 100, "y": 20}, usable)
    assert not fits({"width": 1360, "height": 860, "x": 91, "y": 2}, usable)  # bottom under the taskbar
    assert not fits({"width": 800, "height": 600, "x": -900, "y": 0}, usable)  # on a screen no longer there
    assert not fits({"maximized": True}, usable)


def test_the_windows_storage_lives_in_the_data_folder_and_old_storage_is_brought_along(tmp_path, monkeypatch):
    from pianoviz.app.window import move_old_storage, storage_folder

    monkeypatch.chdir(tmp_path)
    new = storage_folder(Path("data"))
    assert new.is_absolute() and new == (tmp_path / "data" / "webview").resolve(), "absolute: not beside the Python program"
    old = tmp_path / "python" / "data" / "webview"  # where a relative path used to end up
    (old / "EBWebView" / "Default" / "Local Storage" / "leveldb").mkdir(parents=True)
    (old / "EBWebView" / "Default" / "Local Storage" / "leveldb" / "000012.log").write_text("pianoviz.listen", encoding="utf-8")
    (old / "EBWebView" / "Default" / "Cache").mkdir()
    (old / "EBWebView" / "Default" / "Cache" / "big").write_bytes(b"x" * 1000)
    (old / "EBWebView" / "Default" / "LOCK").write_text("", encoding="utf-8")
    assert move_old_storage(new, [tmp_path / "nowhere", old]) == old
    assert (new / "EBWebView" / "Default" / "Local Storage" / "leveldb" / "000012.log").read_text(encoding="utf-8") == "pianoviz.listen"
    assert not (new / "EBWebView" / "Default" / "Cache").exists(), "caches aren't worth copying"
    assert not (new / "EBWebView" / "Default" / "LOCK").exists()
    (old / "EBWebView" / "Default" / "Local Storage" / "leveldb" / "000012.log").write_text("older", encoding="utf-8")
    assert move_old_storage(new, [old]) is None, "only once: what is in the data folder now wins"
    assert (new / "EBWebView" / "Default" / "Local Storage" / "leveldb" / "000012.log").read_text(encoding="utf-8") == "pianoviz.listen"
    assert move_old_storage(tmp_path / "fresh", [tmp_path / "nowhere"]) is None, "nothing to bring: a fresh start"


def _session(id, song="solo/solo.score.json", hand="R", started=1000.0, played=40, wrong=10, **extra):
    return {"id": id, "song": song, "hand": hand, "started": started, "seconds": 300, "speed": 0.75,
            "loop": None, "steps": 100, "played": played, "wrong": wrong, "skipped": 0, **extra}


def test_practice_sessions_are_kept_updated_and_summarised(tmp_path):
    store = Store(tmp_path / "pianoviz.db")
    store.save_practice(_session("a", played=10, wrong=10))
    store.save_practice(_session("a", played=40, wrong=10))  # the same session saved again later: updated
    store.save_practice(_session("b", hand="L", started=2000.0, played=5, wrong=0, loop=[12.5, 30.0]))  # short
    store.save_practice(_session("c", song="other/other.score.json"))
    sessions = store.practice("solo/solo.score.json")
    assert [(s["id"], s["played"], s["accuracy"]) for s in sessions] == [("a", 40, 0.8), ("b", 5, 1.0)]
    assert (sessions[1]["loop_start"], sessions[1]["loop_end"]) == (12.5, 30.0)
    summary = store.practice_summary()["solo/solo.score.json"]
    # best counts sessions of 10+ notes only: the 5-note one at 100% doesn't beat 80%
    assert summary == {"sessions": 2, "minutes": 10.0, "last": 2000.0, "best": 0.8}
    store.close()


def test_api_saves_practice_and_the_library_shows_it(server):
    assert _change(server, "POST", "/api/practice", _session("x"))[0] == 200
    assert _change(server, "POST", "/api/practice", {"id": "y", "song": "solo/solo.score.json"})[0] == 400
    res, data = _request(server, "GET", "/api/practice?song=solo%2Fsolo.score.json")
    assert [s["id"] for s in json.loads(data)["sessions"]] == ["x"]
    songs = {s["title"]: s for s in json.loads(_request(server, "GET", "/api/songs")[1])["songs"]}
    assert songs["solo"]["practice"]["sessions"] == 1 and songs["solo"]["practice"]["best"] == 0.8
    assert songs["First"]["practice"] is None


def test_recordings_are_saved_next_to_the_song_and_listed(server, out):
    midi = base64.b64encode(b"MThd\x00\x00\x00\x06\x00\x00\x00\x01\x01\xe0MTrk\x00\x00\x00\x04\x00\xff\x2f\x00").decode()
    take = {"song": "solo/solo.score.json", "started": 1_760_000_000, "seconds": 42.5, "midi": midi, "notes": 30,
            "targets": 40, "hit": 28, "on_time": 20, "extra": 2, "mean_offset": 0.031, "spread": 0.05}
    status, made = _change(server, "POST", "/api/recordings", take)
    assert status == 200 and made["url"].startswith("/out/solo/recordings/solo%20")
    status, again = _change(server, "POST", "/api/recordings", take)  # same second: no overwrite
    assert again["url"] != made["url"] and again["url"].endswith("%282%29.mid")
    files = sorted(p.name for p in (out / "solo" / "recordings").iterdir())
    assert len(files) == 2 and all(f.startswith("solo ") and f.endswith(".mid") for f in files)
    res, data = _request(server, "GET", "/api/recordings?song=solo%2Fsolo.score.json")
    listed = json.loads(data)["recordings"]
    assert [(r["notes"], r["hit"], r["url"]) for r in listed][0] == (30, 28, made["url"])
    res, data = _request(server, "GET", made["url"])
    assert data.startswith(b"MThd")
    songs = {s["title"]: s for s in json.loads(_request(server, "GET", "/api/songs")[1])["songs"]}
    assert songs["solo"]["recordings"] == 2 and songs["First"]["recordings"] == 0


@pytest.mark.parametrize("change, problem", [
    ({"song": "../secret.txt"}, "unknown song"),
    ({"song": "solo/missing.score.json"}, "unknown song"),
    ({"midi": base64.b64encode(b"not midi").decode()}, "not a MIDI file"),
    ({"midi": "%%%"}, ""),
])
def test_bad_recordings_are_refused(server, change, problem):
    take = {"song": "solo/solo.score.json", "started": 1, "seconds": 1, "notes": 1,
            "midi": base64.b64encode(b"MThd....").decode(), **change}
    status, data = _change(server, "POST", "/api/recordings", take)
    assert status == 400 and problem in data["error"]


def test_lesson_progress_and_the_shared_player_modules(server):
    assert json.loads(_request(server, "GET", "/api/lessons")[1]) == {"progress": {}}
    assert _change(server, "POST", "/api/lessons", {"lesson": "triads", "done": [2, 0, 2]})[0] == 200
    assert json.loads(_request(server, "GET", "/api/lessons")[1]) == {"progress": {"triads": [0, 2]}}
    assert _change(server, "POST", "/api/lessons", {"lesson": "triads"})[0] == 400
    res, data = _request(server, "GET", "/web/theory.js")
    assert res.status == 200 and b"detectChord" in data
    res, data = _request(server, "GET", "/app/learn.html")
    assert res.status == 200 and b"Learn" in data
    assert _request(server, "GET", "/web/../app/server.py")[0].status == 404


def _loop_song(folder, stem, key, roots):
    """A song whose chords go round a loop three times."""
    folder.mkdir(parents=True, exist_ok=True)
    q = {0: "maj", 2: "min", 4: "min", 5: "maj", 7: "maj", 9: "min"}
    tonic = {"C major": 0, "G major": 7}[key]
    chords = [ChordEvent(i * 2.0, i * 2.0 + 2, "x", (tonic + r) % 12, q[r]) for i, r in enumerate(roots * 3)]
    Score(source=f"{stem}.m4a", duration=30.0, key=key, chords=chords).save(folder / f"{stem}.score.json")
    (folder / f"{stem}.html").write_text("player", encoding="utf-8")


def test_theory_and_loops_shared_by_songs(server, out):
    _loop_song(out / "pop1", "pop1", "C major", [0, 7, 9, 5])  # C G Am F
    _loop_song(out / "pop2", "pop2", "G major", [9, 5, 0, 7])  # Em C G D: the same loop from vi
    res, data = _request(server, "GET", "/api/theory?song=pop1%2Fpop1.score.json")
    theory = json.loads(data)
    assert theory["key"] == "C major" and theory["loops"] == [{"loop": ["I", "V", "vi", "IV"], "times": 3, "at": 0.0}]
    assert [c["numeral"] for c in theory["chords"][:4]] == ["I", "V", "vi", "IV"]
    assert _request(server, "GET", "/api/theory?song=..%2Fsecret.txt")[0].status == 404
    shared = json.loads(_request(server, "GET", "/api/progressions")[1])["progressions"]
    assert [(p["loop"], p["mode"], sorted(s["title"] for s in p["songs"])) for p in shared] == [
        (["I", "V", "vi", "IV"], "major", ["pop1", "pop2"])]
    assert shared[0]["songs"][0]["player"].endswith(".html") and shared[0]["songs"][0]["at"] == 0.0
    _loop_song(out / "rock", "rock", "C major", [0, 5, 7, 5])  # C F G F: a loop only this song plays
    assert len(json.loads(_request(server, "GET", "/api/progressions")[1])["progressions"]) == 1, "shared ones only"
    every = json.loads(_request(server, "GET", "/api/progressions?min=1")[1])["progressions"]
    assert ["I", "IV", "V", "IV"] in [p["loop"] for p in every], "with ?min=1, one song is enough (the Book's loop boxes)"


def test_ear_training_progress_is_kept(server):
    assert json.loads(_request(server, "GET", "/api/ear")[1]) == {"stats": {}}
    body = {"kind": "chords", "level": 1, "recent": [True, False, True], "asked": 12, "right": 9}
    assert _change(server, "POST", "/api/ear", body)[0] == 200
    assert json.loads(_request(server, "GET", "/api/ear")[1]) == {"stats": {"chords": {
        "level": 1, "recent": [True, False, True], "asked": 12, "right": 9}}}
    assert _change(server, "POST", "/api/ear", {**body, "kind": "rhythms"})[0] == 400


def test_sheet_music_for_a_song(server):
    res, data = _request(server, "GET", "/api/sheet?song=solo%2Fsolo.score.json")
    assert res.status == 200 and res.getheader("Content-Type") == "application/vnd.recordare.musicxml+xml"
    assert b"<score-partwise" in data and b"<work-title>solo</work-title>" in data
    res, _ = _request(server, "GET", "/api/sheet?song=solo%2Fsolo.score.json&download=1")
    assert "solo.musicxml" in res.getheader("Content-Disposition")
    assert _request(server, "GET", "/api/sheet?song=..%2Fsecret.txt")[0].status == 404
    res, data = _request(server, "GET", "/app/vendor/opensheetmusicdisplay-2.2.0.min.js")
    assert res.status == 200 and len(data) > 1_000_000


def _noon(year, month, day):
    import datetime

    return datetime.datetime(year, month, day, 12, 0).timestamp()


def _practised(store, sid, song, hand, started, seconds):
    store.save_practice({"id": sid, "song": song, "hand": hand, "started": started, "seconds": seconds, "speed": 1.0,
                         "steps": 50, "played": 40, "wrong": 5, "skipped": 0})


def test_activity_adds_up_minutes_per_local_day_and_counts_the_streak(tmp_path):
    store = Store(tmp_path / "pianoviz.db")
    now = _noon(2026, 10, 24)
    _practised(store, "a", "x.score.json", "R", now - 3600, 600)  # today, twice
    _practised(store, "b", "y.score.json", "L", now - 7200, 300)
    _practised(store, "c", "x.score.json", "both", now - 86400, 1200)  # yesterday
    _practised(store, "d", "z.score.json", "R", now - 3 * 86400, 60)  # three days ago: the streak stops before it
    got = store.activity(now, days=7)
    assert [d["date"] for d in got["days"]] == [f"2026-10-{n}" for n in range(18, 25)]
    assert got["days"][-1] == {"date": "2026-10-24", "minutes": 15.0, "sessions": 2}
    assert got["days"][-2]["minutes"] == 20.0 and got["days"][-3]["sessions"] == 0
    assert got["week"] == {"minutes": 36.0, "sessions": 4}
    assert got["streak"] == 2
    assert [(r["song"], r["hand"]) for r in got["recent"]] == [("x.score.json", "R"), ("y.score.json", "L"), ("z.score.json", "R")], \
        "each song once, the newest first, with the hand of its newest session"
    store.close()


def test_the_streak_survives_a_day_that_has_not_happened_yet_and_nothing_gives_zero(tmp_path):
    store = Store(tmp_path / "pianoviz.db")
    now = _noon(2026, 10, 24)
    empty = store.activity(now)
    assert empty["streak"] == 0 and empty["recent"] == [] and len(empty["days"]) == 14
    assert all(d["minutes"] == 0 for d in empty["days"]) and empty["week"] == {"minutes": 0, "sessions": 0}
    for n in (1, 2, 3):  # practised the three days before today, not yet today
        _practised(store, f"s{n}", "x.score.json", "R", now - n * 86400, 300)
    assert store.activity(now)["streak"] == 3
    store.close()


def test_the_pages_of_the_menu_and_the_apis_behind_home_and_settings(server, out, tmp_path):
    for path, marker in [("/", b"Welcome back"), ("/app/library.html", b"Songs"), ("/app/create.html", b"start-job"),
                         ("/app/practice.html", b"p-start"), ("/app/settings.html", b"s-look"), ("/app/learn.html", b"lesson-list"),
                         ("/app/book.html", b"contents"), ("/app/listen.html", b"listen-page"), ("/app/shell.html", b'id="music"')]:
        res, data = _request(server, "GET", path)
        assert res.status == 200 and marker in data, path
        assert b"/app/nav.js" in data or path == "/app/shell.html", f"{path} has the side navigation"  # the shell: via shell.js
    for name in ("nav.js", "nav.css", "home.js", "practice.js", "settings.js", "create.js", "activity.js",
                 "book.js", "chapters.js", "figures.js", "sound.js", "shell.js", "shell.css", "listener.js", "queue.js",
                 "pianoalong.js", "listen.js"):
        res, _ = _request(server, "GET", f"/app/{name}")
        assert res.status == 200, name
    res, data = _request(server, "GET", "/app/book/01-sound.md")  # the book's chapters are plain files
    assert res.status == 200 and data.decode("utf-8").startswith("## ")
    assert "utf-8" in res.getheader("Content-Type", "").lower(), "♯ and ♭ arrive intact"
    res, data = _request(server, "GET", "/api/activity")
    assert res.status == 200 and set(json.loads(data)) == {"days", "week", "streak", "recent"}
    res, data = _request(server, "GET", "/api/about")
    about = json.loads(data)
    assert about["count"] == 4 and about["songs"].endswith("songs") and about["out"] == str(out.resolve())
    assert about["version"] and about["data"].endswith("data")


def test_the_live_piano_page_is_made_fresh_and_opened(server, out):
    res, _ = _request(server, "GET", "/live")
    assert res.status == 302 and res.getheader("Location") == "/out/live/live.html?app=1"
    page = (out / "live" / "live.html")
    assert page.is_file() and "live" in page.read_text(encoding="utf-8")
    res, data = _request(server, "GET", "/out/live/live.html")
    assert res.status == 200 and b"<canvas" in data
