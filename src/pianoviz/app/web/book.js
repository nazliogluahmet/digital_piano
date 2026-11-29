// pianoviz app: the Book page, theory to read. Each chapter is a Markdown file in book/ holding:
//   ## and ### headings, paragraphs, - and 1. lists, | tables |, **bold**, *italic*, `code`, [links](href),
//   x^(…) and x_(…) for super- and subscripts (formulas), :::math Title … ::: and :::note Title … ::: boxes,
//   and figures, each alone on a line: {{keys C4 E4 G4 | together | labels=C,E,G}}, {{chord Am}},
//   {{staff treble C4 E4 G4 | chord}}, {{lesson triads}}, {{wave A4 444 | ms=1000 | harmonics=6}},
//   {{overtones C2 16}}, {{frequencies A0 C8}}, {{scale F# harmonic-minor | numbers}}, {{circle}},
//   {{songs minor}} / {{songs major}} / {{songs keys}} / {{songs tempo}} (from your library), {{chords Dm7 G7}},
//   {{voicings C4.E4.G4 B3.D4.G4}}, {{loop I V vi IV}}, {{music C4:q D4:q E4:h | time=3/4 | bpm=90}},
//   {{rhythm q e e h | swing}}, {{chord-sheet C}}, {{key-table major}}.
// Numbers inside a sentence are worked out here (INLINE_TAGS): {{hz C4}}, {{cents 3:2}}, {{ratio 7}} …
// The reader is pure and exported for the node tests, which also check every chapter's figures.

import { CHAPTERS, PARTS, chapterLabel } from "./chapters.js";
import { LESSONS } from "./lessons.js";
import { el, keyboardSvg, longLabels, staffFigure } from "./figures.js";
import { connectOutput, playGroups, playNotes, playSines } from "./sound.js";
import { detectChord, QUALITIES } from "../../web/theory.js";
import { loopChords, parseNumeral, voicing } from "./numerals.js";
import { KNOWN_LOOPS } from "./theory-view.js";

// --- notes and chords -------------------------------------------------------------------------

const LETTERS = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const SHARP = new Set(["#", "♯"]);

/** "C4" -> 60, "F#3" / "F♯3" -> 54, "Bb2" / "B♭2" -> 46; null if it isn't a note. */
export function notePitch(name) {
  const m = /^([A-G])([#♯b♭]?)(-?\d)$/.exec(String(name).trim());
  if (!m) return null;
  return 12 * (Number(m[3]) + 1) + LETTERS[m[1]] + (SHARP.has(m[2]) ? 1 : m[2] ? -1 : 0);
}

/** A note's name for print: "Bb2" -> "B♭2", "F#" -> "F♯". */
export const pretty = (name) => name.replace(/^([A-G])#/, "$1♯").replace(/^([A-G])b/, "$1♭");

/** "Am" -> {root: 9, quality: "min", flats}, "Cm7♭5" -> {0, "m7b5"}; null if not in the chord vocabulary. */
export function parseChord(symbol) {
  const m = /^([A-G])([#♯b♭]?)(.*)$/.exec(symbol);
  if (!m) return null;
  const suffix = m[3].replace(/♭/g, "b").replace(/♯/g, "#");
  const quality = Object.keys(QUALITIES).find((q) => QUALITIES[q][0] === suffix);
  if (quality === undefined) return null;
  const root = (LETTERS[m[1]] + (SHARP.has(m[2]) ? 1 : m[2] ? -1 : 0) + 12) % 12;
  return { root, quality, flats: m[2] === "b" || m[2] === "♭" };
}

const ORDER = ["C", "D", "E", "F", "G", "A", "B"];
// which letter each chord tone takes, counted from the root's letter (keep in step with QUALITIES)
const DEGREES = { maj: [1, 3, 5], min: [1, 3, 5], 7: [1, 3, 5, 7], maj7: [1, 3, 5, 7], m7: [1, 3, 5, 7], sus2: [1, 2, 5],
  sus4: [1, 4, 5], dim: [1, 3, 5], aug: [1, 3, 5], m7b5: [1, 3, 5, 7], add9: [1, 2, 3, 5], madd9: [1, 2, 3, 5], dim7: [1, 3, 5, 7] };
// double sharps and flats written as two signs: the app's font has no 𝄪, and its fallback draws it like a quote mark
const SIGNS = { "-2": "♭♭", "-1": "♭", 0: "", 1: "♯", 2: "♯♯" };

/** "F#" / "F♯" -> {letter: "F", pc: 6}; null if it isn't a note name without octave. */
export function parseTonic(name) {
  const m = /^([A-G])([#♯b♭]?)$/.exec(name ?? "");
  return m ? { letter: m[1], pc: (LETTERS[m[1]] + (SHARP.has(m[2]) ? 1 : m[2] ? -1 : 0) + 12) % 12 } : null;
}

/** The note `interval` half steps above `tonic` that takes the letter of `degree` (1 = the tonic's own). */
function spellNote(tonic, interval, degree) {
  const letter = ORDER[(ORDER.indexOf(tonic.letter) + degree - 1) % 7];
  const shift = ((((tonic.pc + interval - LETTERS[letter]) % 12) + 18) % 12) - 6;
  return letter + SIGNS[shift];
}

/** A chord's notes spelled by letter, as theory writes them: Cm is C E♭ G (not D♯), Cdim7 ends on B♭♭. */
export function spellChord(symbol) {
  const c = parseChord(symbol);
  if (!c) return null;
  const tonic = { letter: symbol[0], pc: c.root };
  return QUALITIES[c.quality][1].map((interval, i) => spellNote(tonic, interval, DEGREES[c.quality][i]));
}

// scales: the half steps above the tonic, and which degree (letter) each note is
const MAJOR = [0, 2, 4, 5, 7, 9, 11];
const SEVEN = [1, 2, 3, 4, 5, 6, 7];
export const SCALES = {
  major: { name: "major", steps: MAJOR, degrees: SEVEN },
  "natural-minor": { name: "natural minor", steps: [0, 2, 3, 5, 7, 8, 10], degrees: SEVEN },
  "harmonic-minor": { name: "harmonic minor", steps: [0, 2, 3, 5, 7, 8, 11], degrees: SEVEN },
  "melodic-minor": { name: "melodic minor (going up)", steps: [0, 2, 3, 5, 7, 9, 11], degrees: SEVEN },
  ionian: { name: "Ionian", steps: MAJOR, degrees: SEVEN },
  dorian: { name: "Dorian", steps: [0, 2, 3, 5, 7, 9, 10], degrees: SEVEN },
  phrygian: { name: "Phrygian", steps: [0, 1, 3, 5, 7, 8, 10], degrees: SEVEN },
  lydian: { name: "Lydian", steps: [0, 2, 4, 6, 7, 9, 11], degrees: SEVEN },
  mixolydian: { name: "Mixolydian", steps: [0, 2, 4, 5, 7, 9, 10], degrees: SEVEN },
  aeolian: { name: "Aeolian", steps: [0, 2, 3, 5, 7, 8, 10], degrees: SEVEN },
  locrian: { name: "Locrian", steps: [0, 1, 3, 5, 6, 8, 10], degrees: SEVEN },
  "major-pentatonic": { name: "major pentatonic", steps: [0, 2, 4, 7, 9], degrees: [1, 2, 3, 5, 6] },
  "minor-pentatonic": { name: "minor pentatonic", steps: [0, 3, 5, 7, 10], degrees: [1, 3, 4, 5, 7] },
  blues: { name: "blues", steps: [0, 3, 5, 6, 7, 10], degrees: [1, 3, 4, 5, 5, 7] },
};

/** A degree measured against the major scale: 3 half steps as degree 3 is "♭3"; 6 as degree 4 is "♯4"; 15 as 9 "♯9". */
function degreeLabel(step, degree) {
  const shift = (step % 12) - MAJOR[(degree - 1) % 7];
  return (SIGNS[((shift + 18) % 12) - 6] ?? "?") + degree;
}

// the chord-symbol cheat sheet: suffix, name, half steps above the root, and which degree each note is
export const CHORD_SHEET = [
  ["", "major", [0, 4, 7], [1, 3, 5]],
  ["m", "minor", [0, 3, 7], [1, 3, 5]],
  ["dim", "diminished", [0, 3, 6], [1, 3, 5]],
  ["aug", "augmented", [0, 4, 8], [1, 3, 5]],
  ["sus2", "suspended second", [0, 2, 7], [1, 2, 5]],
  ["sus4", "suspended fourth", [0, 5, 7], [1, 4, 5]],
  ["6", "major sixth", [0, 4, 7, 9], [1, 3, 5, 6]],
  ["m6", "minor sixth", [0, 3, 7, 9], [1, 3, 5, 6]],
  ["add9", "added ninth", [0, 4, 7, 14], [1, 3, 5, 9]],
  ["maj7", "major seventh", [0, 4, 7, 11], [1, 3, 5, 7]],
  ["7", "dominant seventh", [0, 4, 7, 10], [1, 3, 5, 7]],
  ["m7", "minor seventh", [0, 3, 7, 10], [1, 3, 5, 7]],
  ["m(maj7)", "minor-major seventh", [0, 3, 7, 11], [1, 3, 5, 7]],
  ["m7♭5", "half-diminished (ø7)", [0, 3, 6, 10], [1, 3, 5, 7]],
  ["dim7", "diminished seventh (°7)", [0, 3, 6, 9], [1, 3, 5, 7]],
  ["7sus4", "dominant seventh, suspended", [0, 5, 7, 10], [1, 4, 5, 7]],
  ["maj9", "major ninth", [0, 4, 7, 11, 14], [1, 3, 5, 7, 9]],
  ["9", "dominant ninth", [0, 4, 7, 10, 14], [1, 3, 5, 7, 9]],
  ["m9", "minor ninth", [0, 3, 7, 10, 14], [1, 3, 5, 7, 9]],
  ["7♭9", "seventh, flat ninth", [0, 4, 7, 10, 13], [1, 3, 5, 7, 9]],
  ["7♯9", "seventh, sharp ninth", [0, 4, 7, 10, 15], [1, 3, 5, 7, 9]],
  ["11", "eleventh (usually without the 3rd)", [0, 7, 10, 14, 17], [1, 5, 7, 9, 11]],
  ["maj7♯11", "major seventh, sharp eleventh", [0, 4, 7, 11, 18], [1, 3, 5, 7, 11]],
  ["13", "thirteenth (usually 1 3 ♭7 13)", [0, 4, 10, 21], [1, 3, 7, 13]],
];

/** The cheat sheet on one root: [{symbol, name, notes (spelled), formula}]; null if not a root. */
export function chordSheet(rootName) {
  const tonic = parseTonic(rootName);
  if (!tonic) return null;
  return CHORD_SHEET.map(([suffix, name, steps, degrees]) => ({
    symbol: pretty(rootName) + suffix, name,
    notes: steps.map((s, i) => spellNote(tonic, s, degrees[i])),
    formula: steps.map((s, i) => degreeLabel(s, degrees[i])),
  }));
}

const SHEET_SHARPS = ["F♯", "C♯", "G♯", "D♯", "A♯", "E♯", "B♯"];
const SHEET_FLATS = ["B♭", "E♭", "A♭", "D♭", "G♭", "C♭", "F♭"];
const MAJOR_KEYS = ["C", "G", "D", "A", "E", "B", "F#", "C#", "F", "Bb", "Eb", "Ab", "Db", "Gb", "Cb"];

/** Every key with up to 7 sharps or flats: its signature, scale and main chords (I IV V, or i iv V in minor). */
export function keyTable(mode) {
  return MAJOR_KEYS.map((major) => {
    const scale = scaleOf(major, "major").names.slice(0, -1);
    const signs = scale.filter((n) => n.length > 1);
    const order = signs.some((n) => n.endsWith("♯")) ? SHEET_SHARPS : SHEET_FLATS;
    const signature = order.filter((n) => signs.includes(n));
    if (mode === "major") {
      return { key: `${pretty(major)} major`, signature, scale, chords: [scale[0], scale[3], scale[4]] };
    }
    const tonic = scale[5];
    const natural = scaleOf(tonic, "natural-minor").names.slice(0, -1);
    return { key: `${tonic} minor`, relative: `${pretty(major)} major`, signature, scale: natural,
      leading: scaleOf(tonic, "harmonic-minor").names[6], chords: [`${natural[0]}m`, `${natural[3]}m`, natural[4]] };
  });
}

// --- notes with lengths: the {{music}} and {{rhythm}} figures --------------------------------

const LENGTH_CODES = { w: ["whole", 4], h: ["half", 2], q: ["quarter", 1], e: ["eighth", 0.5], s: ["16th", 0.25] };

/** One note: "C4:q", "C4+E4+G4:h." (a chord, dotted), "r:e" (a rest), "Bb3:et" (a triplet), or "q" alone in a rhythm. */
export function parseMusicToken(token, defaultPitch = null) {
  const [left, right] = token.includes(":") ? token.split(":") : [null, token];
  const m = /^([whqes])(\.?)(t?)$/.exec(right ?? "");
  if (!m) return null;
  let pitches;
  if (left === null) pitches = defaultPitch === null ? null : [defaultPitch];
  else if (left === "r") pitches = [];
  else pitches = left.split("+").map(notePitch);
  if (pitches === null || pitches.some((p) => p === null)) return null;
  const [type, beats] = LENGTH_CODES[m[1]];
  return { pitches, type: type + m[2] + (m[3] ? "3" : ""), beats: beats * (m[2] ? 1.5 : 1) * (m[3] ? 2 / 3 : 1) };
}

/** A figure's notes in bars ("/" between bars); null if any token is wrong. */
export function parseMusic(args, defaultPitch = null) {
  const bars = [[]];
  for (const a of args) {
    if (a === "/") {
      bars.push([]);
      continue;
    }
    const note = parseMusicToken(a, defaultPitch);
    if (!note) return null;
    bars[bars.length - 1].push(note);
  }
  return bars.filter((b) => b.length);
}

/** Quarter-note beats in a bar of a time signature: "4/4" 4, "3/4" 3, "6/8" 3, "2/2" 4. */
export const barBeats = (time = "4/4") => {
  const [beats, unit] = time.split("/").map(Number);
  return (beats * 4) / unit;
};

/**
 * When each note sounds, in seconds, at `bpm` quarter notes a minute: [{pitches, at, length, velocity}]. The first
 * note of each bar is louder, so the meter can be heard; with `swing`, eighths on the beat get two thirds of it.
 */
export function musicTimes(bars, bpm = 90, swing = false) {
  const beat = 60 / bpm;
  const swung = (pos) => {
    const whole = Math.floor(pos + 1e-9);
    return swing && Math.abs(pos - whole - 0.5) < 1e-9 ? whole + 2 / 3 : pos;
  };
  const out = [];
  let pos = 0;
  for (const bar of bars) {
    bar.forEach((n, i) => {
      const [start, end] = [swung(pos), swung(pos + n.beats)];
      if (n.pitches.length) out.push({ pitches: n.pitches, at: start * beat, length: (end - start) * beat, velocity: i === 0 ? 100 : 70 });
      pos += n.beats;
    });
  }
  return out;
}

// tempo words with the BPM where each starts (rough: books differ)
export const TEMPO_WORDS = [[0, "Largo, Adagio (slow)"], [76, "Andante (walking)"], [108, "Moderato"], [120, "Allegro (fast)"], [168, "Presto"]];

/** Songs with a tempo grouped by tempo word, slowest first: [{word, from, songs (slowest first)}]. */
export function tempoGroups(songs) {
  const timed = songs.filter((s) => s.tempo).sort((a, b) => a.tempo - b.tempo);
  return TEMPO_WORDS.map(([from, word], i) => ({ word, from,
    songs: timed.filter((s) => s.tempo >= from && (i === TEMPO_WORDS.length - 1 || s.tempo < TEMPO_WORDS[i + 1][0])) }))
    .filter((g) => g.songs.length);
}

/**
 * A scale on a tonic: its notes spelled by letter (F♯ harmonic minor has E♯), their degrees against the major
 * scale, the steps between them up to the octave (W, H or 1½), and keys to show it on, from near middle C.
 */
export function scaleOf(tonicName, type) {
  const tonic = parseTonic(tonicName);
  const scale = SCALES[type];
  if (!tonic || !scale) return null;
  const names = scale.steps.map((s, i) => spellNote(tonic, s, scale.degrees[i]));
  const start = tonic.pc <= 4 ? 60 + tonic.pc : 48 + tonic.pc; // from F3 up to E4, so it fits round middle C
  const pitches = [...scale.steps.map((s) => start + s), start + 12];
  const gaps = pitches.slice(1).map((p, i) => p - pitches[i]);
  return { names: [...names, names[0]], degrees: [...scale.steps.map((s, i) => degreeLabel(s, scale.degrees[i])), "8"],
    pitches, steps: gaps.map((g) => ({ 1: "H", 2: "W", 3: "1½" })[g] ?? `${g}`), title: `${pretty(tonicName)} ${scale.name}` };
}

const SHARP_ORDER = ["F♯", "C♯", "G♯", "D♯", "A♯", "E♯", "B♯"];
const FLAT_ORDER = ["B♭", "E♭", "A♭", "D♭", "G♭", "C♭", "F♭"];

/** The circle of fifths from C clockwise: each major key, its relative minor (its 6th degree) and signature. */
export const CIRCLE = ["C", "G", "D", "A", "E", "B", "F#", "Db", "Ab", "Eb", "Bb", "F"].map((major, i) => {
  const sharps = i <= 6 ? i : 0;
  const flats = i > 6 ? 12 - i : 0;
  return { major, minor: scaleOf(major, "major").names[5], sharps, flats,
    signature: sharps ? SHARP_ORDER.slice(0, sharps) : FLAT_ORDER.slice(0, flats), also: i === 6 ? "Gb" : null };
});

/** Songs grouped by key, most songs first: [{key: "A minor", mode, songs}], only `mode` ones if given. */
export function songsByKey(songs, mode = null) {
  const groups = new Map();
  for (const s of songs) {
    const [tonic, m] = (s.key || "").split(" ");
    if (!m || (mode && m !== mode)) continue;
    if (!groups.has(s.key)) groups.set(s.key, { key: `${pretty(tonic)} ${m}`, mode: m, songs: [] });
    groups.get(s.key).songs.push(s);
  }
  return [...groups.values()].sort((a, b) => b.songs.length - a.songs.length || a.key.localeCompare(b.key));
}

/** The keys of a chord figure near middle C, and their names. */
export function chordKeys(symbol) {
  const c = parseChord(symbol);
  if (!c) return null;
  return { ...c, pitches: voicing(c.root, c.quality), names: spellChord(symbol) };
}

// --- the Markdown reader ----------------------------------------------------------------------

/** "{{keys C4 E4 | together | labels=C,E}}" without the braces -> {name, args, opts}. */
export function parseTag(body) {
  const [head, ...rest] = body.split("|").map((s) => s.trim());
  const [name, ...args] = head.split(/\s+/);
  const opts = {};
  for (const r of rest) {
    const i = r.indexOf("=");
    if (i < 0) opts[r] = true;
    else opts[r.slice(0, i).trim()] = r.slice(i + 1).trim();
  }
  return { name, args, opts };
}

export const slug = (text) => text.toLowerCase().replace(/<[^>]*>/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

const LIST = /^([-*]|\d+\.)\s+(.*)$/;
const FIGURE = /^\{\{(.+)\}\}$/;
const startsBlock = (t) => /^#{1,4}\s/.test(t) || /^:::\w/.test(t) || FIGURE.test(t) || t.startsWith("|") || LIST.test(t);

/** Markdown text -> blocks: heading, p, ul, ol, table, box (with blocks inside) and figure. */
export function parseMarkdown(text) {
  return parseLines(text.replace(/\r\n?/g, "\n").split("\n"));
}

function parseLines(lines) {
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const t = lines[i].trim();
    let m;
    if (!t || /^<!--.*-->$/.test(t)) {
      i++;
    } else if ((m = /^:::(\w+)\s*(.*)$/.exec(t))) {
      const inner = [];
      for (i++; i < lines.length && lines[i].trim() !== ":::"; i++) inner.push(lines[i]);
      i++;
      blocks.push({ type: "box", kind: m[1], title: m[2], blocks: parseLines(inner) });
    } else if ((m = /^(#{1,4})\s+(.+)$/.exec(t))) {
      blocks.push({ type: "heading", level: m[1].length, text: m[2], id: slug(m[2]) });
      i++;
    } else if ((m = FIGURE.exec(t))) {
      blocks.push({ type: "figure", tag: parseTag(m[1]) });
      i++;
    } else if (t.startsWith("|")) {
      const rows = [];
      for (; i < lines.length && lines[i].trim().startsWith("|"); i++) rows.push(lines[i].trim());
      const rule = (r) => /^\|[\s:|-]+\|$/.test(r);
      const head = rows.length > 1 && rule(rows[1]);
      const body = rows.filter((r) => !rule(r)).map(splitCells);
      blocks.push({ type: "table", head: head ? body[0] : null, rows: head ? body.slice(1) : body });
    } else if ((m = LIST.exec(t))) {
      const ordered = /\d/.test(m[1]);
      const items = [];
      while (i < lines.length) {
        const line = lines[i];
        const item = LIST.exec(line.trim());
        if (item && /\d/.test(item[1]) === ordered && !/^\s{2,}/.test(line)) items.push(item[2]);
        else if (line.trim() && /^\s/.test(line) && items.length) items[items.length - 1] += ` ${line.trim()}`; // a wrapped item
        else break;
        i++;
      }
      blocks.push({ type: ordered ? "ol" : "ul", items });
    } else {
      const para = [t];
      for (i++; i < lines.length && lines[i].trim() && !startsBlock(lines[i].trim()); i++) para.push(lines[i].trim());
      blocks.push({ type: "p", text: para.join(" ") });
    }
  }
  return blocks;
}

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
const escapeHtml = (s) => s.replace(/[&<>"]/g, (c) => ESCAPES[c]);

// --- numbers worked out by the page, so the text can't get them wrong -------------------------

const SPEED_OF_SOUND = 343; // metres a second, in air at 20 °C

/** A key's frequency in equal temperament (A4 = 440 Hz). */
export const keyHz = (pitch) => 440 * 2 ** ((pitch - 69) / 12);

/** A frequency from a note name ("A4") or a number of hertz ("444"); null if neither. */
export function hzOf(arg) {
  const pitch = notePitch(arg ?? "");
  if (pitch !== null) return keyHz(pitch);
  const x = Number(arg);
  return arg !== undefined && arg !== "" && Number.isFinite(x) && x > 0 ? x : null;
}

/** "3:2" -> 1.5; null if it isn't a ratio of two positive numbers. */
export function ratioOf(arg) {
  const m = /^(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)$/.exec(arg ?? "");
  return m && Number(m[1]) > 0 && Number(m[2]) > 0 ? Number(m[1]) / Number(m[2]) : null;
}

export const cents = (ratio) => 1200 * Math.log2(ratio);

/** 4186.009 -> "4,186.01"; a true minus sign; a + when `signed`. */
export function formatNumber(x, digits = 2, signed = false) {
  const rounded = Number(x.toFixed(digits));
  const text = Math.abs(rounded).toLocaleString("en-US", { maximumFractionDigits: digits });
  return (rounded < 0 ? "−" : signed && rounded > 0 ? "+" : "") + text;
}

const digitsOr = (opts, d) => (opts.digits !== undefined ? Number(opts.digits) : d);
const ifNumber = (x, make) => (x === null || !Number.isFinite(x) ? null : make(x));

// tags inside a sentence, which become numbers: {{hz C4}} -> 261.63 (the text adds the unit)
export const INLINE_TAGS = {
  // a key's frequency in Hz (| times=3: of its 3rd harmonic)
  hz: ({ args, opts }) => ifNumber(hzOf(args[0]), (f) => formatNumber(f * (Number(opts.times) || 1), digitsOr(opts, 2))),
  // one swing, in milliseconds
  period: ({ args, opts }) => ifNumber(hzOf(args[0]), (f) => formatNumber(1000 / f, digitsOr(opts, 2))),
  // one swing's length in the air, in metres
  wavelength: ({ args, opts }) => ifNumber(hzOf(args[0]), (f) => formatNumber(SPEED_OF_SOUND / f, digitsOr(opts, 2))),
  // a frequency ratio in cents: {{cents 3:2}} -> 701.96
  cents: ({ args, opts }) => ifNumber(ratioOf(args[0]), (r) => formatNumber(cents(r), digitsOr(opts, 2))),
  // a ratio as a decimal: {{decimal 531441:524288}} -> 1.0136
  decimal: ({ args, opts }) => ifNumber(ratioOf(args[0]), (r) => formatNumber(r, digitsOr(opts, 4))),
  // n equal half steps as a frequency ratio: {{ratio 7}} -> 1.4983
  ratio: ({ args, opts }) => ifNumber(args[0] === undefined || args[0] === "" ? null : Number(args[0]),
    (n) => formatNumber(2 ** (n / 12), digitsOr(opts, 4))),
  // how far n equal half steps lie from a pure ratio, in cents: {{tempered 5:4 4}} -> +13.69 (wider)
  tempered: ({ args, opts }) => ifNumber(ratioOf(args[0]), (r) => (args[1] === undefined || !Number.isFinite(Number(args[1])) ? null
    : formatNumber(100 * Number(args[1]) - cents(r), digitsOr(opts, 2), true))),
  // beats a second between two keys' nearly meeting overtones: {{beat C4 E4 5:4}} = |5·f(C4) − 4·f(E4)|
  beat: ({ args, opts }) => {
    const [low, high] = [hzOf(args[0]), hzOf(args[1])];
    const m = /^(\d+):(\d+)$/.exec(args[2] ?? "");
    return low === null || high === null || !m ? null
      : formatNumber(Math.abs(Number(m[1]) * low - Number(m[2]) * high), digitsOr(opts, 2));
  },
};

/** The first `count` harmonics of a key: frequency, the nearest key and how far off it lies (cents). */
export function harmonics(pitch, count) {
  return Array.from({ length: count }, (_, i) => {
    const n = i + 1;
    const above = cents(n); // how far above the fundamental
    const key = pitch + Math.round(above / 100);
    return { n, hz: keyHz(pitch) * n, key, off: above - 100 * (key - pitch) };
  });
}

/** A key's name with both spellings for a black key: "C4", "C♯4 / D♭4". */
export function keyName(pitch) {
  const octave = Math.floor(pitch / 12) - 1;
  const sharp = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"][pitch % 12];
  const flat = ["C", "D♭", "D", "E♭", "E", "F", "G♭", "G", "A♭", "A", "B♭", "B"][pitch % 12];
  return sharp === flat ? `${sharp}${octave}` : `${sharp}${octave} / ${flat}${octave}`;
}

/** A sound made of sine waves (frequency, strength), as a function of time in seconds, between −1 and 1. */
export function waveOf(partials) {
  const total = partials.reduce((s, p) => s + p.level, 0) || 1;
  return (t) => partials.reduce((s, p) => s + p.level * Math.sin(2 * Math.PI * p.hz * t), 0) / total;
}

/** A note's partials: its fundamental and overtones up to `count`, each softer (1/n), as a plain string sounds. */
export const notePartials = (hz, count = 1) =>
  Array.from({ length: count }, (_, i) => ({ hz: hz * (i + 1), level: 1 / (i + 1) })).filter((p) => p.hz < 16000);

/**
 * A wave drawn as a band: for each of `columns` columns, the lowest and highest value inside it. A slow
 * wave becomes a line; a fast one a band whose edges show its loudness (two close notes: the beats).
 */
export function waveBand(wave, seconds, columns = 640, samples = 16) {
  const min = [];
  const max = [];
  for (let c = 0; c < columns; c++) {
    let lo = Infinity;
    let hi = -Infinity;
    for (let s = 0; s <= samples; s++) {
      const v = wave(((c + s / samples) / columns) * seconds);
      lo = Math.min(lo, v);
      hi = Math.max(hi, v);
    }
    min.push(lo);
    max.push(hi);
  }
  return { min, max };
}

/** Table cells, keeping a {{tag | option}} in one piece. */
function splitCells(row) {
  const inner = row.trim().replace(/^\|/, "").replace(/\|$/, "");
  const cells = [];
  let depth = 0;
  let cell = "";
  for (let i = 0; i < inner.length; i++) {
    if (inner.startsWith("{{", i)) depth++;
    else if (inner.startsWith("}}", i) && depth) depth--;
    if (inner[i] === "|" && !depth) {
      cells.push(cell.trim());
      cell = "";
    } else {
      cell += inner[i];
    }
  }
  return [...cells, cell.trim()];
}

/** x^(…) and x_(…), with nested brackets, become superscripts and subscripts. */
function scripts(s) {
  let out = "";
  for (let i = 0; i < s.length; i++) {
    if ((s[i] === "^" || s[i] === "_") && s[i + 1] === "(") {
      let depth = 0;
      let j = i + 1;
      for (; j < s.length; j++) {
        if (s[j] === "(") depth++;
        else if (s[j] === ")" && --depth === 0) break;
      }
      if (j < s.length) {
        const tag = s[i] === "^" ? "sup" : "sub";
        out += `<${tag}>${scripts(s.slice(i + 2, j))}</${tag}>`;
        i = j;
        continue;
      }
    }
    out += s[i];
  }
  return out;
}

/** One line of text -> HTML. Problems (an unknown tag) are added to `problems`. */
export function inline(text, problems = []) {
  const kept = [];
  const keep = (html) => `\u0000${kept.push(html) - 1}\u0000`;
  let s = text.replace(/`([^`]+)`/g, (_, code) => keep(`<code>${escapeHtml(code)}</code>`));
  s = s.replace(/\{\{([^}]+)\}\}/g, (all, body) => {
    const tag = parseTag(body);
    const make = INLINE_TAGS[tag.name];
    const value = make ? make(tag) : null;
    if (value === null) {
      problems.push(`unknown or wrong tag ${all}`);
      return keep(`<span class="bad-tag">${escapeHtml(all)}</span>`);
    }
    return keep(escapeHtml(value));
  });
  s = escapeHtml(s)
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '<a href="$2">$1</a>')
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*\s][^*]*)\*/g, "<em>$1</em>");
  return scripts(s).replace(/\u0000(\d+)\u0000/g, (_, n) => kept[Number(n)]);
}

// --- figures ----------------------------------------------------------------------------------

/** What's wrong with a figure tag (an empty list when it's fine). */
export function checkFigure({ name, args, opts }) {
  const bad = (why) => [`{{${name} ${args.join(" ")}}}: ${why}`];
  if (name === "keys") {
    if (!args.length) return bad("no keys");
    const wrong = [...args, opts.from, opts.to].filter((n) => n !== undefined && notePitch(n) === null);
    if (wrong.length) return bad(`not a note: ${wrong.join(", ")}`);
    if (opts.labels && opts.labels.split(",").length !== args.length) return bad("one label per key");
    return [];
  }
  if (name === "chord") {
    const c = chordKeys(args[0] || "");
    if (!c) return bad("not a chord pianoviz knows");
    const named = detectChord(c.pitches, c.flats);
    const want = args[0].replace(/♭/g, "b").replace(/♯/g, "#");
    return named === want ? [] : bad(`its keys make ${named}`);
  }
  if (name === "staff") {
    if (!["treble", "bass"].includes(args[0])) return bad("start with the clef: treble or bass");
    const wrong = args.slice(1).filter((n) => notePitch(n) === null);
    return wrong.length || args.length < 2 ? bad(`not notes: ${wrong.join(", ") || "none given"}`) : [];
  }
  if (name === "lesson") return LESSONS.some((l) => l.id === args[0]) ? [] : bad("no such lesson");
  const whole = (x, lo, hi) => x === undefined || (Number.isInteger(Number(x)) && Number(x) >= lo && Number(x) <= hi);
  if (name === "wave") {
    if (!args.length || args.length > 3) return bad("one to three notes or frequencies");
    const wrong = args.filter((a) => hzOf(a) === null);
    if (wrong.length) return bad(`not a note or a frequency: ${wrong.join(", ")}`);
    if (opts.ms !== undefined && !(Number(opts.ms) > 0 && Number(opts.ms) <= 5000)) return bad("ms= between 0 and 5000");
    return whole(opts.harmonics, 1, 16) ? [] : bad("harmonics= from 1 to 16");
  }
  if (name === "overtones") {
    if (notePitch(args[0] ?? "") === null) return bad("start with a note");
    return whole(args[1], 1, 16) ? [] : bad("1 to 16 harmonics");
  }
  if (name === "chords") {
    if (!args.length) return bad("no chords");
    return args.flatMap((a) => checkFigure({ name: "chord", args: [a], opts: {} }));
  }
  if (name === "voicings") {
    const groups = args.map((g) => g.split("."));
    if (!groups.length || groups.some((g) => !g.length)) return bad("chords as notes joined by dots: C4.E4.G4");
    const wrong = groups.flat().filter((n) => notePitch(n) === null);
    if (wrong.length) return bad(`not a note: ${wrong.join(", ")}`);
    return opts.labels && opts.labels.split(",").length !== groups.length ? bad("one label per chord") : [];
  }
  if (name === "loop") {
    const mode = args[0] === "i" ? "minor" : "major";
    if (args.length < 2 || !["I", "i"].includes(args[0])) return bad("numerals starting on I or i, as the app names loops");
    const wrong = args.filter((n) => !parseNumeral(n, mode));
    return wrong.length ? bad(`not a numeral: ${wrong.join(", ")}`) : [];
  }
  if (name === "scale") return scaleOf(args[0], args[1]) ? [] : bad(`a tonic and one of: ${Object.keys(SCALES).join(", ")}`);
  if (name === "circle") return args.length ? bad("takes nothing") : [];
  if (name === "songs") return ["minor", "major", "keys", "tempo"].includes(args[0]) ? [] : bad("minor, major, keys or tempo");
  if (name === "chord-sheet") return parseTonic(args[0]) ? [] : bad("a root, like C or F#");
  if (name === "key-table") return ["major", "minor"].includes(args[0]) ? [] : bad("major or minor");
  if (name === "music" || name === "rhythm") {
    const bars = parseMusic(args, name === "rhythm" ? 71 : null);
    if (!bars || !bars.length) return bad(name === "rhythm" ? "lengths like q e. ht, bars split by /" : "notes like C4:q, chords C4+E4:h, rests r:e, bars split by /");
    const time = opts.time || "4/4";
    if (!/^\d+\/(2|4|8|16)$/.test(time)) return bad("time= like 3/4 or 6/8");
    const want = barBeats(time);
    const wrong = bars.map((bar, i) => [i + 1, bar.reduce((s, n) => s + n.beats, 0)]).find(([, total]) => Math.abs(total - want) > 1e-6);
    if (wrong) return bad(`bar ${wrong[0]} lasts ${formatNumber(wrong[1], 3)} beats, not the ${want} of ${time}`);
    if (opts.bpm !== undefined && !(Number(opts.bpm) >= 20 && Number(opts.bpm) <= 300)) return bad("bpm= from 20 to 300");
    return opts.clef && !["treble", "bass"].includes(opts.clef) ? bad("clef= treble or bass") : [];
  }
  if (name === "frequencies") {
    const [from, to] = [notePitch(args[0] ?? ""), notePitch(args[1] ?? "")];
    return args.length === 2 && from !== null && to !== null && from <= to ? [] : bad("give the lowest and highest key");
  }
  return bad("unknown figure");
}

/** Everything wrong in a chapter's text: unknown tags, figures that don't add up. */
export function checkChapter(text) {
  const problems = [];
  const walk = (blocks) => {
    for (const b of blocks) {
      if (b.type === "figure") problems.push(...checkFigure(b.tag));
      else if (b.type === "box") {
        inline(b.title, problems);
        walk(b.blocks);
      } else if (b.type === "p" || b.type === "heading") inline(b.text, problems);
      else if (b.type === "ul" || b.type === "ol") b.items.forEach((t) => inline(t, problems));
      else if (b.type === "table") [b.head || [], ...b.rows].flat().forEach((t) => inline(t, problems));
    }
  };
  walk(parseMarkdown(text));
  return problems;
}

/** The keys a {{keys}} figure shows: whole octaves around its notes unless from= / to= say otherwise. */
export function keysRange(pitches, opts = {}) {
  const lo = Math.min(...pitches);
  const hi = Math.max(...pitches);
  return { from: opts.from ? notePitch(opts.from) : lo - (lo % 12), to: opts.to ? notePitch(opts.to) : hi + 11 - (hi % 12) };
}

const hearButton = (groups) => el("button", { onclick: () => playGroups(groups) }, "▶ Hear it");

const WAVE_COLOURS = ["#56c4f8", "#fbbf24", "#a78bfa"];
const SVG = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

/** Rows of waves: each note's, then all of them together. */
function waveSvg(rows, seconds) {
  const W = 640;
  const ROW = 66;
  const height = rows.length * ROW + 16;
  const out = svg("svg", { viewBox: `0 0 ${W} ${height}`, class: "wave-svg", role: "img",
    "aria-label": `Waves: ${rows.map((r) => r.label).join("; ")}` });
  rows.forEach((row, i) => {
    const mid = i * ROW + 40;
    const { min, max } = waveBand(row.wave, seconds, W);
    const top = max.map((v, x) => `${x},${(mid - v * 22).toFixed(1)}`);
    const bottom = min.map((v, x) => `${x},${(mid - v * 22).toFixed(1)}`).reverse();
    out.append(
      svg("line", { x1: 0, x2: W, y1: mid, y2: mid, stroke: "#262a38" }),
      svg("polygon", { points: [...top, ...bottom].join(" "), fill: row.colour, stroke: row.colour, "stroke-width": 1.2, "stroke-linejoin": "round" }),
      svg("text", { x: 0, y: i * ROW + 12, fill: row.colour, "font-size": 12 }, row.label));
  });
  const ms = seconds * 1000;
  out.append(svg("text", { x: 0, y: height - 2, fill: "#868ca0", "font-size": 11 }, "0"),
    svg("text", { x: W, y: height - 2, fill: "#868ca0", "font-size": 11, "text-anchor": "end" }, `${formatNumber(ms, ms < 10 ? 1 : 0)} ms`));
  return out;
}

const playButton = (label, play) => el("button", { onclick: play }, label);

/** A staff with notes of given lengths, and a button that plays them in time. */
function musicFigure(bars, opts) {
  const time = opts.time || "4/4";
  const bpm = Number(opts.bpm) || 90;
  const spec = { clef: opts.clef || "treble", flats: Boolean(opts.flats), time: time.split("/").map(Number),
    bars: bars.map((bar) => bar.map((n) => [n.pitches.length === 0 ? null : n.pitches.length === 1 ? n.pitches[0] : n.pitches, n.type])) };
  const notes = musicTimes(bars, bpm, Boolean(opts.swing));
  // bpm= counts quarter notes; the label counts the beat you feel: three eighths in 6/8 and 12/8, a half note in 2/2
  const [count, unit] = spec.time;
  const felt = unit === 8 && count % 3 === 0 && count > 3 ? (bpm * 2) / 3 : unit === 2 ? bpm / 2 : bpm;
  return [el("div", { class: "figure music-figure" }, staffFigure(spec),
    el("div", { class: "row" }, el("button", { onclick: () => playNotes(notes) }, "▶ Hear it"),
      el("span", { class: "dim" }, `${time} · ${Math.round(felt)} beats a minute${opts.swing ? " · swung" : ""}`))),
  opts.caption ? el("p", { class: "figure-caption" }, opts.caption) : null];
}

let library = null; // the songs, fetched once for every "In your songs" box on the page
const librarySongs = () => (library ??= fetch("/api/songs").then((r) => r.json()).then((d) => d.songs));

let loops = null; // every loop your songs repeat, with when it first comes round in each
const loopSongs = () => (loops ??= fetch("/api/progressions?min=1").then((r) => r.json()).then((d) => d.progressions));

/** A link to a song's player, opening at `at` seconds when given (where a loop first comes round). */
const songLink = (s) => (s.player
  ? el("a", { href: `${s.player}?app=1${s.at ? `&t=${Math.floor(s.at)}` : ""}`, title: s.set || "" }, s.title)
  : el("span", {}, s.title));

/** "Bbm7b5" -> "B♭m7♭5", "C#dim7" -> "C♯dim7": a chord symbol for print. */
export const prettyChord = (symbol) => pretty(symbol).replace(/b(\d)/g, "♭$1").replace(/#(\d)/g, "♯$1").replace(/\/([A-G])b/, "/$1♭").replace(/\/([A-G])#/, "/$1♯");

function songsBox(kind, songs) {
  if (kind === "tempo") {
    const groups = tempoGroups(songs);
    if (!groups.length) return [el("p", { class: "dim" }, "No song has a tempo yet: process a few and come back.")];
    const timed = groups.flatMap((g) => g.songs);
    const median = timed[Math.floor(timed.length / 2)].tempo;
    const meters = [3, 4].map((m) => [m, songs.filter((s) => s.meter === m).length]).filter(([, n]) => n);
    return [el("p", {}, `${timed.length} songs with a tempo, from ${Math.round(timed[0].tempo)} to ${Math.round(timed[timed.length - 1].tempo)}`
      + ` beats a minute; half are slower than ${Math.round(median)}.`
      + (meters.length ? ` ${meters.map(([m, n]) => `${n} in ${m} beats a bar`).join(", ")}.` : "")),
    el("div", { class: "table-wrap" }, el("table", { class: "book-table" },
      el("thead", {}, el("tr", {}, ...["Tempo", "Songs", "For example"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...groups.map((g) => el("tr", {}, el("td", {}, g.word), el("td", {}, String(g.songs.length)),
        el("td", {}, ...g.songs.slice(0, 3).flatMap((s, i) => [i ? " · " : "", songLink(s), ` (${Math.round(s.tempo)})`])))))))];
  }
  const keyed = songs.filter((s) => s.key);
  if (!keyed.length) return [el("p", { class: "dim" }, "No song has a key yet: process a few and come back.")];
  const minor = keyed.filter((s) => s.key.endsWith(" minor")).length;
  if (kind === "keys") {
    return [el("p", {}, `${keyed.length} songs with a key: ${keyed.length - minor} in major, ${minor} in minor.`),
      el("div", { class: "table-wrap" }, el("table", { class: "book-table" },
        el("thead", {}, el("tr", {}, ...["Key", "Songs", "For example"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...songsByKey(keyed).map((g) => el("tr", {}, el("td", {}, g.key), el("td", {}, String(g.songs.length)),
          el("td", {}, songLink(g.songs[0])))))))];
  }
  const groups = songsByKey(keyed, kind);
  const count = groups.reduce((n, g) => n + g.songs.length, 0);
  return [el("p", {}, `${count} of your ${keyed.length} songs are in ${kind}.`),
    el("ul", { class: "song-keys" }, ...groups.map((g) => el("li", {}, el("strong", {}, g.key), ` (${g.songs.length}): `,
      ...g.songs.flatMap((s, i) => [i ? " · " : "", songLink(s)]))))];
}

const FIGURES = {
  keys({ args, opts }) {
    const pitches = args.map(notePitch);
    const labels = opts.labels ? opts.labels.split(",").map((s) => s.trim()) : args.map((n) => pretty(n.replace(/-?\d$/, "")));
    const marks = Object.fromEntries(pitches.map((p, i) => [p, labels[i]]));
    const { from, to } = keysRange(pitches, opts);
    // together, or one by one in the order written (B3 C4: the leading tone rising to the tonic)
    const groups = opts.together ? [{ pitches: [...pitches].sort((a, b) => a - b), pedal: false }]
      : pitches.map((p) => ({ pitches: [p], pedal: false }));
    const caption = opts.caption || longLabels({ marks });
    return [el("div", { class: "figure" }, keyboardSvg(from, to, { marks }), hearButton(groups)),
      caption ? el("p", { class: "figure-caption" }, caption) : null];
  },
  chord({ args }) {
    const c = chordKeys(args[0]);
    const marks = Object.fromEntries(c.pitches.map((p, i) => [p, c.names[i]]));
    const { from, to } = keysRange(c.pitches);
    return [el("div", { class: "figure" }, keyboardSvg(from, to, { marks }), hearButton([{ pitches: c.pitches, pedal: false }])),
      el("p", { class: "figure-caption" }, `${pretty(args[0])}: ${c.names.join(" ")}`)];
  },
  staff({ args, opts }) {
    return [staffFigure({ clef: args[0], notes: args.slice(1).map(notePitch), chord: Boolean(opts.chord),
      labels: opts.labels ? opts.labels.split(",").map((s) => s.trim()) : [] })];
  },
  // sine waves you can see and hear: {{wave A4 E5 | ms=20 | harmonics=6}} (notes or frequencies in Hz)
  wave({ args, opts }) {
    const seconds = (Number(opts.ms) || 10) / 1000;
    const count = Number(opts.harmonics) || 1;
    const notes = args.map((a, i) => {
      const hz = hzOf(a);
      const partials = notePartials(hz, count);
      const name = notePitch(a) !== null ? `${pretty(a)} · ` : "";
      return { hz, partials, label: `${name}${formatNumber(hz, 2)} Hz${count > 1 ? ` with ${count - 1} overtones` : ""}`,
        colour: WAVE_COLOURS[i], wave: waveOf(partials) };
    });
    const all = notes.flatMap((n) => n.partials);
    const together = { label: "Together", colour: "#eceef4", wave: waveOf(all) };
    const cycles = Math.max(...notes.map((n) => n.hz)) * seconds;
    // each note on its own row while its swings can be seen; past that (or with | sum) only the sum, whose
    // outline shows the beats
    const rows = notes.length === 1 ? notes : cycles <= 60 && !opts.sum ? [...notes, together] : [together];
    const each = () => notes.forEach((n, i) => playSines(n.partials, { at: i * 1.3, seconds: 1.1 }));
    return [el("div", { class: "figure wave-figure" }, waveSvg(rows, seconds),
      el("div", { class: "row" },
        notes.length > 1 ? playButton("▶ One by one", each) : null,
        playButton(notes.length > 1 ? "▶ Together" : "▶ Hear it", () => playSines(all, { seconds: notes.length > 1 ? 3 : 1.5 })))),
    opts.caption ? el("p", { class: "figure-caption" }, opts.caption) : null];
  },
  // a key's harmonic series on the keyboard, with how far each overtone lies from the nearest key
  overtones({ args }) {
    const base = notePitch(args[0]);
    const rows = harmonics(base, Number(args[1]) || 8);
    const marks = Object.fromEntries(rows.map((r) => [r.key, String(r.n)]));
    const top = rows[rows.length - 1].key;
    const series = () => rows.forEach((r, i) => playSines([{ hz: r.hz, level: 1 }], { at: i * 0.55, seconds: 0.5 }));
    const together = () => playSines(rows.map((r) => ({ hz: r.hz, level: 1 / r.n })), { seconds: 2.5 });
    const onKeys = () => playGroups(rows.map((r) => ({ pitches: [r.key], pedal: false })));
    const offText = (r) => (Math.abs(r.off) < 0.005 ? "on the key" : `${formatNumber(r.off, 1, true)} cents`);
    return [el("div", { class: "figure" }, keyboardSvg(base - (base % 12), top + 11 - (top % 12), { marks })),
      el("div", { class: "row" }, playButton("▶ One by one", series), playButton("▶ All together", together),
        playButton("▶ The nearest keys", onKeys)),
      el("div", { class: "table-wrap" }, el("table", { class: "book-table" },
        el("thead", {}, el("tr", {}, ...["Harmonic", "Frequency", "Nearest key", "Off the key"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map((r) => el("tr", {}, el("td", {}, `${r.n}${r.n === 1 ? " (the note)" : ""}`),
          el("td", {}, `${formatNumber(r.hz, 1)} Hz`), el("td", {}, keyName(r.key)), el("td", {}, offText(r)))))))];
  },
  // every key between two, with its MIDI number and frequency
  frequencies({ args }) {
    const [from, to] = args.map(notePitch);
    const keys = Array.from({ length: to - from + 1 }, (_, i) => from + i);
    return [el("div", { class: "table-wrap" }, el("table", { class: "book-table" },
      el("thead", {}, el("tr", {}, ...["Key", "MIDI", "Frequency (Hz)"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...keys.map((p) => el("tr", {}, el("td", {}, keyName(p)), el("td", {}, String(p)),
        el("td", {}, formatNumber(keyHz(p), 2)))))))];
  },
  // notes with lengths on a staff, played in time: {{music C4:q D4:q E4:h / C4+E4+G4:w | clef=treble | time=4/4 | bpm=90}}
  music({ args, opts }) {
    return musicFigure(parseMusic(args), opts);
  },
  // a rhythm alone, on the middle line: {{rhythm q q e e q | swing}}
  rhythm({ args, opts }) {
    return musicFigure(parseMusic(args, 71), opts);
  },
  // the chord-symbol cheat sheet on one root, every note spelled: {{chord-sheet C}}
  "chord-sheet"({ args }) {
    const rows = chordSheet(args[0]);
    return [el("div", { class: "table-wrap" }, el("table", { class: "book-table" },
      el("thead", {}, el("tr", {}, ...["Symbol", "Name", "Notes", "Formula"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((r) => el("tr", {}, el("td", {}, el("strong", {}, r.symbol)), el("td", {}, r.name),
        el("td", {}, r.notes.join(" ")), el("td", {}, r.formula.join(" ")))))))];
  },
  // every major or minor key: signature, scale and main chords: {{key-table major}}
  "key-table"({ args }) {
    const minor = args[0] === "minor";
    const rows = keyTable(args[0]);
    const head = minor ? ["Key", "Relative major", "Signature", "Natural minor", "Raised 7th", "i iv V"]
      : ["Key", "Signature", "Scale", "I IV V"];
    const sig = (r) => (r.signature.length ? `${r.signature.length}: ${r.signature.join(" ")}` : "none");
    return [el("div", { class: "table-wrap" }, el("table", { class: "book-table" },
      el("thead", {}, el("tr", {}, ...head.map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((r) => el("tr", {}, ...(minor
        ? [el("strong", {}, r.key), r.relative, sig(r), r.scale.join(" "), r.leading, r.chords.join(" ")]
        : [el("strong", {}, r.key), sig(r), r.scale.join(" "), r.chords.join(" ")]).map((c) => el("td", {}, c)))))))];
  },
  // chords one after another, each spelled: {{chords Dm7 G7 Cmaj7}}
  chords({ args }) {
    const all = args.map(chordKeys);
    const play = () => playGroups(all.map((c) => ({ pitches: c.pitches, pedal: false })));
    return [el("div", { class: "box chords-box" },
      el("div", { class: "chord-steps" }, ...args.map((a, i) => el("span", { class: "chord-step" },
        el("strong", {}, prettyChord(a)), el("span", { class: "dim" }, all[i].names.join(" "))))),
      el("button", { onclick: play }, "▶ Hear it"))];
  },
  // chords played with exactly these keys, one keyboard each: {{voicings C4.E4.G4 C4.F4.A4 | labels=C,F/C}}
  voicings({ args, opts }) {
    const groups = args.map((g) => g.split(".").map(notePitch));
    const labels = opts.labels ? opts.labels.split(",").map((s) => s.trim()) : [];
    const { from, to } = keysRange(groups.flat());
    return [el("div", { class: "figure voicings" },
      ...groups.map((g, i) => el("div", { class: "voicing" },
        keyboardSvg(from, to, { marks: Object.fromEntries(g.map((p) => [p, ""])) }),
        el("span", { class: "dim" }, labels[i] ? prettyChord(labels[i]) : ""))),
      el("button", { onclick: () => playGroups(groups.map((g) => ({ pitches: g, pedal: false }))) }, "▶ Hear it")),
    opts.caption ? el("p", { class: "figure-caption" }, opts.caption) : null];
  },
  // a chord loop by Roman numerals, starting on I or i as the app names loops: {{loop I V vi IV}}. Its chords in C
  // major (or A minor), to hear, and your songs that play it, each opening the player where the loop comes round.
  loop({ args }) {
    const mode = args[0] === "i" ? "minor" : "major";
    const tonic = mode === "minor" ? 9 : 0;
    const chords = args.map((n) => parseNumeral(n, mode));
    const names = loopChords(args, { tonic, mode, flats: false });
    const hear = () => playGroups(chords.map((c) => ({ pitches: voicing((tonic + c.interval) % 12, c.quality), pedal: false })));
    const known = KNOWN_LOOPS[args.join(" ")];
    const songs = el("p", { class: "dim" }, "Looking through your songs…");
    loopSongs().then((all) => {
      const item = all.find((p) => p.mode === mode && p.loop.join(" ") === args.join(" "));
      songs.classList.toggle("dim", !item);
      songs.replaceChildren(...(item ? [`In your songs (${item.songs.length}): `, ...item.songs.flatMap((s, i) => [i ? " · " : "", songLink(s)])]
        : ["None of your songs repeats this loop."]));
    }).catch(() => (songs.textContent = "Your songs couldn't be read."));
    return [el("div", { class: "box loop-box" },
      el("div", { class: "row" }, el("strong", {}, args.join(" – ")), known ? el("span", { class: "dim" }, known) : null),
      el("div", { class: "row" }, el("span", {}, `In ${mode === "minor" ? "A minor" : "C major"}: ${names.join(" – ")}`),
        el("button", { onclick: hear }, "▶ Hear it")),
      songs)];
  },
  // a scale spelled by letter: {{scale F# harmonic-minor}}; | numbers labels the keys with degrees (1 2 ♭3 …)
  scale({ args, opts }) {
    const s = scaleOf(args[0], args[1]);
    const marks = Object.fromEntries(s.pitches.map((p, i) => [p, (opts.numbers ? s.degrees : s.names)[i]]));
    const { from, to } = keysRange(s.pitches);
    return [el("div", { class: "figure" }, keyboardSvg(from, to, { marks }), hearButton(s.pitches.map((p) => ({ pitches: [p], pedal: false })))),
      el("p", { class: "figure-caption" }, `${s.title}: ${s.names.join(" ")} · steps ${s.steps.join(" ")} · ${s.degrees.join(" ")}`)];
  },
  // the circle of fifths: click a major key (outside) or a minor key (inside) to see its scale and hear its chord
  circle() {
    const size = 380;
    const mid = size / 2;
    const polar = (r, deg) => [mid + r * Math.sin((deg * Math.PI) / 180), mid - r * Math.cos((deg * Math.PI) / 180)];
    const wedge = (r1, r2, a1, a2) => {
      const [[x1, y1], [x2, y2], [x3, y3], [x4, y4]] = [polar(r2, a1), polar(r2, a2), polar(r1, a2), polar(r1, a1)];
      return `M${x1},${y1} A${r2},${r2} 0 0 1 ${x2},${y2} L${x3},${y3} A${r1},${r1} 0 0 0 ${x4},${y4} Z`;
    };
    const out = svg("svg", { viewBox: `0 0 ${size} ${size}`, class: "circle-svg", role: "img", "aria-label": "The circle of fifths" });
    const info = el("p", { class: "circle-info dim" }, "Click a major key (outside) or a minor key (inside).");
    const paths = [];
    const select = (i, minor) => {
      const k = CIRCLE[i];
      paths.forEach((p) => {
        const j = Number(p.dataset.i);
        p.classList.toggle("on", j === i && p.classList.contains("minor") === minor);
        p.classList.toggle("near", (j === (i + 1) % 12 || j === (i + 11) % 12) && p.classList.contains("minor") === minor);
      });
      const s = scaleOf(minor ? k.minor : k.major, minor ? "natural-minor" : "major");
      const sig = k.sharps ? `${k.sharps} sharp${k.sharps > 1 ? "s" : ""} (${k.signature.join(" ")})`
        : k.flats ? `${k.flats} flat${k.flats > 1 ? "s" : ""} (${k.signature.join(" ")})` : "no sharps or flats";
      const other = minor ? `${pretty(k.major)} major` : `${k.minor} minor`;
      const near = [(i + 11) % 12, (i + 1) % 12].map((j) => (minor ? `${CIRCLE[j].minor} minor` : `${pretty(CIRCLE[j].major)} major`));
      info.classList.remove("dim");
      info.textContent = `${s.title}: ${s.names.slice(0, -1).join(" ")}. Signature: ${sig}${k.also ? `, or 6 flats as ${minor ? "E♭ minor" : "G♭ major"}` : ""}. `
        + `Relative ${minor ? "major" : "minor"}: ${other}. Neighbours, one note different: ${near.join(" and ")}.`;
      playGroups([{ pitches: chordKeys(minor ? `${k.minor}m` : k.major).pitches, pedal: false }]);
    };
    CIRCLE.forEach((k, i) => {
      const a = i * 30;
      for (const [r1, r2, minor] of [[112, 184, false], [60, 112, true]]) {
        const p = svg("path", { d: wedge(r1, r2, a - 15, a + 15), class: `wedge${minor ? " minor" : ""}`, "data-i": i });
        p.addEventListener("click", () => select(i, minor));
        paths.push(p);
        out.append(p);
      }
      const label = (r, text, size, extra = {}) => {
        const [x, y] = polar(r, a);
        out.append(svg("text", { x, y: y + size / 3, "text-anchor": "middle", "font-size": size, class: "circle-text", ...extra }, text));
      };
      label(160, k.also ? `${pretty(k.major)}/${pretty(k.also)}` : pretty(k.major), k.also ? 12 : 16, { "font-weight": 700 });
      label(130, k.sharps ? `${k.sharps}♯` : k.flats ? `${k.flats}♭` : "", 10, { class: "circle-text dim-text" });
      label(88, `${k.minor}m`, k.minor.length > 1 ? 11 : 13);
    });
    out.append(svg("text", { x: mid, y: mid + 4, "text-anchor": "middle", "font-size": 11, class: "circle-text dim-text" }, "fifths up ↻"));
    return [el("div", { class: "figure circle-figure" }, out, info)];
  },
  // "In your songs": the library's songs in minor, in major, or a count by key, with links to their players
  songs({ args }) {
    const box = el("div", { class: "box songs-box" }, el("strong", { class: "box-title" }, "In your songs"),
      el("p", { class: "dim" }, "Looking through your songs…"));
    librarySongs().then((songs) => box.replaceChildren(el("strong", { class: "box-title" }, "In your songs"), ...songsBox(args[0], songs)))
      .catch(() => box.append(el("p", { class: "dim" }, "Your songs couldn't be read.")));
    return [box];
  },
  lesson({ args }) {
    const index = LESSONS.findIndex((l) => l.id === args[0]);
    const lesson = LESSONS[index];
    return [el("a", { class: "lesson-card", href: `/app/learn.html#${lesson.id}` },
      el("span", { class: "dim" }, "Practise it on your piano"),
      el("strong", {}, `Lesson ${index + 1}. ${lesson.title}`),
      el("span", { class: "dim" }, `${lesson.exercises.length} exercise${lesson.exercises.length === 1 ? "" : "s"} →`))];
  },
};

// --- the page ---------------------------------------------------------------------------------

function htmlEl(tag, props, html) {
  const node = el(tag, props);
  node.innerHTML = html;
  return node;
}

function renderBlocks(blocks) {
  return blocks.flatMap((b) => {
    if (b.type === "heading") return [htmlEl(`h${Math.max(2, b.level)}`, { id: `s-${b.id}` }, inline(b.text))];
    if (b.type === "p") return [htmlEl("p", {}, inline(b.text))];
    if (b.type === "ul" || b.type === "ol") return [el(b.type, {}, ...b.items.map((t) => htmlEl("li", {}, inline(t))))];
    if (b.type === "table") {
      return [el("div", { class: "table-wrap" }, el("table", { class: "book-table" },
        b.head ? el("thead", {}, el("tr", {}, ...b.head.map((c) => htmlEl("th", {}, inline(c))))) : null,
        el("tbody", {}, ...b.rows.map((r) => el("tr", {}, ...r.map((c) => htmlEl("td", {}, inline(c))))))))];
    }
    if (b.type === "box" && b.kind === "math") {
      const box = el("details", { class: "box math", open: true },
        htmlEl("summary", {}, inline(b.title || "The math")), ...renderBlocks(b.blocks));
      return [box];
    }
    if (b.type === "box") {
      return [el("div", { class: `box ${b.kind}` }, b.title ? htmlEl("strong", { class: "box-title" }, inline(b.title)) : null,
        ...renderBlocks(b.blocks))];
    }
    if (b.type === "figure") {
      const problems = checkFigure(b.tag);
      return problems.length ? [el("p", { class: "bad-tag" }, problems.join("; "))] : FIGURES[b.tag.name](b.tag).filter(Boolean);
    }
    return [];
  });
}

function start() {
  const $ = (id) => document.getElementById(id);
  const texts = new Map(); // file -> its text, once fetched
  let current = null;

  function remember(id) {
    try {
      if (id === undefined) return localStorage.getItem("pianoviz.book");
      localStorage.setItem("pianoviz.book", id);
    } catch {
      return null;
    }
  }

  function renderContents() {
    $("contents").replaceChildren(...PARTS.flatMap((part, p) => [
      el("div", { class: "part-title dim" }, part),
      ...CHAPTERS.filter((c) => c.part === p).map((c) => el("a", {
        class: `lesson-link chapter-link${c === current ? " on" : ""}`, href: `#${c.id}`, "data-chapter": c.id,
      }, el("span", { class: "dim" }, `${c.number}.`), el("span", { class: "lesson-title" }, c.title),
      el("span", { class: "dim outline-mark", title: "Only its outline so far" }, c.outline ? "outline" : ""))),
    ]));
  }

  async function openChapter(id) {
    const chapter = CHAPTERS.find((c) => c.id === id) || CHAPTERS[0];
    current = chapter;
    remember(chapter.id);
    if (location.hash !== `#${chapter.id}`) history.replaceState(null, "", `#${chapter.id}`);
    renderContents();
    if (!texts.has(chapter.file)) {
      $("chapter").replaceChildren(el("h1", {}, chapter.title), el("p", { class: "dim" }, "Opening…"));
      try {
        const r = await fetch(`/app/book/${chapter.file}`);
        texts.set(chapter.file, r.ok ? await r.text() : null);
      } catch {
        texts.set(chapter.file, null);
      }
      if (current !== chapter) return; // another chapter was chosen meanwhile
    }
    const text = texts.get(chapter.file);
    const blocks = text === null ? [] : parseMarkdown(text);
    const sections = blocks.filter((b) => b.type === "heading" && b.level === 2);
    const index = CHAPTERS.indexOf(chapter);
    const [before, after] = [CHAPTERS[index - 1], CHAPTERS[index + 1]];
    const step = (c, label) => (c ? el("a", { class: "button", href: `#${c.id}` }, label) : el("span"));
    $("chapter").replaceChildren(...[
      el("p", { class: "dim chapter-place" }, `${PARTS[chapter.part]} · ${chapterLabel(chapter)}`),
      el("h1", {}, chapter.title),
      chapter.outline ? el("div", { class: "box outline" }, el("strong", { class: "box-title" }, "Outline"),
        el("p", {}, "This chapter isn't written yet. Below are its planned sections and what each will cover.")) : null,
      sections.length > 2 ? el("nav", { class: "on-this-page", "aria-label": "On this page" }, el("span", { class: "dim" }, "On this page:"),
        ...sections.map((s) => htmlEl("button", { onclick: () => $(`s-${s.id}`)?.scrollIntoView({ behavior: "smooth" }) }, inline(s.text)))) : null,
      ...(text === null ? [el("p", { class: "dim" }, "This chapter's file couldn't be read.")] : renderBlocks(blocks)),
      el("div", { class: "row chapter-steps" }, step(before, `← ${before?.title}`), step(after, `${after?.title} →`)),
    ].filter(Boolean));
    window.scrollTo(0, 0);
  }

  window.addEventListener("hashchange", () => openChapter(location.hash.slice(1)));

  // sound: the piano when it's connected, else the laptop
  const showSound = (name) => {
    $("sound-status").textContent = name ? `Sound: ${name}` : "Sound: laptop";
    $("sound-status").classList.toggle("connected", Boolean(name));
    $("piano-connect").hidden = Boolean(name) || typeof navigator.requestMIDIAccess !== "function";
  };
  const connect = () => connectOutput(showSound).then(showSound).catch(() => showSound(null));
  showSound(null);
  $("piano-connect").addEventListener("click", connect);
  navigator.permissions?.query({ name: "midi" }).then((p) => p.state === "granted" && connect()).catch(() => {});

  openChapter(location.hash.slice(1) || remember() || CHAPTERS[0].id);
}

if (typeof document !== "undefined" && document.getElementById("chapter")) start();
