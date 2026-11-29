# pianoviz

A digital piano app to practise, learn and generate content. It turns a solo-piano recording into notes,
chord names and a falling-notes keyboard (an interactive player page and an MP4 video, synced to the original
audio), plays the songs on a real digital piano over MIDI, and comes with a music-theory book and drills.

![The player: falling notes for each hand, the current and next chord, key, tempo and meter](docs/player.png)

*Satie's Gymnopédie No. 1 (a public-domain recording) in the player.*

**Highlights**

- **Recording → notes:** a piano transcription model, then beats, tempo, key, chord names, left/right hand
  and the sustain pedal; long recordings are cut into songs from a song list
- **Player:** falling notes, chords, loops, speed, transposing (also by octaves), practice mode that waits for
  your keys, recording and comparing your playing
- **Your digital piano:** the song's notes and pedal sent over Web MIDI (tested with a Roland FP-10), timed
  ahead so nothing stutters
- **Desktop app:** song library, background listening, practice history, ear training, a metronome and a
  23-chapter theory book with figures you can hear
- **Exports:** MIDI, chord timelines, MusicXML sheet music, MP4 videos
- About 560 tests: Python, JavaScript (node) and real-browser tests

Built with [Claude Code](https://claude.com/claude-code). Recordings and their results stay on your computer;
none are included here.

## Quick start

```
uv run pianoviz songs/my_cover.mp3
```

## What you get

For `my_cover.mp3`, everything lands in `out/my_cover/`:

| File | What it is |
|---|---|
| `my_cover.html` | Interactive player. Double-click to open; works offline |
| `my_cover.mp4` | 1080p video with the original audio |
| `my_cover.mid` | MIDI: one track per hand, sustain pedal, chord names as lyrics |
| `my_cover.chords.csv` | Chord timeline (start, end, label) |
| `my_cover.score.json` | Everything: notes, hands, pedal, beats, chords. Edit it and re-render |
| `my_cover.transcription.json` | Cached model output, so re-runs skip transcription |
| `my_cover.video.json` | With `--notes-from-video`: cached reading of the video's bars |
| `my_cover.m4a` / `.wav` | Audio for the player, written for video and MIDI inputs |

## Install

You need [uv](https://docs.astral.sh/uv/). In this folder:

```
uv sync
```

The first transcription downloads the piano model (about 165 MB) to
`~/piano_transcription_inference_data/`. Everything runs on the CPU; no GPU needed.

## Use

```
uv run pianoviz song.mp3                       # any audio: mp3, wav, m4a, ogg, flac...
uv run pianoviz cover.mp4                      # video files work; their audio track is used
uv run pianoviz a.mp3 b.mp4 c.m4a              # several songs: out/a/, out/b/, out/c/
uv run pianoviz played.mid                     # MIDI (e.g. recorded from a digital piano): exact notes
uv run pianoviz song.mp3 --no-video            # skip the video, the slowest step
uv run pianoviz song.mp3 --start 30 --end 60   # render only part of the video
uv run pianoviz out/song/song.score.json       # re-render from an existing score
uv run pianoviz --live                         # live page for playing your MIDI piano
```

Useful options:

| Option | Effect |
|---|---|
| `--meter 3` | Force 3/4 (default: detected, 3 or 4) |
| `--per-beat-chords` | Allow chord changes on every beat. By default they're favored on beats 1 and 3, which keeps passing notes from changing the chord |
| `--no-hands` | One color instead of a left/right split |
| `--height 720`, `--fps 60`, `--lookahead 4` | Video size, frame rate, seconds of falling notes visible |
| `--match` | With a `*.score.json`: how closely the notes, played back, sound like the recording (see below) |
| `--effects glow,sparks` | Extra looks for the video: `glow`, `press`, `sparks`, `rounded`, `loudness`, or `all` (see below) |
| `--soundfont piano.sf2` | Better piano sound for MIDI inputs (default: a small General MIDI font) |
| `--force-transcribe` | Ignore the transcription cache |

On this laptop (Ryzen 5 7530U, CPU only) a 3-minute song takes about 2–3 minutes to
transcribe and about 1 minute to render at 1080p.

### How close is the sound? (`--match`)

```
uv run pianoviz "out/<song>/<song>.score.json" --match
uv run python scripts/match_library.py          # every song in out/, written to out/match.csv
```

The notes are played back through the synthesizer and compared with your recording, frame by frame, in a way
that ignores the two pianos' tones: **pitch** (are the same keys sounding?), **chroma** (the right notes,
octave aside) and **rhythm** (do the beats line up?). The **match** is their mean, 0 to 1; it needs no ground
truth. What a number means depends on the recording: synthetic songs reach 0.95, clean piano recordings 0.75 to
0.8, covers with a lot of reverb about 0.6. Use it to compare a song with itself after a change, and to find
songs or places that are well off. A key lifted under the pedal changes no sound, so it can't see that.
It is worked out for every song you process (`--no-match` to skip) and shown in the library as "sound 63 %".
After changing the program, `uv run python scripts/match_library.py --force --baseline out/match-baseline.csv`
lists the songs whose sound got worse.

### Video looks (animation examples)

The video can add effects to the falling notes. Each is optional (`--effects`), and none changes what the
video says, only how it looks:

| Look | What it does |
|---|---|
| `glow` | Light blooms above the keys while their notes sound, brightest as a note starts |
| `press` | Held keys sink: a shadow at the top edge of a white key, a black key dropping away |
| `sparks` | Sparks fly up from the keys at each note (louder notes throw more) |
| `rounded` | Rounded note bars with a gradient, lighter at the leading edge |
| `loudness` | Louder notes are brighter and softer ones dimmer, relative to the song's own dynamics |

To compare them, make short clips of one song in each look, plus a page that plays them side by side:

```
uv run pianoviz "out/<song>/<song>.score.json" --effect-examples
```

This writes `out/animation-examples/examples.html` (about 15 seconds; the busiest 10 seconds of the
song, or choose the moment with `--start 63 --end 73`) and prints its address to open in Chrome.

## Long recordings and compilations

Recordings of any length work. Anything longer than about 10 minutes is transcribed in 10-minute
blocks:
- **Memory stays flat:** the same for 8 hours as for 10 minutes.
- **Interruptions are safe:** each finished block is saved, so after an interruption, running the
  same command again continues where it stopped.
- **Progress:** a line with the time remaining.

Expect transcription to take about 0.55× the recording's length on this laptop, so roughly 4–5 hours
for 8 hours. A video adds about 0.35× more; use `--no-video` to skip it.

While it processes, pianoviz asks Windows not to go to sleep (the screen may still turn off), so an
overnight run doesn't pause. Closing the laptop lid can still put it to sleep, depending on your
power settings.

For a compilation or a medley, split it into its songs:

```
uv run pianoviz long.mp4 --split                 # cut at pauses of 5+ seconds between songs
uv run pianoviz long.mp4 --split --split-gap 3   # songs separated by shorter pauses
uv run pianoviz long.mp4 --split-at 9:09,17:30   # or cut at exact times
uv run pianoviz long.mp4 --timeline songs.txt    # or at the songs of a song list, with their names
```

A song list is a text file with one song per line and its start time, as in a video description:

```
1. Daddy 00:00
2. A L I E N 09:58
11. The Scientist 1:00:48
```

`00:00 Daddy` and `Daddy - 00:00` work too. Each song gets its own folder named after it
(`out/long/01 Daddy/Daddy.html`, `Daddy.mp4`...). Since the times are rounded to the second, each cut
moves to the quietest moment within a second of the given time, so it doesn't cut through a note.

Each song gets its own player and video, in `out/long/partNN/` (or a folder named after the song).
**`out/long/index.html`** lists them all with time, key, tempo and opening chords. It's updated after every song, so you can open the
finished ones while the rest are still being processed.

## The app

```
uv run pianoviz --app            # opens the pianoviz window
uv run pianoviz --app-shortcut   # a "pianoviz" shortcut on the desktop and in the Start menu (no console window)
```

The shortcuts carry the app's own icon and name. To get it on the taskbar, open pianoviz from the shortcut (or
from the Start menu: search "pianoviz") and right-click its taskbar button → **Pin to taskbar**; the button
and the pin are the same one (the window tells Windows its name, icon and how to start it again, instead of
showing Python's). If an older pin shows a Python icon, unpin it and pin again.

**The side menu** is on the left of every page (a slim column of icons inside a song's player; **Hide labels**
shrinks it elsewhere, and Settings keeps your choice):

| | |
|---|---|
| **Home** | what to do next: carry on with the song you practised last, this week's practice, what is processing, the next lesson, ear training, your newest songs and favourites |
| **Songs** | your library (below) |
| **Listen** | play your songs one after another in the background, like a music app (below) |
| **Create** | turn a recording into a song: choose it, an optional song list, videos and their look; the processing queue |
| **Practice** | choose a song, hand, speed and **Hear first**, then **Start practising**; your last two weeks as bars, a table of the songs you practised with their best accuracy |
| **Learn** | the lessons (below) |
| **Book** | music theory to read: sound and tuning, scales, chords and harmony, time, the keyboard (below) |
| **Ear & rhythm** | ear training and the metronome |
| **Live piano** | play your piano and see the keys and chords |
| **Settings** | your folders, the player's look and pedal tails, videos by default and their look, the side menu |

While something is processing, the menu shows a note with its progress at the bottom, and a pulsing dot on Create.

**Listening in the background.** Choose what to hear and pianoviz plays it song after song by itself, like YouTube
or Spotify, while you read the Book, practise or do anything else: the music bar at the bottom of the window
stays and keeps playing as pages change.
- **Start it** from **Listen** in the menu (all your songs, favourites, each recording, each setlist; each in order
  or shuffled, or **Start from a song…**), or from **Songs**: **▶ Listen** and **⇄ Shuffle** play what the page
  shows (so a search or a setlist works too), **▶ Listen** next to a recording plays that one, and **♪** on a song
  starts there and goes on with the songs after it.
- **Original or your digital piano.** Hear each song as **the original recording**, or **on your digital piano**: the
  FP-10 plays the song's notes, when each finger lifts and with the song's pedal, while the recording, muted, keeps
  time. Your digital piano is the first choice; choose with **Original** / **Digital piano** next to ▶ Listen in Songs,
  or with the pill at the right of the bar (both are the same choice, it carries on from the same moment, and it is
  remembered). The bar looks for the piano by itself; until it is found (switched on, cable or Bluetooth) the
  recording plays and the bar says so.
- **The bar:** previous, play / pause, next, shuffle, repeat (all songs to begin with, so the music goes round
  again by itself; or this song, or off), the position (drag it), volume, and **the queue** (what plays next; click
  a song to jump to it, ✕ takes it out).
  **Watch** opens the song's own player at this moment. Media keys work too.
- **Sleep timer** (the moon): 15 minutes to 2 hours, the music fades out at the end.
- **What you hear** (the keys icon): *My digital piano*, *Original recording*, *Recording + my piano* (both together),
  or *Built-in piano sound*: the app's own piano made from the notes, through the computer, for when the FP-10 isn't
  there. That is a small general-purpose piano sound (the same as **Each hand** in a song's player), plainer than
  the FP-10 and more exposed to transcription mistakes; it is played about 11 dB softer so it is as loud as the
  recordings. The panel also has **Connect piano**, **Octave on your piano** (−2 … +2: the FP-10 plays the songs
  an octave or two higher or lower, in the same key), a **Timing** slider (sends the notes earlier or later, for the
  delay of a Bluetooth piano) and **Piano volume** (the player's setting).
- **It remembers:** the queue, your place, shuffle, repeat, volume and what you hear come back, paused, the next
  time you open the app (the window keeps this in `data/webview`). Opening a song's own player pauses the bar and hides it (the player has its own sound and controls); it comes back, paused where it was, when you leave the player.
- **How it works:** the app's window shows one *shell* page (`/app/shell.html`) with the menu and the bar, and every
  other page inside a frame, so changing page never interrupts the music. A page opened on its own in a browser
  (`http://127.0.0.1:8765/`) works as before, without the bar; `/app/shell.html` gives you the bar there too.
  Songs without an audio file are skipped.

**Songs.** Everything processed into `out/` shows up by itself, grouped by the recording it was cut from.
- **Search** titles, keys, chords and your notes (press `/` to jump to the search box).
- **★ Favourites**, **Note** (your notes per song), and **setlists**: "+ Setlist" on a song, then pick
  the setlist at the top to play through it, reorder or remove songs.
- **Play** opens the song's player in the same window; **← Songs** brings you back. **Video**
  shows the MP4.
- Your piano works inside the app the same as in Chrome; the window allows the piano for its own pages.
- **Create** processes a new recording without the terminal:
  1. Put the file in `songs/` (**Open songs folder** opens it in File Explorer) and choose it.
  2. Optionally paste a song list to cut it into songs; it's saved next to the file
     (`songs/<name>.txt`) and filled in again next time. A list you pasted stays when you click a recording, and a
     recording over 20 minutes with no list asks before it becomes one long song.
  3. Tick **Make videos too** if you want MP4s (choose a **Video look** for them if you like), then **Start**.
     Settings keeps your usual choices.
  - A card shows the song being worked on, the step, and the time left. **Cancel** stops it, and
    **Details** shows the program's messages.
  - Finished songs appear in Songs right away.
  - Recordings are processed one at a time; add several and they wait their turn.
  - Closing the app while one runs asks first; the job then continues where it stopped the next time
    you open pianoviz (finished songs are kept).

The same steps from the terminal: `--resume` skips songs that are already done, and `--progress json`
prints machine-readable progress lines (what the app reads).

**Learn.** **Learn** in the side menu opens a short course with exercises your piano checks:
- **Nine lessons:** the keyboard, half and whole steps, intervals, the major scale, keys and the
  circle of fifths, major and minor triads, seventh chords, inversions and slash chords, chords in
  a key (Roman numerals, I–V–vi–IV) and the sustain pedal.
- **Keyboard pictures:** each has **▶ Hear it**, which plays on your piano when connected, else
  through the laptop speakers.
- **Exercises:** play the answer on your piano or the computer keys, e.g. "Play D minor (any
  inversion)", "Play the G major scale upwards", "Play C – G – Am – F". It's checked as you play,
  with a hint when something's off.
  - **▶ Show me** plays the answer; **Skip** moves on.
  - Your progress is kept.
- **Your keys:** the strip at the bottom always shows the keys you hold and their chord name.
- **Why it works:** each lesson links to the Book chapter that explains it.

**Book.** **Book** in the side menu is the theory to read, where the lessons are the theory to play:
23 chapters in five parts (sound and tuning, notes and scales, chords and harmony, time, at the
keyboard) and five appendices (chord symbols, every key, the frequency of every key, a math toolbox, a glossary),
about 70 pages, with the math in boxes you can fold away. There is a circle of fifths you can click, boxes that list
your own songs by key and by tempo (the 16 in minor, for example), chord loops with the songs of yours that repeat
them (each link opens the player where the loop first comes round), and rhythms, melodies and accompaniment
patterns on a staff that play in time. (A chapter marked **outline** would show only its planned sections; none is
left.) Keyboard and chord pictures have **▶ Hear it** (the piano when connected,
else the laptop); sound-wave and overtone pictures play pure tones through the laptop, since they hold
frequencies a piano can't play. Chord names are spelled the way theory writes them (Cm is C E♭ G), and each
chapter links to the lessons that drill it.
- The chapters are plain Markdown files in `src/pianoviz/app/web/book/`, listed in `chapters.js`; you
  can edit the text yourself. Besides the usual Markdown they take `x^(…)` / `x_(…)` for formulas,
  `:::math` and `:::note` boxes, and figures on a line of their own: `{{keys C4 E4 G4 | together}}`,
  `{{chord Am}}`, `{{staff treble C4 E4}}`, `{{lesson triads}}`, `{{wave A4 444 | ms=1000}}`,
  `{{overtones C2 16}}`, `{{frequencies A0 C8}}`, `{{scale F# harmonic-minor}}`, `{{circle}}`,
  `{{songs minor}}` (or `major`, `keys`), `{{chords Dm7 G7 Cmaj7}}`, `{{voicings C4.E4.G4 B3.D4.G4}}`,
  `{{loop I V vi IV}}`, `{{music C4:q D4:q E4:h / G4:w | time=4/4 | bpm=90}}` (lengths w h q e s, a dot
  for dotted, t for triplets, r for a rest, C4+E4+G4 for a chord, / between bars), `{{rhythm q e e h | swing}}`,
  `{{chord-sheet C}}`, `{{key-table major}}`, `{{songs tempo}}`.
- Numbers inside the text are worked out by the page, so they can't be mistyped: `{{hz C4}}` (261.63),
  `{{cents 3:2}}` (701.96), `{{ratio 7}}` (1.4983), `{{tempered 5:4 4}}` (+13.69), `{{beat C4 E4 5:4}}` (10.38),
  `{{decimal 531441:524288}}`, `{{period A4}}`, `{{wavelength A4}}`.
- `node --test "tests/web/*.test.mjs"` checks every chapter: each figure must add up (a chord's keys must be
  that chord), each number tag must work, and each lesson link must exist.

**Sheet music (experimental).** Details → **Sheet music** shows a song on a grand staff: right
hand on the treble staff, left hand on the bass staff, the key signature, tempo and chord names.
**Download MusicXML** opens it in MuseScore and similar programs; `--sheet` on the command line
writes `<name>.musicxml` too. It comes from the recording, not from a written score:
- **Rhythms:** rounded to sixteenths along the detected beats, so rubato shows up as busy
  rhythms. Read it as a guide.
- **Voices:** one per hand; a held note is cut where that hand's next note starts.
- **Bars:** follow the detected downbeats; if the beat tracker heard eighth notes as beats, the
  bars are half as long as in the original.

Learn has two reading lessons to go with it: **Reading notes on the staff** (both clefs, the line
and space names, middle C; "play the note shown" exercises) and **Note lengths and rests**.

**Ear training and metronome** (**Ear & rhythm** in the side menu, or at the bottom of the Learn list):
- **Ear training:** the laptop (or your piano, when connected) plays an interval or a chord.
  - Name it by clicking, or play it back on the piano in any octave.
  - It starts with major 3rd / perfect 5th / octave (and major vs minor chords). Each time you get
    8 of your last 10 right, more come in: up to all twelve intervals, and diminished, augmented,
    7th and sus chords. Your level is kept.
- **Metronome:** 30–220 BPM, 2/3/4/6 beats per bar with the first beat accented, and Tap tempo.
  Space starts and stops it; T taps (when the computer keys are off). It keeps time with the window
  in the background.
- **In a song's player,** tick **Click** to hear the song's own beats (louder on each bar's first
  beat). It follows the speed setting, so it stays on the song's beat at 0.75× too.

**Your songs in Roman numerals.** **Details** under a song has three tabs: **Notes**, **Chords** and
**History**. **Chords** shows:
- **The key:** e.g. "In E♭ major, E♭ is home (I)".
- **Chords it uses most:** as numerals with names, e.g. IV A♭ 30%, I E♭ 30%, V B♭ 23%.
- **Loops it repeats:** e.g. "I – V – vi – IV = E♭ – B♭ – Cm – A♭ · played 3 times in a row · the
  four-chord pop progression".
- **The whole song chord by chord,** each chord with its numeral.

Colour notes are set aside for loops (Gadd9 counts as V, Am7 as vi), so a progression is
recognised however it's voiced. On the **Learn** page, **Loops in your songs** lists the loops that
several of your songs share, with ▶ Hear it and links to those songs.

**Practice history.** When you practise in a player opened from the app, each session is saved:
- **What:** which hand, the speed, any loop, notes played, wrong keys, skipped steps (Enter), and the
  time you actually spent. The clock stops a minute after your last key press or playback.
- **Badge:** a practised song shows **✓ 92%** in Songs (your best accuracy) or **✓ 3×**. The Practice page lists them all.
  Click it for the history: a chart of accuracy per session (one line per hand) and the list of
  sessions.
- **Accuracy** is notes played ÷ (notes played + wrong keys). "Best" only counts sessions with 10+
  notes played, and the chart leaves out sessions under 5 notes.
- Players opened as plain files work as before, without saving.

It runs a small server for the window on 127.0.0.1 (not reachable from other computers). Favourites,
notes and setlists are kept in `data/pianoviz.db`; the songs themselves stay in `out/`.

## Falling-notes videos

Some piano covers show the notes as bars falling onto a keyboard. The bars come from the pianist's own
key presses, so they show exactly how long each key is held:

```
uv run pianoviz cover.mp4 --notes-from-video
```

- **Notes and their lengths come from the bars.** Audio alone hears how long a note *sounds*, and the
  pedal stretches that; here notes last as long as the key is down. The bars no longer run together,
  and practice mode asks for the keys that were really pressed.
- **The audio still gives** loudness, precise timing, the pedal, and the chords (from what is heard).
- **Two bar colors give the hands**; with one color the usual hand split is used.
- **A report** says how well the video and the audio agree. Notes heard clearly but not drawn in the
  video are added from the audio (U.F.O.'s video, for example, never draws its F#s).
- **Fast:** reading a 3-minute video takes about 10 seconds.
- **Effects around the keyboard** (sparks, glow, a pianist's hands) make false bars where the reader looks.
  If the audio hardly confirms what it read, it looks higher up the screen, where the bars are clean, and
  reads again (a Matrix-style 640x360 video: 2985 "bars" with 18 % confirmed became 3268 with 81 %).
- The keyboard can be filmed or drawn, full or partial. Not combined with `--split` yet.

## The player

Open `out/<song>/<song>.html` in Chrome or Edge.

| Key | Action |
|---|---|
| Space | Play / pause |
| ← / → | Jump 5 seconds |
| `[` and `]` | Set loop start / end at the current time |
| Esc | Clear the loop |
| H | Hear the practice step, else the chord now |

There are also a seek bar, a speed menu (0.5–1×, pitch preserved), and **Left hand / Right hand**
toggles to practice one hand. Adding `?t=42` to the address opens at 0:42.

**Key and Show.** **Key** plays the song in another key (up to six semitones either way), or one or two octaves
up or down (the same key, higher or lower): the falling notes,
the chord names, the key name, practice mode, **Piano plays**, hearing a chord and the chord backing all move
together. The recording itself can't be shifted in the browser, so it is muted and the song's notes play instead
through your piano, or the laptop (**Sound: Notes**); going back to the original key brings the recording back.
Notes that would fall off the keyboard are left out and counted. **Show** keeps only the top notes (the tune: a
note stays unless a higher one is struck with it or still held) or only the lowest notes (the bass), for display,
practice and the notes' sound. `?shift=2` and `?show=melody` in the address open a song that way.

**Sound: Recording / Each hand / Notes.** The recording can't be split by hand, so pianoviz also re-plays
the song from its notes, one track per hand (`<song>.left.m4a` and `<song>.right.m4a`, made with
the player). Choose **Each hand** and switching a hand off mutes it, so you hear only the hand
you aren't playing. **Notes** plays the notes live (piano or laptop), also with a hand off. It follows play, pause, jumps, loops and speed, and **Song volume** sets its
volume. It's a re-performance of the transcribed notes, so expect the odd wrong note and the
hand-split guesses. A third file, `<song>.piano.m4a`, has both hands together: the music bar's *Built-in piano
sound* (see Listening in the background). `--no-hand-tracks` skips making these files.

**Bright and faint.** A key is bright while it is pressed. When the sustain pedal keeps a note sounding after
the finger lifts, its bar continues as a faint, narrower tail and its key gets a pale tint: so you see what the
hands do and what the pedal holds on. **Ringing** turns the faint part off. This needs to know when each finger
lifts: a falling-notes video (`--notes-from-video`) or a MIDI file says so exactly; for audio it is
**estimated** (a model learned from a falling-notes video, inside limits the pedal gives, five fingers a hand:
about two thirds of presses within 0.2 s on a song the model hasn't seen). `--no-key-press` turns the estimate off. A key
struck again is always shown lifted for a moment in between. The hands are split with the pressed keys in
mind, the MIDI file ends each note where the finger lifts (the pedal events keep the sound), and the piano
you connect lifts its keys there too (its own pedal holds the sound). Sheet music keeps the sounding lengths,
as written piano music does.

**Look.** The **Look** menu changes how the notes are drawn: **Glow** (light blooms above the keys as notes
sound), **Key press** (held keys sink), **Sparks**, **Rounded bars** (with a gradient), **Loudness colour**
(louder notes brighter), or **All together**. It's remembered. Adding `?looks=glow,sparks` to the address
tries any mix. The hit line stays red in every look. The same looks are in the videos (below).

**Hearing notes and chords.** These play on your piano once it's connected, and through the laptop's
speakers (a plain tone, not a real piano) when it isn't:
- **Click a key** on the on-screen keyboard to hear it (it lights pink while it sounds), or **click a
  chord** (the big one at the top left, "next", or a chord marker on its way down) to hear it as a
  block chord. **H** hears the chord at this moment.
- **Hear first**, next to Practice: in practice mode each step is played once before the player waits
  for you, so you hear what you're about to play. **H** plays it again.
- **Chord backing**: the song's chords play as block chords, one on each chord change and bar line.
  Turn **Song volume** down and play along over them.

Playback, loops, practice mode and your piano keep going when the player isn't on screen (another
tab, minimized).

### Playing along on a MIDI piano

Connect a digital piano by USB (tested with a Roland FP-10, which Windows lists as
"Roland Digital Piano") and click **Connect piano** in the player. The browser asks once for MIDI
permission.
- **USB:** the cable goes into the piano's square **USB COMPUTER** (USB-B) socket. The flat USB-A
  socket next to it is for memory sticks and doesn't connect to a computer. Any length up to about
  5 m works.
- **Bluetooth (no cable):** pair the piano once in Windows (Settings → Bluetooth & devices → Add
  device; it shows up as "FP-10"), with the USB cable unplugged. The **app** then finds it on its
  own ("FP-10 (Bluetooth MIDI IN)").
  - In plain Chrome, turn on `chrome://flags/#use-winrt-midi-api` first.
  - Bluetooth adds a little delay; for tight timing, prefer USB.
- **The pedal:** when the app plays a song on the piano, it sends the song's pedal too. On the FP-10 that worked
  only with the pedal plugged into the piano (2026-11-03): keep it connected. **Test the pedal** behind the
  music bar's keys icon plays a chord held by the pedal, then the same chord without it.
- The keys you play light up in **green** on the lower part of each key, alongside the song's colors.
- The chord you're playing appears in the header as **you C**.
- No piano at hand? Tick **Computer keys**. Z S X D C V… play from C3, and Q 2 W 3 E R… from C4.

```
uv run pianoviz --live          # out/live/live.html: no song, just your playing
```

The live page shows your chord big in the header, and the notes you play rise from the keyboard.

### Your piano plays the song

Once the piano is connected, choose **Piano plays: Left hand / Right hand / Both hands**.
- The piano plays those notes of the song on its own sound, with the transcribed loudness and pedal.
  It stays in time with the recording, at any speed.
- Turn the **Song volume** slider (the original audio) down to hear only the piano.
- **Piano volume** sets how loud the piano plays the song's notes, in 128 fine steps (the FP-10's own
  volume has 5). The setting is remembered.
- Combine it with practice mode: e.g. the piano plays the left hand while you practice the right.
- The piano stops cleanly whenever playback pauses, seeks or loops.

### Recording your playing

Press **● Record**, play along with the song (on your piano or the computer keys), then **■ Stop**.
- **The result line** says how it went, e.g. "You hit 26 of 32 notes (26 on time) · 6 missed ·
  2 extra · right on the beat on average".
  - A played note counts for a song note on the same key within 0.3 s; within 0.08 s it's on time.
  - Notes are compared for the hand you practise, else the hand the piano isn't playing, else the
    hands shown.
- **Your take is drawn over the song** as thin bars: green on time, yellow early or late, red for
  extra keys. Song notes you missed get a red outline. Scroll back to see where. **Hide my take**
  switches the overlay off.
- **Inside the app** the take is saved as a `.mid` file in the song's `recordings/` folder and
  listed in the song's history. Outside the app there's a **Download .mid** link instead.
- Recording while the song isn't playing just records (a free take); there's nothing to compare.

### Practice mode

Choose **Practice: Right hand / Left hand / Both hands**, then press Space.
- Playback stops at each note or chord of that hand until you play it. The keys still missing pulse
  with a yellow outline, and the status line says what to play ("Play C4 E4 G4").
- Keys pressed up to 0.3 s early count. Notes of the other hand are never counted as wrong.
- The status line keeps score: "12 / 68 played · 2 wrong".
- **Enter** skips a step, for when the transcription got a note wrong.
- Works with the computer keys too.

## Fixing a chord by hand

Chord names are a best guess. To correct one:
1. Open `out/<song>/<song>.score.json` and find the chord in `"chords"`.
2. Change its `"label"` (any text, e.g. `"Bb/D"`).
3. Run `uv run pianoviz out/<song>/<song>.score.json`.

This rebuilds the player and video from your edited file without re-transcribing.

## How it works

1. **Transcription:** ByteDance's piano transcription model finds every note (pitch, start,
   end, loudness) and the sustain pedal.
2. **Beats and bars:** librosa finds the beats. The meter (3 or 4) comes from how far apart the bass
   notes enter. Bar lines come from a small model that follows the bass and recovers when the beat
   tracker slips a beat during rubato.
3. **Hands:** a heuristic splits notes between hands, using distance to each hand's recent position
   and hand span.
4. **Chords:**
   - Each beat's pitch classes are mostly taken from its half-bar, and compressed so a quiet 7th still
     counts next to a loud bass.
   - Those are matched against major, minor, 7, maj7, m7, sus2/4, dim, aug and m7b5 chords.
   - The chord sequence is smoothed, with changes cheap on strong beats and expensive on weak ones.
   - The bass note gives inversions (C/E).
5. **Outputs:** player page, video, MIDI, CSV.

## Accuracy and limits

- **Synthetic test songs:** 98% of the time the exact chord label is right.
- **Real recordings:**
  - Satie's Gymnopédie No. 1: every bar right in the main sections.
  - Bach's Prelude in C: about 30 of 35 bars match the textbook analysis.
- **Limits:**
  - **Hands:** the split is a guess, and one hand's chord is sometimes split across both.
  - **Tempo:** slow 4/4 music is shown at half the tracker's value (Bach 56 BPM instead of 112).
    This is a rule of thumb based on how long the chords last, so check it by ear. Chords are
    unaffected either way.
  - **Chord names:** major, minor, 7, maj7, m7, sus2, sus4, add9, m(add9), dim, dim7, aug, m7b5 and
    slash chords. Anything richer (9ths, 11ths, 13ths, altered chords) is shown as the nearest of these.
  - **Fast harmony:** chords changing on every beat need `--per-beat-chords`.
  - **Recording quality:** cleaner recordings transcribe better. Heavy reverb, noise or other instruments
    reduce accuracy.

## Other instruments

`--backend basic-pitch` uses Spotify's instrument-agnostic Basic Pitch model. It's less accurate on
piano and has no pedal, but it's the starting point for guitar and other instruments.

It needs TensorFlow, which conflicts with this environment, so it runs in its own environment through
`uv tool run`. The first use downloads about 600 MB.

## Development

```
uv run pytest                                           # everything: Python tests, the JS player tests via node, and the browser tests
uv run pytest -m "not browser"                          # without the browser tests (they need Chrome or Edge, and skip themselves without)
uv run python scripts/make_test_song.py songs/synthetic # synthetic songs with known chords
uv run python scripts/evaluate.py out/test_song/test_song.score.json songs/synthetic/test_song.truth.json
uv run python scripts/bench_transcribe.py               # transcription speed
uv run python scripts/rebuild_players.py                # write every song's player again (a player is one file with its code inside)
uv run python scripts/make_piano_versions.py            # write every song's built-in piano sound (one of the music bar's choices)
```

Code layout:
- `src/pianoviz/`: `cli.py`, `transcribe/`, `beats.py`, `chords.py`, `hands.py`, `midi.py`,
  `synth.py`, `vision.py` (reading falling-notes videos), `render/` (video and player builder),
  `app/` (the app: server, library, database, window, and its pages in `app/web/`), `roman.py`
  (Roman numerals and chord loops), `sheet.py` (MusicXML)
- `src/pianoviz/app/web/vendor/`: OpenSheetMusicDisplay 2.2.0 (BSD-3-Clause, licence beside it),
  which draws the sheet music
- `src/pianoviz/web/`: player HTML/CSS/JS (a song's player is one file with this code inside). Each page carries a
  fingerprint of the player that wrote it; the app writes again, when it starts, every page from an older player
  (`render.web.refresh_players`: from the score beside it, keeping its audio; about 3 s for 87 songs).
  `scripts/rebuild_players.py` instead runs each song through the whole command again (hand tracks too)

## Test recordings

`songs/real/` holds two recordings from Wikimedia Commons, used only for testing:
- J. S. Bach, Prelude in C, BWV 846, performed by Kimiko Ishizaka (CC0)
- E. Satie, Gymnopédie No. 1, performed by Robin Alciatore via Musopen (public domain)
