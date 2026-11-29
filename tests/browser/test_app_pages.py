"""The app's pages in a real browser: the side navigation on each, Home, Practice, Settings, Create."""

from conftest import quoted

NAV = "document.querySelector('#appnav a.on')?.dataset.section"


def open_page(page, site, path, ready="!!document.getElementById('appnav')"):
    page.goto(f"{site.url}{path}")
    page.wait_for(ready, 15, f"{path} and its side navigation")


def test_every_page_has_the_side_navigation_with_its_own_section_lit(page, site):
    song = f"/out/{quoted('demo/demo.html')}?app=1"
    for path, section in [("/", "home"), ("/app/library.html", "songs"), ("/app/create.html", "create"),
                          ("/app/practice.html", "practice"), ("/app/learn.html#ear", "ear"),
                          ("/app/settings.html", "settings"), ("/app/learn.html", "learn"), ("/app/book.html", "book"), (song, "songs")]:
        # (neighbours differ by more than a #fragment: the browser would not reload the page for those)
        open_page(page, site, path)
        assert page.eval(NAV) == section, path
        items = page.eval("[...document.querySelectorAll('#appnav a.item')].map((a) => a.dataset.section)")
        assert items == ["home", "songs", "listen", "create", "practice", "learn", "book", "ear", "live", "settings"], path
        assert page.eval("document.querySelectorAll('#appnav a.on').length") == 1, "only one is lit"


def test_the_menu_can_be_reduced_to_icons_and_remembers(page, site):
    open_page(page, site, "/app/library.html")
    page.eval("localStorage.removeItem('pianoviz.nav')")
    open_page(page, site, "/app/library.html")
    full = page.eval("document.getElementById('appnav').getBoundingClientRect().width")
    assert full > 150 and page.eval("getComputedStyle(document.querySelector('#appnav .label')).display") != "none"
    page.eval("document.querySelector('#appnav .nav-toggle').click()")
    page.frames(12)  # the width eases over a moment
    slim = page.eval("document.getElementById('appnav').getBoundingClientRect().width")
    assert slim < 70, slim
    assert page.eval("getComputedStyle(document.querySelector('#appnav .label')).display") == "none"
    assert page.eval("localStorage.getItem('pianoviz.nav')") == "slim"
    assert abs(page.eval("document.getElementById('list').getBoundingClientRect().left") - slim) < 30, "the page moved over"
    open_page(page, site, "/app/library.html")  # still icons only
    assert page.eval("document.body.classList.contains('nav-slim')")
    page.eval("localStorage.removeItem('pianoviz.nav')")


def test_a_song_opened_in_the_app_gets_a_slim_menu_and_keeps_the_notes_visible(page, site):
    open_page(page, site, f"/out/{quoted('demo/demo.html')}?app=1")
    page.wait_for("document.body.dataset.audio === 'ready'", 15, "the player")
    assert page.eval("document.body.classList.contains('nav-slim')"), "slim in a player"
    assert page.eval("!!document.querySelector('#appnav .nav-toggle')") is False, "no toggle: it is always slim here"
    page.wait_for("Math.abs(document.getElementById('stage').getBoundingClientRect().left - 56) < 2", 5,
                  "the notes to start right of the menu, not under it")
    assert page.eval("document.getElementById('library-link').textContent") == "← Songs"
    page.wait_for("document.getElementById('library-link').href.endsWith('/app/library.html')", 5)


def test_the_live_piano_item_opens_the_live_page(page, site):
    open_page(page, site, "/live", ready="document.body.classList.contains('live-page') && !!document.getElementById('appnav')")
    assert page.eval(NAV) == "live" and page.eval("location.pathname") == "/out/live/live.html"


def test_in_the_lessons_the_menu_follows_between_learn_and_ear_and_rhythm(page, site):
    open_page(page, site, "/app/learn.html", ready="!!document.querySelector('#lesson-list .lesson-link')")
    assert page.eval(NAV) == "learn"
    page.eval("[...document.querySelectorAll('#lesson-list .lesson-link')].find((b) => b.textContent.includes('Ear training')).click()")
    page.wait_for(f"{NAV} === 'ear'", 5, "Ear & rhythm to light up")
    page.eval("document.querySelector('#lesson-list .lesson-link').click()")  # Loops in your songs: back among the lessons
    page.wait_for(f"{NAV} === 'learn'", 5)


def test_the_book_shows_its_contents_and_opens_chapters_with_their_figures(page, site):
    page.goto(f"{site.url}/app/settings.html")
    page.eval("localStorage.removeItem('pianoviz.book')")
    open_page(page, site, "/app/book.html", ready="!!document.querySelector('#chapter h2')")
    assert page.eval(NAV) == "book"
    parts = page.eval("[...document.querySelectorAll('#contents .part-title')].map((p) => p.textContent)")
    assert parts[0] == "Part I: Sound and tuning" and parts[-1] == "Appendices", parts
    assert page.eval("document.querySelectorAll('#contents a.chapter-link').length") == 28
    assert page.eval("document.querySelector('#chapter h1').textContent") == "What a note is", "chapter 1 first"
    assert page.eval("location.hash") == "#sound"
    assert not page.eval("!!document.querySelector('#chapter .box.outline')"), "written: no outline note"
    assert "null" not in page.eval("document.getElementById('chapter').textContent")
    assert page.eval("document.querySelectorAll('#chapter .wave-svg polygon').length") == 3, "three waves drawn"
    assert page.eval("document.querySelector('#chapter .math summary').textContent") == "Frequency, period and wavelength"
    assert "2.27 ms" in page.eval("document.querySelector('#chapter .math').textContent"), "the period worked out"
    assert page.eval("document.querySelector('#chapter .lesson-card').getAttribute('href')") == "/app/learn.html#pedal"
    assert page.eval("document.querySelectorAll('#chapter .bad-tag').length") == 0
    page.eval("document.querySelector('#chapter .wave-figure button').click()")  # a pure tone on the laptop
    # a chapter with keyboards, a table of worked-out numbers and a formula, opened from the contents
    page.eval("document.querySelector('#contents a[data-chapter=octaves]').click()")
    page.wait_for("document.querySelector('#chapter h1').textContent.startsWith('Octaves')", 5, "chapter 2")
    assert page.eval("document.querySelectorAll('#chapter .keys-svg').length") == 2
    assert page.eval("[...document.querySelectorAll('#chapter sup')].some((s) => s.textContent === '(n − 69)/12')")
    assert page.eval("[...document.querySelectorAll('#chapter td')].map((c) => c.textContent).includes('3,520')"), "A7's Hz"
    assert page.eval("document.querySelector('#contents a.on').dataset.chapter") == "octaves"
    page.eval("[...document.querySelectorAll('#chapter .figure button')][0].click()")  # ▶ Hear it: plays on the laptop
    assert page.eval("localStorage.getItem('pianoviz.book')") == "octaves"
    # the harmonic series with its table, and the 88 keys
    page.eval("location.hash = '#overtones'")
    page.wait_for("document.querySelector('#chapter h1').textContent.startsWith('Overtones')", 5, "chapter 3")
    # the title shows at once, the chapter once its file is in
    page.wait_for("document.querySelector('#chapter .book-table')?.querySelectorAll('tbody tr').length === 16", 5, "the harmonics table")
    assert page.eval("document.querySelector('#chapter .book-table tbody tr:nth-child(7)').textContent") == \
        "7457.8 HzA♯4 / B♭4−31.2 cents"  # 7 × 65.41 Hz, a third of a half step under B♭4
    page.eval("location.hash = '#frequencies'")
    page.wait_for("document.querySelector('#chapter h1').textContent.startsWith('Frequencies')", 5, "appendix C")
    page.wait_for("document.querySelectorAll('#chapter .book-table tbody tr').length === 88", 5, "the 88 keys")
    # the circle of fifths answers a click, and the library's keys fill their box
    page.eval("location.hash = '#keys'")
    page.wait_for("document.querySelectorAll('#chapter .circle-svg path.wedge').length === 24", 5, "the circle")
    page.eval("document.querySelector('#chapter .circle-svg path.wedge[data-i=\"1\"]:not(.minor)').dispatchEvent(new MouseEvent('click'))")
    info = page.eval("document.querySelector('#chapter .circle-info').textContent")
    assert info.startswith("G major: G A B C D E F♯. Signature: 1 sharp (F♯).") and "Relative minor: E minor" in info, info
    assert page.eval("document.querySelectorAll('#chapter .circle-svg path.near').length") == 2, "C and D light up as neighbours"
    page.wait_for("!document.querySelector('#chapter .songs-box').textContent.includes('Looking through')", 5, "the songs box")
    assert "songs with a key" in page.eval("document.querySelector('#chapter .songs-box').textContent") or \
        "No song has a key yet" in page.eval("document.querySelector('#chapter .songs-box').textContent")
    # chords spelled by letter, and a loop with the songs that play it
    page.eval("location.hash = '#chords'")
    page.wait_for("document.querySelector('#chapter h1').textContent === 'Building chords'", 5, "chapter 11")
    steps = page.eval("[...document.querySelectorAll('#chapter .chords-box')][0].textContent")
    assert steps.startswith("CC E GCmC E♭ GCdimC E♭ G♭CaugC E G♯"), steps
    page.eval("location.hash = '#progressions'")
    page.wait_for("document.querySelector('#chapter h1').textContent.startsWith('Cadences')", 5, "chapter 15")
    page.wait_for("!document.querySelector('#chapter .loop-box').textContent.includes('Looking')", 5, "the loop's songs")
    first = page.eval("document.querySelector('#chapter .loop-box').textContent")
    assert first.startswith("I – V – vi – IVthe four-chord pop progressionIn C major: C – G – Am – F"), first
    # rhythms on a staff, played in time, and the library's tempos
    page.eval("location.hash = '#meter'")
    page.wait_for("document.querySelector('#chapter h1').textContent.startsWith('Beat')", 5, "chapter 18")
    page.wait_for("document.querySelectorAll('#chapter .music-figure .staff-figure svg').length >= 3", 10, "the rhythms drawn")
    assert page.eval("document.querySelector('#chapter .music-figure .dim').textContent") == "4/4 · 100 beats a minute"
    page.eval("document.querySelector('#chapter .music-figure button').click()")
    page.wait_for("!document.querySelector('#chapter .songs-box').textContent.includes('Looking')", 5, "the tempo box")
    assert "songs with a tempo" in page.eval("document.querySelector('#chapter .songs-box').textContent") or \
        "No song has a tempo yet" in page.eval("document.querySelector('#chapter .songs-box').textContent")
    assert page.eval("[...document.querySelectorAll('#contents .outline-mark')].every((m) => !m.textContent)"), "all written"
    open_page(page, site, "/app/book.html", ready="document.querySelector('#chapter h1')?.textContent.startsWith('Beat')")
    page.eval("localStorage.removeItem('pianoviz.book')")


def test_a_lesson_links_to_the_chapter_that_explains_it(page, site):
    open_page(page, site, "/app/learn.html#triads", ready="!!document.querySelector('#lesson .read-more a')")
    link = page.eval("document.querySelector('#lesson .read-more a')")
    assert page.eval("document.querySelector('#lesson .read-more a').getAttribute('href')") == "/app/book.html#chords", link
    assert "chapter 11. Building chords" in page.eval("document.querySelector('#lesson .read-more a').textContent")


def test_home_offers_what_to_do_next_and_the_newest_songs(page, site):
    open_page(page, site, "/", ready="document.querySelectorAll('#cards .card').length >= 5")
    titles = page.eval("[...document.querySelectorAll('#cards .card h2')].map((h) => h.textContent)")
    assert titles == ["Start practising", "This week", "Processing", "Learn next", "Ear and rhythm"], titles
    page.wait_for("document.querySelectorAll('#recent-songs .song-item').length >= 1", 5, "the newest songs")
    assert "demo" in page.eval("document.getElementById('recent-songs').textContent")
    hrefs = page.eval("[...document.querySelectorAll('#recent-songs a.button')].map((a) => a.getAttribute('href'))")
    assert sorted(hrefs) == ["/out/demo/demo.html?app=1", "/out/ring/ring.html?app=1"], "newest first, each opens its player"
    assert page.eval("document.getElementById('summary').textContent").startswith("2 songs")
    assert page.eval("document.querySelector('#cards .card:nth-child(4) a.button').getAttribute('href')") == "/app/learn.html#keyboard"


def test_the_practice_page_opens_the_song_ready_to_practise(page, site):
    open_page(page, site, "/app/practice.html", ready="document.querySelectorAll('#p-song option').length >= 1")
    page.wait_for("document.getElementById('p-start').getAttribute('href') !== '#'", 5)
    assert "practice=R" in page.eval("document.getElementById('p-start').getAttribute('href')")
    page.eval("document.querySelector('#p-hand [data-hand=L]').click()")
    page.eval("(() => { const s = document.getElementById('p-speed'); s.value = '0.75'; s.dispatchEvent(new Event('change')); })()")
    page.eval("document.getElementById('p-hear').click()")
    href = page.eval("document.getElementById('p-start').getAttribute('href')")
    assert href.endswith("demo.html?app=1&practice=L&speed=0.75&hear=1") or all(
        part in href for part in ("practice=L", "speed=0.75", "hear=1", "app=1")), href
    page.eval("document.getElementById('p-start').click()")
    page.wait_for("document.body.dataset.audio === 'ready'", 15, "the player")
    assert page.eval("document.getElementById('practice').value") == "L"
    assert page.eval("document.getElementById('speed').value") == "0.75"
    assert page.eval("document.getElementById('hear-first').checked") is True
    page.eval("localStorage.removeItem('pianoviz.practiceHand'); localStorage.removeItem('pianoviz.practiceSpeed');"
              "localStorage.removeItem('pianoviz.practiceHear')")


def test_a_look_chosen_in_settings_is_the_players_look(page, site):
    open_page(page, site, "/app/settings.html", ready="document.getElementById('s-look').options.length > 1")
    page.eval("localStorage.removeItem('pianoviz.look')")
    page.eval("(() => { const s = document.getElementById('s-look'); s.value = 'glow'; s.dispatchEvent(new Event('change')); })()")
    assert page.eval("localStorage.getItem('pianoviz.look')") == "glow"
    assert "Saved" in page.eval("document.getElementById('saved').textContent")
    page.goto(f"{site.url}/out/{quoted('demo/demo.html')}?app=1")
    page.wait_for("document.body.dataset.audio === 'ready'", 15, "the player")
    assert page.eval("document.getElementById('look').value") == "glow"
    page.eval("localStorage.removeItem('pianoviz.look')")


def test_settings_shows_the_folders_and_the_menu_choice_applies_at_once(page, site):
    open_page(page, site, "/app/settings.html", ready="document.getElementById('f-songs').textContent.length > 3")
    assert "songs" in page.eval("document.getElementById('f-songs').textContent").lower()
    assert "out" in page.eval("document.getElementById('f-out').textContent").lower()
    page.wait_for("document.getElementById('about').textContent.startsWith('2 songs in your library')", 5, "the library size")
    page.eval("document.querySelector('#s-nav [data-nav=slim]').click()")
    page.wait_for("document.body.classList.contains('nav-slim')", 5, "the menu to shrink")
    page.eval("document.querySelector('#s-nav [data-nav=full]').click()")
    page.wait_for("!document.body.classList.contains('nav-slim')", 5, "the menu to grow")
    page.eval("localStorage.removeItem('pianoviz.nav')")


def test_create_starts_with_your_usual_choices_from_settings(page, site):
    page.goto(f"{site.url}/app/settings.html")
    page.eval("localStorage.setItem('pianoviz.makeVideos', 'on'); localStorage.setItem('pianoviz.videoLook', 'sparks')")
    open_page(page, site, "/app/create.html", ready="document.querySelectorAll('#file-list .file').length >= 1")
    assert page.eval("document.getElementById('opt-video').checked") is True
    assert page.eval("document.getElementById('opt-look').value") == "sparks"
    assert page.eval("document.getElementById('opt-look').disabled") is False, "videos are on: the look can be chosen"
    page.eval("document.getElementById('opt-video').click()")
    assert page.eval("document.getElementById('opt-look').disabled") is True
    page.eval("localStorage.removeItem('pianoviz.makeVideos'); localStorage.removeItem('pianoviz.videoLook')")


def test_create_keeps_a_pasted_song_list_and_asks_before_making_one_long_song(page, site):
    open_page(page, site, "/app/create.html", ready="document.querySelectorAll('#file-list .file').length >= 1")
    page.eval("""(() => {
      window.__posts = [];
      const files = [
        { path: 'long.mp4', name: 'long.mp4', size: 1e8, duration: 5400, video: true, timeline: '', processed: false },
        { path: 'saved.mp3', name: 'saved.mp3', size: 1e6, duration: 240, video: false, timeline: '1. Daddy 00:00', processed: false },
      ];
      const real = window.fetch;
      window.fetch = (url, options) => {
        const json = (body) => Promise.resolve(new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } }));
        if (url === '/api/files') return json({ files });
        if (options && options.method === 'POST' && url === '/api/jobs') return window.__posts.push(JSON.parse(options.body)), json({ id: 1 });
        return real(url, options);
      };
      window.__row = (name) => [...document.querySelectorAll('#file-list .file')].find((r) => r.querySelector('.name')?.textContent === name);
      window.__type = (text) => { const t = document.getElementById('timeline'); t.value = text; t.dispatchEvent(new Event('input')); };
    })()""")
    page.eval("document.getElementById('refresh-files').click()")
    page.wait_for("!!window.__row('long.mp4') && !!window.__row('saved.mp3')", 5, "the two recordings")
    pasted = "1. Sunrise 00:00\\n2. Higher Power 04:25"
    page.eval(f"window.__type('{pasted}')")
    page.eval("window.__row('long.mp4').click()")
    assert page.eval("document.getElementById('timeline').value") == pasted.replace("\\n", "\n"), "choosing a recording kept the list"
    assert page.eval("document.getElementById('timeline-info').textContent") == "2 songs found."
    page.eval("window.__row('saved.mp3').click()")
    assert page.eval("document.getElementById('timeline').value") == pasted.replace("\\n", "\n"), "also over a saved list"
    assert "kept" in page.eval("document.getElementById('timeline-info').textContent")
    page.eval("window.__type('')")  # emptied: the recording's own list comes in
    page.eval("window.__row('saved.mp3').click()")
    assert page.eval("document.getElementById('timeline').value") == "1. Daddy 00:00"
    # a long recording with no list: the first Start only says what would happen
    page.eval("window.__row('long.mp4').click()")
    assert page.eval("document.getElementById('timeline').value") == "", "a list that came with another recording goes"
    page.eval("document.getElementById('start-job').click()")
    page.frames(5)
    assert page.eval("window.__posts.length") == 0
    assert "becomes one song" in page.eval("document.getElementById('add-error').textContent")
    assert page.eval("document.getElementById('add-error').hidden") is False
    page.eval("document.getElementById('start-job').click()")
    page.wait_for("window.__posts.length === 1", 5, "the second click to go on")
    assert page.eval("window.__posts[0].file") == "long.mp4" and page.eval("window.__posts[0].timeline") == ""


def test_a_song_row_in_songs_can_be_opened_from_the_practice_pages_history_link(page, site):
    open_page(page, site, f"/app/library.html?open={quoted('demo/demo.score.json')}&tab=history",
              ready="document.querySelectorAll('.song .details').length === 1")
    assert page.eval("document.querySelector('.details .tabs button.on').textContent") == "History"
    assert "open=" not in page.eval("location.search"), "not opened again on the next refresh"


def test_create_offers_a_song_you_have_its_files_and_a_new_video(page, site):
    open_page(page, site, "/app/create.html", ready="document.querySelectorAll('#c-song option').length >= 2")
    page.eval("localStorage.removeItem('pianoviz.videoLook')")
    page.eval("(() => { const s = document.getElementById('c-song'); s.value = 'demo/demo.score.json'; s.dispatchEvent(new Event('change')); })()")
    assert page.eval("document.getElementById('c-midi').hidden") is True, "this song has no MIDI file written"
    assert page.eval("document.getElementById('c-watch').hidden") is True, "and no video"
    assert page.eval("document.getElementById('c-sheet').getAttribute('href')") == "/api/sheet?song=demo%2Fdemo.score.json&download=1"
    assert page.eval("document.getElementById('c-video').disabled") is False
    page.eval("""(() => { window.__posts = []; const real = window.fetch;
      window.fetch = (url, options) => (options && options.method === 'POST' && url === '/api/jobs')
        ? (window.__posts.push(JSON.parse(options.body)), Promise.resolve(new Response('{"id": 1}', { headers: { 'Content-Type': 'application/json' } })))
        : real(url, options); })()""")
    page.eval("(() => { const s = document.getElementById('c-look'); s.value = 'sparks'; s.dispatchEvent(new Event('change')); })()")
    page.eval("document.getElementById('c-video').click()")
    page.wait_for("window.__posts.length === 1", 5, "the job to be sent")
    assert page.eval("window.__posts[0]") == {"song": "demo/demo.score.json", "effects": "sparks"}
