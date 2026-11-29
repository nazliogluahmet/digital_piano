"""Fixtures for the browser tests: a headless browser, and a small demo song served by the app."""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import pytest
import soundfile as sf
from devtools import INIT_SCRIPT, Browser, find_browser

from pianoviz.app.server import App, make_server, serve_in_background
from pianoviz.model import ChordEvent, NoteEvent, PedalEvent, Score
from pianoviz.render.web import write_player
from pianoviz.synth import SAMPLE_RATE, render, write_hand_tracks, write_piano_track

BAR = 2.4  # seconds: four beats at 100 BPM
# (chord, root pitch class, quality, bass note, right-hand tones): C Am F G, a bar each
PROGRESSION = [
    ("C", 0, "maj", 36, [60, 64, 67]),
    ("Am", 9, "min", 45, [57, 60, 64]),
    ("F", 5, "maj", 41, [57, 60, 65]),
    ("G", 7, "maj", 43, [59, 62, 67]),
]


def demo_score(source: Path, right_press: float | None = None) -> Score:
    """`right_press`: the right hand lifts its keys this long after striking them, the pedal holding the sound on."""
    notes, chords = [], []
    for i, (label, root, quality, bass, tones) in enumerate(PROGRESSION):
        start = i * BAR
        notes.append(NoteEvent(bass, start, start + BAR - 0.05, 70 + 6 * i, "L"))
        press = None if right_press is None else start + right_press
        notes += [NoteEvent(p, start, start + BAR - 0.05, 55 + 12 * i, "R", press=press) for p in tones]
        chords.append(ChordEvent(start, start + BAR, label, root, quality, bass % 12))
    duration = len(PROGRESSION) * BAR + 1.0
    return Score(source=str(source), duration=duration, tempo=100.0, meter=4, key="C major", notes=notes,
                 chords=chords, beats=[round(k * 0.6, 4) for k in range(int(duration / 0.6))],
                 downbeats=[round(i * BAR, 4) for i in range(len(PROGRESSION))])


@dataclass
class Site:
    url: str
    out: Path
    stem: str = "demo"

    @property
    def song_id(self) -> str:
        return f"{self.stem}/{self.stem}.score.json"

    def player(self, query: str = "", stem: str | None = None) -> str:
        stem = stem or self.stem
        return f"{self.url}/out/{stem}/{stem}.html{query}"


@pytest.fixture(scope="session")
def browser():
    exe = find_browser()
    if exe is None:
        pytest.skip("no Chrome or Edge found (set PIANOVIZ_CHROME to its path)")
    b = Browser(exe)
    yield b
    b.close()


@pytest.fixture
def page(browser):
    p = browser.new_page()
    p.add_init_script(INIT_SCRIPT)
    yield p
    errors, _ = list(p.errors), p.close()
    assert not errors, f"the page reported errors: {errors}"


@pytest.fixture(scope="session")
def site(tmp_path_factory):
    """A temporary out/ with one small song (its score, audio, a track per hand and its player), served by
    the app on a free port."""
    root = tmp_path_factory.mktemp("browser-site")
    folder = root / "out" / "demo"
    folder.mkdir(parents=True)
    wav = folder / "demo.wav"
    score = demo_score(wav)
    sf.write(wav, render(score.notes, [], None), SAMPLE_RATE)
    score.save(folder / "demo.score.json")
    (folder / "demo.match.json").write_text('{"match": 0.712, "pitch": 0.6, "chroma": 0.7, "rhythm": 0.8, "seconds": 10}')
    write_hand_tracks(score.notes, score.pedals, folder, "demo")
    write_piano_track(score.notes, score.pedals, folder, "demo")  # the demo has a piano version, ring only its recording
    write_player(score, folder, "demo")
    ring = root / "out" / "ring"  # the same song, its right hand lifting after 0.6 s while the pedal holds it on
    ring.mkdir()
    ring_score = demo_score(wav, right_press=0.6)
    ring_score.pedals = [PedalEvent(0.01, 4.7), PedalEvent(4.8, 9.5)]  # down from the very start, as in most songs
    ring_score.save(ring / "ring.score.json")
    write_player(ring_score, ring, "ring")
    (root / "songs").mkdir()
    sf.write(root / "songs" / "clip.wav", render(score.notes[:2], [], None), SAMPLE_RATE)  # something to add from the form
    app = App(root / "out", root / "data", songs_dir=root / "songs")
    server, url = make_server(app, port=0)
    serve_in_background(server)
    yield Site(url=url, out=root / "out")
    server.shutdown()
    app.close()


def quoted(path: str) -> str:
    return urllib.parse.quote(path)
