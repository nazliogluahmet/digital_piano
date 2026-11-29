"""Sheet music (MusicXML) from a score: an experimental reading aid, not an engraved edition.

Times become positions in beats by following the tracked beats (so rubato bends the grid instead of
breaking it), then snap to sixteenths with each tracked beat as a quarter note. Bars follow the
downbeats with the song's meter; a shorter first bar is a pickup. The right hand goes on the treble
staff and the left on the bass staff, one voice each: notes starting together are a chord, and a
note is cut where the next one on its staff starts. Notes crossing a bar line are tied. Spelling
follows the key; the chord names go above the treble staff.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

import numpy as np

from .chords import NO_CHORD
from .model import NoteEvent, Score

GRID = 4  # positions per beat (sixteenths, a beat being a quarter note)
# a duration in sixteenths -> (type, dots); others are written as tied notes
NOTE_VALUES = {16: ("whole", 0), 12: ("half", 1), 8: ("half", 0), 6: ("quarter", 1), 4: ("quarter", 0),
               3: ("eighth", 1), 2: ("eighth", 0), 1: ("16th", 0)}
MAJOR_FIFTHS = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 1: -5, 5: -1, 10: -2, 3: -3, 8: -4}
SHARP_SPELLING = [("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0), ("F", 1), ("G", 0), ("G", 1),
                  ("A", 0), ("A", 1), ("B", 0)]
FLAT_SPELLING = [("C", 0), ("D", -1), ("D", 0), ("E", -1), ("E", 0), ("F", 0), ("G", -1), ("G", 0), ("A", -1),
                 ("A", 0), ("B", -1), ("B", 0)]
KIND = {"maj": "major", "min": "minor", "7": "dominant", "maj7": "major-seventh", "m7": "minor-seventh",
        "dim": "diminished", "aug": "augmented", "sus2": "suspended-second", "sus4": "suspended-fourth",
        "m7b5": "half-diminished", "dim7": "diminished-seventh", "add9": "major", "madd9": "minor"}
KEY_NAMES = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7,
             "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}


def key_fifths(key: str | None) -> int:
    """Sharps (+) or flats (-) in the key signature: 'Ab major' -> -4, 'C# minor' -> 4."""
    if not key or " " not in key:
        return 0
    name, mode = key.split(" ", 1)
    tonic = KEY_NAMES.get(name)
    if tonic is None:
        return 0
    major = tonic if mode == "major" else (tonic + 3) % 12  # a minor key shares its relative major's signature
    fifths = MAJOR_FIFTHS[major]
    if fifths == -5 and name.endswith("#"):  # C# major / A# minor are rare, but spelled with sharps
        fifths = 7
    return fifths


def spell(pitch: int, fifths: int) -> tuple[str, int, int]:
    """(step, alter, octave) of a MIDI pitch, with sharps in sharp keys and flats in flat keys."""
    step, alter = (FLAT_SPELLING if fifths < 0 else SHARP_SPELLING)[pitch % 12]
    return step, alter, pitch // 12 - 1


def beat_positions(times: np.ndarray, beats: list[float]) -> np.ndarray:
    """Time (s) -> position in beats along the tracked beats, extended evenly before and after them."""
    b = np.asarray(beats, dtype=float)
    if len(b) < 2:
        return times / 0.5  # no beats: 120 BPM
    idx = np.arange(len(b), dtype=float)
    pos = np.interp(times, b, idx)
    first, last = b[1] - b[0], b[-1] - b[-2]
    pos = np.where(times < b[0], (times - b[0]) / first, pos)
    return np.where(times > b[-1], idx[-1] + (times - b[-1]) / last, pos)


def split_value(length: int) -> list[int]:
    """A length in sixteenths as note values that can be written (tied together): 5 -> [4, 1]."""
    out = []
    while length > 0:
        part = max(v for v in NOTE_VALUES if v <= length)
        out.append(part)
        length -= part
    return out


def _events(notes: list[NoteEvent], pos_on: np.ndarray, pos_off: np.ndarray, start: int) -> list[list]:
    """One staff as [[start, end, pitches, continued]] in grid units from the first bar: chords cut at
    the next onset. `continued` marks the rest of a note carried over a bar line."""
    groups: dict[int, list[tuple[int, int]]] = {}
    for n, a, b in zip(notes, pos_on, pos_off):
        on = int(round(a * GRID)) - start
        off = max(on + 1, int(round(b * GRID)) - start)
        if on < 0:
            continue
        groups.setdefault(on, []).append((n.pitch, off))
    onsets = sorted(groups)
    events = []
    for i, on in enumerate(onsets):
        nxt = onsets[i + 1] if i + 1 < len(onsets) else None
        end = min(off for _, off in groups[on])
        if nxt is not None:
            end = min(end, nxt)
        events.append([on, max(end, on + 1), sorted({p for p, _ in groups[on]}), False])
    return events


def _measure_items(events: list[list], bars: list[tuple[int, int]]) -> list[list[tuple]]:
    """Per bar, its items in order: ("note", length, pitches, tied_on, tied_from) or ("rest", length)."""
    out: list[list[tuple]] = [[] for _ in bars]
    k = 0
    for m, (b0, b1) in enumerate(bars):
        cursor = b0
        while k < len(events) and events[k][0] < b1:
            on, end, pitches, continued = events[k]
            if on > cursor:
                out[m].append(("rest", on - cursor))
            stop = min(end, b1)
            out[m].append(("note", stop - on, pitches, end > b1, continued))
            cursor = stop
            if end > b1:  # carries on into the next bar: the rest of it starts that bar, tied
                events[k] = [b1, end, pitches, True]
                break
            k += 1
        if cursor < b1:
            out[m].append(("rest", b1 - cursor))
    return out


def _note_xml(item: tuple, staff: int, fifths: int) -> list[str]:
    kind, length = item[0], item[1]
    voice = 1 if staff == 1 else 5
    xml = []
    parts = split_value(length)
    for i, part in enumerate(parts):
        typ, dots = NOTE_VALUES[part]
        if kind == "rest":
            xml.append(f"<note><rest/><duration>{part}</duration><voice>{voice}</voice><type>{typ}</type>"
                       + "<dot/>" * dots + f"<staff>{staff}</staff></note>")
            continue
        _, _, pitches, tie_out, tie_in = item
        starts = tie_out or i < len(parts) - 1  # tied on to the next part or bar
        stops = tie_in or i > 0
        for j, p in enumerate(pitches):
            step, alter, octave = spell(p, fifths)
            ties = ("<tie type=\"stop\"/>" if stops else "") + ("<tie type=\"start\"/>" if starts else "")
            tied = ("<tied type=\"stop\"/>" if stops else "") + ("<tied type=\"start\"/>" if starts else "")
            xml.append("<note>" + ("<chord/>" if j else "")
                       + f"<pitch><step>{step}</step>" + (f"<alter>{alter}</alter>" if alter else "")
                       + f"<octave>{octave}</octave></pitch><duration>{part}</duration>{ties}<voice>{voice}</voice>"
                       + f"<type>{typ}</type>" + "<dot/>" * dots + f"<staff>{staff}</staff>"
                       + (f"<notations>{tied}</notations>" if tied else "") + "</note>")
    return xml


def _harmony(label: str, root: int, quality: str, bass: int | None, fifths: int) -> str:
    step, alter, _ = spell(root, fifths)
    xml = f"<harmony><root><root-step>{step}</root-step>" + (f"<root-alter>{alter}</root-alter>" if alter else "") + "</root>"
    suffix = label.split("/")[0][len(step) + (1 if alter else 0):]
    xml += f"<kind text=\"{escape(suffix)}\">{KIND.get(quality, 'major')}</kind>"
    if bass is not None and bass != root:
        bstep, balter, _ = spell(bass, fifths)
        xml += f"<bass><bass-step>{bstep}</bass-step>" + (f"<bass-alter>{balter}</bass-alter>" if balter else "") + "</bass>"
    return xml + "</harmony>"


def musicxml(score: Score, title: str | None = None) -> str:
    """The score as MusicXML 4.0 (one piano part, two staves)."""
    meter = score.meter or 4
    fifths = key_fifths(score.key)
    notes = sorted(score.notes, key=lambda n: n.onset)
    on = beat_positions(np.array([n.onset for n in notes], dtype=float), score.beats)
    # note values are the sounding lengths, not key presses: written piano music means the pedal-held value
    # (with presses a song fills with rests: 229 -> 1101 on Lost, 34 -> 443 on U.F.O. with its true presses)
    off = beat_positions(np.array([n.offset for n in notes], dtype=float), score.beats)

    # bars: whole bars of `meter` beats in line with the first downbeat; what comes before is a pickup
    first_down = 0
    if score.downbeats and len(score.beats) >= 2:
        first_down = int(round(float(beat_positions(np.array([score.downbeats[0]]), score.beats)[0])))
    begin = min(0, int(np.floor(on.min())) if len(notes) else 0)
    phase = (first_down - begin) % meter
    end = int(np.ceil(off.max())) if len(notes) else meter
    bar_len = meter * GRID
    bars = [(0, phase * GRID)] if phase else []
    t = phase * GRID
    while t < (end - begin) * GRID:
        bars.append((t, t + bar_len))
        t += bar_len
    if not bars:
        bars = [(0, bar_len)]
    start = begin * GRID

    hand = lambda n: n.hand or ("L" if n.pitch < 60 else "R")  # noqa: E731
    staves = {}
    for staff, side in ((1, "R"), (2, "L")):
        pick = [i for i, n in enumerate(notes) if hand(n) == side]
        staves[staff] = _measure_items(_events([notes[i] for i in pick], on[pick], off[pick], start), bars)

    # chord names: where each chord starts, in grid units
    harmonies: dict[int, str] = {}
    chords = [c for c in score.chords if c.label != NO_CHORD and c.root is not None]
    if chords:
        cpos = beat_positions(np.array([c.start for c in chords], dtype=float), score.beats)
        for c, p in zip(chords, cpos):
            harmonies.setdefault(int(round(p * GRID)) - start, _harmony(c.label, c.root, c.quality, c.bass, fifths))

    tempo = round(score.tempo) if score.tempo else None
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
           '"http://www.musicxml.org/dtds/partwise.dtd">',
           '<score-partwise version="4.0">',
           f"<work><work-title>{escape(title or 'pianoviz')}</work-title></work>",
           "<identification><encoding><software>pianoviz (quantized from a recording)</software></encoding></identification>",
           '<part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list>',
           '<part id="P1">']
    for m, (b0, b1) in enumerate(bars):
        implicit = ' implicit="yes"' if m == 0 and phase else ""
        out.append(f'<measure number="{m if phase else m + 1}"{implicit}>')
        if m == 0:
            out.append(f"<attributes><divisions>{GRID}</divisions><key><fifths>{fifths}</fifths></key>"
                       f"<time><beats>{meter}</beats><beat-type>4</beat-type></time><staves>2</staves>"
                       '<clef number="1"><sign>G</sign><line>2</line></clef>'
                       '<clef number="2"><sign>F</sign><line>4</line></clef></attributes>')
            if tempo:
                out.append('<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit>'
                           f"<per-minute>{tempo}</per-minute></metronome></direction-type><sound tempo=\"{tempo}\"/></direction>")
        cursor = b0
        for item in staves[1][m]:  # the treble staff, with the chord names where they start
            for h in sorted(p for p in harmonies if cursor <= p < cursor + item[1]):
                # a chord starting inside a longer note: <offset> places it (last in <harmony>, per the schema)
                out.append(harmonies[h].replace("</harmony>", f"<offset>{h - cursor}</offset></harmony>")
                           if h > cursor else harmonies[h])
            out += _note_xml(item, 1, fifths)
            cursor += item[1]
        out.append(f"<backup><duration>{b1 - b0}</duration></backup>")
        for item in staves[2][m]:
            out += _note_xml(item, 2, fifths)
        out.append("</measure>")
    out += ["</part>", "</score-partwise>"]
    return "\n".join(out)
