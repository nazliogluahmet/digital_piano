"""Command line entry point.

    pianoviz song.mp3                    # transcribe, analyse, export, web player, video
    pianoviz cover.mp4 other.m4a         # several inputs; video files are fine (their audio is used)
    pianoviz played.mid                  # MIDI (e.g. recorded from a digital piano): exact notes, no transcription
    pianoviz --live                      # live page: play your MIDI piano, see your keys and chords
    pianoviz long.mp4 --split            # a compilation or medley: one player + video per song, and an index
    pianoviz song.mp3 --no-video         # skip the (slowest) render step
    pianoviz out/song/song.score.json    # re-render from an existing (possibly hand-edited) score

Outputs in out/<song>/: <song>.score.json, .mid, .chords.csv, .html (interactive player,
opens with a double-click; plays the copy of the audio next to it) and .mp4.

Transcription is cached per audio file + backend, so re-running to tweak analysis or
rendering options does not re-run the model.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

from . import progress as report
from .model import NoteEvent, PedalEvent, Score

SCORE_SUFFIX = ".score.json"
# Bump when transcription output changes for the same audio (e.g. new inference settings).
TRANSCRIPTION_CACHE_VERSION = 2
MAX_PRINTED_CHORDS = 120


def transcribe_cached(
    audio: Path, cache: Path, backend: str, force: bool
) -> tuple[list[NoteEvent], list[PedalEvent]]:
    st = audio.stat()
    signature = {"backend": backend, "size": st.st_size, "mtime": int(st.st_mtime),
                 "version": TRANSCRIPTION_CACHE_VERSION}
    if not force and cache.is_file():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("signature") == signature:
            print(f"Using cached transcription {cache}", file=sys.stderr)
            return ([NoteEvent(**n) for n in data["notes"]], [PedalEvent(**p) for p in data["pedals"]])

    from .audio import probe
    from .transcribe import get_transcriber

    minutes = probe(audio).duration / 60
    print(f"Transcribing {audio.name} with {backend} on the CPU "
          f"({minutes:.0f} min of audio: expect about {max(1, round(minutes * 0.6))} min)...", file=sys.stderr)
    t0 = time.perf_counter()
    notes, pedals = get_transcriber(backend).transcribe(audio, cache_dir=cache.parent / "blocks")
    print(f"  {len(notes)} notes, {len(pedals)} pedal presses in {time.perf_counter() - t0:.0f}s", file=sys.stderr)
    cache.write_text(json.dumps({
        "signature": signature,
        "notes": [asdict(n) for n in notes],
        "pedals": [asdict(p) for p in pedals],
    }), encoding="utf-8")
    return notes, pedals


def synthesize_cached(midi: Path, notes: list[NoteEvent], pedals: list[PedalEvent], wav: Path,
                      soundfont: Path | None) -> Path:
    """Give a MIDI input a sound (for beat tracking, the player and the video); redone if the MIDI changes."""
    if wav.is_file() and wav.stat().st_mtime >= midi.stat().st_mtime and soundfont is None:
        return wav
    import soundfile as sf

    from .synth import SAMPLE_RATE, render

    print(f"Synthesizing audio for {midi.name}...", file=sys.stderr)
    sf.write(wav, render(notes, pedals, soundfont), SAMPLE_RATE)
    return wav


def read_video_notes(src: Path, notes: list[NoteEvent], cache: Path
                     ) -> tuple[list[NoteEvent], list[NoteEvent] | None]:
    """Key presses from the video's falling bars, combined with the audio transcription.
    Returns (key presses, the same notes as long as they were heard), or the audio's notes and None."""
    from .vision import notes_from_video

    print("Reading the key presses from the video's falling bars...", file=sys.stderr)
    try:
        combined, r = notes_from_video(src, notes, cache)
    except (ValueError, RuntimeError) as e:
        print(f"  can't read notes from the video ({e}); using the audio's notes", file=sys.stderr)
        return notes, None
    print(f"  {r['video_notes']} bars read: {r['video_found_by_audio']:.0%} also heard in the audio, "
          f"{r['audio_confirmed_by_video']:.0%} of the heard notes shown"
          + (f"; {r['added_from_audio']} loud notes heard but not shown were added" if r["added_from_audio"] else ""),
          file=sys.stderr)
    print(f"  key presses: median {r['median_length_video']:.2f} s (sounding with pedal: "
          f"{r['median_length_audio']:.2f} s); at most {r['max_keys_pressed']} keys down at once", file=sys.stderr)
    if r["video_found_by_audio"] < 0.5:
        print("  warning: the video and the audio hardly agree; is this a falling-notes video of this recording?",
              file=sys.stderr)
    return combined.notes, combined.heard


def presses_out_of_date(score: Score) -> bool:
    """No presses known apart from the sound yet, or estimated by an older model."""
    from .keypress import model_id

    if all(n.press is None for n in score.notes):
        return True
    return (score.presses or "").startswith("estimate:") and score.presses != model_id()


MAX_MATCH_SECONDS = 20 * 60  # a longer recording is compared in its songs, not whole (the synthesized copy is large)


def check_match(path: Path, score: Score) -> None:
    """The sound match of a processed song (kept in <name>.match.json: see match.py), unless it is a MIDI
    file (its recording is its own synthesis) or too long to compare whole."""
    from .match import match_file

    if score.transcriber == "midi" or not score.notes or score.duration > MAX_MATCH_SECONDS or not Path(score.source).is_file():
        return
    try:
        m = match_file(path)
    except Exception as e:  # a failed comparison must never stop a song being made
        print(f"  sound match skipped: {e}", file=sys.stderr)
        return
    print(f"  sound match {m['match']:.0%} (pitch {m['pitch']:.0%}, chroma {m['chroma']:.0%}, rhythm {m['rhythm']:.0%})",
          file=sys.stderr)


def upgrade_presses(path: Path, score: Score) -> None:
    """A score saved before presses were known apart from the sound: add them and save it. A MIDI file's
    notes were key releases (the pedal now holds them on); audio notes get estimated presses. Estimates
    change nothing that sounds, so the file keeps its time and what was made from the sound (the per-hand
    tracks, the sound match) isn't made again."""
    import os

    from .keypress import ring_through_pedal

    if score.transcriber == "midi":
        ring_through_pedal(score.notes, score.pedals)
        score.presses = "midi"
        score.save(path)
        return
    when = path.stat()
    hands = [n.hand for n in score.notes]
    score.presses = add_key_presses(score.notes, score.pedals, split_hands=all(h is not None for h in hands))
    score.save(path)
    if hands == [n.hand for n in score.notes]:  # nothing that sounds changed: keep the file's time, so the
        os.utime(path, ns=(when.st_atime_ns, when.st_mtime_ns))  # per-hand tracks aren't made again
    # (a changed hand split leaves the file newer, and the tracks are made again)


def write_hand_tracks_cached(score: Score, out: Path, stem: str, soundfont: Path | None) -> None:
    """The song re-played from its notes, one track per hand (the player's "Each hand" sound);
    written again only when the score is newer."""
    from .synth import HAND_TRACKS, write_hand_tracks

    tracks = [out / f"{stem}.{name}.m4a" for name in HAND_TRACKS.values()]
    score_file = out / f"{stem}{SCORE_SUFFIX}"
    newest = score_file.stat().st_mtime if score_file.is_file() else float("inf")
    if not (all(t.is_file() and t.stat().st_mtime >= newest for t in tracks) and soundfont is None):
        print("Rendering a track per hand...", file=sys.stderr)
        write_hand_tracks(score.notes, score.pedals, out, stem, soundfont)
    write_piano_track_cached(score, out, stem, soundfont)


def write_piano_track_cached(score: Score, out: Path, stem: str, soundfont: Path | None = None) -> bool:
    """The song as one piano file (`<stem>.piano.m4a`, what the app's music bar plays first); written again only
    when the score is newer. True when it was (re)written."""
    from .synth import piano_track_path, write_piano_track

    track = piano_track_path(out, stem)
    score_file = out / f"{stem}{SCORE_SUFFIX}"
    newest = score_file.stat().st_mtime if score_file.is_file() else float("inf")
    if track.is_file() and track.stat().st_mtime >= newest and soundfont is None:
        return False
    print("Rendering the piano version...", file=sys.stderr)
    write_piano_track(score.notes, score.pedals, out, stem, soundfont)
    return True


def analyze(audio: Path, notes: list[NoteEvent], pedals: list[PedalEvent], backend: str,
            meter: int | None, hands: bool, per_beat_chords: bool, heard: list[NoteEvent] | None = None,
            key_press: bool = True, presses_known: bool = False) -> Score:
    """`heard`: what beats and chords are found from, when it differs from `notes` (a video's key presses
    with the audio's lengths; a MIDI file's notes before the pedal holds them on)."""
    from .beats import display_tempo, track_beats_file
    from .chords import analyze_chords
    from .cleanup import clean_notes
    from .hands import assign_hands

    from_audio = heard is None and not presses_known  # neither a video nor a MIDI file says when the fingers lift
    notes = clean_notes(notes)
    heard = clean_notes(heard) if heard is not None else notes
    if not hands:
        for n in notes:
            n.hand = None
    elif any(n.hand is None for n in notes):  # MIDI files may already carry hands
        assign_hands(notes)
    presses = None if from_audio else ("midi" if backend == "midi" else "video")  # MIDI: set in sustain_midi
    if from_audio and key_press:
        presses = add_key_presses(notes, pedals, split_hands=hands)
    tempo, beats, downbeats, meter, duration = track_beats_file(audio, heard, meter=meter)
    chords, key = analyze_chords(heard, pedals, beats, duration, downbeats, meter, per_beat_chords)
    tempo = display_tempo(tempo, chords, meter)  # what's shown and written to the MIDI file
    return Score(
        source=str(audio.resolve()), duration=round(duration, 3), transcriber=backend,
        notes=notes, pedals=pedals, beats=beats, downbeats=downbeats,
        tempo=round(tempo, 1), meter=meter, key=key, chords=chords, presses=presses,
    )


def sustain_midi(score: Score, wav: Path, soundfont: Path | None) -> None:
    """A MIDI file's notes end where the keys lift. Keep that as `press`, make `offset` the sound the pedal
    holds on, and synthesize that as the song's audio: the synthesizer has no pedal of its own (a note
    released at 0.3 s dies the same with it down), so a pedalled performance would sound dry otherwise."""
    import soundfile as sf

    from .keypress import ring_through_pedal
    from .synth import SAMPLE_RATE, render

    ring_through_pedal(score.notes, score.pedals)
    score.presses = "midi"
    sf.write(wav, render(score.notes, score.pedals, soundfont), SAMPLE_RATE)
    score.source = str(wav.resolve())


def add_key_presses(notes: list[NoteEvent], pedals: list[PedalEvent], split_hands: bool = True) -> str:
    """Estimate when each finger lifts (see keypress.py), say how sure that is, and return where the
    presses came from (for Score.presses). With hands, they are split again knowing which keys are down
    (a pedal-held note is not a finger on the key), then the presses are estimated again for them."""
    from .hands import assign_hands
    from .keypress import estimate_presses, model_id

    r = estimate_presses(notes, pedals)
    if split_hands:
        assign_hands(notes)
        r = estimate_presses(notes, pedals)
    if notes:
        print(f"  key presses: {r['observed']} seen ended with the pedal up, {r['estimated']} estimated "
              f"({r['held']} of them held through the pedal), {r['hand_limited']} shortened to five fingers a hand",
              file=sys.stderr)
    return model_id()


def print_summary(score: Score) -> None:
    hands = {h: sum(n.hand == h for n in score.notes) for h in ("L", "R")}
    meter = f" · {score.meter}/4 time" if score.meter else ""
    print(f"\nDuration {score.duration:.1f}s · {len(score.notes)} notes "
          f"(L {hands['L']}, R {hands['R']}) · key {score.key} · tempo {score.tempo} BPM{meter}")
    print("Chords:")
    cells = [f"{int(c.start // 60)}:{c.start % 60:04.1f} {c.label:<8}" for c in score.chords]
    shown = cells[:MAX_PRINTED_CHORDS]
    for i in range(0, len(shown), 6):
        print("  " + "  ".join(shown[i:i + 6]))
    if len(cells) > len(shown):
        print(f"  ... and {len(cells) - len(shown)} more (all in the .chords.csv file)")


def match_songs(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """--match: the sound match of each given *.score.json (see match.py)."""
    from .match import match_file

    scores = [f for f in args.input if f.name.endswith(SCORE_SUFFIX)]
    if not scores or len(scores) != len(args.input):
        parser.error(f"--match takes *{SCORE_SUFFIX} files")
    for f in scores:
        m = match_file(f, force=args.force_transcribe)
        print(f"{f.name.removesuffix(SCORE_SUFFIX)}: match {m['match']:.0%}  "
              f"(pitch {m['pitch']:.0%}, chroma {m['chroma']:.0%}, rhythm {m['rhythm']:.0%})")


def effect_examples(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """--effect-examples: one clip of the song in each look, plus the page that compares them."""
    from .model import Score
    from .render.examples import write_examples

    if len(args.input) != 1 or not args.input[0].name.endswith(SCORE_SUFFIX):
        parser.error(f"--effect-examples takes one song's *{SCORE_SUFFIX}")
    score = Score.load(args.input[0])
    seconds = args.end - args.start if args.start is not None and args.end is not None else 10.0
    page = write_examples(score, args.out or Path("out") / "animation-examples", start=args.start, seconds=seconds)
    print(f"Examples: {page.resolve().as_uri()}")


def main(argv: list[str] | None = None) -> None:
    from .render.effects import EFFECTS, parse_effects
    from .transcribe import BACKENDS

    p = argparse.ArgumentParser(prog="pianoviz", description="Piano audio -> notes, chords and keyboard video.")
    p.add_argument("input", type=Path, nargs="*",
                   help=f"audio or video file (mp3/wav/m4a/mp4/...), MIDI file, or an existing *{SCORE_SUFFIX}")
    p.add_argument("--live", action="store_true",
                   help="write the live page (out/live/live.html): play your MIDI piano and see keys and chords")
    p.add_argument("--app", action="store_true",
                   help="open the pianoviz app: a window with your song library (songs from out/, or -o)")
    p.add_argument("--app-shortcut", action="store_true",
                   help="put a 'pianoviz' shortcut on the desktop that opens the app")
    p.add_argument("-o", "--out", type=Path,
                   help="output directory (default: out/<name>); with several inputs, the parent directory")
    p.add_argument("--soundfont", type=Path, help="SoundFont (.sf2) used to give MIDI inputs a sound")
    p.add_argument("--backend", default="bytedance", choices=sorted(BACKENDS))
    p.add_argument("--force-transcribe", action="store_true", help="ignore the transcription cache")
    p.add_argument("--meter", type=int, help="beats per bar (default: auto-detect 3 or 4)")
    p.add_argument("--per-beat-chords", action="store_true",
                   help="allow chord changes on every beat (default favours changes on strong beats)")
    p.add_argument("--notes-from-video", action="store_true",
                   help="the input is a falling-notes piano video: read the key presses from its bars "
                        "(exact lengths, unaffected by the pedal); the audio still gives loudness and pedal")
    p.add_argument("--no-hands", action="store_true", help="single colour, no left/right split")
    p.add_argument("--no-key-press", action="store_true",
                   help="don't estimate when fingers lift (for audio; a video or MIDI file says so exactly)")
    p.add_argument("--no-ringing", action="store_true",
                   help="in the video, don't show notes the pedal keeps sounding after the key lifts (shown faint)")
    p.add_argument("--effects", default="",
                   help=f"extra looks for the video, comma-separated: {', '.join(EFFECTS)}, or all")
    p.add_argument("--no-match", action="store_true",
                   help="don't compare the song's sound with the recording after processing (a second or two)")
    p.add_argument("--match", action="store_true",
                   help="how closely a song's notes, played back, sound like its recording (for *.score.json files); "
                        "kept in <name>.match.json")
    p.add_argument("--effect-examples", action="store_true",
                   help="render a short clip of a song's *.score.json in each look (--start/--end pick the "
                        "moment, default the busiest 10 s) and a page to compare them: out/animation-examples/")
    p.add_argument("--no-video", action="store_true")
    p.add_argument("--sheet", action="store_true",
                   help="also write sheet music (<name>.musicxml, for MuseScore etc.): experimental, rhythms rounded to the beat")
    p.add_argument("--no-player", action="store_true", help="skip the interactive HTML player")
    p.add_argument("--no-hand-tracks", action="store_true",
                   help="skip the piano sound made from the notes: the per-hand tracks (for hearing each hand alone) "
                        "and the whole-song piano version the app's music bar plays")
    p.add_argument("--height", type=int, default=1080, help="video height; width is 16:9 (default 1080)")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--lookahead", type=float, default=2.5, help="seconds of falling notes visible")
    p.add_argument("--start", type=float, help="render only from this time (seconds)")
    p.add_argument("--end", type=float, help="render only up to this time (seconds)")
    p.add_argument("--split", action="store_true",
                   help="split a long recording into its songs at long pauses; each song gets its own "
                        "player and video, listed on out/<name>/index.html")
    p.add_argument("--split-gap", type=float, default=5.0,
                   help="seconds of quiet that separate two songs (default 5)")
    p.add_argument("--split-at", help="split at these times instead, e.g. 9:09,17:30")
    p.add_argument("--timeline", type=Path,
                   help="split at the songs listed in this text file, one per line with its start time "
                        "as in a video description ('1. Daddy 00:00'); each song is named after its title")
    p.add_argument("--resume", action="store_true",
                   help="skip songs whose outputs are all there already (continue an interrupted run)")
    p.add_argument("--progress", choices=("text", "json"), default="text",
                   help="json: also print one JSON progress line per step on stdout (used by the app)")
    args = p.parse_args(argv)

    if args.app_shortcut:
        from .app import DATA_DIR
        from .app.window import make_shortcut

        for shortcut in make_shortcut(Path.cwd(), DATA_DIR):
            print(f"Shortcut: {shortcut}")
    if args.app:
        from .app import run

        return run(out_root=args.out or Path("out"))
    if args.app_shortcut:
        return
    if args.live:
        from .render.web import write_live_page

        out = args.out if args.out and not args.input else Path("out") / "live"
        out.mkdir(parents=True, exist_ok=True)
        print(f"Live page: {write_live_page(out).resolve()}")
    if not args.input:
        if not args.live:
            p.error("give at least one input file, or --live")
        return
    missing = [str(s) for s in args.input if not s.is_file()]
    if missing:
        p.error(f"not found: {', '.join(missing)}")
    try:
        parse_effects(args.effects)
    except ValueError as e:
        p.error(str(e))
    if args.effect_examples:
        return effect_examples(args, p)
    if args.match:
        return match_songs(args, p)
    splitting = args.split or args.split_at or args.timeline
    if args.notes_from_video and splitting:
        p.error("--notes-from-video can't be combined with splitting yet")
    if args.timeline and not args.timeline.is_file():
        p.error(f"not found: {args.timeline}")
    real_stdout = sys.stdout
    if args.progress == "json":
        report.enable_json(real_stdout)
        sys.stdout = sys.stderr  # stdout carries only the progress lines; messages for people go to stderr
    from .system import keep_awake

    try:
        with keep_awake():  # a long run shouldn't stop because Windows went to sleep
            for i, src in enumerate(args.input):
                if len(args.input) > 1:
                    print(f"\n=== [{i + 1}/{len(args.input)}] {src.name}", file=sys.stderr)
                if splitting:
                    split_process(src, args)
                else:
                    report.emit("plan", songs=[{"title": src.stem, "duration": _duration(src)}],
                                video=not args.no_video, notes_from_video=args.notes_from_video)
                    report.set_song(1)
                    process(src, args)
    except (Exception, SystemExit) as e:
        report.emit("error", message=str(e) or type(e).__name__)
        raise
    else:
        report.emit("done")
    finally:
        sys.stdout = real_stdout
        report.reset()


def _duration(src: Path) -> float:
    """Length of an input for progress estimates (0 if it can't be told cheaply)."""
    from .midi import MIDI_SUFFIXES

    try:
        if src.name.endswith(SCORE_SUFFIX):
            return float(json.loads(src.read_text(encoding="utf-8"))["duration"])
        if src.suffix.lower() in MIDI_SUFFIXES:  # not something ffmpeg reads
            return 0.0
        from .audio import probe

        return round(probe(src).duration, 2)
    except Exception:  # only an estimate: never stop a run over it
        return 0.0


def _finished(out: Path, stem: str, args: argparse.Namespace) -> bool:
    """Are all of a song's requested outputs there (so --resume can skip it)?"""
    return ((out / f"{stem}{SCORE_SUFFIX}").is_file()
            and (args.no_player or (out / f"{stem}.html").is_file())
            and (args.no_video or (out / f"{stem}.mp4").is_file() or (out / f"{stem}.piano.mp4").is_file()))


def split_process(src: Path, args: argparse.Namespace) -> None:
    """Cut a long recording into its songs and process each like a separate song."""
    from .audio import extract_audio, probe
    from .render.index import PartRow, write_index
    from .split import (
        SNAP, clock_for_filename, detect_silences, parse_time, parse_timeline, plan_parts, safe_name, snap_cut,
    )

    root = (args.out or Path("out")) / src.stem if len(args.input) > 1 or not args.out else args.out
    root.mkdir(parents=True, exist_ok=True)
    duration = probe(src).duration
    clock = lambda s: clock_for_filename(s).replace("-", ":")  # noqa: E731
    titles: list[str] = []
    if getattr(args, "timeline", None):
        songs = parse_timeline(args.timeline.read_text(encoding="utf-8"))
        if not songs:
            raise SystemExit(f"no song start times found in {args.timeline}")
        print(f"Cutting at the {len(songs)} songs of {args.timeline.name}, each at the quietest moment "
              f"within {SNAP:g} s of its time:", file=sys.stderr)
        cuts = [snap_cut(src, start) for start, _ in songs[1:]]
        for (start, title), cut in zip(songs[1:], cuts):
            print(f"  {title}: {clock(start)} -> {cut - start:+.1f} s", file=sys.stderr)
        parts = plan_parts(duration, cut_times=cuts)
        titles = [title for _, title in songs]
    elif args.split_at:
        parts = plan_parts(duration, cut_times=[parse_time(t) for t in args.split_at.split(",")])
    else:
        print(f"Looking for pauses of {args.split_gap:g}+ s between songs...", file=sys.stderr)
        parts = plan_parts(duration, detect_silences(src, args.split_gap, duration=duration))
    print(f"{len(parts)} songs:", file=sys.stderr)
    for i, (a, b) in enumerate(parts, 1):
        print(f"  {i:2d}. {clock(a)} - {clock(b)}" + (f"  {titles[i - 1]}" if titles else ""), file=sys.stderr)
    report.emit("plan", songs=[{"title": titles[i] if titles else f"Part {i + 1}", "duration": round(b - a, 2)}
                               for i, (a, b) in enumerate(parts)],
                video=not args.no_video, notes_from_video=False)

    rows: list[PartRow] = []
    for i, (a, b) in enumerate(parts, 1):
        print(f"\n=== song {i}/{len(parts)}" + (f": {titles[i - 1]}" if titles else ""), file=sys.stderr)
        report.set_song(i)
        if titles:  # out/<recording>/01 Daddy/Daddy.html, .mp4, .m4a ...
            name = safe_name(titles[i - 1]) or f"Song {i}"
            part_out = root / f"{i:02d} {name}"
            part_audio = part_out / f"{name}.m4a"
        else:
            name = f"{src.stem} - part {i:02d} ({clock_for_filename(a)})"
            part_out = root / f"part{i:02d}"
            part_audio = root / "parts" / f"{name}.m4a"
        part_audio.parent.mkdir(parents=True, exist_ok=True)
        if not part_audio.is_file():
            extract_audio(src, part_audio, start=a, duration=b - a)
        score, player, video = process(part_audio, args, out=part_out)
        rel = lambda p: p.relative_to(root).as_posix() if p else None  # noqa: E731
        firsts = [c.label for c in score.chords if c.label != "N.C."][:6]
        rows.append(PartRow(i, a, b, rel(player), rel(video), score.key, score.tempo, score.meter,
                            len(score.notes), " ".join(firsts), titles[i - 1] if titles else ""))
        index = write_index(root, src.stem, rows, total=len(parts))
    print(f"\nAll songs: {index.resolve()}")


def process(src: Path, args: argparse.Namespace, out: Path | None = None
            ) -> tuple[Score, Path | None, Path | None]:
    """Run the whole pipeline on one input; returns (score, player page, video) paths."""
    from .midi import MIDI_SUFFIXES

    from_score = src.name.endswith(SCORE_SUFFIX)
    stem = src.name[: -len(SCORE_SUFFIX)] if from_score else src.stem
    if out is None:
        if len(args.input) > 1:
            out = (args.out or Path("out")) / stem
        else:
            out = args.out or (src.parent if from_score else Path("out") / stem)
    out.mkdir(parents=True, exist_ok=True)
    if getattr(args, "resume", False) and not from_score and _finished(out, stem, args):
        print(f"Already done: {out.resolve()}", file=sys.stderr)
        report.song_done(skipped=True)
        video = next((v for v in (out / f"{stem}.mp4", out / f"{stem}.piano.mp4") if v.is_file()), None)
        return (Score.load(out / f"{stem}{SCORE_SUFFIX}"), None if args.no_player else out / f"{stem}.html",
                None if args.no_video else video)
    player = video = None
    if from_score:
        score = Score.load(src)
        if not getattr(args, "no_key_press", False) and score.notes and presses_out_of_date(score):
            upgrade_presses(src, score)
    else:
        if src.suffix.lower() in MIDI_SUFFIXES:
            from .midi import load_midi

            notes, pedals = load_midi(src)
            backend = "midi"
            # beats and chords are found on the dry synthesis of the key releases, exact onsets with no pedal
            # smear; the pedal-sustained sound is made after that (below)
            audio = synthesize_cached(src, notes, pedals, out / f"{stem}.dry.wav", args.soundfont)
            heard = None
        else:
            backend = args.backend
            report.stage("transcribe", 0.0)
            notes, pedals = transcribe_cached(src, out / f"{stem}.transcription.json", backend, args.force_transcribe)
            audio = src
            heard = None
        if getattr(args, "notes_from_video", False) and backend != "midi":
            report.stage("read-video", 0.0)
            notes, heard = read_video_notes(src, notes, out / f"{stem}.video.json")
        print("Analysing beats, chords and hands...", file=sys.stderr)
        report.stage("analyze", 0.0)
        score = analyze(audio, notes, pedals, backend, args.meter, not args.no_hands, args.per_beat_chords, heard,
                        key_press=not getattr(args, "no_key_press", False), presses_known=backend == "midi")
        if backend == "midi":
            sustain_midi(score, out / f"{stem}.wav", args.soundfont)

        from .export import write_chords_csv, write_midi

        score.save(out / f"{stem}{SCORE_SUFFIX}")
        write_midi(score, out / f"{stem}.mid")
        write_chords_csv(score, out / f"{stem}.chords.csv")
    if getattr(args, "sheet", False):
        from .sheet import musicxml

        (out / f"{stem}.musicxml").write_text(musicxml(score, title=stem), encoding="utf-8")
    print_summary(score)

    if not getattr(args, "no_match", False):
        check_match(out / f"{stem}{SCORE_SUFFIX}", score)

    if not args.no_player:
        from .render import write_player

        report.stage("player", 0.0)
        if not getattr(args, "no_hand_tracks", False):
            write_hand_tracks_cached(score, out, stem, args.soundfont)
        player = write_player(score, out, stem)
        print(f"Player: {player.resolve()}", file=sys.stderr)

    if not args.no_video:
        from .render import RenderOptions, render_video
        from .render.effects import parse_effects

        width = round(args.height * 16 / 9 / 2) * 2
        opts = RenderOptions(
            width=width, height=args.height, fps=args.fps, lookahead=args.lookahead,
            start=args.start, end=args.end, hands=not args.no_hands,
            effects=parse_effects(getattr(args, "effects", "")), ringing=not getattr(args, "no_ringing", False),
        )
        if args.start is not None:
            opts.lead_in = 0.0
        video = out / f"{stem}.mp4"
        if video.resolve() == Path(score.source).resolve():  # never overwrite an input video
            video = out / f"{stem}.piano.mp4"
        print(f"Rendering {video} ({width}x{args.height} @ {args.fps}fps)...", file=sys.stderr)
        t0 = time.perf_counter()
        report.stage("video", 0.0)
        render_video(score, video, opts)
        print(f"  done in {time.perf_counter() - t0:.0f}s", file=sys.stderr)

    print(f"\nOutputs in {out.resolve()}")
    report.song_done()
    return score, player, video


if __name__ == "__main__":
    main()
