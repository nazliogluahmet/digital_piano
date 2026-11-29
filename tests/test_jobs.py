"""Processing from the app: the job queue, its progress and time estimate, cancelling and resuming."""

import http.client
import json
import sys
import time

import pytest

from pianoviz.app.db import Store
from pianoviz.app.jobs import Jobs, Progress
from pianoviz.app.server import App, make_server, serve_in_background

# Stands in for the pianoviz command line: prints the same JSON progress lines, and remembers its
# arguments. A file name containing "slow" makes it take long (to cancel), "broken" makes it fail.
FAKE = r'''
import json, sys, time
from pathlib import Path
Path(sys.argv[0]).with_suffix(".args").write_text(json.dumps(sys.argv[1:]))
name = sys.argv[1]
say = lambda **e: print(json.dumps(e), flush=True)
say(type="plan", songs=[{"title": "One", "duration": 10}, {"title": "Two", "duration": 30}],
    video="--no-video" not in sys.argv, notes_from_video=False)
if "broken" in name:
    say(type="error", message="could not read the recording")
    sys.exit(1)
for song in (1, 2):
    for stage in ("transcribe", "analyze", "player"):
        say(type="progress", song=song, stage=stage, fraction=0.5)
        time.sleep(30 if "slow" in name else 0.02)
    say(type="song-done", song=song, skipped=False)
print("messages for people go to stderr", file=sys.stderr)
say(type="done")
'''


@pytest.fixture
def fake(tmp_path):
    script = tmp_path / "fake_pianoviz.py"
    script.write_text(FAKE, encoding="utf-8")
    return script


def _wait(store, job, statuses, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        info = store.job(job)
        if info["status"] in statuses:
            return info
        time.sleep(0.05)
    raise AssertionError(f"job {job} still {store.job(job)['status']}")


def test_progress_weighs_songs_by_length_and_stages_by_cost():
    p = Progress(video=False, notes_from_video=False)
    p.apply({"type": "plan", "songs": [{"title": "A", "duration": 100}, {"title": "B", "duration": 300}],
             "video": False}, now=0)
    assert p.overall() == 0
    p.apply({"type": "song-done", "song": 1, "skipped": False}, now=60)
    assert p.overall() == pytest.approx(0.25)
    p.apply({"type": "progress", "song": 2, "stage": "transcribe", "fraction": 0.5}, now=90)
    # transcription is most of a song without video: 0.6 of 0.665 per second of audio
    assert p.overall() == pytest.approx(0.25 + 0.75 * 0.5 * 0.6 / 0.665, abs=1e-3)
    view = p.view(90)
    assert (view["song"], view["songs"], view["title"], view["done"]) == (2, 2, "B", 1)


def test_time_left_from_the_usual_costs_then_from_the_pace():
    p = Progress(video=True, notes_from_video=False)
    p.apply({"type": "plan", "songs": [{"title": "A", "duration": 600}], "video": True}, now=0)
    assert p.eta(0) == pytest.approx(600 * (0.6 + 0.06 + 0.005 + 0.35))  # nothing measured yet
    p.apply({"type": "progress", "song": 1, "stage": "transcribe", "fraction": 0.5}, now=200)
    done = p.overall()
    assert p.eta(200) == pytest.approx((1 - done) * 200 / done, rel=1e-6)  # the pace so far


def test_resumed_songs_dont_count_as_speed():
    p = Progress(video=False, notes_from_video=False)
    p.apply({"type": "plan", "songs": [{"title": "A", "duration": 100}, {"title": "B", "duration": 100}]}, now=0)
    p.apply({"type": "song-done", "song": 1, "skipped": True}, now=1)  # finished in an earlier run
    assert len(p.samples) == 1  # the pace is measured from here on


def test_a_job_runs_to_the_end_with_its_options(tmp_path, fake):
    store = Store(tmp_path / "db.sqlite")
    jobs = Jobs(store, tmp_path / "logs", tmp_path / "out", command=[sys.executable, str(fake)])
    job = jobs.add(str(tmp_path / "set.mp4"), video=False, notes_from_video=False, timeline=str(tmp_path / "set.txt"))
    info = _wait(store, job, {"done", "failed"})
    jobs.stop()
    assert info["status"] == "done" and info["message"] is None
    assert info["progress"]["overall"] == 1.0 and info["progress"]["done"] == 2
    args = json.loads(fake.with_suffix(".args").read_text())
    assert args == [str(tmp_path / "set.mp4"), "-o", str(tmp_path / "out" / "set"), "--progress", "json",
                    "--resume", "--timeline", str(tmp_path / "set.txt"), "--no-video"]
    assert "messages for people" in jobs.log(job)
    store.close()


def test_a_video_look_reaches_the_command_only_when_there_is_a_video(tmp_path, fake):
    store = Store(tmp_path / "db.sqlite")
    jobs = Jobs(store, tmp_path / "logs", tmp_path / "out", command=[sys.executable, str(fake)])
    with_video = jobs.add(str(tmp_path / "a.mp3"), video=True, notes_from_video=False, timeline=None, effects="glow,sparks")
    _wait(store, with_video, {"done", "failed"})
    args = json.loads(fake.with_suffix(".args").read_text())
    assert args[-2:] == ["--effects", "glow,sparks"] and "--no-video" not in args
    no_video = jobs.add(str(tmp_path / "b.mp3"), video=False, notes_from_video=False, timeline=None, effects="glow")
    _wait(store, no_video, {"done", "failed"})
    jobs.stop()
    args = json.loads(fake.with_suffix(".args").read_text())
    assert "--effects" not in args and args[-1] == "--no-video"
    store.close()


def test_a_failing_job_says_why(tmp_path, fake):
    store = Store(tmp_path / "db.sqlite")
    jobs = Jobs(store, tmp_path / "logs", tmp_path / "out", command=[sys.executable, str(fake)])
    job = jobs.add(str(tmp_path / "broken.mp3"), video=True, notes_from_video=False, timeline=None)
    info = _wait(store, job, {"done", "failed"})
    jobs.stop()
    assert info["status"] == "failed" and info["message"] == "could not read the recording"
    store.close()


def test_cancel_stops_the_running_job_and_the_queue_moves_on(tmp_path, fake):
    store = Store(tmp_path / "db.sqlite")
    jobs = Jobs(store, tmp_path / "logs", tmp_path / "out", command=[sys.executable, str(fake)])
    slow = jobs.add(str(tmp_path / "slow.mp3"), video=False, notes_from_video=False, timeline=None)
    waiting = jobs.add(str(tmp_path / "next.mp3"), video=False, notes_from_video=False, timeline=None)
    _wait(store, slow, {"running"})
    time.sleep(0.5)
    assert jobs.busy() == "slow.mp3 (song 1 of 2)"
    assert jobs.cancel(slow)
    assert _wait(store, slow, {"cancelled", "done", "failed"})["status"] == "cancelled"
    assert _wait(store, waiting, {"done", "failed"})["status"] == "done"
    assert not jobs.cancel(waiting)  # finished jobs can't be cancelled
    jobs.stop()
    store.close()


def test_closing_the_app_stops_a_job_and_it_continues_next_time(tmp_path, fake):
    store = Store(tmp_path / "db.sqlite")
    jobs = Jobs(store, tmp_path / "logs", tmp_path / "out", command=[sys.executable, str(fake)])
    job = jobs.add(str(tmp_path / "slow.mp3"), video=False, notes_from_video=False, timeline=None)
    _wait(store, job, {"running"})
    jobs.stop()  # the app closes
    assert store.job(job)["status"] == "queued"
    store.update_job(job, status="running")  # even if it was left marked running
    fake.write_text(FAKE.replace('"slow" in name', "False"), encoding="utf-8")
    jobs = Jobs(store, tmp_path / "logs", tmp_path / "out", command=[sys.executable, str(fake)])  # next start
    assert _wait(store, job, {"done", "failed"})["status"] == "done"
    assert "--resume" in json.loads(fake.with_suffix(".args").read_text())
    jobs.stop()
    store.close()


# -- through the app's API


@pytest.fixture
def api(tmp_path, fake):
    songs = tmp_path / "songs"
    (songs / "sets").mkdir(parents=True)
    (songs / "sets" / "Vol 1.mp4").write_bytes(b"not really a video")
    (songs / "sets" / "Vol 1.txt").write_text("1. Everglow 00:00\n2. Ink 02:00\n", encoding="utf-8")
    (songs / "solo.mp3").write_bytes(b"x")
    (songs / "notes.pdf").write_bytes(b"x")  # not a recording
    (tmp_path / "secret.mp3").write_bytes(b"x")
    app = App(tmp_path / "out", tmp_path / "data", songs_dir=songs, job_command=[sys.executable, str(fake)])
    srv, _ = make_server(app, port=0)
    serve_in_background(srv)
    yield srv.server_address[1], app, songs
    srv.shutdown()
    app.close()


def _call(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"X-Pianoviz": "1", "Content-Type": "application/json"} if method != "GET" else {}
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    res = conn.getresponse()
    data = res.read()
    conn.close()
    is_json = (res.getheader("Content-Type") or "").startswith("application/json")
    return res.status, json.loads(data) if is_json else data.decode()


def test_api_lists_recordings_in_the_songs_folder(api):
    port, _, _ = api
    status, data = _call(port, "GET", "/api/files")
    files = {f["path"]: f for f in data["files"]}
    assert status == 200 and set(files) == {"sets/Vol 1.mp4", "solo.mp3"}
    assert files["sets/Vol 1.mp4"]["timeline"].startswith("1. Everglow") and files["sets/Vol 1.mp4"]["video"]
    assert files["solo.mp3"]["timeline"] == "" and not files["solo.mp3"]["processed"]


def test_api_starts_a_job_and_saves_its_song_list(api):
    port, app, songs = api
    status, made = _call(port, "POST", "/api/jobs", {"file": "solo.mp3", "timeline": "1. A 0:00\n2. B 1:00",
                                                      "video": False})
    assert status == 200
    assert (songs / "solo.txt").read_text(encoding="utf-8") == "1. A 0:00\n2. B 1:00\n"
    info = _wait(app.store, made["id"], {"done", "failed"})
    assert info["status"] == "done"
    status, data = _call(port, "GET", "/api/jobs")
    assert data["jobs"][0]["name"] == "solo.mp3" and data["jobs"][0]["progress"]["overall"] == 1.0
    assert "messages for people" in _call(port, "GET", f"/api/jobs/{made['id']}/log")[1]
    assert _call(port, "DELETE", f"/api/jobs/{made['id']}", {})[0] == 200
    assert _call(port, "GET", "/api/jobs")[1]["jobs"] == []


@pytest.mark.parametrize("body, problem", [
    ({"file": "../secret.mp3"}, "songs folder"),
    ({"file": "notes.pdf"}, "songs folder"),
    ({"file": "missing.mp3"}, "songs folder"),
    ({"file": "solo.mp3", "timeline": "no times here"}, "no start times"),
    ({"file": "solo.mp3", "timeline": "1. A 0:00", "notes_from_video": True}, "song list"),
])
def test_api_refuses_bad_jobs(api, body, problem):
    port, app, _ = api
    status, data = _call(port, "POST", "/api/jobs", body)
    assert status == 400 and problem in data["error"]
    assert app.store.jobs() == []


def test_api_takes_a_video_look_and_refuses_an_unknown_one(api):
    port, app, _ = api
    status, data = _call(port, "POST", "/api/jobs", {"file": "solo.mp3", "video": True, "effects": "Sparks, glow"})
    assert status == 200
    assert app.store.job(data["id"])["options"]["effects"] == "glow,sparks", "checked and written the same way"
    status, data = _call(port, "POST", "/api/jobs", {"file": "solo.mp3", "video": True, "effects": "disco"})
    assert status == 400 and "unknown effect disco" in data["error"]


def test_api_opens_the_songs_folder(api, monkeypatch):
    port, _, songs = api
    opened = []
    monkeypatch.setattr("os.startfile", opened.append, raising=False)
    assert _call(port, "POST", "/api/open-folder", {"folder": "songs"})[0] == 200
    assert opened == [songs.resolve()]
    assert _call(port, "POST", "/api/open-folder", {"folder": "C:/Windows"})[0] == 400


# -- a new video for a song you already have

def test_a_new_video_only_counts_the_player_and_the_video():
    p = Progress(video=True, notes_from_video=False, rerender=True)
    p.apply({"type": "plan", "songs": [{"title": "A", "duration": 100}], "video": True}, now=0)
    assert p.eta(0) == pytest.approx(100 * (0.005 + 0.35))
    p.apply({"type": "progress", "song": 1, "stage": "player", "fraction": 1.0}, now=1)
    assert p.overall() == pytest.approx(0.005 / 0.355), "not 70 % done as if it had listened to the recording first"


def test_a_new_video_runs_from_the_songs_own_score_and_says_so(tmp_path, fake):
    store = Store(tmp_path / "db.sqlite")
    jobs = Jobs(store, tmp_path / "logs", tmp_path / "out", command=[sys.executable, str(fake)])
    score = tmp_path / "out" / "solo" / "solo.score.json"
    job = jobs.add(str(score), video=True, notes_from_video=False, timeline=None, effects="glow", rerender="Solo")
    _wait(store, job, {"done", "failed"})
    jobs.stop()
    args = json.loads(fake.with_suffix(".args").read_text())
    assert args == [str(score), "--progress", "json", "--effects", "glow"], "no -o, no --resume: written beside the score"
    assert jobs.list()[0]["name"] == "Solo (new video)"
    store.close()


def _library_song(app, folder="solo", mid=False):
    from pianoviz.model import NoteEvent, Score

    path = app.out_root / folder / f"{folder}.score.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    Score(source=f"{folder}.m4a", duration=60.0, notes=[NoteEvent(60, 1.0, 2.0, 80)]).save(path)
    if mid:
        (path.parent / f"{folder}.mid").write_bytes(b"MThd")
    return f"{folder}/{folder}.score.json"


def test_api_makes_a_new_video_for_a_song_in_the_library(api):
    port, app, _ = api
    song = _library_song(app)
    status, made = _call(port, "POST", "/api/jobs", {"song": song, "effects": "Sparks"})
    assert status == 200
    options = app.store.job(made["id"])["options"]
    assert options["rerender"] == "solo" and options["effects"] == "sparks" and options["video"] is True
    assert _wait(app.store, made["id"], {"done", "failed"})["status"] == "done"
    args = json.loads((app.jobs.command[-1] and __import__("pathlib").Path(app.jobs.command[-1]).with_suffix(".args")).read_text())
    assert args[0] == str((app.out_root / song).resolve()) and args[-2:] == ["--effects", "sparks"]
    status, data = _call(port, "POST", "/api/jobs", {"song": "nope/nope.score.json"})
    assert status == 400 and "choose a song from your library" in data["error"]
    status, data = _call(port, "POST", "/api/jobs", {"song": song, "effects": "disco"})
    assert status == 400 and "unknown effect disco" in data["error"]


def test_the_library_points_to_a_songs_midi_file_when_it_has_one(api):
    port, app, _ = api
    _library_song(app, "with", mid=True)
    _library_song(app, "without")
    songs = {s["title"]: s for s in _call(port, "GET", "/api/songs")[1]["songs"]}
    assert songs["with"]["midi"] == "/out/with/with.mid" and songs["without"]["midi"] is None
