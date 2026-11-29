"""The player in a real browser: what it draws, what it sounds (on the laptop or on a fake piano), and
how the per-hand tracks follow the song. The demo song is C Am F G, a 2.4 s bar each, so at 3 s the
chord is Am: bass A2, then A3 C4 E4."""

from __future__ import annotations

import time

import pytest
from conftest import quoted
from helpers import AM, F, RIGHT_BLUE, click_checkbox, load, pitch_of, pitches, pixel, sent, strikes, tones

from pianoviz.render.web import write_live_page

pytestmark = pytest.mark.browser

# ---------------------------------------------------------------------------------- drawing

def test_the_player_draws_the_song_and_lights_the_keys_it_plays(page, site):
    g = load(page, site.player("?t=0.5"))
    assert pixel(page, g.key_x(60), g.low_y) == RIGHT_BLUE, "C4 is held by the right hand: lit in its colour"
    white_unlit = pixel(page, g.key_x(72), g.low_y)
    assert white_unlit[0] > 200 and white_unlit[1] > 200, "C5 isn't played: an ordinary white key"
    assert page.eval("document.getElementById('time').textContent").endswith("/ 0:10")
    assert page.eval("document.querySelectorAll('#controls [data-song-only]').length") > 10


# ---------------------------------------------------------------------------------- hands

def test_each_hand_sound_follows_the_song_and_mutes_a_hand(page, site):
    load(page, site.player())
    page.wait_for("!document.getElementById('sound-label').hidden", what="the Sound menu (both hand tracks exist)")
    page.eval("(() => { const s = document.getElementById('sound'); s.value = 'hands'; s.dispatchEvent(new Event('change')); })()")
    state = ("(() => { const a = document.getElementById('audio'); return {song: a.currentTime, muted: a.muted, rate: a.playbackRate,"
             " tracks: window.__tracks.map((t) => ({src: t.src.split('/').pop(), t: t.currentTime, paused: t.paused, muted: t.muted, rate: t.playbackRate}))}; })()")
    first = page.eval(state)
    assert first["muted"] and sorted(t["src"] for t in first["tracks"]) == ["demo.left.m4a", "demo.right.m4a"], \
        "the recording goes quiet (it stays the clock) and the two hand tracks are loaded"

    click_checkbox(page, "play")
    page.wait_for(f"({state}).song > 0.8", 10, "playback")
    s = page.eval(state)
    assert all(not t["paused"] and abs(t["t"] - s["song"]) < 0.3 for t in s["tracks"]), s

    page.eval("(() => { const h = document.getElementById('hand-L'); h.checked = false; h.dispatchEvent(new Event('change')); })()")
    page.wait_for(f"({state}).tracks.map((t) => t.muted).join() === 'true,false'", 3, "the left track to mute")
    left, right = page.eval(state)["tracks"]
    assert left["src"].startswith("demo.left") and left["muted"] and not right["muted"]

    page.press("ArrowRight")  # +5 s
    page.wait_for(f"(() => {{ const s = {state}; return s.song > 5.5 && s.tracks.every((t) => Math.abs(t.t - s.song) < 0.4); }})()",
                  5, "the tracks to follow a jump")

    page.eval("(() => { const sp = document.getElementById('speed'); sp.value = '0.5'; sp.dispatchEvent(new Event('change')); })()")
    page.wait_for(f"({state}).tracks.every((t) => t.rate === 0.5)", 3, "the tracks to slow down")

    click_checkbox(page, "play")  # pause
    page.wait_for(f"({state}).tracks.every((t) => t.paused)", 3, "the tracks to pause")

    page.eval("(() => { const s = document.getElementById('sound'); s.value = 'recording'; s.dispatchEvent(new Event('change')); })()")
    assert page.eval(state)["muted"] is False, "back to the recording"


# ---------------------------------------------------------------------------------- hearing notes

def test_a_clicked_key_and_a_clicked_chord_sound_through_the_laptop(page, site):
    g = load(page, site.player("?t=3"))  # Am
    page.click(g.key_x(60), g.key_y)
    page.wait_for("window.__oscs.length >= 2", 3, "a tone")
    assert sorted(round(o["f"], 1) for o in tones(page)) == [261.6, 523.3], "C4 and the quiet octave above it"
    pink = pixel(page, g.key_x(60), g.low_y)
    assert pink[0] > 200 and pink[1] < 140 and pink[2] > 120, f"the key lights pink while it sounds: {pink}"
    page.wait_for(f"(() => {{ const d = window.devicePixelRatio || 1; const p = document.getElementById('stage').getContext('2d')"
                  f".getImageData(Math.round({g.key_x(60)} * d), Math.round({g.low_y} * d), 1, 1).data; return p[1] > 150; }})()",
                  3, "the key to go back to normal")

    before = len(tones(page))
    page.click(40, g.header_h / 2)  # the big chord at the top left
    page.wait_for(f"window.__oscs.length > {before}", 3, "the chord")
    assert pitches(page, before) >= AM, pitches(page, before)


def test_a_connected_piano_gets_the_notes_instead_of_the_laptop(page, site):
    g = load(page, site.player("?t=3"))
    click_checkbox(page, "piano-connect")
    page.wait_for("document.body.dataset.midi === 'connected'", 5, "the fake piano")
    page.eval("window.__sent.length = 0; window.__oscs.length = 0")

    page.click(g.key_x(60), g.key_y)
    page.wait_for("window.__sent.length >= 2", 3, "the key's notes")
    messages = [m["bytes"] for m in sent(page)]
    assert messages[0] == [0x90, 60, 80] and messages[1] == [0x80, 60, 0], messages
    assert tones(page) == [], "the laptop stays quiet while a piano is connected"

    page.eval("window.__sent.length = 0")
    page.click(40, g.header_h / 2)
    page.wait_for("window.__sent.filter((m) => m.bytes[0] === 0x90).length >= 4", 3, "the chord")
    assert {m["bytes"][1] for m in sent(page) if m["bytes"][0] == 0x90} == AM

    page.eval("window.__sent.length = 0")
    click_checkbox(page, "backing")
    click_checkbox(page, "play")
    page.wait_for("document.getElementById('audio').currentTime > 5.0", 15, "the song to reach the F chord")
    click_checkbox(page, "play")
    page.wait_for("window.__sent.some((m) => m.bytes[0] === 0xB0 && m.bytes[1] === 123)", 3, "all notes off on pause")
    notes_on = [m for m in sent(page) if m["bytes"][0] == 0x90]
    assert {m["bytes"][1] for m in notes_on[:4]} == AM, "it joined the Am chord at once"
    assert F <= {m["bytes"][1] for m in notes_on}, "and struck F when the chord changed"
    assert all(m["ts"] is not None and m["ts"] >= m["wall"] - 50 for m in notes_on), "timestamped, not late"
    assert tones(page) == []


def test_chord_backing_on_the_laptop_joins_the_chord_and_follows_the_changes(page, site):
    g = load(page, site.player("?t=3"))
    click_checkbox(page, "backing")
    assert tones(page) == [], "nothing sounds until the song plays"
    click_checkbox(page, "play")
    page.wait_for("document.getElementById('audio').currentTime > 5.0", 15, "the song to reach the F chord")
    click_checkbox(page, "play")
    played = strikes(page)
    ordered = sorted(played.items())
    assert abs(ordered[0][0] - 3.0) < 0.5 and ordered[0][1] >= AM, f"Am sounds at once, from where playback began: {ordered}"
    assert any(abs(t - 4.8) < 0.5 and notes >= F for t, notes in ordered), f"F strikes at the chord change: {ordered}"
    page.wait_for("document.getElementById('audio').paused", 3, "the pause")
    count = len(tones(page))
    time.sleep(0.6)
    assert len(tones(page)) == count, "nothing more once paused"


def test_hear_first_plays_each_practice_step_once_and_h_plays_it_again(page, site):
    load(page, site.player("?practice=R"))
    click_checkbox(page, "hear-first")
    page.wait_for("window.__oscs.length >= 6", 5, "the first step to sound")
    assert pitches(page) >= {60, 64, 67}, "the right hand's first step: C4 E4 G4 (each tone has an octave partial too)"
    assert "Play" in page.eval("document.getElementById('practice-info').textContent")
    time.sleep(0.8)
    assert len(tones(page)) == 6, "once, not again and again"
    page.press("h")
    page.wait_for("window.__oscs.length >= 12", 3, "H to play it again")


def test_the_live_page_hides_the_song_controls_and_still_sounds_a_clicked_key(page, site):
    (site.out / "live").mkdir(exist_ok=True)
    live = write_live_page(site.out / "live")
    g = load(page, f"{site.url}/out/live/{live.name}")
    for control in ("backing", "hear-first", "sound-label", "play"):
        shown = page.eval(f"getComputedStyle(document.getElementById('{control}').closest('label') || document.getElementById('{control}')).display")
        assert shown == "none", control
    page.click(g.width / 2, g.low_y)
    page.wait_for("window.__oscs.length >= 2", 3, "a tone")


def test_the_library_lists_the_song_and_opens_its_player(page, site):
    page.goto(f"{site.url}/app/library.html")
    page.wait_for("document.querySelectorAll('.song').length >= 1", 10, "the song list")
    assert "demo" in page.eval("document.body.innerText").lower()
    assert "sound 71%" in page.eval("document.querySelector('.song .meta').textContent"), "the sound match, next to key and tempo"
    assert "reverby" in page.eval("document.querySelector('.song .meta').title"), "with its explanation"
    page.goto(f"{site.url}/out/{quoted('demo/demo.html')}?app=1")
    page.wait_for("document.body.dataset.audio === 'ready'", 15, "the player")
    assert not page.eval("document.getElementById('library-link').hidden"), "a way back to the library inside the app"


def test_a_key_struck_again_is_shown_lifted_in_between(page, site):
    # in the demo song C4 sounds to the end of the C bar (2.35 s) and is struck again by the Am bar at 2.4 s
    g = load(page, site.player("?t=2.0"))
    assert pixel(page, g.key_x(60), g.low_y) == RIGHT_BLUE
    g = load(page, site.player("?t=2.35"))
    lifted = pixel(page, g.key_x(60), g.low_y)
    assert lifted[0] > 200 and lifted[1] > 200, f"between the strikes the key is shown released: {lifted}"
    g = load(page, site.player("?t=2.45"))
    assert pixel(page, g.key_x(60), g.low_y) == RIGHT_BLUE, "struck again"
