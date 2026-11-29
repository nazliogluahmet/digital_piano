"""The player's looks (glow, key press, sparks, rounded bars, loudness colour) as drawn in a real browser.

The demo song is C Am F G, a bar (2.4 s) each; the right hand's velocity rises by bar, 55 to 91, so the
loudness look has something to show. A paused player draws the same frame every time, which these
tests compare with the plain frame.
"""

from __future__ import annotations

import pytest
from helpers import RIGHT_BLUE, brightness, load, pixel, region

pytestmark = pytest.mark.browser

HIT_RED = (214, 48, 72)
PRESS_SHADE = (0x34, 0x34, 0x3A)


def lane(page, g, pitch: int, above: int = 130) -> str:
    """The pixels above the hit line around a key: where glow and sparks appear."""
    x = g.key_x(pitch)
    return region(page, x - 60, g.kb_top - above, x + 60, g.kb_top - 6)


def test_the_look_menu_changes_the_picture_and_is_remembered(page, site):
    g = load(page, site.player("?t=0.5"))
    plain = lane(page, g, 60)
    page.eval("(() => { const m = document.getElementById('look'); m.value = 'glow'; m.dispatchEvent(new Event('change')); })()")
    page.frames()
    assert lane(page, g, 60) != plain, "glow lights the lane above the key"
    assert page.eval("localStorage.getItem('pianoviz.look')") == "glow"

    g = load(page, site.player("?t=0.5"))  # a new visit: the choice is kept
    assert page.eval("document.getElementById('look').value") == "glow"
    assert lane(page, g, 60) != plain

    page.eval("(() => { const m = document.getElementById('look'); m.value = 'plain'; m.dispatchEvent(new Event('change')); })()")
    page.frames()
    assert lane(page, g, 60) == plain, "back to plain: the very same frame as before"
    assert page.eval("[...document.getElementById('look').options].map((o) => o.value).join()") == \
        "plain,glow,press,sparks,rounded,loudness,all"


def test_a_look_in_the_address_overrides_the_menu_and_a_custom_mix_works(page, site):
    g = load(page, site.player("?t=0.5&looks=glow,sparks"))
    assert page.eval("document.getElementById('look').value") == "glow,sparks", "shown as a custom choice"
    page.eval("localStorage.removeItem('pianoviz.look')")
    plain = load(page, site.player("?t=0.5")) and lane(page, g, 60)
    mixed = load(page, site.player("?t=0.25&looks=glow,sparks")) and lane(page, g, 60)
    assert mixed != plain
    load(page, site.player("?t=0.5&looks=nonsense"))  # an unknown name is ignored, the page still works
    assert lane(page, g, 60) == plain


def test_glow_lights_the_lane_beside_a_sounding_key(page, site):
    g = load(page, site.player("?t=0.5"))
    beside = (g.key_x(62), g.kb_top - 12)  # D4 is silent; C4 and E4 sound next to it
    before = pixel(page, *beside)
    g = load(page, site.player("?t=0.5&looks=glow"))
    after = pixel(page, *beside)
    assert brightness(after) > brightness(before) + 25, (before, after)


def test_key_press_sinks_a_held_key(page, site):
    g = load(page, site.player("?t=0.5&looks=press"))
    assert pixel(page, g.key_x(60), g.kb_top + 2) == PRESS_SHADE, "a shadow where the key's top edge was"
    assert pixel(page, g.key_x(60), g.low_y) == RIGHT_BLUE, "the rest of the key is lit as before"
    g = load(page, site.player("?t=0.5"))
    assert pixel(page, g.key_x(60), g.kb_top + 2) == RIGHT_BLUE


def test_sparks_burst_when_a_note_starts_and_are_gone_a_second_later(page, site):
    g = load(page, site.player("?t=0.5"))
    plain_early = lane(page, g, 60, above=200)
    g = load(page, site.player("?t=0.25&looks=sparks"))
    assert lane(page, g, 60, above=200) != region(page, 0, 0, 1, 1) and lane(page, g, 60, above=200) != plain_early
    g = load(page, site.player("?t=1.5"))
    plain_late = lane(page, g, 60, above=200)
    g = load(page, site.player("?t=1.5&looks=sparks"))
    assert lane(page, g, 60, above=200) == plain_late, "the notes started 1.5 s ago: their sparks have faded"


def test_rounded_bars_cut_their_corners(page, site):
    # at 1.0 s the Am chord's A3 bar is still falling: its bottom end is free, its top runs off the screen
    g = load(page, site.player("?t=1.0"))
    pps = (g.kb_top - g.header_h) / 2.5
    y_bottom = round(g.kb_top - (2.4 - 1.0) * pps)
    x_left = round(g.whites.index(57) * g.width / 52) + 3  # the bar's left edge
    row = y_bottom - 1
    background = pixel(page, x_left - 6, row)
    distance = lambda a, b: sum(abs(x - y) for x, y in zip(a, b))
    square = distance(pixel(page, x_left, row), background)
    assert square > 100, "square corner: the bar's edge colour, far from the background"
    g = load(page, site.player("?t=1.0&looks=rounded"))
    assert distance(pixel(page, x_left, row), background) < square / 4, "rounded: the corner is cut away (smooth-edged)"
    assert brightness(pixel(page, x_left + 9, y_bottom - 5)) > brightness(pixel(page, x_left + 9, g.header_h + 20)), \
        "lighter toward the bottom (the gradient)"


def test_loudness_colours_louder_notes_brighter(page, site):
    g = load(page, site.player("?t=0.5"))  # the first bar: right hand at velocity 55
    soft_plain = pixel(page, g.key_x(67), g.low_y)
    g = load(page, site.player("?t=7.5"))  # the last bar: velocity 91
    assert pixel(page, g.key_x(67), g.low_y) == soft_plain == RIGHT_BLUE, "the same blue without the look"
    g = load(page, site.player("?t=0.5&looks=loudness"))
    soft = pixel(page, g.key_x(67), g.low_y)
    g = load(page, site.player("?t=7.5&looks=loudness"))
    loud = pixel(page, g.key_x(67), g.low_y)
    assert brightness(loud) > brightness(soft) + 100, (soft, loud)


def test_every_look_leaves_the_hit_line_red(page, site):
    g = load(page, site.player("?t=0.5&looks=all"))
    for pitch in (72, 79, 84):  # keys nothing plays
        assert pixel(page, g.key_x(pitch), g.kb_top - 2) == HIT_RED, pitch


def test_the_add_recording_form_offers_a_video_look_only_with_a_video(page, site):
    page.goto(f"{site.url}/app/create.html")
    page.wait_for("!!document.getElementById('start-job')", 10, "the Create page")
    # stand in for the server: remember what the form sends
    page.eval("""(() => { window.__posts = []; const real = window.fetch;
      window.fetch = (url, options) => (options && options.method === 'POST' && url === '/api/jobs')
        ? (window.__posts.push(JSON.parse(options.body)), Promise.resolve(new Response('{"id": 1}', { headers: { 'Content-Type': 'application/json' } })))
        : real(url, options); })()""")
    page.wait_for("document.querySelectorAll('#file-list .file').length >= 1", 10, "the recordings of the songs folder")
    page.eval("document.querySelector('#file-list .file').click()")
    assert page.eval("document.getElementById('opt-look').disabled") is True, "no video, no look"
    page.eval("document.getElementById('opt-video').click()")
    assert page.eval("document.getElementById('opt-look').disabled") is False
    page.eval("(() => { const m = document.getElementById('opt-look'); m.value = 'glow'; m.dispatchEvent(new Event('change')); })()")
    page.eval("document.getElementById('start-job').click()")
    page.wait_for("window.__posts.length === 1", 5, "the job to be sent")
    posted = page.eval("window.__posts[0]")
    assert posted["video"] is True and posted["effects"] == "glow" and posted["file"] == "clip.wav", posted


def test_a_key_is_bright_while_down_and_faint_while_the_pedal_holds_it(page, site):
    g = load(page, site.player("?t=0.3", stem="ring"))
    assert pixel(page, g.key_x(60), g.low_y) == RIGHT_BLUE, "the key is down"
    assert not page.eval("document.getElementById('ringing-label').hidden")
    g = load(page, site.player("?t=1.0", stem="ring"))
    faint = pixel(page, g.key_x(60), g.low_y)
    assert faint != RIGHT_BLUE and brightness(faint) > brightness(RIGHT_BLUE) and faint[0] < 200, f"ringing: a pale tint {faint}"
    assert pixel(page, g.key_x(60), g.kb_top - 2) == HIT_RED, "the hit line stays red"
    page.eval("document.getElementById('ringing').click()")
    page.frames()
    up = pixel(page, g.key_x(60), g.low_y)
    assert up[0] > 200 and up[1] > 200, f"ringing off: the key shows up {up}"
    assert page.eval("localStorage.getItem('pianoviz.ringing')") == "off"
    page.eval("document.getElementById('ringing').click()")  # leave it on for other tests
    load(page, site.player("?t=1.0"))
    assert page.eval("document.getElementById('ringing-label').hidden"), "a song without known presses has no Ringing switch"
