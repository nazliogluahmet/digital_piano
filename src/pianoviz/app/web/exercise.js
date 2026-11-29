// Exercises the piano checks: "play a D minor chord", "play the G major scale up", ...
// Pure functions: feed the keyboard state after each key event, get the progress back.

import { QUALITIES, SHARP_NAMES, detectChord } from "../../web/theory.js";

/** Pitch classes of a chord, e.g. chordPcs(2, "min") -> {2, 5, 9} (D F A). */
export function chordPcs(root, quality) {
  return new Set(QUALITIES[quality][1].map((i) => (root + i) % 12));
}

const pcsOf = (pitches) => new Set(pitches.map((p) => p % 12));
const sameSet = (a, b) => a.size === b.size && [...a].every((x) => b.has(x));
const name = (pitch) => SHARP_NAMES[pitch % 12];

export function startProgress() {
  return { step: 0, done: false, last: null, message: "" };
}

/**
 * The next progress after a key event.
 * state: { event: {type: "on"|"off"|"pedal", pitch}, held: [pitches], sounding: [pitches], pedal: bool }
 * (held = keys down; sounding = held plus keys still ringing under the pedal)
 */
export function advance(ex, prog, { event, held, sounding = held, pedal = false }) {
  if (prog.done) return prog;
  // a hint stays up until your next key press (letting go of the key shouldn't wipe it)
  const next = { ...prog, message: event?.type === "on" ? "" : prog.message };
  const keys = [...held].sort((a, b) => a - b);
  const finish = (message = "") => ({ ...next, done: true, step: stepsOf(ex), message });
  switch (ex.type) {
    case "keys": // exactly these keys (this octave)
      if (sameSet(new Set(keys), new Set(ex.pitches))) return finish();
      return next;
    case "any-key": // any key of these pitch classes, any octave
      if (event?.type === "on" && ex.pcs.includes(event.pitch % 12)) return finish();
      if (event?.type === "on") next.message = `That was ${name(event.pitch)}.`;
      return next;
    case "interval":
      if (keys.length === 2 && keys[1] - keys[0] === ex.semitones) return finish();
      if (keys.length === 2) next.message = `Those are ${keys[1] - keys[0]} half steps apart.`;
      return next;
    case "chord": { // the chord's notes, any octave and order; with `bass`, that note lowest
      const want = chordPcs(ex.root, ex.quality);
      if (keys.length >= want.size && sameSet(pcsOf(keys), want)) {
        if (ex.bass == null || keys[0] % 12 === ex.bass) return finish();
        next.message = `Right notes, but the lowest should be ${name(ex.bass)}.`;
        return next;
      }
      if (keys.length >= 3) next.message = `You're holding ${keys.map(name).join(" ")}${detectChord(keys) ? ` (${detectChord(keys)})` : ""}.`;
      return next;
    }
    case "sequence": { // these pitch classes one after another (ascending if asked)
      if (event?.type !== "on") return next;
      const want = ex.pcs[prog.step];
      const up = prog.last == null || !ex.ascending || event.pitch > prog.last;
      if (event.pitch % 12 === want && up) {
        next.step = prog.step + 1;
        next.last = event.pitch;
        if (next.step === ex.pcs.length) return finish();
        return next;
      }
      const restart = event.pitch % 12 === ex.pcs[0];
      next.step = restart ? 1 : 0;
      next.last = restart ? event.pitch : null;
      next.message = `${name(event.pitch)} isn't next${ex.ascending && !up ? " (keep going up)" : ""}: start again from ${name(ex.pcs[0])}.`;
      return next;
    }
    case "progression": { // these chords one after another
      const chord = ex.chords[prog.step];
      if (keys.length >= 3 && sameSet(pcsOf(keys), chordPcs(chord.root, chord.quality))) {
        next.step = prog.step + 1;
        if (next.step === ex.chords.length) return finish();
      }
      return next;
    }
    case "pedal-chord": { // pedal down, hands off the keys, the chord still sounding
      const want = chordPcs(ex.root, ex.quality);
      const ringing = pcsOf(sounding);
      if (pedal && keys.length === 0 && [...want].every((pc) => ringing.has(pc))) return finish();
      if (!pedal && keys.length >= 3 && sameSet(pcsOf(keys), want)) next.message = "Now press the pedal before you let go.";
      return next;
    }
    default:
      return next;
  }
}

/** How many steps an exercise has (for "2 / 8" progress). */
export function stepsOf(ex) {
  if (ex.type === "sequence") return ex.pcs.length;
  if (ex.type === "progression") return ex.chords.length;
  return 1;
}
