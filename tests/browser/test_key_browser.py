"""Playing a song in another key, showing only its melody or bass, and the Notes sound: in the real player."""

from conftest import quoted
from helpers import RIGHT_BLUE, brightness, load, pitches, pixel

LEFT_ORANGE = (255, 170, 60)


def is_white(rgb):
    return rgb[0] > 200 and rgb[1] > 200 and rgb[2] > 190


def forget_sound(page):  # the sound you pick is remembered for every song: leave none behind for other tests
    page.eval("localStorage.removeItem('pianoviz.sound')")


def play(page):
    page.eval("document.getElementById('play').click()")


def test_another_key_moves_the_notes_the_chords_and_the_sound(page, site):
    g = load(page, site.player("?t=0.5&shift=2"))
    assert page.eval("document.getElementById('shift').value") == "2"
    # the first chord is C E G (60 64 67); two semitones up it is D F# A (62 66 69)
    assert pixel(page, g.key_x(62), g.low_y) == RIGHT_BLUE and pixel(page, g.key_x(69), g.low_y) == RIGHT_BLUE
    for pitch in (60, 64, 67):
        assert is_white(pixel(page, g.key_x(pitch), g.low_y)), f"{pitch} is no longer played"
    note = page.eval("document.getElementById('shift-note').textContent")
    assert "+2 semitones" in note and "notes play instead of the recording" in note, note
    assert page.eval("document.getElementById('sound').value") == "notes"
    assert page.eval("document.getElementById('audio').muted") is True, "the recording is in the old key: muted"


def test_an_octave_up_plays_the_same_chord_twelve_keys_higher(page, site):
    g = load(page, site.player("?t=0.5&shift=12"))
    assert page.eval("document.getElementById('shift').value") == "12"
    assert pixel(page, g.key_x(72), g.low_y) == RIGHT_BLUE and pixel(page, g.key_x(79), g.low_y) == RIGHT_BLUE, "C E G an octave up"
    assert is_white(pixel(page, g.key_x(60), g.low_y)), "not where it was written"
    note = page.eval("document.getElementById('shift-note').textContent")
    assert "1 octave up, same key" in note, note
    options = page.eval("[...document.getElementById('shift').options].map((o) => o.value)")
    assert options[:2] == ["-24", "-12"] and options[-2:] == ["12", "24"]
    forget_sound(page)


def test_in_another_key_the_notes_play_through_the_laptop_in_the_new_key(page, site):
    load(page, site.player("?shift=2"))
    play(page)
    page.wait_for("window.__oscs.length >= 6", 5, "the first chord")
    heard = pitches(page)
    assert {62, 66, 69} <= heard, heard
    assert heard.isdisjoint({60, 64, 67}), f"not the original chord: {heard}"
    play(page)


def test_back_to_the_original_key_brings_back_the_recording(page, site):
    load(page, site.player("?t=0.5"))
    page.eval("(() => { const s = document.getElementById('shift'); s.value = '3'; s.dispatchEvent(new Event('change')); })()")
    assert page.eval("document.getElementById('sound').value") == "notes"
    page.eval("(() => { const s = document.getElementById('shift'); s.value = '0'; s.dispatchEvent(new Event('change')); })()")
    assert page.eval("document.getElementById('sound').value") == "recording"
    assert page.eval("document.getElementById('audio').muted") is False
    assert page.eval("document.getElementById('shift-note').textContent") == ""
    g = load(page, site.player("?t=0.5"))
    assert pixel(page, g.key_x(60), g.low_y) == RIGHT_BLUE, "the original notes again"


def test_the_notes_that_fall_off_the_keyboard_are_counted(page, site):
    load(page, site.player("?t=0.5"))
    page.eval("(() => { const s = document.getElementById('shift'); s.value = '-6'; s.dispatchEvent(new Event('change')); })()")
    assert "−6 semitones" in page.eval("document.getElementById('shift-note').textContent")
    # a recording left chosen by hand stays, with a warning
    page.eval("(() => { const s = document.getElementById('sound'); s.value = 'recording'; s.dispatchEvent(new Event('change')); })()")
    assert "recording is still in the original key" in page.eval("document.getElementById('shift-note').textContent")
    forget_sound(page)


def test_melody_keeps_the_top_notes_and_bass_the_lowest(page, site):
    g = load(page, site.player("?t=0.5&show=melody"))
    assert pixel(page, g.key_x(67), g.low_y) == RIGHT_BLUE, "the top note of the chord"
    for pitch in (60, 64):
        assert is_white(pixel(page, g.key_x(pitch), g.low_y)), f"{pitch}: under the melody"
    assert is_white(pixel(page, g.key_x(36), g.low_y)), "the bass is hidden"
    assert "only the top notes" in page.eval("document.getElementById('shift-note').textContent")
    g = load(page, site.player("?t=0.5&show=bass"))
    assert not is_white(pixel(page, g.key_x(36), g.low_y)), "the bass note"
    assert is_white(pixel(page, g.key_x(67), g.low_y))
    g = load(page, site.player("?t=0.5"))
    assert pixel(page, g.key_x(60), g.low_y) == RIGHT_BLUE


def test_practice_asks_for_the_notes_in_the_new_key_and_only_the_part_shown(page, site):
    load(page, site.player("?shift=2&practice=R"))
    info = page.eval("document.getElementById('practice-info').textContent")
    assert "D4" in info and "A4" in info and "C4" not in info, info
    load(page, site.player("?show=melody&practice=R"))
    info = page.eval("document.getElementById('practice-info').textContent")
    assert "G4" in info and "C4" not in info and "E4" not in info, info
    # changing the key with practice on asks for the new notes at once
    page.eval("(() => { const s = document.getElementById('shift'); s.value = '2'; s.dispatchEvent(new Event('change')); })()")
    page.wait_for("document.getElementById('practice-info').textContent.includes('A4')", 3, "the practice step in the new key")


def test_the_notes_sound_plays_the_songs_notes_and_follows_the_hand_switches(page, site):
    load(page, site.player())
    page.eval("(() => { const s = document.getElementById('sound'); s.value = 'notes'; s.dispatchEvent(new Event('change')); })()")
    assert page.eval("document.getElementById('audio').muted") is True
    page.eval("document.getElementById('hand-L').click()")  # the left hand off: the bass stays quiet
    play(page)
    page.wait_for("window.__oscs.length >= 6", 5, "the right hand's chord")
    heard = pitches(page)
    assert {60, 64, 67} <= heard and 36 not in heard, heard
    assert page.eval("localStorage.getItem('pianoviz.sound')") == "notes", "a sound you pick yourself is kept, like Each hand"
    forget_sound(page)
    play(page)


def test_the_player_in_the_app_keeps_working_with_the_new_controls_on_the_live_page(page, site):
    page.goto(f"{site.url}/live")
    page.wait_for("document.body.classList.contains('live-page')", 15, "the live page")
    assert page.eval("getComputedStyle(document.getElementById('shift').closest('label')).display") == "none", "no song, no key"
    assert page.eval("getComputedStyle(document.getElementById('sound-label')).display") == "none"
