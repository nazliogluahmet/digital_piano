// Unit tests for the Book page: its Markdown reader, its figure tags, and every chapter's text.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import {
  CIRCLE, checkChapter, checkFigure, chordKeys, harmonics, inline, keyName, keysRange, notePartials, notePitch, parseChord,
  parseMarkdown, parseTag, pretty, prettyChord, scaleOf, songsByKey, spellChord, waveBand, waveOf, parseMusicToken, parseMusic,
  barBeats, musicTimes, chordSheet, keyTable, tempoGroups,
} from "../../src/pianoviz/app/web/book.js";
import { CHAPTERS, PARTS, chapterLabel } from "../../src/pianoviz/app/web/chapters.js";
import { LESSONS } from "../../src/pianoviz/app/web/lessons.js";

const BOOK = fileURLToPath(new URL("../../src/pianoviz/app/web/book/", import.meta.url));
const read = (file) => readFileSync(BOOK + file, "utf-8");

test("note names become key numbers", () => {
  const cases = { C4: 60, A4: 69, "F#3": 54, "F♯3": 54, Bb2: 46, "B♭2": 46, A0: 21, C8: 108, "C-1": 0, "Cb4": 59, "B#3": 60 };
  for (const [name, pitch] of Object.entries(cases)) assert.equal(notePitch(name), pitch, name);
  for (const bad of ["H4", "C", "c4", "C#", "", "C##4"]) assert.equal(notePitch(bad), null, bad);
  assert.equal(pretty("Bb"), "B♭");
  assert.equal(pretty("F#3"), "F♯3");
});

test("chord symbols become keys near middle C", () => {
  assert.deepEqual(parseChord("Am"), { root: 9, quality: "min", flats: false });
  assert.equal(parseChord("Cm7♭5").quality, "m7b5");
  assert.equal(parseChord("C#").root, 1);
  assert.equal(parseChord("Hm"), null);
  assert.equal(parseChord("Cfoo"), null);
  assert.deepEqual(chordKeys("C").pitches, [60, 64, 67]);
});

test("chord tones are spelled by letter, as theory writes them", () => {
  const cases = { C: "C E G", Cm: "C E♭ G", Bb: "B♭ D F", "F#m": "F♯ A C♯", Cdim7: "C E♭ G♭ B♭♭", "Caug": "C E G♯",
    G7: "G B D F", "Cm7♭5": "C E♭ G♭ B♭", Dbmaj7: "D♭ F A♭ C", Csus4: "C F G", Cadd9: "C D E G", "G#dim": "G♯ B D" };
  for (const [symbol, notes] of Object.entries(cases)) assert.equal(spellChord(symbol).join(" "), notes, symbol);
  assert.equal(spellChord("Hm"), null);
  assert.deepEqual(chordKeys("Bb").names, ["B♭", "D", "F"]);
});

test("scales are spelled by letter, with their steps and degrees", () => {
  const notes = (tonic, type) => scaleOf(tonic, type).names.slice(0, -1).join(" ");
  const cases = [
    ["C", "major", "C D E F G A B"], ["F", "major", "F G A B♭ C D E"], ["B", "major", "B C♯ D♯ E F♯ G♯ A♯"],
    ["Db", "major", "D♭ E♭ F G♭ A♭ B♭ C"], ["A", "natural-minor", "A B C D E F G"], ["C", "natural-minor", "C D E♭ F G A♭ B♭"],
    ["F#", "harmonic-minor", "F♯ G♯ A B C♯ D E♯"], ["C", "melodic-minor", "C D E♭ F G A B"], ["D", "dorian", "D E F G A B C"],
    ["E", "phrygian", "E F G A B C D"], ["F", "lydian", "F G A B C D E"], ["G", "mixolydian", "G A B C D E F"],
    ["B", "locrian", "B C D E F G A"], ["C", "locrian", "C D♭ E♭ F G♭ A♭ B♭"], ["G", "major-pentatonic", "G A B D E"],
    ["A", "minor-pentatonic", "A C D E G"], ["C", "blues", "C E♭ F G♭ G B♭"], ["Eb", "blues", "E♭ G♭ A♭ B♭♭ B♭ D♭"],
  ];
  for (const [tonic, type, want] of cases) assert.equal(notes(tonic, type), want, `${tonic} ${type}`);
  const major = scaleOf("C", "major");
  assert.deepEqual(major.steps, ["W", "W", "H", "W", "W", "W", "H"]);
  assert.deepEqual(major.pitches, [60, 62, 64, 65, 67, 69, 71, 72]);
  assert.deepEqual(scaleOf("A", "harmonic-minor").steps, ["W", "H", "W", "W", "H", "1½", "H"]);
  assert.deepEqual(scaleOf("C", "natural-minor").degrees, ["1", "2", "♭3", "4", "5", "♭6", "♭7", "8"]);
  assert.deepEqual(scaleOf("F", "lydian").degrees.slice(3, 4), ["♯4"]);
  assert.equal(scaleOf("A", "major").pitches[0], 57, "tonics from F up start below middle C, so the scale fits round it");
  assert.equal(scaleOf("H", "major"), null);
  assert.equal(scaleOf("C", "bebop"), null);
});

test("the circle of fifths: each key's signature and relative minor", () => {
  assert.deepEqual(CIRCLE.map((k) => k.major), ["C", "G", "D", "A", "E", "B", "F#", "Db", "Ab", "Eb", "Bb", "F"]);
  assert.deepEqual(CIRCLE.map((k) => k.minor), ["A", "E", "B", "F♯", "C♯", "G♯", "D♯", "B♭", "F", "C", "G", "D"]);
  assert.deepEqual(CIRCLE.map((k) => k.sharps - k.flats), [0, 1, 2, 3, 4, 5, 6, -5, -4, -3, -2, -1]);
  assert.deepEqual(CIRCLE[3].signature, ["F♯", "C♯", "G♯"]);
  assert.deepEqual(CIRCLE[9].signature, ["B♭", "E♭", "A♭"]);
  for (const k of CIRCLE) { // the signature is exactly the scale's sharps or flats
    const accidentals = scaleOf(k.major, "major").names.slice(0, -1).filter((n) => n.length > 1);
    assert.deepEqual([...accidentals].sort(), [...k.signature].sort(), k.major);
  }
});

test("notes with lengths: tokens, bars, and when each sounds (straight and swung)", () => {
  assert.deepEqual(parseMusicToken("C4+E4+G4:h."), { pitches: [60, 64, 67], type: "half.", beats: 3 });
  assert.deepEqual(parseMusicToken("r:e"), { pitches: [], type: "eighth", beats: 0.5 });
  assert.deepEqual(parseMusicToken("Bb3:et"), { pitches: [58], type: "eighth3", beats: 1 / 3 });
  assert.equal(parseMusicToken("q"), null, "a rhythm token needs a default pitch");
  assert.deepEqual(parseMusicToken("q", 71).pitches, [71]);
  for (const bad of ["C4:x", "H4:q", "C4:", "C4+Q:q"]) assert.equal(parseMusicToken(bad), null, bad);
  const bars = parseMusic(["C4:q", "D4:q", "E4:h", "/", "G4:w"]);
  assert.deepEqual(bars.map((b) => b.length), [3, 1]);
  assert.deepEqual([barBeats("4/4"), barBeats("3/4"), barBeats("6/8"), barBeats("2/2")], [4, 3, 3, 4]);
  const straight = musicTimes(parseMusic(["e", "e", "q", "h"], 71), 120);
  assert.deepEqual(straight.map((n) => [n.at, n.length, n.velocity]), [[0, 0.25, 100], [0.25, 0.25, 70], [0.5, 0.5, 70], [1, 1, 70]]);
  const swung = musicTimes(parseMusic(["e", "e", "e", "e", "h"], 71), 60, true);
  const close = (a, b) => Math.abs(a - b) < 1e-9;
  assert.ok(close(swung[1].at, 2 / 3) && close(swung[0].length, 2 / 3) && close(swung[1].length, 1 / 3), "long–short");
  assert.ok(close(swung[2].at, 1) && close(swung[4].at, 2), "back on the beat");
  assert.equal(musicTimes(parseMusic(["r:q", "C4:q"]), 60)[0].at, 1, "a rest takes its time but isn't played");
});

test("the chord sheet spells every chord and its formula", () => {
  const sheet = Object.fromEntries(chordSheet("C").map((r) => [r.symbol, r]));
  assert.equal(sheet.C7.notes.join(" "), "C E G B♭");
  assert.equal(sheet.C7.formula.join(" "), "1 3 5 ♭7");
  assert.equal(sheet["C7♯9"].notes.join(" "), "C E G B♭ D♯");
  assert.equal(sheet["C7♯9"].formula.join(" "), "1 3 5 ♭7 ♯9");
  assert.equal(sheet.Cdim7.formula.join(" "), "1 ♭3 ♭5 ♭♭7");
  assert.equal(sheet.C13.notes.join(" "), "C E B♭ A");
  assert.equal(sheet["Cmaj7♯11"].notes.join(" "), "C E G B F♯");
  assert.equal(Object.fromEntries(chordSheet("F#").map((r) => [r.symbol, r]))["F♯dim7"].notes.join(" "), "F♯ A C E♭");
  assert.equal(chordSheet("H"), null);
  for (const r of chordSheet("Bb")) assert.ok(r.notes.every((n) => /^[A-G](♯♯|♭♭|♯|♭)?$/.test(n)), r.symbol);
});

test("the key tables: 15 signatures each, spelled from the scales", () => {
  const major = keyTable("major");
  const minor = keyTable("minor");
  assert.equal(major.length, 15);
  const find = (rows, key) => rows.find((r) => r.key === key);
  assert.deepEqual(find(major, "C♯ major").signature, ["F♯", "C♯", "G♯", "D♯", "A♯", "E♯", "B♯"]);
  assert.deepEqual(find(major, "E♭ major").signature, ["B♭", "E♭", "A♭"]);
  assert.deepEqual(find(major, "E♭ major").chords, ["E♭", "A♭", "B♭"]);
  assert.deepEqual(find(major, "C major").signature, []);
  assert.deepEqual(find(minor, "A minor"), { key: "A minor", relative: "C major", signature: [], scale: ["A", "B", "C", "D", "E", "F", "G"],
    leading: "G♯", chords: ["Am", "Dm", "E"] });
  assert.equal(find(minor, "A♯ minor").leading, "G♯♯");
  assert.equal(find(minor, "E♭ minor").relative, "G♭ major");
});

test("songs are grouped by tempo word, slowest first", () => {
  const groups = tempoGroups([{ title: "a", tempo: 70 }, { title: "b", tempo: 130 }, { title: "c", tempo: 60 }, { title: "d", tempo: null },
    { title: "e", tempo: 200 }]);
  assert.deepEqual(groups.map((g) => [g.word.split(" ")[0], g.songs.map((s) => s.title)]), [["Largo,", ["c", "a"]], ["Allegro", ["b"]], ["Presto", ["e"]]]);
});

test("songs are grouped by key, the most used key first", () => {
  const songs = [{ title: "a", key: "A minor" }, { title: "b", key: "C major" }, { title: "c", key: "A minor" },
    { title: "d", key: "Eb minor" }, { title: "e", key: null }];
  assert.deepEqual(songsByKey(songs).map((g) => [g.key, g.songs.length]), [["A minor", 2], ["C major", 1], ["E♭ minor", 1]]);
  assert.deepEqual(songsByKey(songs, "minor").map((g) => g.key), ["A minor", "E♭ minor"]);
  assert.deepEqual(songsByKey(songs, "major").map((g) => g.songs.map((s) => s.title)), [["b"]]);
});

test("a tag has a name, arguments and options", () => {
  assert.deepEqual(parseTag("keys C4 E4 | together | labels=C,E"), { name: "keys", args: ["C4", "E4"], opts: { together: true, labels: "C,E" } });
  assert.deepEqual(parseTag("lesson triads"), { name: "lesson", args: ["triads"], opts: {} });
});

test("the Markdown reader: headings, paragraphs, lists, tables, boxes and figures", () => {
  const blocks = parseMarkdown([
    "## The octave: twice the frequency", "", "One line", "and the next.", "", "- first", "- second", "  wrapped",
    "", "1. one", "2. two", "", "| Interval | Ratio |", "|---|---:|", "| fifth | 3:2 |", "", ":::math Working it out",
    "f = 440", ":::", "", ":::note", "A note.", ":::", "{{keys C4 | together}}", "<!-- a comment -->", "### Small",
  ].join("\r\n"));
  assert.deepEqual(blocks.map((b) => b.type), ["heading", "p", "ul", "ol", "table", "box", "box", "figure", "heading"]);
  assert.equal(blocks[0].id, "the-octave-twice-the-frequency");
  assert.equal(blocks[1].text, "One line and the next.");
  assert.deepEqual(blocks[2].items, ["first", "second wrapped"]);
  assert.deepEqual(blocks[3].items, ["one", "two"]);
  assert.deepEqual([blocks[4].head, blocks[4].rows], [["Interval", "Ratio"], [["fifth", "3:2"]]]);
  assert.deepEqual([blocks[5].kind, blocks[5].title, blocks[5].blocks[0].text], ["math", "Working it out", "f = 440"]);
  assert.deepEqual([blocks[6].kind, blocks[6].title], ["note", ""]);
  assert.equal(blocks[7].tag.name, "keys");
  assert.equal(blocks[8].level, 3);
  assert.deepEqual(parseMarkdown("Text\n## Heading").map((b) => b.type), ["p", "heading"], "a heading ends a paragraph");
  assert.deepEqual(parseMarkdown("*italic* starts a paragraph").map((b) => b.type), ["p"], "not a list");
  assert.deepEqual(parseMarkdown("| a | {{hz C4 | digits=0}} |")[0].rows, [["a", "{{hz C4 | digits=0}}"]], "a tag's | stays in its cell");
});

test("numbers in the text are worked out by the page: frequencies, cents, ratios, beats", () => {
  const cases = {
    "hz A4": "440", "hz C4": "261.63", "hz A0": "27.5", "hz C8": "4,186.01", "hz C4 | times=1.25": "327.03", "hz 444": "444",
    "period A4": "2.27", "wavelength A4": "0.78", "wavelength C8 | digits=3": "0.082",
    "cents 3:2": "701.96", "cents 2:1": "1,200", "cents 5:4": "386.31", "cents 531441:524288": "23.46", "cents 81:80": "21.51",
    "cents 442:440 | digits=1": "7.9", "decimal 531441:524288": "1.0136", "decimal 531441:4096 | digits=2": "129.75",
    "ratio 1": "1.0595", "ratio 7": "1.4983", "ratio 12": "2", "ratio -9": "0.5946",
    "tempered 5:4 4": "+13.69", "tempered 3:2 7": "−1.96", "tempered 6:5 3": "−15.64", "tempered 4:3 5": "+1.96",
    "beat C4 E4 5:4": "10.38", "beat A3 E4 3:2": "0.74",
  };
  for (const [body, want] of Object.entries(cases)) assert.equal(inline(`{{${body}}}`), want, body);
  for (const bad of ["hz H4", "hz", "hz -3", "cents 3:0", "cents 3", "ratio", "ratio x", "tempered 5:4", "beat C4 E4", "decimal 1"]) {
    const problems = [];
    inline(`{{${bad}}}`, problems);
    assert.equal(problems.length, 1, bad);
  }
});

test("the harmonic series: each overtone's nearest key and how far off it lies", () => {
  const h = harmonics(36, 16); // C2
  assert.deepEqual(h.slice(0, 8).map((r) => r.key), [36, 48, 55, 60, 64, 67, 70, 72]); // C2 C3 G3 C4 E4 G4 B♭4 C5
  const off = (n) => Math.round(h[n - 1].off * 100) / 100;
  assert.deepEqual([off(2), off(3), off(5), off(7), off(11), off(13)], [0, 1.96, -13.69, -31.17, -48.68, 40.53]);
  assert.equal(h[15].key, 84);
  assert.ok(Math.abs(h[0].hz - 65.406) < 0.001 && Math.abs(h[2].hz - 3 * 65.406) < 0.01);
  assert.deepEqual([keyName(60), keyName(61), keyName(21), keyName(108)], ["C4", "C♯4 / D♭4", "A0", "C8"]);
});

test("a wave is drawn as a band: a line when slow, its outline when fast, so two close notes show their beats", () => {
  const slow = waveBand(waveOf([{ hz: 1, level: 1 }]), 1, 100);
  assert.ok(Math.abs(slow.max[25] - 1) < 0.02 && slow.max[25] - slow.min[25] < 0.1, "one swing a second: a thin line");
  const beats = waveBand(waveOf([{ hz: 440, level: 1 }, { hz: 444, level: 1 }]), 1, 400);
  assert.ok(beats.max[0] > 0.9, "in step at the start: loud");
  assert.ok(beats.max[50] < 0.1, `out of step after 1/8 s: silent (${beats.max[50]})`);
  assert.ok(beats.max[100] > 0.9, "in step again after 1/4 s: four beats a second");
  assert.deepEqual(notePartials(440, 3), [{ hz: 440, level: 1 }, { hz: 880, level: 0.5 }, { hz: 1320, level: 1 / 3 }]);
  assert.equal(notePartials(4000, 6).length, 3, "nothing above 16 kHz");
});

test("inline text: escaped, emphasis, code, links, and formulas with super- and subscripts", () => {
  assert.equal(inline("a <b> & c"), "a &lt;b&gt; &amp; c");
  assert.equal(inline("**bold** and *italic*"), "<strong>bold</strong> and <em>italic</em>");
  assert.equal(inline("`2*3*4`"), "<code>2*3*4</code>", "nothing is formatted inside code");
  assert.equal(inline("[Learn](/app/learn.html#keys)"), '<a href="/app/learn.html#keys">Learn</a>');
  assert.equal(inline("f = 440 · 2^((n − 69)/12)"), "f = 440 · 2<sup>(n − 69)/12</sup>");
  assert.equal(inline("log_(2)(f_(2) / f_(1))"), "log<sub>2</sub>(f<sub>2</sub> / f<sub>1</sub>)");
  assert.equal(inline("an unclosed 2^(12"), "an unclosed 2^(12");
  const problems = [];
  assert.match(inline("A {{nonsense 3}} here", problems), /class="bad-tag"/);
  assert.equal(problems.length, 1);
});

test("figure tags are checked: notes, chords that add up, clefs, lessons", () => {
  const check = (body) => checkFigure(parseTag(body));
  for (const good of ["keys C4 E4 G4", "keys C4 E4 | labels=C,E | from=A3", "chord C", "chord Cm", "chord Cmaj7", "chord Bbm",
    "chord Cm7♭5", "staff treble C4 E4", "staff bass C3 | chord", "lesson triads", "wave A4", "wave 440 444 | ms=1000",
    "wave C4 E4 | harmonics=6 | ms=1000", "overtones C2 16", "overtones A1", "frequencies A0 C8", "scale F# harmonic-minor",
    "scale C major | numbers", "circle", "songs minor", "songs keys", "chords Dm7 G7 Cmaj7", "chords Bm7♭5 E7 Am F#m",
    "voicings C4.E4.G4 B3.D4.G4 | labels=C,G/B", "voicings C4.F4", "loop I V vi IV", "loop i VI III VII", "loop I ♭VII IV",
    "music C4:q D4:q E4:h / G4:w", "music C4:q r:q C4+E4:h | clef=bass", "music G4:q G4:q G4:q | time=3/4",
    "rhythm et et et q h", "rhythm e e e e e e | time=6/8 | swing", "chord-sheet F#", "key-table minor", "songs tempo"])
    assert.deepEqual(check(good), [], good);
  for (const bad of ["keys", "keys C4 H4", "keys C4 E4 | labels=C", "keys C4 | from=Q", "chord Hm", "chord C/E", "staff C4",
    "staff treble", "lesson nowhere", "picture C4", "wave", "wave Q", "wave A4 | ms=0", "wave A4 | harmonics=40",
    "wave A4 B4 C5 D5", "overtones", "overtones C2 40", "frequencies C5 C4", "frequencies A0", "scale C", "scale C4 major",
    "scale C bebop", "circle C", "songs", "songs all", "chords", "chords C Hm", "voicings", "voicings C4.Q4",
    "voicings C4.E4 D4.F4 | labels=C", "loop", "loop V I", "loop I X", "music q q h", "music C4:q C4:q / C4:w",
    "music C4:w | time=3/4", "rhythm q q q", "rhythm q q h | time=5", "music C4:w | bpm=900", "music C4:w | clef=alto",
    "chord-sheet H", "key-table dorian"]) assert.equal(check(bad).length, 1, bad);
  assert.deepEqual([prettyChord("Bbm7b5"), prettyChord("C#dim7"), prettyChord("G/Bb"), prettyChord("Cadd9")],
    ["B♭m7♭5", "C♯dim7", "G/B♭", "Cadd9"]);
});

test("a keyboard figure shows whole octaves around its notes", () => {
  assert.deepEqual(keysRange([64, 67]), { from: 60, to: 71 });
  assert.deepEqual(keysRange([60, 72]), { from: 60, to: 83 });
  assert.deepEqual(keysRange([64], { from: "A3", to: "F4" }), { from: 57, to: 65 });
});

test("every chapter has its file, reads cleanly and links to lessons that exist", () => {
  assert.equal(new Set(CHAPTERS.map((c) => c.id)).size, CHAPTERS.length, "ids are unique");
  assert.equal(new Set(CHAPTERS.map((c) => c.file)).size, CHAPTERS.length, "files are unique");
  PARTS.forEach((part, i) => assert.ok(CHAPTERS.some((c) => c.part === i), `${part} has chapters`));
  for (const c of CHAPTERS) {
    assert.ok(existsSync(BOOK + c.file), `${c.file} exists`);
    const text = read(c.file);
    assert.deepEqual(checkChapter(text), [], c.file);
    assert.ok(parseMarkdown(text).some((b) => b.type === "heading" && b.level === 2), `${c.file} has sections`);
  }
  const listed = new Set(CHAPTERS.map((c) => c.file));
  assert.deepEqual(readdirSync(BOOK).filter((f) => !listed.has(f)), [], "no chapter file is left out of the contents");
  assert.equal(chapterLabel(CHAPTERS[0]), "chapter 1");
  assert.equal(chapterLabel(CHAPTERS.find((c) => c.number === "C")), "appendix C");
  assert.equal(CHAPTERS.find((c) => c.number === "C").file, "c-frequencies.md");
});

test("every lesson says which chapter explains it, and that chapter is there", () => {
  const ids = new Set(CHAPTERS.map((c) => c.id));
  for (const lesson of LESSONS) assert.ok(ids.has(lesson.book), `${lesson.id} -> ${lesson.book}`);
});
