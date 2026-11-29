// Unit tests for playing a song in another key and showing part of it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { FILTERS, MAX_SHIFT, filterNotes, isShift, shiftKey, shiftLabel, shiftText, transposeScore } from "../../src/pianoviz/web/transpose.js";
import { chordPitches } from "../../src/pianoviz/web/reference.js";

test("a key is renamed the usual way for its new place", () => {
  assert.equal(shiftKey("C major", 2), "D major");
  assert.equal(shiftKey("Ab major", 2), "Bb major");
  assert.equal(shiftKey("G major", -2), "F major");
  assert.equal(shiftKey("D major", 1), "Eb major", "Eb, not D#");
  assert.equal(shiftKey("A minor", 3), "C minor");
  assert.equal(shiftKey("A minor", -1), "G# minor");
  assert.equal(shiftKey("E minor", 6), "Bb minor");
  assert.equal(shiftKey("C major", 0), "C major");
  assert.equal(shiftKey(null, 3), null);
  assert.equal(shiftKey("unknown", 3), "unknown");
});

test("a chord name is shifted root and bass, keeping what comes between", () => {
  assert.equal(shiftLabel("C", 2), "D");
  assert.equal(shiftLabel("Fm7/Eb", 2, true), "Gm7/F");
  assert.equal(shiftLabel("Abadd9/Eb", 2), "A#add9/F");
  assert.equal(shiftLabel("Abadd9/Eb", 1, true), "Aadd9/E");
  assert.equal(shiftLabel("Bm7b5", 1), "Cm7b5");
  assert.equal(shiftLabel("C#sus2", 11, true), "Csus2");
  assert.equal(shiftLabel("N.C.", 5), "N.C.");
  assert.equal(shiftLabel("C", 0), "C");
});

const SCORE = {
  key: "Ab major",
  notes: [
    { pitch: 21, onset: 0, offset: 1, velocity: 70, hand: "L" },
    { pitch: 60, onset: 0, offset: 1, velocity: 70, hand: "R", press: 0.5 },
    { pitch: 107, onset: 1, offset: 2, velocity: 70, hand: "R" },
  ],
  chords: [
    { start: 0, end: 1, label: "Ab", root: 8, quality: "maj", bass: 8 },
    { start: 1, end: 2, label: "Fm7/Eb", root: 5, quality: "m7", bass: 3 },
    { start: 2, end: 3, label: "N.C.", root: null, quality: null, bass: null },
  ],
};

test("transposing moves the notes, the chords and the key together, and says what fell off the keyboard", () => {
  const { score, lost } = transposeScore(SCORE, 2);
  assert.deepEqual(score.notes.map((n) => n.pitch), [23, 62], "the top note goes off the end");
  assert.equal(lost, 1);
  assert.equal(score.key, "Bb major");
  assert.deepEqual(score.chords.map((c) => c.label), ["Bb", "Gm7/F", "N.C."]);
  assert.deepEqual([score.chords[0].root, score.chords[0].bass, score.chords[1].root, score.chords[1].bass], [10, 10, 7, 5]);
  assert.equal(score.chords[2].root, null);
  assert.equal(score.notes[1].press, 0.5, "everything else about a note stays");
  assert.equal(SCORE.notes[1].pitch, 60, "the original is untouched");
  assert.equal(transposeScore(SCORE, 0).score, SCORE);
  const down = transposeScore(SCORE, -1);
  assert.equal(down.lost, 1, "the lowest note falls off the bottom");
  assert.equal(down.score.key, "G major");
  assert.equal(down.score.chords[0].label, "G");
});

test("the backing chords follow the shifted chords", () => {
  const up = transposeScore(SCORE, 2).score;
  const before = chordPitches(SCORE.chords[0]);
  const after = chordPitches(up.chords[0]);
  assert.equal(before.length, after.length);
  assert.deepEqual(after.map((p) => p % 12).sort(), before.map((p) => (p + 2) % 12).sort());
});

test("the menu text and the limit", () => {
  assert.equal(shiftText(0), "Original key");
  assert.equal(shiftText(1), "+1 semitone");
  assert.equal(shiftText(-3), "−3 semitones");
  assert.equal(shiftText(12), "1 octave up, same key");
  assert.equal(shiftText(-24), "2 octaves down, same key");
  assert.deepEqual([-24, -12, -7, -6, 0, 6, 7, 12, 13, 24, 36, 1.5].map(isShift),
    [true, true, false, true, true, true, false, true, false, true, false, false]);
  assert.equal(transposeScore({ key: "Ab major", notes: [{ pitch: 60 }], chords: [{ label: "Ab", root: 8, bass: 8 }] }, 12).score.key, "Ab major",
    "an octave keeps the key");
  assert.equal(MAX_SHIFT, 6);
  assert.deepEqual(Object.keys(FILTERS), ["all", "melody", "bass"]);
});

const note = (pitch, onset, offset, extra = {}) => ({ pitch, onset, offset, velocity: 70, ...extra });

test("melody keeps the top note of each moment and drops what a higher held note covers", () => {
  const notes = [
    note(48, 0, 4), // bass held for the whole bar
    note(64, 0, 1), // top of the first chord
    note(60, 0.01, 1), // inside it
    note(67, 1, 2), // melody moves up
    note(55, 1.5, 2), // played under a held 67: accompaniment
    note(72, 3, 3.5),
    note(70, 3.2, 4), // lower than the 72 still down at 3.2
  ].sort((a, b) => a.onset - b.onset || a.pitch - b.pitch);
  assert.deepEqual(filterNotes(notes, "melody").map((n) => n.pitch), [64, 67, 72]);
  assert.deepEqual(filterNotes(notes, "bass").map((n) => n.pitch), [48]);
  assert.equal(filterNotes(notes, "all"), notes);
});

test("a note a higher key's pedal-stretched sound outlasts still counts as played when the finger lifted", () => {
  const notes = [note(72, 0, 5, { press: 0.4 }), note(60, 1, 2)];
  assert.deepEqual(filterNotes(notes, "melody").map((n) => n.pitch), [72, 60], "the 72 key was lifted: 60 is the melody now");
  assert.deepEqual(filterNotes([note(72, 0, 5), note(60, 1, 2)], "melody").map((n) => n.pitch), [72]);
});
