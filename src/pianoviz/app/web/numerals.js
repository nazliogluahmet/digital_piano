// Roman numerals back to chords: "vi" in A♭ major is Fm. Same scale-step tables as src/pianoviz/roman.py.

import { FLAT_NAMES, QUALITIES, SHARP_NAMES, keyUsesFlats } from "../../web/theory.js";

const STEPS = {
  major: { I: 0, II: 2, III: 4, IV: 5, V: 7, VI: 9, VII: 11 },
  minor: { I: 0, II: 2, III: 3, IV: 5, V: 7, VI: 8, VII: 10 },
};

/** "Ab major" -> {tonic: 8, mode: "major", flats: true}; null if not a key. */
export function parseKey(key) {
  if (!key) return null;
  const [name, mode] = key.split(" ");
  let tonic = SHARP_NAMES.indexOf(name);
  if (tonic < 0) tonic = FLAT_NAMES.indexOf(name);
  if (tonic < 0 || !STEPS[mode]) return null;
  return { tonic, mode, flats: keyUsesFlats(key) };
}

/** A triad numeral -> {interval above the tonic, quality}: "♭VII" -> {10, "maj"}, "vii°" -> {11, "dim"}. */
export function parseNumeral(numeral, mode = "major") {
  const m = /^([♭♯]?)([IViv]+)(°|\+)?/.exec(numeral);
  if (!m) return null;
  const step = STEPS[mode][m[2].toUpperCase()];
  if (step === undefined) return null;
  const shift = m[1] === "♭" ? -1 : m[1] === "♯" ? 1 : 0;
  const quality = m[3] === "°" ? "dim" : m[3] === "+" ? "aug" : m[2] === m[2].toUpperCase() ? "maj" : "min";
  return { interval: (step + shift + 12) % 12, quality };
}

const SUFFIX = { maj: "", min: "m", dim: "dim", aug: "+" };

/** Chord names for a loop of numerals in a key: ["I", "vi", "V", "IV"] in A♭ major -> ["Ab", "Fm", "Eb", "Db"]. */
export function loopChords(loop, key) {
  const names = key.flats ? FLAT_NAMES : SHARP_NAMES;
  return loop.map((n) => {
    const c = parseNumeral(n, key.mode);
    return c ? names[(key.tonic + c.interval) % 12] + SUFFIX[c.quality] : "?";
  });
}

/** Keys for a chord near middle C: the root between G3 and F#4, the rest stacked above it. */
export function voicing(rootPc, quality) {
  const root = 55 + ((rootPc - 7 + 12) % 12);
  return QUALITIES[quality][1].map((i) => root + i);
}
