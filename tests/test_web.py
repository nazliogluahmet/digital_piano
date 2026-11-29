"""Web player: generated page, JavaScript unit tests, and JS/Python keyboard parity."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from pianoviz.instruments.piano import KeyboardLayout
from pianoviz.model import ChordEvent, NoteEvent, Score
from pianoviz.render.web import build_player_html, player_build, refresh_players, write_live_page, write_player

ROOT = Path(__file__).parents[1]
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def test_player_page_embeds_score_and_copies_audio(tmp_path):
    audio = tmp_path / "My Song.mp3"
    audio.write_bytes(b"fake audio")
    score = Score(source=str(audio), duration=3.0, notes=[NoteEvent(60, 0.5, 1.0, 80, "R")],
                  chords=[ChordEvent(0.0, 3.0, "C</script>", 0, "maj", 0)])
    out = tmp_path / "out"
    out.mkdir()
    text = write_player(score, out, "My Song").read_text(encoding="utf-8")
    assert (out / "My Song.mp3").read_bytes() == b"fake audio"
    assert 'src="My%20Song.mp3"' in text
    data = re.search(r'<script type="application/json" id="score-data">(.*?)</script>', text, re.S).group(1)
    assert json.loads(data)["chords"][0]["label"] == "C</script>"  # escaped so it cannot close the tag
    assert "export function drawFrame" in text
    assert not any(token in text for token in ("/*__JS__*/", "/*__CSS__*/", "__SCORE_JSON__", "__AUDIO_SRC__"))


def test_player_without_audio_still_written(tmp_path):
    score = Score(source=str(tmp_path / "gone.wav"), duration=1.0)
    text = write_player(score, tmp_path, "gone").read_text(encoding="utf-8")
    assert 'src=""' in text  # the page falls back to silent playback


def test_old_player_pages_get_the_current_player_and_keep_their_audio(tmp_path):
    audio = tmp_path / "My Song.mp3"
    audio.write_bytes(b"fake audio")
    song = tmp_path / "out" / "set" / "01 My Song"
    song.mkdir(parents=True)
    score = Score(source=str(audio), duration=3.0, notes=[NoteEvent(60, 0.5, 1.0, 80, "R")])
    score.save(song / "My Song.score.json")
    page = write_player(score, song, "My Song")
    assert f'<meta name="pianoviz-build" content="{player_build()}">' in page.read_text(encoding="utf-8")
    assert refresh_players(tmp_path / "out") == [], "written by this player: left alone"
    # a page from before (no fingerprint, an old Key menu), whose original audio has since moved away
    old = page.read_text(encoding="utf-8").replace(f'<meta name="pianoviz-build" content="{player_build()}">', "")
    page.write_text(old.replace('<option value="12">1 octave up</option>', ""), encoding="utf-8")
    audio.unlink()
    (tmp_path / "out" / "live").mkdir()
    (tmp_path / "out" / "live" / "live.html").write_text("<html><head></head></html>", encoding="utf-8")
    assert refresh_players(tmp_path / "out") == [page, tmp_path / "out" / "live" / "live.html"]
    text = page.read_text(encoding="utf-8")
    assert '<option value="12">1 octave up</option>' in text, "the current Key menu"
    assert 'src="My%20Song.mp3"' in text, "still playing the copy beside it"
    assert player_build() in (tmp_path / "out" / "live" / "live.html").read_text(encoding="utf-8")
    assert not list((tmp_path / "out").rglob("*.tmp"))


def _module_script(page: str) -> str:
    return re.search(r'<script type="module">(.*?)</script>', page, re.S).group(1)


@needs_node
def test_bundled_page_script_is_one_valid_module(tmp_path):
    """theory.js + midi.js + player.js inlined: no relative imports left, no clashing names."""
    page = build_player_html(Score(source="x.mp3", duration=1.0), "", "x")
    script = _module_script(page)
    assert 'from "./' not in script
    assert "function detectChord" in script and "function parseMidi" in script and "function start" in script
    assert "class LaptopPiano" in script and "function backingNotes" in script  # reference sounds
    assert all(f'id="{control}"' in page for control in ("backing", "hear-first", "sound", "look"))
    path = tmp_path / "bundle.mjs"
    path.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_live_page_has_no_song(tmp_path):
    text = write_live_page(tmp_path).read_text(encoding="utf-8")
    assert (tmp_path / "live.html").is_file()
    data = re.search(r'<script type="application/json" id="score-data">(.*?)</script>', text, re.S).group(1)
    assert json.loads(data)["notes"] == []
    assert 'src=""' in text and 'id="piano-connect"' in text


@needs_node
def test_javascript_unit_tests():
    r = subprocess.run([NODE, "--test", "tests/web/*.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@needs_node
def test_js_recorder_midi_reads_back_in_python(tmp_path):
    """The browser recorder's .mid must be a valid MIDI file with the played timing."""
    path = (tmp_path / "take.mid").as_posix()
    script = (
        "import('./src/pianoviz/web/midi.js').then(m => {"
        " const r = new m.Recorder(); r.begin(0);"
        " r.add([0xb0, 64, 127], 250); r.add([0x90, 60, 100], 500); r.add([0x90, 64, 90], 500);"
        " r.add([0x80, 60, 0], 1500); r.add([0x80, 64, 0], 1750); r.add([0xb0, 64, 0], 2000);"
        f" require('fs').writeFileSync('{path}', r.end()); }})"
    )
    subprocess.run([NODE, "-e", script], cwd=ROOT, check=True, capture_output=True)
    import pretty_midi

    pm = pretty_midi.PrettyMIDI(path)
    notes = sorted((n.pitch, round(n.start, 3), round(n.end, 3), n.velocity) for n in pm.instruments[0].notes)
    assert notes == [(60, 0.5, 1.5, 100), (64, 0.5, 1.75, 90)]
    pedal = [(c.value, round(c.time, 3)) for c in pm.instruments[0].control_changes if c.number == 64]
    assert pedal == [(127, 0.25), (0, 2.0)]


@needs_node
def test_js_keyboard_matches_python():
    widths = [1920, 1280, 1366, 333]
    script = ("import('./src/pianoviz/web/player.js').then(m => console.log(JSON.stringify("
              f"{widths}.map(w => [...m.keyboardLayout(w).spans]))))")
    r = subprocess.run([NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
    for width, spans in zip(widths, json.loads(r.stdout)):
        kb = KeyboardLayout(width)
        assert {p: tuple(s) for p, s in spans} == {p: kb.span(p) for p in range(21, 109)}


@needs_node
def test_player_and_video_lift_repeated_keys_the_same_way():
    """liftOf (player.js) and shown_ends (video.py) are the same rule: compare them on a messy list of notes."""
    from pianoviz.render.video import shown_ends

    rng = [(37 * i % 17, 11 * i % 13) for i in range(60)]
    notes = [NoteEvent(60 + (a % 3), round(0.05 * i + 0.001 * a, 4), round(0.05 * i + 0.01 * (b + 1) * 4, 4), 80)
             for i, (a, b) in enumerate(rng)]  # three keys, repeated at varying gaps, some overlapping
    script = ("import('./src/pianoviz/web/player.js').then(m => console.log(JSON.stringify("
              f"m.prepareSong({{duration: 10, notes: {json.dumps([n.__dict__ for n in notes])}}}).notes.map(n => [n.pitch, n.onset, n.lift]))))")
    r = subprocess.run([NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
    from_player = {(p, o): lift for p, o, lift in json.loads(r.stdout)}
    for n, lift in zip(notes, shown_ends(notes)):
        assert from_player[(n.pitch, n.onset)] == pytest.approx(lift, abs=1e-9), n
    assert any(lift < n.offset - 1e-6 for n, lift in zip(notes, shown_ends(notes))), "some were lifted: the test means something"
