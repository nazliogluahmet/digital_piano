// Reference sounds for the player: hear a key, a chord or the next practice step, and the song's
// chords as backing. They go to the connected piano, or else to a simple tone through the laptop.

import { QUALITIES } from "./theory.js";

export const REFERENCE_COLOUR = "#f472b6"; // keys sounded by the player itself (pink)

const BASS_LOW = 36; // a chord's bass note sits in C2..B2
const CHORD_LOW = 55; // its other notes in G3..F#4, each pitch class once: close, smooth from chord to chord
const MIN_STRIKE = 0.25; // s: a bar line this close to a chord's edge doesn't strike the chord again
const MAX_HOLD = 6; // s: a chord is let go after this long, whatever the song does

/** The notes of a chord event as a block chord, lowest first: bass note, then its tones. [] for N.C. */
export function chordPitches(chord) {
  if (!chord || chord.root == null) return [];
  const intervals = QUALITIES[chord.quality]?.[1] ?? [0]; // an unknown quality: the root alone
  const tones = intervals.map((i) => CHORD_LOW + ((((chord.root + i) % 12) - CHORD_LOW) % 12 + 12) % 12);
  return [BASS_LOW + (chord.bass ?? chord.root), ...[...new Set(tones)].sort((a, b) => a - b)];
}

/**
 * The song's chords as notes for the piano: a block chord when the chord changes, struck again on
 * each bar line inside it. Sorted by onset, with no hand (PianoScheduler plays those for any hand).
 */
export function backingNotes(song) {
  const downbeats = song.downbeats || [];
  const notes = [];
  let d = 0; // chords and bar lines are both in time order: one pass over the bar lines
  for (const chord of song.chords || []) {
    const pitches = chordPitches(chord);
    if (!pitches.length) continue;
    while (d < downbeats.length && downbeats[d] <= chord.start + MIN_STRIKE) d++;
    const strikes = [chord.start];
    for (let k = d; k < downbeats.length && downbeats[k] < chord.end - MIN_STRIKE; k++) strikes.push(downbeats[k]);
    strikes.forEach((onset, i) => {
      const offset = Math.min((strikes[i + 1] ?? chord.end) - 0.03, onset + MAX_HOLD); // off just before the next strike
      pitches.forEach((pitch, j) => notes.push({ pitch, onset, offset, velocity: j === 0 ? 68 : 52, hand: null }));
    });
  }
  return notes.sort((a, b) => a.onset - b.onset || a.pitch - b.pitch);
}

/**
 * Indices of the backing notes already struck before t (more than 0.05 s ago, the scheduler's reach)
 * and still held a moment longer: the chord to join when playback starts or jumps part way through it.
 */
export function heldAt(notes, t) {
  let lo = 0;
  let hi = notes.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (notes[mid].onset < t - MAX_HOLD) lo = mid + 1;
    else hi = mid;
  }
  const held = [];
  for (let i = lo; i < notes.length && notes[i].onset < t - 0.05; i++) if (notes[i].offset > t + 0.15) held.push(i);
  return held;
}

/** The piano key at (x, y) on the drawn keyboard, or null: black keys cover the top of it. */
export function keyAt(layout, kbTop, blackH, x, y) {
  if (y < kbTop) return null;
  const within = (p) => x >= layout.span(p)[0] && x < layout.span(p)[1];
  if (y < kbTop + blackH) {
    const black = layout.blacks.find(within);
    if (black !== undefined) return black;
  }
  return layout.whites.find(within) ?? null;
}

/** The chord of the clickable area {x0, y0, x1, y1, chord} at (x, y), or null. */
export function chordHitAt(hits, x, y) {
  const hit = hits.find((h) => x >= h.x0 && x < h.x1 && y >= h.y0 && y < h.y1);
  return hit ? hit.chord : null;
}

/**
 * A plain piano-like tone through the laptop's speakers, played from the same MIDI-style messages
 * the real piano gets (note on, note off, all notes off), so the same schedulers can drive either.
 * `send(bytes, atMs)` takes a time on the performance clock, like Web MIDI's `output.send`.
 */
export class LaptopPiano {
  constructor(makeContext = () => new AudioContext(), clock = () => performance.now()) {
    this.makeContext = makeContext;
    this.clock = clock;
    this.ctx = null;
    this.voices = new Set();
    this.held = new Map(); // pitch -> voices not released yet, the latest last
  }

  /** Make (and wake) the audio context. Browsers allow it after a click or key press. */
  prepare() {
    if (!this.ctx) {
      this.ctx = this.makeContext();
      this.out = this.ctx.createGain();
      this.out.gain.value = 0.9;
      this.out.connect(this.ctx.destination);
    }
    if (this.ctx.state === "suspended") this.ctx.resume?.();
    return this.ctx;
  }

  send(bytes, atMs) {
    const [status = 0, a = 0, b = 0] = bytes;
    const kind = status & 0xf0;
    const noteOn = kind === 0x90 && b > 0;
    if (!this.ctx && !noteOn) return; // nothing has sounded yet: nothing to release
    const ctx = this.prepare();
    const when = ctx.currentTime + (atMs == null ? 0 : Math.max(0, (atMs - this.clock()) / 1000));
    if (noteOn) this.start(a, b, when);
    else if (kind === 0x80 || kind === 0x90) this.release(a, when);
    else if (kind === 0xb0 && (a === 123 || a === 120)) this.clear();
  }

  start(pitch, velocity, when) {
    const { ctx } = this;
    for (const v of this.voices) if (v.until < ctx.currentTime) this.voices.delete(v); // sounded out
    const freq = 440 * 2 ** ((pitch - 69) / 12);
    const peak = (0.3 * velocity) / 127;
    const decay = Math.max(0.5, 2.2 - (pitch - 36) * 0.02); // s: low notes ring longer
    const voice = { pitch, start: when, until: when + 8, oscs: [], gains: [], released: false };
    // a triangle for the body, a quiet sine an octave up that fades sooner
    for (const [type, mult, level, tau] of [["triangle", 1, 1, decay], ["sine", 2, 0.3, decay * 0.4]]) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.value = freq * mult;
      gain.gain.setValueAtTime(0.0001, when);
      gain.gain.linearRampToValueAtTime(peak * level, when + 0.01);
      gain.gain.setTargetAtTime(peak * level * 0.05, when + 0.01, tau);
      osc.connect(gain).connect(this.out);
      osc.start(when);
      osc.stop(voice.until);
      voice.oscs.push(osc);
      voice.gains.push(gain);
    }
    this.voices.add(voice);
    this.held.set(pitch, [...(this.held.get(pitch) ?? []), voice]);
  }

  release(pitch, when) {
    const stack = this.held.get(pitch);
    const voice = stack?.pop();
    if (!voice) return;
    const end = Math.max(when, voice.start + 0.05); // never before the strike has begun
    voice.released = true;
    voice.until = end + 0.6;
    for (const gain of voice.gains) {
      gain.gain.cancelScheduledValues(end);
      gain.gain.setTargetAtTime(0, end, 0.07); // the damper comes down
    }
    for (const osc of voice.oscs) osc.stop(voice.until);
  }

  /** Silence everything now, including notes scheduled but not yet begun. */
  clear() {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    for (const v of this.voices) {
      const sounding = v.start <= now;
      for (const gain of v.gains) {
        if (!sounding) continue;
        gain.gain.cancelScheduledValues(now);
        gain.gain.setTargetAtTime(0, now, 0.02);
      }
      for (const osc of v.oscs) osc.stop(sounding ? now + 0.15 : now); // stopping before it starts: it never sounds
    }
    this.voices.clear();
    this.held.clear();
  }
}
