// Music theory for the player: live chord names from the keys you hold.
// Same chord vocabulary, priors, bass bonuses and slash rule as src/pianoviz/chords.py.

export const SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
export const FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];

// quality -> [label suffix, intervals, prior]; keep in sync with chords.QUALITIES
export const QUALITIES = {
  maj: ["", [0, 4, 7], 0.0],
  min: ["m", [0, 3, 7], 0.0],
  7: ["7", [0, 4, 7, 10], -0.01],
  maj7: ["maj7", [0, 4, 7, 11], -0.01],
  m7: ["m7", [0, 3, 7, 10], -0.01],
  sus2: ["sus2", [0, 2, 7], -0.03],
  sus4: ["sus4", [0, 5, 7], -0.03],
  dim: ["dim", [0, 3, 6], -0.04],
  aug: ["aug", [0, 4, 8], -0.06],
  m7b5: ["m7b5", [0, 3, 6, 10], -0.04],
  add9: ["add9", [0, 2, 4, 7], -0.05],
  madd9: ["m(add9)", [0, 2, 3, 7], -0.05],
  dim7: ["dim7", [0, 3, 6, 9], -0.04],
};
// Python iterates qualities in insertion order; JS puts the integer-like key "7" first, so fix the order.
const QUALITY_ORDER = ["maj", "min", "7", "maj7", "m7", "sus2", "sus4", "dim", "aug", "m7b5", "add9", "madd9", "dim7"];
const BASS_ROOT_BONUS = 0.1;
const BASS_TONE_BONUS = 0.03;
const MIN_MATCH = 0.7; // cosine below this is not called a chord

const FLAT_MAJOR_TONICS = new Set([1, 3, 5, 8, 10]);
const FLAT_MINOR_TONICS = new Set([0, 2, 3, 5, 7, 10]);

export function noteName(pitch, flats = false) {
  return (flats ? FLAT_NAMES : SHARP_NAMES)[pitch % 12] + (Math.floor(pitch / 12) - 1);
}

/** Whether a key name like "Eb major" or "D minor" is spelled with flats (as chords.key_uses_flats). */
export function keyUsesFlats(keyName) {
  if (!keyName) return false;
  const [tonic, mode] = keyName.split(" ");
  let pc = SHARP_NAMES.indexOf(tonic);
  if (pc < 0) pc = FLAT_NAMES.indexOf(tonic);
  if (pc < 0) return false;
  return (mode === "minor" ? FLAT_MINOR_TONICS : FLAT_MAJOR_TONICS).has(pc);
}

/** Chord name for the given MIDI pitches (e.g. keys held down), or null for fewer than 3 pitch classes. */
export function detectChord(pitches, flats = false) {
  const pcs = new Set(pitches.map((p) => p % 12));
  if (pcs.size < 3) return null;
  const bass = Math.min(...pitches) % 12;
  let best = null;
  for (const quality of QUALITY_ORDER) {
    const [suffix, intervals, prior] = QUALITIES[quality];
    for (let root = 0; root < 12; root++) {
      const tones = new Set(intervals.map((i) => (root + i) % 12));
      let hits = 0;
      for (const pc of pcs) if (tones.has(pc)) hits++;
      const cos = hits / Math.sqrt(pcs.size * tones.size);
      const score = cos + prior + (bass === root ? BASS_ROOT_BONUS : 0) + (tones.has(bass) ? BASS_TONE_BONUS : 0);
      if (!best || score > best.score) best = { score, cos, root, suffix, tones };
    }
  }
  if (best.cos < MIN_MATCH) return null;
  const names = flats ? FLAT_NAMES : SHARP_NAMES;
  const slash = bass !== best.root && best.tones.has(bass) ? `/${names[bass]}` : "";
  return names[best.root] + best.suffix + slash;
}
