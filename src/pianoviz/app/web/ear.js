// Ear training: the laptop or your piano plays an interval or a chord; you name it (or play it back).
// It starts with the easiest to tell apart and adds more as you get them right.

import { QUALITIES } from "../../web/theory.js";

export const INTERVAL_NAMES = {
  1: "Minor 2nd", 2: "Major 2nd", 3: "Minor 3rd", 4: "Major 3rd", 5: "Perfect 4th", 6: "Tritone",
  7: "Perfect 5th", 8: "Minor 6th", 9: "Major 6th", 10: "Minor 7th", 11: "Major 7th", 12: "Octave",
};
export const CHORD_NAMES = {
  maj: "Major", min: "Minor", dim: "Diminished", aug: "Augmented", 7: "Dominant 7th", maj7: "Major 7th",
  m7: "Minor 7th", sus2: "Sus2", sus4: "Sus4",
};
export const LEVELS = {
  intervals: [[4, 7, 12], [3, 4, 7, 12], [3, 4, 5, 7, 12], [2, 3, 4, 5, 7, 9, 12], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]],
  chords: [["maj", "min"], ["maj", "min", "dim", "aug"], ["maj", "min", "7", "maj7", "m7"],
    ["maj", "min", "dim", "aug", "7", "maj7", "m7", "sus2", "sus4"]],
};
export const LEVEL_UP = { last: 10, right: 8 }; // 8 of your last 10 right: on to the next level

export function optionName(kind, option) {
  return kind === "intervals" ? INTERVAL_NAMES[option] : CHORD_NAMES[option];
}

/** A question: what is played and the possible answers. `random` returns 0..1 (Math.random). */
export function makeQuestion(kind, level, random = Math.random) {
  const options = LEVELS[kind][level];
  const answer = options[Math.floor(random() * options.length)];
  if (kind === "intervals") {
    const low = 55 + Math.floor(random() * 10); // G3 .. E4
    return { kind, level, answer, options, pitches: [low, low + answer] };
  }
  const root = 53 + Math.floor(random() * 10); // F3 .. D4
  return { kind, level, answer, options, pitches: QUALITIES[answer][1].map((i) => root + i) };
}

/** Did you play the question back: the same notes (any octave), and for an interval the same size? */
export function playedBack(question, held) {
  const keys = [...held].sort((a, b) => a - b);
  const want = new Set(question.pitches.map((p) => p % 12));
  const got = new Set(keys.map((p) => p % 12));
  if (got.size !== want.size || ![...want].every((pc) => got.has(pc))) return false;
  if (question.kind === "intervals") return keys.length === 2 && keys[1] - keys[0] === question.answer;
  return keys.length >= question.pitches.length;
}

/** After an answer: the new level and recent results ({level, recent, up}). */
export function afterAnswer(kind, level, recent, right) {
  const results = [...recent, right].slice(-LEVEL_UP.last);
  const ready = results.length >= LEVEL_UP.last && results.filter(Boolean).length >= LEVEL_UP.right;
  if (ready && level < LEVELS[kind].length - 1) return { level: level + 1, recent: [], up: true };
  return { level, recent: results, up: false };
}
