// Playing a song in another key, and showing only part of it: pure helpers for the player.
// (The recording itself can't be shifted in the browser; the player plays the notes instead.)

import { FLAT_NAMES, SHARP_NAMES, keyUsesFlats } from "./theory.js";

const MAJOR_KEYS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const MINOR_KEYS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B"];
const PITCH_CLASS = { C: 0, "C#": 1, Db: 1, D: 2, "D#": 3, Eb: 3, E: 4, F: 5, "F#": 6, Gb: 6, G: 7, "G#": 8, Ab: 8, A: 9, "A#": 10, Bb: 10, B: 11 };
const CHORD_LABEL = /^([A-G][#b]?)(.*?)(?:\/([A-G][#b]?))?$/;
const mod12 = (x) => ((x % 12) + 12) % 12;

export const MAX_SHIFT = 6; // semitones either way: up to a tritone
// and whole octaves (12 semitones): the same key, higher or lower. Beyond a tritone another key is nearer the other way
export const OCTAVE_SHIFTS = [-24, -12, 12, 24];

/** Is n a shift the Key menu offers? */
export const isShift = (n) => Number.isInteger(n) && (Math.abs(n) <= MAX_SHIFT || OCTAVE_SHIFTS.includes(n));

/** "Ab major" shifted by n semitones, spelled the usual way for the new key ("Bb major"). Other text is left alone. */
export function shiftKey(key, n) {
  const m = /^([A-G][#b]?)\s+(major|minor)$/i.exec(key || "");
  if (!m || !n || !(m[1] in PITCH_CLASS)) return key;
  const mode = m[2].toLowerCase();
  return `${(mode === "minor" ? MINOR_KEYS : MAJOR_KEYS)[mod12(PITCH_CLASS[m[1]] + n)]} ${mode}`;
}

/** "Fm7/Eb" shifted by n semitones, with sharps or flats as asked ("N.C." stays). */
export function shiftLabel(label, n, flats = false) {
  const m = CHORD_LABEL.exec(label || "");
  if (!m || !n || !(m[1] in PITCH_CLASS)) return label;
  const names = flats ? FLAT_NAMES : SHARP_NAMES;
  const bass = m[3] && m[3] in PITCH_CLASS ? `/${names[mod12(PITCH_CLASS[m[3]] + n)]}` : m[3] ? `/${m[3]}` : "";
  return `${names[mod12(PITCH_CLASS[m[1]] + n)]}${m[2]}${bass}`;
}

/**
 * The score in another key: every note n semitones up (down), the chords and the key named to match.
 * Returns {score, lost}; `lost` counts notes pushed off the keyboard (kept out of the new score).
 */
export function transposeScore(score, n, { lowest = 21, highest = 108 } = {}) {
  if (!n) return { score, lost: 0 };
  const key = shiftKey(score.key, n);
  const flats = keyUsesFlats(key);
  const shifted = (score.notes || []).map((note) => ({ ...note, pitch: note.pitch + n }));
  const notes = shifted.filter((note) => note.pitch >= lowest && note.pitch <= highest);
  const chords = (score.chords || []).map((c) => ({
    ...c,
    label: shiftLabel(c.label, n, flats),
    root: c.root == null ? c.root : mod12(c.root + n),
    bass: c.bass == null ? c.bass : mod12(c.bass + n),
  }));
  return { score: { ...score, notes, chords, key }, lost: shifted.length - notes.length };
}

/** How the shift reads in a menu: "+2", "−3", "Original". */
export function shiftText(n) {
  if (n && n % 12 === 0) return `${Math.abs(n / 12)} octave${Math.abs(n) === 12 ? "" : "s"} ${n > 0 ? "up" : "down"}, same key`;
  return n === 0 ? "Original key" : `${n > 0 ? "+" : "−"}${Math.abs(n)} semitone${Math.abs(n) === 1 ? "" : "s"}`;
}

export const FILTERS = { all: "All notes", melody: "Melody (the top notes)", bass: "Bass (the lowest notes)" };
const TOGETHER = 0.04; // s: notes struck this close count as one moment
const LOOK_BACK = 8; // s: how far back a held note can still cover a new one

/**
 * Part of the song: the top line ("melody": a note stays unless a higher one is struck with it or is still held
 * when it starts) or the lowest line ("bass"). A key lifted is a key lifted: held notes end where the finger does.
 */
export function filterNotes(notes, mode) {
  if (mode !== "melody" && mode !== "bass") return notes;
  const above = mode === "melody" ? (a, b) => a > b : (a, b) => a < b;
  const ended = (m) => m.press ?? m.offset;
  return notes.filter((n, i) => {
    for (let j = i - 1; j >= 0 && notes[j].onset >= n.onset - LOOK_BACK; j--) {
      const m = notes[j];
      if (above(m.pitch, n.pitch) && (n.onset - m.onset <= TOGETHER || ended(m) > n.onset + 0.02)) return false;
    }
    for (let j = i + 1; j < notes.length && notes[j].onset <= n.onset + TOGETHER; j++) {
      if (above(notes[j].pitch, n.pitch)) return false;
    }
    return true;
  });
}
