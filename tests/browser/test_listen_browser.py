"""Listening: the music bar in the app's shell keeps playing while pages change, goes on to the next song by
itself, and can have your (fake) piano play along."""

NAV = "document.querySelector('#appnav a.on')?.dataset.section"
FRAME = "document.getElementById('page').contentDocument"
PLAYER = "window.pianoviz.player"
PLAY_ALL = f"""(async () => {{ const {{songs}} = await (await fetch('/api/songs')).json(); {PLAYER}.play(songs); }})()"""


def open_shell(page, site, go=None):
    """The app's shell with nothing remembered (browser tests share one profile)."""
    page.goto(f"{site.url}/app/settings.html")
    page.eval("localStorage.removeItem('pianoviz.listen')")
    page.goto(f"{site.url}/app/shell.html" + (f"?go={go}" if go else ""))
    page.wait_for(f"!!document.getElementById('appnav') && {FRAME}?.readyState === 'complete' && !!window.pianoviz", 20, "the shell")


def start_music(page):
    page.eval(PLAY_ALL)
    page.wait_for(f"{PLAYER}.state.playing && {PLAYER}.state.time > 0.4", 15, "the music to play")


def finish(page):
    """Leave nothing playing or remembered for the next test."""
    page.eval(f"{PLAYER}.pause(); {PLAYER}.setSleep(null); {PLAYER}.setShuffle(false); {PLAYER}.setRepeat('off'); {PLAYER}.setSound('piano');"
              "localStorage.removeItem('pianoviz.listen')")


def test_the_music_keeps_playing_while_you_move_between_pages(page, site):
    open_shell(page, site)
    assert page.eval("document.getElementById('bar').hidden") is True, "no bar until there is music"
    start_music(page)
    assert page.eval("document.getElementById('bar').hidden") is False
    assert page.eval("document.getElementById('bar-title').textContent") in ("demo", "ring")
    assert page.eval("document.getElementById('b-play').getAttribute('aria-label')") == "Pause"
    page.eval("document.querySelector('#appnav a[data-section=book]').click()")  # the menu opens the page in the frame
    page.wait_for(f"{FRAME}.querySelector('#chapter h1')?.textContent === 'What a note is'", 15, "the Book in the frame")
    assert page.eval(NAV) == "book" and page.eval("location.pathname") == "/app/shell.html", "the shell itself never moved"
    t = page.eval(f"{PLAYER}.state.time")
    page.wait_for(f"{PLAYER}.state.playing && {PLAYER}.state.time > {t} + 0.5", 10, "the music to go on")
    page.eval("document.querySelector('#appnav a[data-section=learn]').click()")
    page.wait_for(f"!!{FRAME}.querySelector('#lesson-list .lesson-link')", 15, "Learn")
    assert page.eval(NAV) == "learn" and page.eval(f"{PLAYER}.state.playing")
    assert page.eval(f"{FRAME}.getElementById('appnav')") is None, "a page in the shell builds no menu of its own"
    finish(page)


def test_your_digital_piano_is_the_first_choice_and_the_pill_switches_to_the_recording(page, site):
    open_shell(page, site)
    page.wait_for("window.pianoviz.piano().connected", 10, "the (fake) FP-10 to be found by itself")
    page.eval("window.__src = () => document.getElementById('music').getAttribute('src'); window.__sent = []")
    start_music(page)
    assert page.eval(f"{PLAYER}.state.sound") == "piano"
    assert page.eval("document.getElementById('b-source').textContent") == "My digital piano"
    assert page.eval("window.__src()").endswith("/demo.wav"), "the recording plays as the clock"
    page.wait_for("document.getElementById('music').muted === true", 5, "the recording muted: the piano plays instead")
    page.wait_for("window.__sent.filter((m) => m.bytes[0] === 0x90).length > 3", 10, "the song's notes on the piano")
    assert page.eval("document.getElementById('b-piano').classList.contains('on')")
    page.eval("document.getElementById('b-source').click()")  # the original recording
    assert page.eval("document.getElementById('b-source').textContent") == "Original recording"
    page.wait_for("document.getElementById('music').muted === false", 5, "the recording to sound")
    page.eval("window.__sent.length = 0")
    page.eval("new Promise((r) => setTimeout(r, 700))")
    assert page.eval("window.__sent.filter((m) => m.bytes[0] === 0x90).length") == 0, "the piano is quiet"
    page.eval("document.getElementById('b-piano').click()")  # all four, behind the keys icon
    assert page.eval("[...document.querySelectorAll('#panel .opt')].map((b) => b.dataset.mode)") == ["piano", "original", "both", "generated"]
    assert "Digital piano: FP-10" in page.eval("document.getElementById('panel').textContent")
    page.eval("document.querySelector('#panel [data-mode=generated]').click()")
    page.wait_for("window.__src().endsWith('/demo.piano.m4a')", 5, "the app's own piano sound")
    assert abs(page.eval("document.getElementById('music').volume") - 0.8 * 0.28) < 0.01, "as loud as the recordings"
    page.eval(f"{PLAYER}.next()")  # ring: none made, so its recording, at your own volume
    page.wait_for("window.__src().endsWith('/ring.wav')", 5)
    assert abs(page.eval("document.getElementById('music').volume") - 0.8) < 0.01
    page.eval("location.reload()")  # the choice is remembered
    page.wait_for("!!window.pianoviz && !!document.getElementById('appnav')", 20, "the shell again")
    page.wait_for(f"!!{PLAYER}.state.song", 10)
    assert page.eval(f"{PLAYER}.state.sound") == "generated"
    finish(page)


def test_without_a_digital_piano_the_recording_plays_and_the_bar_says_why(page, site):
    page.add_init_script("navigator.requestMIDIAccess = async () => ({ inputs: new Map(), outputs: new Map(), onstatechange: null });")
    open_shell(page, site)
    start_music(page)
    assert page.eval(f"{PLAYER}.state.sound") == "piano"
    page.wait_for("document.getElementById('bar-sub').textContent.includes('digital piano not connected')", 5, "the bar to say so")
    assert page.eval("document.getElementById('music').muted") is False, "nothing replaces the recording"
    page.eval("document.getElementById('b-piano').click()")
    assert "No digital piano is connected" in page.eval("document.getElementById('panel').textContent")
    assert page.eval("!!document.getElementById('p-connect')")
    assert page.eval("document.getElementById('p-volume').value") == "100", "the piano's volume starts at its usual 100"
    finish(page)


def test_the_menu_follows_the_page_inside_the_frame(page, site):
    open_shell(page, site)
    items = page.eval("[...document.querySelectorAll('#appnav a.item')].map((a) => a.dataset.section)")
    assert items == ["home", "songs", "listen", "create", "practice", "learn", "book", "ear", "live", "settings"]
    assert page.eval(NAV) == "home"
    page.eval("document.querySelector('#appnav a[data-section=ear]').click()")
    page.wait_for(f"{NAV} === 'ear'", 15, "Ear & rhythm to light up")
    page.wait_for(f"!!{FRAME}.querySelector('#lesson-list .lesson-link')", 15, "the lessons")
    page.eval(f"{FRAME}.querySelector('#lesson-list .lesson-link').click()")  # a lesson page: back to Learn, by the page itself
    page.wait_for(f"{NAV} === 'learn'", 5, "the menu to follow the page's own change")
    page.eval("document.querySelector('#appnav a[data-section=settings]').click()")
    page.wait_for(f"!!{FRAME}.querySelector('#s-nav [data-nav=slim]')", 15, "Settings")
    page.eval(f"{FRAME}.querySelector('#s-nav [data-nav=slim]').click()")
    page.wait_for("document.body.classList.contains('nav-slim')", 5, "the menu up in the shell to shrink")
    page.eval(f"{FRAME}.querySelector('#s-nav [data-nav=full]').click()")
    page.wait_for("!document.body.classList.contains('nav-slim')", 5)
    page.eval("localStorage.removeItem('pianoviz.nav')")


def test_the_next_song_starts_by_itself_and_the_buttons_steer_the_queue(page, site):
    open_shell(page, site)
    start_music(page)
    assert page.eval(f"{PLAYER}.state.repeat") == "all", "background music loops unless you turn it off"
    assert page.eval("document.getElementById('b-repeat').classList.contains('on')")
    page.eval("document.getElementById('b-repeat').click(); document.getElementById('b-repeat').click()")  # all -> one -> off
    assert page.eval(f"{PLAYER}.state.repeat") == "off"
    assert page.eval(f"{PLAYER}.state.items.length") == 2
    first = page.eval(f"{PLAYER}.state.song.id")
    page.eval("(() => { const a = document.getElementById('music'); a.currentTime = a.duration - 0.3; })()")
    page.wait_for(f"{PLAYER}.state.index === 1 && {PLAYER}.state.playing", 10, "the second song to begin by itself")
    assert page.eval(f"{PLAYER}.state.song.id") != first
    page.eval("document.getElementById('b-next').click()")  # the last song: next does nothing without repeat
    assert page.eval(f"{PLAYER}.state.index") == 1
    page.eval("document.getElementById('b-repeat').click()")  # off -> all
    assert page.eval(f"{PLAYER}.state.repeat") == "all"
    assert page.eval("document.getElementById('b-repeat').classList.contains('on')")
    page.eval("(() => { const a = document.getElementById('music'); a.currentTime = a.duration - 0.3; })()")
    page.wait_for(f"{PLAYER}.state.index === 0 && {PLAYER}.state.playing", 10, "repeat all to start over")
    page.eval("document.getElementById('b-shuffle').click()")
    assert page.eval(f"{PLAYER}.state.shuffle") is True and page.eval("document.getElementById('b-shuffle').classList.contains('on')")
    page.eval("document.getElementById('b-play').click()")
    assert page.eval(f"{PLAYER}.state.playing") is False
    page.eval("document.getElementById('b-play').click()")
    page.wait_for(f"{PLAYER}.state.playing", 5)
    page.eval("(() => { const s = document.getElementById('b-seek'); s.value = '3'; s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change')); })()")
    page.wait_for(f"{PLAYER}.state.time >= 3", 5, "the seek bar to move the song")
    finish(page)


def test_the_queue_and_sleep_timer_panels(page, site):
    open_shell(page, site)
    start_music(page)
    page.eval("document.getElementById('b-queue').click()")
    assert page.eval("document.querySelectorAll('#panel .queue-row').length") == 2
    assert page.eval("document.querySelectorAll('#panel .queue-row.now').length") == 1
    page.eval("document.querySelector('#panel .queue-row:not(.now)').click()")  # a click on a song plays it
    page.wait_for(f"{PLAYER}.state.index === 1 && {PLAYER}.state.playing", 5)
    page.eval("document.querySelector('#panel .queue-row:not(.now) .x').click()")  # take the other out
    assert page.eval(f"{PLAYER}.state.items.length") == 1
    page.eval("document.getElementById('b-queue').click()")
    assert page.eval("document.getElementById('panel').hidden") is True
    page.eval("document.getElementById('b-sleep').click()")
    page.eval("document.querySelector('#panel [data-minutes=\"15\"]').click()")
    left = page.eval(f"{PLAYER}.state.sleepLeft")
    assert 14 * 60000 < left <= 15 * 60000
    assert "15 min" in page.eval("document.querySelector('#b-sleep .sleep-left').textContent")
    page.eval("document.getElementById('sleep-off').click()")
    assert page.eval(f"{PLAYER}.state.sleepLeft") is None
    finish(page)


def test_your_place_is_kept_and_comes_back_paused(page, site):
    open_shell(page, site)
    start_music(page)
    page.eval(f"{PLAYER}.setRepeat('all'); {PLAYER}.pause()")
    title = page.eval(f"{PLAYER}.state.song.title")
    page.eval("location.reload()")
    page.wait_for("!!window.pianoviz && !!document.getElementById('appnav')", 20, "the shell again")
    page.wait_for(f"!!{PLAYER}.state.song", 10, "the queue to come back")
    assert page.eval(f"{PLAYER}.state.song.title") == title and page.eval(f"{PLAYER}.state.playing") is False
    assert page.eval(f"{PLAYER}.state.repeat") == "all"
    assert page.eval("document.getElementById('bar').hidden") is False
    finish(page)


def test_a_page_opened_on_its_own_goes_into_the_shell_and_the_listen_page_starts_music(page, site):
    page.goto(f"{site.url}/app/settings.html")
    page.eval("localStorage.removeItem('pianoviz.listen')")
    page.goto(f"{site.url}/app/listen.html")  # not in the shell: it moves there
    page.wait_for(f"location.pathname === '/app/shell.html' && !!{FRAME}?.querySelector('.source')", 20, "the Listen page in the shell")
    assert page.eval(NAV) == "listen"
    cards = page.eval(f"[...{FRAME}.querySelectorAll('.source')].map((c) => c.dataset.kind)")
    assert cards[0] == "all" and "single" in cards, cards
    assert "2 songs" in page.eval(f"{FRAME}.querySelector('.source').textContent")
    page.eval(f"{FRAME}.querySelector('.source .play-all').click()")
    page.wait_for(f"{PLAYER}.state.playing && {PLAYER}.state.items.length === 2", 10, "the music to start")
    assert page.eval(f"{FRAME}.getElementById('listen-now').hidden") is False
    page.eval(f"{FRAME}.querySelector('.source .shuffle-all').click()")
    assert page.eval(f"{PLAYER}.state.shuffle") is True
    finish(page)


def test_the_songs_page_listens_to_what_it_shows_and_from_any_song(page, site):
    open_shell(page, site, go="/app/library.html")
    page.wait_for(f"{FRAME}.querySelectorAll('.song').length === 2", 15, "the songs")
    assert page.eval(f"{FRAME}.getElementById('listen-buttons').hidden") is False
    page.eval(f"{FRAME}.querySelector('.song[data-id=\"ring/ring.score.json\"] .listen-from').click()")
    page.wait_for(f"{PLAYER}.state.playing", 10)
    assert page.eval(f"{PLAYER}.state.song.id") == "ring/ring.score.json"
    page.eval(f"{FRAME}.getElementById('listen-list').click()")
    assert page.eval(f"{PLAYER}.state.index") == 0 and page.eval(f"{PLAYER}.state.items.length") == 2
    page.eval(f"{FRAME}.getElementById('shuffle-list').click()")
    assert page.eval(f"{PLAYER}.state.shuffle") is True
    page.eval(f"{FRAME}.querySelector('#listen-sound [data-sound=original]').click()")
    assert page.eval(f"{PLAYER}.state.sound") == "original"
    assert page.eval(f"{FRAME}.querySelector('#listen-sound [data-sound=original]').classList.contains('on')")
    page.eval(f"{FRAME}.querySelector('#listen-sound [data-sound=piano]').click()")
    assert page.eval(f"{PLAYER}.state.sound") == "piano" and page.eval("document.getElementById('b-source').textContent") == "My digital piano"
    page.wait_for(f"{FRAME}.getElementById('listen-piano').textContent === 'on FP-10'", 5, "the piano named")
    # the octave your piano plays in, beside it (only for the piano: the recording can't move)
    assert page.eval(f"{FRAME}.getElementById('listen-octave-box').hidden") is False
    assert page.eval(f"[...{FRAME}.querySelectorAll('#listen-octave button')].map((b) => b.textContent)") == ["−2", "−1", "0", "+1", "+2"]
    page.eval(f"{FRAME}.querySelector('#listen-octave [data-octave=\"-1\"]').click()")
    assert page.eval(f"{PLAYER}.state.octave") == -1
    assert page.eval(f"{FRAME}.querySelector('#listen-octave [data-octave=\"-1\"]').classList.contains('on')")
    assert page.eval("document.getElementById('b-source').textContent") == "My digital piano · −1 oct"
    page.eval(f"{FRAME}.querySelector('#listen-sound [data-sound=original]').click()")
    assert page.eval(f"{FRAME}.getElementById('listen-octave-box').hidden") is True
    page.eval(f"{FRAME}.querySelector('#listen-sound [data-sound=piano]').click()")
    page.eval(f"{PLAYER}.setOctave(0)")
    page.eval(f"{FRAME}.getElementById('search').value = 'ring'; {FRAME}.getElementById('search').dispatchEvent(new Event('input'))")
    page.eval(f"{FRAME}.getElementById('listen-list').click()")
    assert page.eval(f"{PLAYER}.state.items.length") == 1, "only the songs shown"
    finish(page)


def test_a_songs_own_player_takes_over_from_the_bar(page, site):
    page.goto(f"{site.url}/app/settings.html")
    page.eval("localStorage.setItem('pianoviz.nav', 'full')")  # your choice beats the (narrow) test window
    open_shell(page, site)
    start_music(page)
    page.eval("document.getElementById('b-watch').click()")  # watch this song's falling notes, from here
    page.wait_for(f"{FRAME}.body?.dataset.audio === 'ready'", 20, "the player in the frame")
    page.wait_for(f"{PLAYER}.state.playing === false", 5, "the bar to pause for the player's own sound")
    page.wait_for("document.getElementById('bar').hidden", 5, "the bar to step aside: the player has its own controls")
    assert not page.eval("document.body.classList.contains('bar-on')")
    assert page.eval("document.body.classList.contains('nav-slim')"), "the menu is slim in a player"
    assert page.eval(f"{FRAME}.querySelector('#appnav')") is None
    assert page.eval(f"{FRAME}.getElementById('library-link').hidden") is False
    page.eval(f"{FRAME}.getElementById('library-link').click()")  # back to the songs
    page.wait_for(f"{NAV} === 'songs'", 15)
    page.wait_for("!document.body.classList.contains('nav-slim')", 5, "the full menu to come back after the player")
    assert page.eval("document.getElementById('bar').hidden") is False, "the bar is back, paused where it was"
    page.eval("localStorage.removeItem('pianoviz.nav')")
    finish(page)


def connect_piano(page):
    page.eval("window.__sent = []")
    page.eval("window.pianoviz.connectPiano()")
    page.wait_for("window.pianoviz.piano().connected", 10, "the fake piano")


def notes_on(page):
    return page.eval("window.__sent.filter((m) => m.bytes[0] === 0x90).length")


def test_your_piano_plays_along_when_you_ask_and_not_otherwise(page, site):
    open_shell(page, site)
    connect_piano(page)
    page.eval(f"{PLAYER}.setSound('both')")
    start_music(page)
    page.wait_for("window.__sent.filter((m) => m.bytes[0] === 0x90).length > 3", 10, "notes to reach the piano")
    assert page.eval("document.getElementById('music').muted") is False, "recording and piano both sound"
    page.eval(f"{PLAYER}.pause()")
    page.wait_for("window.__sent.some((m) => m.bytes[0] === 0xb0 && m.bytes[1] === 123)", 5, "all notes off when paused")
    page.eval(f"{PLAYER}.setSound('piano'); {PLAYER}.toggle()")
    page.wait_for("document.getElementById('music').muted === true", 5, "the recording to be muted")
    sent = notes_on(page)
    page.wait_for(f"window.__sent.filter((m) => m.bytes[0] === 0x90).length > {sent}", 10, "more notes")
    page.eval(f"{PLAYER}.setSound('original')")
    page.wait_for("document.getElementById('music').muted === false", 5, "the recording to sound again")
    page.eval("window.__sent.length = 0")
    page.eval("new Promise((r) => setTimeout(r, 700))")
    assert notes_on(page) == 0, "piano off: no notes"
    finish(page)


def test_the_pedal_is_held_from_the_start_and_your_piano_can_play_an_octave_higher(page, site):
    open_shell(page, site)
    connect_piano(page)
    page.eval("""(async () => { const {songs} = await (await fetch('/api/songs')).json();
      window.pianoviz.player.play(songs.filter((s) => s.id.startsWith('ring/'))); })()""")
    page.wait_for(f"{PLAYER}.state.playing && {PLAYER}.state.song.id === 'ring/ring.score.json'", 15, "ring to play")
    # its pedal goes down at 0.01 s, before the song's notes have even been fetched
    page.wait_for("window.__sent.some((m) => m.bytes[0] === 0xb0 && m.bytes[1] === 64 && m.bytes[2] === 127)", 5, "the pedal down")
    page.wait_for("window.__sent.some((m) => m.bytes[0] === 0x90)", 5, "notes")
    low = page.eval("Math.min(...window.__sent.filter((m) => m.bytes[0] === 0x90).map((m) => m.bytes[1]))")
    assert low in (36, 41, 43, 45), f"a bass note as written: {low}"
    page.eval("document.getElementById('b-piano').click()")
    assert page.eval("[...document.querySelectorAll('#panel [data-octave]')].map((b) => b.textContent)") == ["−2", "−1", "0", "+1", "+2"]
    page.eval("document.querySelector('#panel [data-octave=\"1\"]').click()")
    assert page.eval(f"{PLAYER}.state.octave") == 1
    assert page.eval("document.getElementById('b-source').textContent") == "My digital piano · +1 oct"
    page.wait_for("window.__sent.some((m) => m.bytes[0] === 0xb0 && m.bytes[1] === 123)", 5, "the old octave stopped")
    page.eval("window.__sent.length = 0")
    page.wait_for("window.__sent.filter((m) => m.bytes[0] === 0x90).length >= 4", 10, "notes in the new octave")
    low = page.eval("Math.min(...window.__sent.filter((m) => m.bytes[0] === 0x90).map((m) => m.bytes[1]))")
    assert low in (48, 53, 55, 57), f"a bass note an octave above where it was written: {low}"
    page.eval(f"{PLAYER}.setOctave(0)")
    # the pedal test: the music pauses, then a chord held by the pedal and the same chord without it
    page.eval("window.__sent.length = 0; document.getElementById('p-pedal-test').click()")
    page.wait_for("window.__sent.filter((m) => m.bytes[0] === 0x90 && m.bytes[1] === 60).length === 2", 5, "the chord twice")
    assert page.eval(f"{PLAYER}.state.playing") is False, "the music paused for it"
    pedal = page.eval("window.__sent.filter((m) => m.bytes[0] === 0xb0 && m.bytes[1] === 64).map((m) => m.bytes[2])")
    assert pedal[-2:] == [127, 0], pedal
    finish(page)
