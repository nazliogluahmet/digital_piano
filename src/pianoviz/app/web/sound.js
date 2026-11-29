// pianoviz app: hearing what a picture shows, for the Learn and Book pages: on the piano when one is
// connected (MIDI out), else a simple tone through the laptop.

import { openMidi, pickPort } from "../../web/midi.js";

let audio = null;
let output = null; // a MIDI output port, or null for the laptop

export function setOutput(port) {
  output = port || null;
}

export const currentOutput = () => output;

/** A simple tone through the laptop, `at` seconds from now; louder with a higher velocity (80 is normal). */
export function tone(pitch, at, length, velocity = 80) {
  audio ??= new AudioContext();
  const t0 = audio.currentTime + at;
  const osc = audio.createOscillator();
  const gain = audio.createGain();
  osc.type = "triangle";
  osc.frequency.value = 440 * 2 ** ((pitch - 69) / 12);
  gain.gain.setValueAtTime(0.0001, t0);
  gain.gain.exponentialRampToValueAtTime(Math.min(0.4, (0.25 * velocity) / 80), t0 + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.0001, t0 + length + 0.6);
  osc.connect(gain).connect(audio.destination);
  osc.start(t0);
  osc.stop(t0 + length + 0.7);
}

/**
 * Pure tones through the laptop, for sounds a piano can't make (frequencies between its keys, a single
 * overtone): [{hz, level}] together, `at` seconds from now.
 */
export function playSines(partials, { at = 0, seconds = 1.5 } = {}) {
  audio ??= new AudioContext();
  const t0 = audio.currentTime + at + 0.02;
  const total = partials.reduce((s, p) => s + p.level, 0) || 1;
  const out = audio.createGain();
  out.gain.setValueAtTime(0.0001, t0);
  out.gain.exponentialRampToValueAtTime(0.22, t0 + 0.03);
  out.gain.setValueAtTime(0.22, t0 + Math.max(0.04, seconds - 0.15));
  out.gain.exponentialRampToValueAtTime(0.0001, t0 + seconds);
  out.connect(audio.destination);
  for (const p of partials) {
    const osc = audio.createOscillator();
    const level = audio.createGain();
    osc.frequency.value = p.hz;
    level.gain.value = p.level / total;
    osc.connect(level).connect(out);
    osc.start(t0);
    osc.stop(t0 + seconds + 0.05);
  }
}

/** Notes at given times, in rhythm: [{pitches, at, length, velocity}] in seconds from now. */
export function playNotes(notes) {
  const out = output;
  const now = performance.now();
  for (const n of notes) {
    for (const p of n.pitches) {
      if (out) {
        out.send([0x90, p, n.velocity], now + n.at * 1000);
        out.send([0x80, p, 0], now + (n.at + n.length * 0.95) * 1000);
      } else {
        tone(p, n.at, n.length * 0.9, n.velocity);
      }
    }
  }
}

/** Play groups of keys one after another: [{pitches, pedal}], each group's keys together. */
export function playGroups(groups) {
  const out = output;
  const now = performance.now();
  let t = 0;
  let pedalOn = false;
  for (const g of groups) {
    const length = g.pitches.length > 1 ? 0.9 : 0.35;
    if (out && g.pedal !== pedalOn) out.send([0xb0, 64, g.pedal ? 127 : 0], now + t * 1000);
    pedalOn = g.pedal;
    for (const p of g.pitches) {
      if (out) {
        out.send([0x90, p, 80], now + t * 1000);
        out.send([0x80, p, 0], now + (t + length) * 1000);
      } else {
        tone(p, t, pedalOn ? length + 1.5 : length);
      }
    }
    t += length + 0.12;
  }
  if (out && pedalOn) out.send([0xb0, 64, 0], now + (t + 2) * 1000);
}

/**
 * Sound only (pages that don't listen to your playing): send notes to the piano when it's there, following
 * it being plugged in or out. `onChange` gets the port's name, or null for the laptop.
 */
export async function connectOutput(onChange = () => {}) {
  const { access } = await openMidi();
  if (!access) return null;
  const attach = () => {
    setOutput(pickPort([...access.outputs.values()]));
    onChange(output?.name ?? null);
  };
  access.addEventListener("statechange", attach);
  attach();
  return output?.name ?? null;
}
