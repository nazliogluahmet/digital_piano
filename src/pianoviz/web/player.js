// pianoviz web player: falling notes, keyboard and chords, synced to the song's audio.
//
// The CLI inlines this file, player.css and the song's score.json into <song>.html next to a
// copy of the audio, so the page opens with a double-click and needs no server or build step.
// Pure helpers are exported for tests (tests/web/player.test.mjs, run with `node --test`).
// Layout and colours mirror src/pianoviz/render/video.py.
// With a MIDI piano (or the computer keyboard) the keys you play show in green and your chord
// is named live; the song-less live page (`pianoviz --live`) shows notes rising as you play.

import { detectChord, keyUsesFlats, noteName } from "./theory.js";
import { COMPUTER_KEYS, PianoScheduler, Recorder, channelVolume, openMidi, parseMidi, pickPort } from "./midi.js";
import { Practice, SessionClock, buildSteps, sessionRecord } from "./practice.js";
import { TAKE_COLOURS, compareTake, messageBytes, takeNotes, takeSummary } from "./take.js";
import { CLICK_AHEAD, playClick, songClicks } from "./metronome.js";
import { LaptopPiano, REFERENCE_COLOUR, backingNotes, chordHitAt, chordPitches, heldAt, keyAt } from "./reference.js";
import { filterNotes, isShift, shiftText, transposeScore } from "./transpose.js";

export const LOWEST = 21;
export const HIGHEST = 108;
const BLACK_PCS = new Set([1, 3, 6, 8, 10]);
const BLACK_OFFSET = { 1: -0.10, 3: 0.10, 6: -0.12, 8: 0.0, 10: 0.12 };
const BLACK_WIDTH = 0.58;
const NO_CHORD = "N.C.";

export const THEME = {
  bg: "#10121a", headerBg: "#0b0c12", rule: "#282c3a", octaveLine: "#1e212d",
  beat: "#222532", downbeat: "#3a4054", hit: "#d63048", text: "#eceef4", textDim: "#868ca0",
  whiteKey: "#f0f0ec", whiteShade: "#cdcdc8", keyGap: "#46464a", blackKey: "#16161a", blackEdge: "#404046",
  // [white-key colour, black-key colour] per hand
  hands: { R: ["#56c4f8", "#1880c8"], L: ["#ffaa3c", "#d6700a"], null: ["#9678ff", "#6244d2"] },
};
const FONT = '"DejaVu Sans", "Segoe UI", system-ui, sans-serif';
export const LIVE_COLOUR = "#4ade80"; // keys you play
export const LIVE_SUSTAIN_COLOUR = "rgba(74, 222, 128, 0.4)"; // released but held by your pedal
export const PRACTICE_RGB = "253, 224, 71"; // outline of keys practice mode is waiting for (yellow)

export const isBlack = (p) => BLACK_PCS.has(((p % 12) + 12) % 12);

/** Live playing state: keys held, keys ringing under the pedal, pedal, recent notes. */
export function createLive() {
  return { held: new Map(), sustained: new Set(), pedal: false, history: [] };
}

/** Apply one parsed MIDI message (see midi.parseMidi) at time nowS, in seconds. */
export function applyMidi(live, msg, nowS) {
  if (!msg) return;
  const release = (pitch) => {
    for (let i = live.history.length - 1; i >= 0; i--) {
      const n = live.history[i];
      if (n.pitch === pitch && n.offset === null) {
        n.offset = nowS;
        break;
      }
    }
  };
  if (msg.type === "on") {
    if (live.held.has(msg.pitch)) release(msg.pitch); // re-struck without a key-up
    live.held.set(msg.pitch, msg.velocity);
    live.sustained.delete(msg.pitch);
    live.history.push({ pitch: msg.pitch, velocity: msg.velocity, onset: nowS, offset: null });
  } else if (msg.type === "off") {
    if (!live.held.delete(msg.pitch)) return;
    if (live.pedal) live.sustained.add(msg.pitch);
    release(msg.pitch);
  } else if (msg.type === "pedal") {
    live.pedal = msg.down;
    if (!msg.down) live.sustained.clear();
  } else if (msg.type === "alloff") {
    for (const p of live.held.keys()) release(p);
    live.held.clear();
    live.sustained.clear();
  }
}

/** Chord name for what is sounding: keys held plus keys ringing under the pedal. */
export function liveChord(live, flats = false) {
  return detectChord([...live.held.keys(), ...live.sustained], flats);
}

/** Hands chosen in a menu ("off" | "L" | "R" | "both"), as {L, R}. */
export function handsFor(value) {
  return { L: value === "L" || value === "both", R: value === "R" || value === "both" };
}

/** Practice status line: the keys still to play, and the counts. */
export function practiceInfo(practice, flats = false) {
  if (!practice) return "";
  const { done, wrong } = practice.stats;
  const counts = `${done} / ${practice.steps.length} played · ${wrong} wrong`;
  if (practice.finished) return `Finished: ${counts}`;
  const missing = practice.missing;
  return missing.length ? `Play ${missing.map((p) => noteName(p, flats)).join(" ")} · ${counts}` : counts;
}

/** Whether `pitch` is part of the song (any hand) sounding or starting within `window` s of t. */
export function songHasPitchNear(song, pitch, t, window = 0.35) {
  for (let i = lowerBound(song.notes, t - window - song.maxDuration, (n) => n.onset); i < song.notes.length; i++) {
    const n = song.notes[i];
    if (n.onset > t + window) break;
    if (n.pitch === pitch && n.offset > t - window) return true;
  }
  return false;
}

/**
 * Bars for notes played live, rising from the keyboard: a held note grows upward from the hit line,
 * a released one floats up at `pps` pixels per second. Returns [{pitch, yTop, yBot}] still on screen.
 */
export function risingBars(history, now, kbTop, headerH, pps) {
  const hit = kbTop - 4;
  const bars = [];
  for (const n of history) {
    const yBot = Math.round(hit - (now - (n.offset ?? now)) * pps);
    if (yBot <= headerH) continue;
    const yTop = Math.max(headerH, Math.min(Math.round(hit - (now - n.onset) * pps), yBot - 3));
    bars.push({ pitch: n.pitch, yTop, yBot });
  }
  return bars;
}

/** Python's round() (half to even), so key spans match pianoviz.instruments.piano exactly. */
export function pyRound(x) {
  const r = Math.round(x);
  return Math.abs(x - Math.trunc(x)) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

export function keyboardLayout(width, lowest = LOWEST, highest = HIGHEST) {
  const whites = [];
  const blacks = [];
  for (let p = lowest; p <= highest; p++) (isBlack(p) ? blacks : whites).push(p);
  const ww = width / whites.length;
  const index = new Map(whites.map((p, i) => [p, i]));
  const spans = new Map();
  for (let p = lowest; p <= highest; p++) {
    if (!isBlack(p)) {
      const i = index.get(p);
      spans.set(p, [pyRound(i * ww), pyRound((i + 1) * ww)]);
    } else {
      // sits on the boundary after the white key below it
      const centre = (index.get(p - 1) + 1 + BLACK_OFFSET[p % 12]) * ww;
      const half = (BLACK_WIDTH * ww) / 2;
      spans.set(p, [pyRound(centre - half), pyRound(centre + half)]);
    }
  }
  return { width, whites, blacks, spans, span: (p) => spans.get(p) };
}

/** The least time a key is shown lifted between two strikes of it (the real gap, when it is longer). */
export const REPEAT_GAP = 0.08;
const MIN_SHOWN = 0.04; // s: a note is always drawn at least this long

/**
 * When a note's key is drawn as released. Audio hears a note ring until the next strike of the same key
 * (and the pedal stretches it), so a repeated key can seem never to lift. Keep a visible gap before the
 * next strike: 0.08 s, or at most 40 % of the time between the strikes. Mirrors shown_ends in video.py.
 */
export function liftOf(onset, offset, nextOnset) {
  if (!(nextOnset < offset + REPEAT_GAP)) return offset;
  const gap = Math.min(REPEAT_GAP, 0.4 * (nextOnset - onset));
  return Math.max(Math.min(offset, nextOnset - gap), onset + MIN_SHOWN);
}

export function prepareSong(score) {
  const notes = score.notes
    .filter((n) => n.pitch >= LOWEST && n.pitch <= HIGHEST)
    .map((n) => ({ ...n }))
    .sort((a, b) => a.onset - b.onset || a.pitch - b.pitch);
  const nextOnset = new Map(); // pitch -> onset of its next note, walking backwards
  for (let i = notes.length - 1; i >= 0; i--) {
    const n = notes[i];
    const next = nextOnset.get(n.pitch) ?? Infinity;
    n.lift = liftOf(n.onset, n.press ?? n.offset, next); // the key is down: drawn bright
    n.ring = Math.max(n.lift, liftOf(n.onset, n.offset, next)); // the pedal keeps it sounding: drawn faint
    nextOnset.set(n.pitch, n.onset);
  }
  const maxDuration = notes.reduce((m, n) => Math.max(m, n.offset - n.onset), 0);
  const velocity = velocityRange(notes);
  const title = (score.source || "").split(/[\\/]/).pop().replace(/\.[^.]+$/, "") || "pianoviz";
  return {
    ...score,
    notes,
    maxDuration,
    velocity,
    hasRinging: notes.some((n) => n.ring > n.lift + 0.05), // presses known apart from the sound (video, MIDI, estimate)
    title,
    beats: score.beats || [],
    downbeatSet: new Set((score.downbeats || []).map((d) => d.toFixed(4))),
    chords: score.chords || [],
    pedals: score.pedals || [],
  };
}

/** First index whose key(item) >= x in an array sorted by key. */
export function lowerBound(items, x, key) {
  let lo = 0;
  let hi = items.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (key(items[mid]) < x) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

/** Notes that overlap [t, t + lookahead): falling or currently held. */
export function visibleNotes(song, t, lookahead) {
  const out = [];
  for (let i = lowerBound(song.notes, t - song.maxDuration, (n) => n.onset); i < song.notes.length; i++) {
    const n = song.notes[i];
    if (n.onset >= t + lookahead) break;
    if (n.offset > t) out.push(n);
  }
  return out;
}

export function chordAt(chords, t) {
  const i = lowerBound(chords, t + 1e-9, (c) => c.start) - 1;
  const current = i >= 0 && t < chords[i].end ? chords[i] : null;
  let next = null; // first real chord after the current one (no copying: long scores have thousands)
  for (let j = i + 1; j < chords.length && !next; j++) if (chords[j].label !== NO_CHORD) next = chords[j];
  return { current, next };
}

/** Time to jump back to when an A-B loop is set and `t` has passed B, else null. */
export function loopJump(t, loop) {
  if (loop && loop.a != null && loop.b != null && loop.b > loop.a && t >= loop.b) return loop.a;
  return null;
}

export function fmtTime(t) {
  const s = Math.max(0, Math.floor(t));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function darken(hex) {
  const v = parseInt(hex.slice(1), 16);
  const c = [(v >> 16) & 255, (v >> 8) & 255, v & 255].map((x) => x >> 1);
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}

// --- looks: the optional effects of the animation examples (the same five as the video's --effects)
export const LOOKS = ["glow", "press", "sparks", "rounded", "loudness"];
const PRESS_SHADE = "#34343a"; // the dark line above a held white key
const SPARKS = 14; // at most, per note
const SPARK_LIFE = 0.9; // s

/** 'glow,sparks' or 'all' -> a Set of look names; 'plain' and anything unknown give no look. */
export function parseLooks(text) {
  const names = String(text ?? "").toLowerCase().split(/[\s,]+/).filter(Boolean);
  return new Set(names.includes("all") ? LOOKS : names.filter((n) => LOOKS.includes(n)));
}

const rgbOf = (hex) => {
  const v = parseInt(hex.slice(1), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
};
const hexOf = (rgb) => `#${rgb.map((c) => Math.round(Math.min(255, Math.max(0, c))).toString(16).padStart(2, "0")).join("")}`;
const mixRgb = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);

/** The velocities that count as soft and loud in this song: its 5th and 95th percentiles (at least 10 apart). */
export function velocityRange(notes) {
  if (!notes.length) return { lo: 0, hi: 127 };
  const v = notes.map((n) => n.velocity).sort((a, b) => a - b);
  const at = (q) => v[Math.floor(q * (v.length - 1))];
  let [lo, hi] = [at(0.05), at(0.95)];
  if (hi - lo < 10) [lo, hi] = [(lo + hi) / 2 - 5, (lo + hi) / 2 + 5];
  return { lo, hi };
}

/** How loud a note is for its song, 0..1. */
export const loudness = (song, velocity) => Math.min(1, Math.max(0, (velocity - song.velocity.lo) / (song.velocity.hi - song.velocity.lo)));

/** A colour at 62 % brightness for the softest notes up to full at the loudest, which are lifted toward white. */
export function loudColour(hex, k) {
  const dim = mixRgb([0, 0, 0], rgbOf(hex), 0.62 + 0.38 * k);
  return hexOf(mixRgb(dim, [255, 255, 255], 0.4 * Math.max(0, (k - 0.6) / 0.4)));
}

/** A fixed pseudo-random number 0..1 for n, so a frame is drawn the same every time. */
export function hash01(n) {
  n = n ^ 61 ^ (n >>> 16);
  n = (n + (n << 3)) | 0;
  n ^= n >>> 4;
  n = Math.imul(n, 0x27d4eb2d);
  n ^= n >>> 15;
  return (n >>> 0) / 4294967296;
}

/** A note bar with rounded ends and a gradient, lighter toward the bottom (where it meets the keys). */
function roundedBar(ctx, x, y, w, h, base, radius, roundTop, roundBottom) {
  const path = (px, py, pw, ph, pr) => {
    const r = Math.min(pr, pw / 2, ph / 2);
    ctx.beginPath();
    if (typeof ctx.roundRect === "function") {
      ctx.roundRect(px, py, pw, ph, [roundTop ? r : 0, roundTop ? r : 0, roundBottom ? r : 0, roundBottom ? r : 0]);
    } else {
      ctx.rect(px, py, pw, ph);
    }
  };
  path(x, y, w, h, radius);
  ctx.fillStyle = darken(base);
  ctx.fill();
  const rgb = rgbOf(base);
  const gradient = ctx.createLinearGradient(0, y, 0, y + h);
  gradient.addColorStop(0, hexOf(mixRgb(rgb, [0, 0, 0], 0.12)));
  gradient.addColorStop(1, hexOf(mixRgb(rgb, [255, 255, 255], 0.25)));
  path(x + 1, y + 1, w - 2, h - 2, Math.max(radius - 1, 1));
  ctx.fillStyle = gradient;
  ctx.fill();
}

/** Light in `hex` above the hit line y: strongest at the line, an ellipse rx wide and ry tall. Only the half above is drawn. */
function glow(ctx, cx, y, rx, ry, hex, strength) {
  const [r, g, b] = rgbOf(hex);
  ctx.save();
  ctx.translate(cx, y);
  ctx.scale(rx, ry);
  const gradient = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
  gradient.addColorStop(0, `rgba(${r},${g},${b},${strength.toFixed(3)})`);
  gradient.addColorStop(0.4, `rgba(${r},${g},${b},${(strength * 0.45).toFixed(3)})`);
  gradient.addColorStop(1, `rgba(${r},${g},${b},0)`);
  ctx.fillStyle = gradient;
  ctx.fillRect(-1, -1, 2, 1);
  ctx.restore();
}

/** The sparks each note throws up from the keyboard as it starts: louder notes throw more. */
function sparks(ctx, song, t, layout, kbTop, H, shown, colourOf) {
  const scale = H / 1080;
  const spark = (i, j, k) => hash01(i * 64 + j * 4 + k + 1);
  for (let i = lowerBound(song.notes, t - SPARK_LIFE, (n) => n.onset); i < song.notes.length && song.notes[i].onset <= t; i++) {
    const n = song.notes[i];
    if (!shown(n)) continue;
    const age = t - n.onset;
    const [x0, x1] = layout.span(n.pitch);
    const [r, g, b] = mixRgb(rgbOf(colourOf(n)), [255, 255, 255], 0.7).map(Math.round);
    const count = 3 + Math.round((SPARKS - 3) * loudness(song, n.velocity));
    for (let j = 0; j < count; j++) {
      const life = 0.35 + (SPARK_LIFE - 0.35) * spark(i, j, 2);
      if (age >= life) continue;
      const x = (x0 + x1) / 2 + (spark(i, j, 0) - 0.5) * 2 * 170 * scale * age;
      const y = kbTop - 4 - (200 + 420 * spark(i, j, 1)) * scale * age + 0.5 * 900 * scale * age * age; // up, then gravity
      if (y >= kbTop - 2) continue;
      ctx.fillStyle = `rgba(${r},${g},${b},${((1 - age / life) ** 1.2).toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(x, y, Math.max(3, Math.round((3 + 4 * spark(i, j, 3)) * scale)) / 2, 0, 2 * Math.PI);
      ctx.fill();
    }
  }
}

/** Where the header and the keyboard are in a drawing H pixels tall. */
export function frameGeometry(H) {
  const kbH = Math.round(H * 0.17);
  return { headerH: Math.round(H * 0.11), kbH, kbTop: H - kbH, blackH: Math.round(kbH * 0.62) };
}

/**
 * Draw one frame at music time `t` into a W x H (CSS pixel) area.
 * opts: { layout, lookahead, hands: { L: bool, R: bool }, live?, practice? }
 * live (optional): createLive() state plus { chord, status, now } - your playing. On a song-less
 * page (live page) the header shows your chord and your notes rise from the keyboard.
 * practice (optional): { missing: [pitch], pulse: 0..1 } - keys practice mode waits for get a
 * pulsing outline.
 * take (optional): compareTake() result - your recorded notes as thin bars over the song's,
 * coloured by how they compare, and an outline on song notes you missed.
 * hear (optional): [pitch] - keys the player itself is sounding (a clicked key, a reference chord).
 * hits (optional): an array that is emptied and filled with the chords drawn as clickable areas,
 * {x0, y0, x1, y1, chord}, for chordHitAt.
 * looks (optional): a Set of LOOKS (see parseLooks): glow, press, sparks, rounded, loudness.
 * ringing (optional, default true): show notes the pedal holds on after the key lifts, faint.
 */
export function drawFrame(ctx, song, t, W, H, opts) {
  const { layout, lookahead, live, practice, take, hear, hits, looks } = opts;
  const look = (name) => looks?.has(name) === true;
  const liveMode = Boolean(live) && song.notes.length === 0;
  const { headerH, kbH, kbTop, blackH } = frameGeometry(H);
  const pps = (kbTop - headerH) / lookahead;
  if (hits) hits.length = 0;
  const yOf = (time) => Math.round(kbTop - (time - t) * pps);
  const shown = (n) => (n.hand ? opts.hands[n.hand] !== false : true);
  const endOf = (n) => n.lift ?? n.offset; // when the key is drawn released (see liftOf)
  const ringEnd = (n) => n.ring ?? endOf(n); // when it stops sounding, the pedal holding it on
  const ringing = opts.ringing !== false;
  const faint = (hex, toward, k) => hexOf(mixRgb(rgbOf(hex), rgbOf(toward), k));
  const colour = (n) => {
    const base = THEME.hands[n.hand ?? "null"][isBlack(n.pitch) ? 1 : 0];
    return look("loudness") ? loudColour(base, loudness(song, n.velocity)) : base;
  };

  // background, octave lines
  ctx.fillStyle = THEME.bg;
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = THEME.octaveLine;
  for (const p of layout.whites) if (p % 12 === 0) ctx.fillRect(layout.span(p)[0], headerH, 1, kbTop - headerH);

  // beat lines
  for (let i = lowerBound(song.beats, t, (b) => b); i < song.beats.length && song.beats[i] < t + lookahead; i++) {
    const y = yOf(song.beats[i]);
    if (y <= headerH || y >= kbTop - 4) continue;
    const down = song.downbeatSet.has(song.beats[i].toFixed(4));
    ctx.fillStyle = down ? THEME.downbeat : THEME.beat;
    ctx.fillRect(0, y, W, down ? 2 : 1);
  }

  // falling notes: white-key lanes first so black-key bars draw on top
  const visible = visibleNotes(song, t, lookahead).filter(shown);
  const ordered = [...visible.filter((n) => !isBlack(n.pitch)), ...visible.filter((n) => isBlack(n.pitch))];
  for (const n of ordered) {
    const [x0, x1] = layout.span(n.pitch);
    const inset = isBlack(n.pitch) ? 2 : 3;
    // ringing: the pedal holds the note on after the finger lifts: a faint, narrower tail
    if (ringing && ringEnd(n) > endOf(n)) {
      const top = Math.max(headerH, yOf(ringEnd(n)));
      const bottom = Math.min(kbTop - 4, yOf(endOf(n)));
      if (bottom > top && bottom > headerH) {
        ctx.fillStyle = faint(colour(n), THEME.bg, 0.7);
        ctx.fillRect(x0 + inset + 2, top, x1 - x0 - 2 * inset - 4, bottom - top);
      }
    }
    if (endOf(n) <= t) continue; // the key is already up: only its ringing shows
    let yTop = Math.max(headerH, yOf(endOf(n)));
    const yBot = Math.min(kbTop - 4, yOf(n.onset));
    if (yBot - yTop < 3) yTop = yBot - 3;
    if (yBot <= headerH) continue;
    if (look("rounded")) {
      // a bar cut off by the header or the keyboard keeps square ends there
      roundedBar(ctx, x0 + inset, yTop, x1 - x0 - 2 * inset, yBot - yTop, colour(n), Math.max(2, Math.round(H * 0.006)),
        yOf(endOf(n)) >= headerH, yOf(n.onset) <= kbTop - 4);
      continue;
    }
    ctx.fillStyle = darken(colour(n));
    ctx.fillRect(x0 + inset, yTop, x1 - x0 - 2 * inset, yBot - yTop);
    ctx.fillStyle = colour(n);
    ctx.fillRect(x0 + inset + 1, yTop + 1, x1 - x0 - 2 * inset - 2, yBot - yTop - 2);
  }

  // glow: light above the hit line at each sounding key (before the keyboard and the red line, which stay on top)
  if (look("glow")) {
    const spread = (W / layout.whites.length) * 1.4;
    for (const n of visible) {
      if (n.onset > t || endOf(n) <= t) continue;
      const strength = Math.min(1, (0.35 + 0.85 * Math.exp(-(t - n.onset) / 0.25)) * Math.min(1, (endOf(n) - t) / 0.15));
      const [x0, x1] = layout.span(n.pitch);
      glow(ctx, (x0 + x1) / 2, kbTop - 4, spread + (x1 - x0) / 2, Math.round(H * 0.12), colour(n), strength);
    }
  }

  // your recorded take over the song: missed song notes outlined, your notes as thin bars
  if (take) {
    const span = (n) => {
      let yTop = Math.max(headerH, yOf(endOf(n)));
      const yBot = Math.min(kbTop - 4, yOf(n.onset));
      if (yBot - yTop < 3) yTop = yBot - 3;
      return yBot > headerH && n.onset < t + lookahead && endOf(n) > t ? [yTop, yBot] : null;
    };
    ctx.lineWidth = 2;
    ctx.strokeStyle = TAKE_COLOURS.missed;
    for (const n of take.missed) {
      const ys = span(n);
      if (!ys || n.pitch < LOWEST || n.pitch > HIGHEST) continue;
      const [x0, x1] = layout.span(n.pitch);
      ctx.strokeRect(x0 + 2, ys[0] + 1, x1 - x0 - 4, ys[1] - ys[0] - 2);
    }
    for (const n of take.notes) {
      const ys = span(n);
      if (!ys || n.pitch < LOWEST || n.pitch > HIGHEST) continue;
      const [x0, x1] = layout.span(n.pitch);
      const w = Math.max(3, (x1 - x0) * 0.4);
      const x = (x0 + x1 - w) / 2;
      ctx.fillStyle = THEME.bg; // a dark edge keeps the bar readable over a song bar of any colour
      ctx.fillRect(x - 1, ys[0], w + 2, ys[1] - ys[0]);
      ctx.fillStyle = TAKE_COLOURS[n.result];
      ctx.fillRect(x, ys[0] + 1, w, ys[1] - ys[0] - 2);
    }
  }

  // live page: what you play rises from the keyboard
  if (liveMode) {
    for (const bar of risingBars(live.history, live.now, kbTop, headerH, pps)) {
      if (bar.pitch < LOWEST || bar.pitch > HIGHEST) continue;
      const [x0, x1] = layout.span(bar.pitch);
      const inset = isBlack(bar.pitch) ? 2 : 3;
      ctx.fillStyle = darken(LIVE_COLOUR);
      ctx.fillRect(x0 + inset, bar.yTop, x1 - x0 - 2 * inset, bar.yBot - bar.yTop);
      ctx.fillStyle = LIVE_COLOUR;
      ctx.fillRect(x0 + inset + 1, bar.yTop + 1, x1 - x0 - 2 * inset - 2, bar.yBot - bar.yTop - 2);
    }
  }

  // keyboard. A key is coloured by the song, by you, or split when both: the song's colour on
  // top and yours on the lower part of the key.
  const songLit = new Map(); // pitch -> colour of the song note whose key is down now
  const songRing = new Map(); // pitch -> colour of a note only ringing now (key up, pedal down): a faint tint
  for (const n of visible) {
    if (n.onset > t) continue;
    if (endOf(n) > t) songLit.set(n.pitch, colour(n));
    else if (ringing && ringEnd(n) > t) songRing.set(n.pitch, colour(n));
  }
  const yours = new Map(); // pitch -> colour of your press (held, or ringing under your pedal)
  if (live) {
    for (const p of live.sustained) yours.set(p, LIVE_SUSTAIN_COLOUR);
    for (const p of live.held.keys()) yours.set(p, LIVE_COLOUR);
  }
  for (const p of hear ?? []) yours.set(p, REFERENCE_COLOUR);
  const sink = look("press") ? Math.max(4, Math.round(kbH * 0.05)) : 0; // how far a held key sinks
  ctx.fillStyle = THEME.whiteKey;
  ctx.fillRect(0, kbTop, W, kbH);
  ctx.fillStyle = THEME.whiteShade;
  ctx.fillRect(0, H - Math.round(kbH * 0.06), W, Math.round(kbH * 0.06));
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  ctx.font = `${Math.max(9, Math.round(H * 0.014))}px ${FONT}`;
  for (const p of layout.whites) {
    const [x0, x1] = layout.span(p);
    const song = songLit.get(p);
    const you = yours.get(p);
    if (!song && songRing.has(p)) {
      ctx.fillStyle = faint(songRing.get(p), THEME.whiteKey, 0.6);
      ctx.fillRect(x0 + 2, kbTop, x1 - x0 - 2, kbH);
    }
    if (song) {
      ctx.fillStyle = song;
      ctx.fillRect(x0 + 2, kbTop, x1 - x0 - 2, kbH);
      if (sink) {
        // the key sinks: a shadow where its top edge was, fading into the key's colour
        ctx.fillStyle = PRESS_SHADE;
        ctx.fillRect(x0 + 2, kbTop, x1 - x0 - 2, sink);
        ctx.fillStyle = hexOf(mixRgb(rgbOf(PRESS_SHADE), rgbOf(song), 0.5));
        ctx.fillRect(x0 + 2, kbTop + sink, x1 - x0 - 2, sink);
      }
    }
    if (you) {
      const top = song ? kbTop + blackH + 2 : kbTop; // below the black keys when split
      ctx.fillStyle = you;
      ctx.fillRect(x0 + 2, top, x1 - x0 - 2, H - top);
    }
    if (!song && !you && p % 12 === 0) {
      ctx.fillStyle = THEME.textDim;
      ctx.fillText(`C${Math.floor(p / 12) - 1}`, (x0 + x1) / 2, H - Math.round(kbH * 0.1));
    }
    ctx.fillStyle = THEME.keyGap;
    ctx.fillRect(x0, kbTop, 2, kbH);
  }
  for (const p of layout.blacks) {
    const [x0, x1] = layout.span(p);
    const song = songLit.get(p);
    const you = yours.get(p);
    ctx.fillStyle = THEME.blackEdge;
    ctx.fillRect(x0, kbTop, x1 - x0, blackH);
    ctx.fillStyle = song || (songRing.has(p) ? faint(songRing.get(p), THEME.blackKey, 0.5) : THEME.blackKey);
    ctx.fillRect(x0 + 2, kbTop, x1 - x0 - 4, blackH - 4);
    if (song && sink) {
      // a held black key's back end drops out of sight, showing the white keys behind it
      ctx.fillStyle = THEME.whiteShade;
      ctx.fillRect(x0, kbTop, x1 - x0, sink);
    }
    if (you) {
      const top = song ? kbTop + Math.round(blackH * 0.5) : kbTop; // lower half when split
      ctx.fillStyle = you;
      ctx.fillRect(x0 + 2, top, x1 - x0 - 4, kbTop + blackH - 4 - top);
    }
  }
  // hit line: stays red where you play (only the keys show your presses); the song's white
  // keys glow in their colour, as in the video
  ctx.fillStyle = THEME.hit;
  ctx.fillRect(0, kbTop - 4, W, 4);
  for (const [p, c] of songLit) {
    if (isBlack(p)) continue;
    const [x0, x1] = layout.span(p);
    ctx.fillStyle = c;
    ctx.fillRect(x0 + 2, kbTop - 4, x1 - x0 - 2, 4);
  }

  // practice mode: a pulsing outline around each key still to be played
  if (practice && practice.missing.length) {
    ctx.fillStyle = `rgba(${PRACTICE_RGB}, ${(0.45 + 0.55 * practice.pulse).toFixed(2)})`;
    const b = 3; // outline width
    for (const p of practice.missing) {
      if (p < LOWEST || p > HIGHEST) continue;
      const [x0, x1] = layout.span(p);
      const left = isBlack(p) ? x0 : x0 + 2;
      const bottom = isBlack(p) ? kbTop + blackH : H;
      ctx.fillRect(left, kbTop, x1 - left, b);
      ctx.fillRect(left, bottom - b, x1 - left, b);
      ctx.fillRect(left, kbTop, b, bottom - kbTop);
      ctx.fillRect(x1 - b, kbTop, b, bottom - kbTop);
    }
  }

  if (look("sparks")) sparks(ctx, song, t, layout, kbTop, H, shown, colour);

  // upcoming chord markers
  const markerSize = Math.max(11, Math.round(H * 0.026));
  ctx.font = `bold ${markerSize}px ${FONT}`;
  ctx.textAlign = "left";
  ctx.textBaseline = "bottom";
  const first = lowerBound(song.chords, t + 1e-9, (c) => c.start);
  for (let i = first; i < song.chords.length && song.chords[i].start < t + lookahead; i++) {
    const c = song.chords[i];
    if (c.label === NO_CHORD) continue;
    const y = yOf(c.start);
    if (y - markerSize - 8 < headerH || y >= kbTop - 4) continue;
    const w = ctx.measureText(c.label).width + 12;
    ctx.fillStyle = "rgba(0,0,0,0.65)";
    ctx.fillRect(8, y - markerSize - 8, w, markerSize + 6);
    ctx.fillStyle = THEME.textDim;
    ctx.fillRect(0, y, Math.round(W * 0.02), 1);
    ctx.fillStyle = THEME.text;
    ctx.fillText(c.label, 14, y - 4);
    if (hits) hits.push({ x0: 8, y0: y - markerSize - 8, x1: 8 + w, y1: y - 2, chord: c });
  }

  drawHeader(ctx, song, t, W, H, headerH, live, liveMode, hits);
}

function drawHeader(ctx, song, t, W, H, headerH, live, liveMode, hits) {
  ctx.fillStyle = THEME.headerBg;
  ctx.fillRect(0, 0, W, headerH);
  ctx.fillStyle = THEME.rule;
  ctx.fillRect(0, headerH - 1, W, 1);
  // text scales with the smaller of height and width, with readable minimums for narrow windows
  const u = Math.min(H, W);
  const px = (f, min) => Math.max(min, Math.round(u * f));
  const margin = Math.max(8, Math.round(W * 0.0125));
  // live page: the big chord is yours; song page: the song's chord, with yours in the centre
  const { current, next } = liveMode ? { current: null, next: null } : chordAt(song.chords, t);
  const hasChord = liveMode ? Boolean(live.chord) : current && current.label !== NO_CHORD;
  const label = hasChord ? (liveMode ? live.chord : current.label) : "–";
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  ctx.font = `bold ${px(0.07, 24)}px ${FONT}`;
  ctx.fillStyle = !hasChord ? THEME.textDim : liveMode ? LIVE_COLOUR : THEME.text;
  ctx.fillText(label, margin, headerH / 2);
  let leftEnd = margin + Math.max(ctx.measureText(label).width, u * 0.26);
  if (hits && hasChord && !liveMode) hits.push({ x0: margin, y0: 0, x1: leftEnd, y1: headerH, chord: current });
  if (next) {
    const x = leftEnd + W * 0.01;
    ctx.fillStyle = THEME.textDim;
    ctx.font = `${px(0.018, 10)}px ${FONT}`;
    ctx.fillText("next", x, headerH * 0.3);
    ctx.font = `bold ${px(0.038, 15)}px ${FONT}`;
    ctx.fillText(next.label, x, headerH * 0.64);
    leftEnd = x + ctx.measureText(next.label).width;
    if (hits) hits.push({ x0: x, y0: 0, x1: leftEnd, y1: headerH, chord: next });
  }

  // right side: title and info, each only if it fits
  const title = liveMode ? "Live" : song.title;
  const info = liveMode
    ? live.status || ""
    : [song.key, song.tempo ? `${Math.round(song.tempo)} BPM` : null, song.meter ? `${song.meter}/4` : null]
        .filter(Boolean)
        .join("  ·  ");
  ctx.textAlign = "right";
  let rightStart = W - margin;
  const titleFont = `bold ${px(0.026, 13)}px ${FONT}`;
  const infoFont = `${px(0.021, 11)}px ${FONT}`;
  ctx.font = titleFont;
  const titleW = ctx.measureText(title).width;
  ctx.font = infoFont;
  const infoW = ctx.measureText(info).width;
  if (W - margin - Math.max(titleW, infoW) > leftEnd + 24) {
    ctx.font = titleFont;
    ctx.fillStyle = THEME.text;
    ctx.fillText(title, W - margin, headerH * 0.36);
    ctx.font = infoFont;
    ctx.fillStyle = THEME.textDim;
    ctx.fillText(info, W - margin, headerH * 0.68);
    rightStart = W - margin - Math.max(titleW, infoW);
  }

  // centre, each part only if it fits: your chord while playing along a song, then the pedal
  // (the song's pedal on a song page, yours on the live page)
  ctx.textAlign = "left";
  const youFont = `${px(0.018, 10)}px ${FONT}`;
  const youChordFont = `bold ${px(0.038, 15)}px ${FONT}`;
  const pedalFont = `bold ${px(0.02, 10)}px ${FONT}`;
  const yours = live && !liveMode && live.chord ? live.chord : null;
  let youW = 0;
  if (yours) {
    ctx.font = youFont;
    youW = ctx.measureText("you").width + 8;
    ctx.font = youChordFont;
    youW += ctx.measureText(yours).width;
  }
  ctx.font = pedalFont;
  const pedalW = ctx.measureText("PEDAL").width;
  const room = rightStart - leftEnd - 32;
  const showPedal = room > (yours ? youW + 24 : 0) + pedalW;
  const groupW = (yours && room > youW ? youW : 0) + (showPedal ? pedalW + (yours ? 24 : 0) : 0);
  let x = (leftEnd + rightStart) / 2 - groupW / 2;
  if (yours && room > youW) {
    ctx.font = youFont;
    ctx.fillStyle = THEME.textDim;
    ctx.fillText("you", x, headerH / 2);
    x += ctx.measureText("you").width + 8;
    ctx.font = youChordFont;
    ctx.fillStyle = LIVE_COLOUR;
    ctx.fillText(yours, x, headerH / 2);
    x += ctx.measureText(yours).width + 24;
  }
  if (showPedal) {
    const pedalDown = liveMode ? live.pedal : song.pedals.some((p) => p.onset <= t && p.offset > t);
    ctx.font = pedalFont;
    ctx.fillStyle = !pedalDown ? THEME.rule : liveMode ? LIVE_COLOUR : THEME.hit;
    ctx.fillText("PEDAL", x, headerH / 2);
  }
}

/** Wire up the page: canvas, audio clock, controls and keyboard shortcuts. */
export function start() {
  const $ = (id) => document.getElementById(id);
  const baseScore = JSON.parse($("score-data").textContent); // as written; the song below is what is shown (another key, part of it)
  const song = prepareSong(baseScore);
  const audio = $("audio");
  const canvas = $("stage");
  const ctx = canvas.getContext("2d");
  const params = new URLSearchParams(location.search);
  const state = {
    t: Math.max(0, parseFloat(params.get("t")) || 0),
    lookahead: 2.5,
    hands: { L: true, R: true },
    loop: { a: null, b: null },
    silent: false, // no playable audio: run on the wall clock instead
    playing: false,
    lastAudio: -1,
    lastNow: 0,
    dragging: false,
    live: createLive(),
    pianoName: "", // connected MIDI input
    computerKeys: false,
    practice: null, // Practice while practice mode is on
    held: false, // playback paused by practice mode, to resume once the keys are played
    pianoPlays: handsFor("off"), // hands the connected piano plays along
    wasPlaying: false,
    lastFrame: 0, // when the last animation frame was drawn (performance.now)
    session: null, // the practice session being recorded for the app's history
    click: null, // the beat click: {ctx: AudioContext, until: song time clicks are scheduled up to}
    rec: null, // while recording your playing: {recorder, events, started, wall}
    take: null, // the last recording compared with the song (compareTake)
    showTake: true,
    sound: "recording", // or "hands": the song re-played, one track per hand; or "notes": its notes played live
    soundBefore: null, // the sound to go back to when the key is the original again
    shift: 0, // semitones the song is moved
    show: "all", // or "melody" | "bass": the part of the song shown
    tracks: null, // the hand tracks once used: {L: {el: Audio, fixedAt: ms last put in place}, R: …}
    hear: null, // keys the player is sounding itself: {pitches, until: performance.now() they stop}
    hearFirst: false, // practice mode plays each step once before it waits for you
    heardStep: -1, // index of the practice step already played for you
    backing: null, // while the chords play along: {notes, pedals} for the scheduler
    looks: new Set(), // the optional effects switched on (see parseLooks)
    ringing: true, // show notes the pedal keeps sounding after the finger lifts (faint)
  };
  let W = 0;
  let H = 0;
  let layout = null;
  const livePage = song.notes.length === 0;
  let flats = keyUsesFlats(song.key);
  document.body.classList.toggle("live-page", livePage);
  document.title = `${livePage ? "Live" : song.title} · pianoviz`;
  $("seek").max = song.duration;
  $("library-link").hidden = !params.has("app"); // opened from the pianoviz app: a way back to the library
  $("library-link").href = "/app/library.html"; // (players written before the app had a Home page say "/")
  $("library-link").textContent = "← Songs";
  // ?keys=60,64,67 holds those keys from the start (screenshots, tests)
  for (const p of (params.get("keys") || "").split(",").map(Number).filter((p) => p >= LOWEST && p <= HIGHEST)) {
    applyMidi(state.live, { type: "on", pitch: p, velocity: 80 }, performance.now() / 1000);
  }

  // --- MIDI piano (Web MIDI) and computer keyboard -------------------------------------------
  const midi = { access: null, input: null, output: null };
  // the song's notes for the chosen hands, sent to the piano's own sound
  const scheduler = new PianoScheduler(
    (bytes, at) => midi.output?.send(bytes, at),
    () => midi.output?.clear?.(),
  );

  // reference sounds (reference.js): on the piano when connected, else a plain tone through the laptop
  const laptop = new LaptopPiano();
  const sounder = {
    send: (bytes, at) => (midi.output ? midi.output.send(bytes, at) : laptop.send(bytes, at)),
    clear: () => (midi.output ? midi.output.clear?.() : laptop.clear()),
  };
  const backing = new PianoScheduler(sounder.send, sounder.clear); // the song's chords as block chords
  const bothHands = handsFor("both");
  // "Sound: Notes": every note of the song played live. The laptop has no pedal, so there a note lasts as
  // long as it was sounding; a piano gets the key-up and its own pedal (as the scheduler above)
  const notesPlay = new PianoScheduler(sounder.send, sounder.clear, { endOf: (n) => (midi.output ? (n.press ?? n.offset) : n.offset) });

  /** Silence anything the piano was playing for the song (pause, seek, menu change...). */
  function stopPiano() {
    if (scheduler.sentNotes.size || scheduler.sentPedals.size) scheduler.stop();
    if (backing.sentNotes.size) backing.stop();
    if (notesPlay.sentNotes.size || notesPlay.sentPedals.size) notesPlay.stop();
  }

  function setMidiState(status) {
    document.body.dataset.midi = status; // lets tests and debugging see the MIDI state
    const connected = status === "connected";
    document.body.classList.toggle("piano-connected", connected);
    $("piano-plays").disabled = !(connected && midi.output);
    if (connected) {
      // the computer keys only stand in for a missing piano
      state.computerKeys = false;
      $("computer-keys").checked = false;
    }
    const text = {
      unsupported: "No MIDI in this browser (use Chrome or Edge)",
      "needs-click": "Piano: not connected",
      connected: `Piano: ${state.pianoName}`,
      "no-device": "Piano: none found (plugged in and switched on?)",
      denied: "Piano: permission denied",
    }[status];
    $("piano-status").textContent = text;
    $("piano-status").classList.toggle("connected", status === "connected");
    $("piano-connect").hidden = status === "connected" || status === "unsupported";
  }

  // every key you play, from the piano or the computer keyboard: live display and practice mode
  function handleKey(msg) {
    applyMidi(state.live, msg, performance.now() / 1000);
    if (msg && msg.type === "on" && state.practice) {
      state.practice.press(msg.pitch, state.t, songHasPitchNear(song, msg.pitch, state.t));
      state.session?.clock.tick(performance.now() / 1000, true); // you're at the piano
    }
    if (msg && state.rec) {
      const bytes = messageBytes(msg);
      if (bytes) state.rec.recorder.add(bytes, performance.now()); // real time, for the .mid file
      if (msg.type === "on" || msg.type === "off") state.rec.events.push({ ...msg, t: state.t }); // song time
    }
  }

  // --- recording your playing ("a take"), compared with the song ----------------------------
  /** The hands you play: practice mode's, else those the piano isn't playing, else the ones shown. */
  function comparedHands() {
    if (state.practice) return handsFor($("practice").value);
    const p = state.pianoPlays;
    if (p.L !== p.R) return { L: !p.L, R: !p.R };
    return { ...state.hands };
  }

  function bytesToBase64(bytes) {
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }

  function startRecording() {
    const recorder = new Recorder();
    recorder.begin(performance.now());
    state.rec = { recorder, events: [], started: Date.now() / 1000, wall: performance.now(), fromT: state.t };
    $("record").textContent = "■ Stop";
    $("record").classList.add("on");
    $("take-info").textContent = "Recording… play along";
  }

  function stopRecording() {
    const rec = state.rec;
    state.rec = null;
    $("record").textContent = "● Record";
    $("record").classList.remove("on");
    const notes = takeNotes(rec.events, state.t);
    const comparison = livePage ? (notes.length ? { comparable: false, played: notes.length } : null)
      : compareTake(song.notes, notes, comparedHands(), { from: rec.fromT, to: state.t });
    state.take = comparison;
    state.showTake = true;
    $("take-info").textContent = takeSummary(comparison);
    $("take-toggle").hidden = !comparison?.comparable;
    $("take-toggle").textContent = "Hide my take";
    if (!notes.length) return;
    const midi = rec.recorder.end();
    const link = $("take-download");
    if (link.href) URL.revokeObjectURL(link.href);
    link.href = URL.createObjectURL(new Blob([midi], { type: "audio/midi" }));
    link.download = `${song.title || "my playing"} take.mid`;
    link.hidden = inApp; // inside the app the take is kept in the song's history instead
    if (inApp) {
      const c = comparison?.comparable ? comparison : null;
      fetch("/api/recordings", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Pianoviz": "1" },
        body: JSON.stringify({
          song: songId, started: rec.started, seconds: Math.round((performance.now() - rec.wall) / 100) / 10,
          midi: bytesToBase64(midi), notes: notes.length, targets: c?.targets ?? null, hit: c?.hit ?? null,
          on_time: c?.onTime ?? null, extra: c?.extra ?? null, mean_offset: c?.meanOffset ?? null,
          spread: c?.spread ?? null,
        }),
      }).then((r) => r.ok && ($("take-info").textContent += " · saved in your history")).catch(() => {});
    }
  }

  $("record").addEventListener("click", () => (state.rec ? stopRecording() : startRecording()));
  $("click").addEventListener("change", (e) => {
    state.click = e.target.checked ? { ctx: state.click?.ctx ?? new AudioContext(), until: null } : null;
    e.target.blur(); // keep Space for the player
  });
  $("take-toggle").addEventListener("click", () => {
    state.showTake = !state.showTake;
    $("take-toggle").textContent = state.showTake ? "Hide my take" : "Show my take";
  });

  function onMidiMessage(e) {
    handleKey(parseMidi(e.data));
  }

  function attachInput() {
    const port = pickPort([...midi.access.inputs.values()]);
    if (midi.input && midi.input !== port) midi.input.onmidimessage = null;
    midi.input = port;
    state.pianoName = port ? port.name : "";
    if (port) port.onmidimessage = onMidiMessage;
    const output = pickPort([...midi.access.outputs.values()]);
    if (midi.output && midi.output !== output) stopPiano();
    if (output && output !== midi.output) output.send(channelVolume($("piano-volume").value)); // your last setting
    midi.output = output;
    setMidiState(port ? "connected" : "no-device");
  }

  async function connectMidi() {
    try {
      const { access } = await openMidi();
      if (!access) return setMidiState("unsupported");
      midi.access = access;
      access.onstatechange = attachInput; // piano plugged in or out
      attachInput();
    } catch {
      setMidiState("denied");
    }
  }

  if (typeof navigator.requestMIDIAccess !== "function") {
    setMidiState("unsupported");
  } else {
    setMidiState("needs-click");
    // connect without a click only if this page already has MIDI permission
    navigator.permissions?.query({ name: "midi" })
      .then((p) => p.state === "granted" && connectMidi())
      .catch(() => {});
  }
  $("piano-connect").addEventListener("click", connectMidi);
  $("computer-keys").addEventListener("change", (e) => (state.computerKeys = e.target.checked));

  function computerKey(e, down) {
    if (!state.computerKeys || e.ctrlKey || e.metaKey || e.altKey) return false;
    const pitch = COMPUTER_KEYS[e.key.toLowerCase()];
    if (pitch === undefined) return false;
    e.preventDefault();
    if (!e.repeat) handleKey(down ? { type: "on", pitch, velocity: 80 } : { type: "off", pitch });
    return true;
  }

  // --- practice history: kept by the pianoviz app, so only when the player runs inside it ------
  const inApp = params.has("app") && location.pathname.startsWith("/out/");
  const songId = inApp ? decodeURIComponent(location.pathname.slice(5)).replace(/\.html$/, ".score.json") : null;
  if (inApp) import("/app/nav.js").catch(() => {}); // the app's slim side navigation (a song opened on its own has none)

  function saveSession(final = false) {
    const s = state.session;
    const record = s && state.practice && sessionRecord(s, state.practice, {
      speed: speed(), loop: state.loop.a != null ? [state.loop.a, state.loop.b] : null,
    });
    if (!record) return;
    const key = JSON.stringify([record.played, record.wrong, record.skipped, record.seconds, record.speed]);
    if (!final && key === s.savedKey) return;
    s.savedKey = key;
    s.savedAt = performance.now() / 1000;
    fetch("/api/practice", {
      method: "POST", keepalive: true, // still sent when the page is closing
      headers: { "Content-Type": "application/json", "X-Pianoviz": "1" }, body: JSON.stringify(record),
    }).catch(() => {});
  }

  function endSession() {
    saveSession(true);
    state.session = null;
  }

  // --- practice mode ---------------------------------------------------------------------------
  function setPractice(value) {
    endSession();
    state.held = false;
    if (value === "off") {
      state.practice = null;
      return;
    }
    state.practice = new Practice(buildSteps(song.notes, handsFor(value)));
    state.practice.seek(state.t);
    if (inApp) {
      const now = performance.now() / 1000;
      state.session = {
        id: crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`, song: songId, hand: value,
        started: Date.now() / 1000, clock: new SessionClock(now), savedKey: null, savedAt: now,
      };
    }
  }
  $("practice").addEventListener("change", (e) => {
    setPractice(e.target.value);
    e.target.blur(); // keep Space / Enter for the player
  });
  if (["R", "L", "both"].includes(params.get("practice"))) {
    $("practice").value = params.get("practice"); // ?practice=R opens with practice on
    setPractice(params.get("practice"));
  }

  // --- reference sounds: click a key or a chord, hear the next practice step, the chords as backing ---
  const hits = []; // the chords drawn as clickable areas, filled by drawFrame

  /** Sound these keys now, on the piano or the laptop, and light them while they ring. */
  function hear(pitches, { velocity = 80, length = 0.8 } = {}) {
    if (!pitches.length) return;
    const at = performance.now();
    for (const p of pitches) {
      sounder.send([0x90, p, velocity], at);
      sounder.send([0x80, p, 0], at + length * 1000);
    }
    state.hear = { pitches, until: at + length * 1000 };
  }

  /** Playback started or jumped into the middle of a chord: it sounds from here, not from its next strike. */
  function joinBacking(t, rate) {
    const now = performance.now();
    for (const i of heldAt(state.backing.notes, t)) {
      const n = state.backing.notes[i];
      backing.sentNotes.add(i); // so that stopping the piano also stops these
      sounder.send([0x90, n.pitch, n.velocity], now);
      sounder.send([0x80, n.pitch, 0], now + ((n.offset - t) / rate) * 1000);
    }
  }

  /** What practice mode is waiting for, else the song's chord at this moment. */
  function hearNow() {
    const step = state.practice?.waiting ? state.practice.current : null;
    if (step) hear([...step.pitches].sort((a, b) => a - b), { velocity: 75, length: 0.9 });
    else hear(chordPitches(chordAt(song.chords, state.t).current), { velocity: 70, length: 1.4 });
  }

  function pointerHit(e) {
    const r = canvas.getBoundingClientRect();
    const x = e.clientX - r.left;
    const y = e.clientY - r.top;
    const chord = chordHitAt(hits, x, y);
    if (chord) return { chord };
    const { kbTop, blackH } = frameGeometry(H);
    return { key: keyAt(layout, kbTop, blackH, x, y) };
  }
  canvas.title = "Click a key or a chord to hear it";
  canvas.addEventListener("pointerdown", (e) => {
    const { chord, key } = pointerHit(e);
    if (chord) hear(chordPitches(chord), { velocity: 70, length: 1.4 });
    else if (key != null) hear([key]);
  });
  canvas.addEventListener("pointermove", (e) => {
    const { chord, key } = pointerHit(e);
    canvas.style.cursor = chord || key != null ? "pointer" : "";
  });
  $("hear-first").addEventListener("change", (e) => {
    state.hearFirst = e.target.checked;
    state.heardStep = -1;
    laptop.prepare(); // a click now lets the browser play sound later
    e.target.blur();
  });
  $("backing").addEventListener("change", (e) => {
    stopPiano(); // start or stop at the song's time, not part way through what was scheduled
    state.backing = e.target.checked ? { notes: backingNotes(song), pedals: [] } : null;
    laptop.prepare();
    e.target.blur();
  });

  // --- the piano plays along, and the recording's volume ---------------------------------------
  $("piano-plays").addEventListener("change", (e) => {
    stopPiano();
    state.pianoPlays = handsFor(e.target.value);
    e.target.blur();
  });
  $("rec-volume").addEventListener("input", (e) => (audio.volume = parseFloat(e.target.value)));
  // the piano's volume for the notes sent to it; remembered across pages (if the browser allows)
  try {
    $("piano-volume").value = localStorage.getItem("pianoviz.pianoVolume") ?? $("piano-volume").value;
  } catch {}
  $("piano-volume").addEventListener("input", (e) => {
    midi.output?.send(channelVolume(e.target.value));
    try {
      localStorage.setItem("pianoviz.pianoVolume", e.target.value);
    } catch {}
  });
  // --- looks: glow, key press, sparks, rounded bars, loudness colour (as in the animation examples) ---
  const lookMenu = $("look");
  const lookParam = params.get("looks"); // ?looks=glow,sparks tries any combination
  let lookSaved = null;
  try {
    lookSaved = localStorage.getItem("pianoviz.look");
  } catch {}
  const lookChoice = lookParam ?? lookSaved;
  if (lookChoice != null) {
    state.looks = parseLooks(lookChoice);
    if (![...lookMenu.options].some((o) => o.value === lookChoice)) lookMenu.add(new Option("Custom", lookChoice));
    lookMenu.value = lookChoice;
  }
  lookMenu.addEventListener("change", (e) => {
    state.looks = parseLooks(e.target.value);
    try {
      localStorage.setItem("pianoviz.look", e.target.value);
    } catch {}
    e.target.blur();
  });

  // --- ringing: bright while a key is down, faint while the pedal keeps the note sounding ---------
  $("ringing-label").hidden = livePage || !song.hasRinging;
  try {
    state.ringing = localStorage.getItem("pianoviz.ringing") !== "off";
  } catch {}
  $("ringing").checked = state.ringing;
  $("ringing").addEventListener("change", (e) => {
    state.ringing = e.target.checked;
    try {
      localStorage.setItem("pianoviz.ringing", state.ringing ? "on" : "off");
    } catch {}
    e.target.blur();
  });

  // --- the sound: the recording, or the song re-played with one track per hand ------------------
  // (a recording can't be split by hand; the re-played song can, so a hand switched off goes quiet)
  const handTracks = JSON.parse($("hand-tracks").textContent || "{}");
  $("sound-label").hidden = livePage;
  if (!(handTracks.L && handTracks.R)) $("sound").querySelector("[value=hands]").disabled = true; // no track per hand written for this song
  $("sound").addEventListener("change", (e) => {
    state.soundBefore = null; // your own choice now
    setSound(e.target.value);
    describeView();
    try {
      localStorage.setItem("pianoviz.sound", e.target.value);
    } catch {}
    e.target.blur();
  });
  try {
    const saved = localStorage.getItem("pianoviz.sound");
    if (!$("sound-label").hidden && (saved === "notes" || (saved === "hands" && !$("sound").querySelector("[value=hands]").disabled))) {
      $("sound").value = saved;
      setSound(saved);
    }
  } catch {}

  function setSound(sound) {
    if (sound === "hands" && !state.tracks) {
      state.tracks = {};
      for (const hand of ["L", "R"]) {
        const el = new Audio(handTracks[hand]);
        el.preload = "auto";
        el.preservesPitch = true;
        el.addEventListener("error", () => {
          $("sound").value = "recording";
          $("sound").querySelector("[value=hands]").disabled = true;
          setSound("recording");
        });
        state.tracks[hand] = { el, fixedAt: -Infinity };
      }
    }
    state.sound = sound;
    audio.muted = sound !== "recording"; // still playing: the recording stays the clock
    if (sound !== "hands") for (const { el } of Object.values(state.tracks ?? {})) el.pause();
    stopPiano(); // whatever was sounding for the old choice stops; the new one starts at the next frame
  }

  // --- another key, or only part of the song: rebuilt from the song as it was written -------------
  function describeView() {
    const parts = [];
    if (state.shift) {
      parts.push(shiftText(state.shift));
      if (song.lostNotes) parts.push(`${song.lostNotes} note${song.lostNotes === 1 ? "" : "s"} off the keyboard`);
      if (state.sound !== "notes") parts.push(`the recording is still in the original ${state.shift % 12 ? "key" : "octave"}`);
      else if (state.soundBefore) parts.push("the notes play instead of the recording");
    }
    if (state.show !== "all") parts.push(state.show === "melody" ? "only the top notes" : "only the lowest notes");
    $("shift-note").textContent = parts.join(" · ");
  }

  function applyView() {
    const { score, lost } = transposeScore(baseScore, state.shift);
    const shifted = prepareSong(score);
    const next = state.show === "all" ? shifted : prepareSong({ ...score, notes: filterNotes(shifted.notes, state.show) });
    Object.assign(song, next, { lostNotes: lost });
    flats = keyUsesFlats(song.key);
    stopPiano();
    state.heardStep = -1;
    if (state.practice) setPractice($("practice").value); // steps from the notes now shown
    if (state.backing) state.backing = { notes: backingNotes(song), pedals: [] };
    describeView();
  }

  $("shift").addEventListener("change", (e) => {
    state.shift = Number(e.target.value);
    if (state.shift !== 0 && state.sound !== "notes") { // the recording cannot be moved to another key: the notes play
      state.soundBefore = state.sound;
      $("sound").value = "notes";
      setSound("notes");
    } else if (state.shift === 0 && state.soundBefore) {
      $("sound").value = state.soundBefore;
      setSound(state.soundBefore);
      state.soundBefore = null;
    }
    applyView();
    e.target.blur();
  });
  $("show").addEventListener("change", (e) => {
    state.show = e.target.value;
    applyView();
    e.target.blur();
  });

  /** Keep each hand's track in step with the song, at its speed and volume, quiet if its hand is off. */
  function syncTracks(t, playing) {
    const rate = state.silent ? speed() : audio.playbackRate;
    const nowMs = performance.now();
    for (const [hand, track] of Object.entries(state.tracks)) {
      const el = track.el;
      if (el.playbackRate !== rate) el.playbackRate = rate;
      if (el.volume !== audio.volume) el.volume = audio.volume;
      el.muted = !state.hands[hand];
      const action = trackAction(playing, t, el, nowMs - track.fixedAt);
      if (action === "pause") el.pause();
      if (action === "start" || action === "seek") {
        el.currentTime = t;
        track.fixedAt = nowMs;
      }
      if (action === "start") el.play().catch(() => {});
    }
  }

  window.addEventListener("pagehide", stopPiano); // never leave the piano holding notes
  window.addEventListener("pagehide", endSession); // back to the library, or the app closing
  window.addEventListener("keyup", (e) => computerKey(e, false));

  function liveFrame(nowS) {
    const live = state.live;
    // forget notes that have risen off the screen
    live.history = live.history.filter((n) => n.offset === null || nowS - n.offset < state.lookahead + 1);
    const status = [state.pianoName && `Piano: ${state.pianoName}`, state.computerKeys && "computer keys on"]
      .filter(Boolean).join("  ·  ") || "Connect your piano or turn on computer keys";
    return { ...live, chord: liveChord(live, flats), status, now: nowS };
  }

  function resize() {
    const r = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(r.width * dpr);
    canvas.height = Math.round(r.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    W = r.width;
    H = r.height;
    layout = keyboardLayout(Math.round(W));
  }

  function isPlaying() {
    return state.silent ? state.playing : !audio.paused;
  }

  function now(ts) {
    if (state.silent) {
      // frames and the background tick take their times slightly apart: never step backwards
      const elapsed = Math.max(0, ts - state.lastNow) / 1000;
      if (state.playing) state.t = Math.min(song.duration, state.t + elapsed * speed());
      state.lastNow = Math.max(state.lastNow, ts);
      if (state.t >= song.duration) state.playing = false;
      return state.t;
    }
    if (audio.paused) return state.t;
    // currentTime updates coarsely; interpolate between updates for smooth motion
    if (audio.currentTime !== state.lastAudio) {
      state.lastAudio = audio.currentTime;
      state.lastNow = ts;
    }
    state.t = Math.min(state.lastAudio + ((ts - state.lastNow) / 1000) * audio.playbackRate, state.lastAudio + 0.3);
    return state.t;
  }

  /** Position playback at t (practice mode keeps its place). */
  function moveTo(t) {
    state.t = Math.min(Math.max(0, t), song.duration);
    state.lastAudio = -1;
    if (!state.silent && audio.readyState >= 1) audio.currentTime = state.t;
    for (const track of Object.values(state.tracks ?? {})) track.fixedAt = -Infinity; // follow at once
  }

  /** Jump to t: playback, practice mode and the piano all continue from there. */
  function seek(t) {
    stopPiano();
    moveTo(t);
    state.practice?.seek(state.t);
  }

  function speed() {
    return parseFloat($("speed").value);
  }

  function startPlayback() {
    if (state.silent) {
      state.playing = true;
      state.lastNow = performance.now();
    } else {
      audio.play().catch(() => {
        goSilent();
        startPlayback();
      });
    }
  }

  function pausePlayback() {
    if (state.silent) state.playing = false;
    else audio.pause();
  }

  function togglePlay() {
    state.held = false; // your play / pause overrides practice mode's automatic resume
    if (isPlaying()) pausePlayback();
    else startPlayback();
  }

  function goSilent() {
    state.silent = true;
    $("audio-note").hidden = false;
    document.body.dataset.audio = "silent";
  }

  function setLoop(which) {
    state.loop[which] = state.t;
    if (state.loop.a != null && state.loop.b != null && state.loop.b <= state.loop.a) state.loop.b = null;
  }

  function updateControls(t) {
    $("play").textContent = isPlaying() ? "❚❚" : "▶";
    $("time").textContent = `${fmtTime(t)} / ${fmtTime(song.duration)}`;
    if (!state.dragging) $("seek").value = t;
    const { a, b } = state.loop;
    $("loop-info").textContent = a == null ? "" : `loop ${fmtTime(a)} – ${b == null ? "…" : fmtTime(b)}`;
    $("loop-a").classList.toggle("on", a != null);
    $("loop-b").classList.toggle("on", b != null);
    $("practice-info").textContent = practiceInfo(state.practice, flats);
  }

  /** Everything but drawing: the clock, the loop, practice mode and the piano. Returns the time. */
  function step(ts) {
    let t = now(ts);
    const jump = loopJump(t, state.loop);
    if (jump !== null) {
      seek(jump);
      t = jump;
    }
    // practice mode: hold at each step until its keys are played, then carry on
    if (state.practice) {
      const waiting = state.practice.update(t);
      if (waiting && isPlaying()) {
        pausePlayback();
        // just after the step's last note starts, so all of its keys are lit
        moveTo((state.practice.current.last ?? state.practice.current.time) + 0.001);
        t = state.t;
        state.held = true;
      } else if (!waiting && state.held) {
        state.held = false;
        startPlayback();
      }
    }
    // hear first: practice mode plays the step it is holding at, once, before you play it
    if (state.practice?.waiting) {
      if (state.hearFirst && state.heardStep !== state.practice.index) {
        state.heardStep = state.practice.index;
        hearNow();
      }
    } else {
      state.heardStep = -1;
    }
    // the piano plays the chosen hands while the song plays, and stops whenever it stops
    const playing = isPlaying();
    if (state.wasPlaying && !playing) stopPiano();
    state.wasPlaying = playing;
    if (state.sound === "hands") syncTracks(t, playing);
    if (playing && midi.output && (state.pianoPlays.L || state.pianoPlays.R)) {
      const rate = state.silent ? speed() : audio.playbackRate;
      scheduler.update(song, t, rate, performance.now(), state.pianoPlays);
    }
    if (playing && state.sound === "notes") {
      const rate = state.silent ? speed() : audio.playbackRate;
      notesPlay.update(song, t, rate, performance.now(), state.hands);
    }
    if (playing && state.backing) {
      const rate = state.silent ? speed() : audio.playbackRate;
      if (!backing.sentNotes.size) joinBacking(t, rate);
      backing.update(state.backing, t, rate, performance.now(), bothHands);
    }
    // the beat click: schedule the beats just ahead, in song time (so it follows the speed setting)
    if (state.click && playing) {
      const rate = state.silent ? speed() : audio.playbackRate;
      const ahead = t + CLICK_AHEAD * rate;
      const c = state.click;
      if (c.until == null || c.until < t - 0.1 || c.until > ahead + 0.1) c.until = t; // started, or jumped
      for (const beat of songClicks(song.beats, song.downbeatSet, c.until, ahead)) {
        playClick(c.ctx, c.ctx.currentTime + Math.max(0, (beat.t - t) / rate), beat.accent);
      }
      c.until = ahead;
    } else if (state.click) {
      state.click.until = null;
    }
    if (state.session) {
      const now = ts / 1000;
      state.session.clock.tick(now, isPlaying());
      if (now - state.session.savedAt > SESSION_SAVE_EVERY || state.practice?.finished) saveSession();
    }
    if (!livePage) updateControls(t);
    return t;
  }

  function frame(ts) {
    const t = step(ts);
    state.lastFrame = performance.now();
    const live = liveFrame(ts / 1000);
    const practice = state.practice?.waiting
      ? { missing: state.practice.missing, pulse: 0.5 + 0.5 * Math.sin(ts / 160) }
      : null;
    const take = state.showTake && state.take?.comparable ? state.take : null;
    const sounding = state.hear && performance.now() < state.hear.until ? state.hear.pitches : null;
    drawFrame(ctx, song, t, W, H,
      { layout, lookahead: state.lookahead, hands: state.hands, live, practice, take, hear: sounding, hits, looks: state.looks, ringing: state.ringing });
    requestAnimationFrame(frame);
  }

  audio.addEventListener("loadedmetadata", () => {
    document.body.dataset.audio = "ready"; // lets tests and debugging see that the audio loaded
    seek(state.t);
  });
  audio.addEventListener("error", () => !livePage && goSilent());
  audio.addEventListener("pause", () => (state.t = audio.currentTime));
  if (!audio.getAttribute("src") && !livePage) goSilent();
  audio.preservesPitch = true;

  // drop focus after mouse use so Space always means play/pause, not "press the focused control"
  for (const el of document.querySelectorAll("#controls button, #controls input[type=checkbox]")) {
    el.addEventListener("click", () => el.blur());
  }
  $("play").addEventListener("click", togglePlay);
  $("seek").addEventListener("input", (e) => {
    state.dragging = true;
    seek(parseFloat(e.target.value));
  });
  $("seek").addEventListener("change", () => (state.dragging = false));
  $("speed").addEventListener("change", (e) => {
    stopPiano(); // reschedule at the new speed
    audio.playbackRate = speed();
    e.target.blur(); // keep Space / arrows for the player
  });
  const speedParam = params.get("speed"); // ?speed=0.75 and ?hear=1: how the Practice page opens a song
  if ([...$("speed").options].some((o) => o.value === speedParam)) {
    $("speed").value = speedParam;
    $("speed").dispatchEvent(new Event("change"));
  }
  if (params.get("hear") === "1") {
    $("hear-first").checked = true;
    $("hear-first").dispatchEvent(new Event("change"));
  }
  const shiftParam = Number(params.get("shift")); // ?shift=2 and ?show=melody open the song that way
  if (shiftParam && isShift(shiftParam)) {
    $("shift").value = String(shiftParam);
    $("shift").dispatchEvent(new Event("change"));
  }
  if (["melody", "bass"].includes(params.get("show"))) {
    $("show").value = params.get("show");
    $("show").dispatchEvent(new Event("change"));
  }
  $("loop-a").addEventListener("click", () => setLoop("a"));
  $("loop-b").addEventListener("click", () => setLoop("b"));
  $("loop-clear").addEventListener("click", () => (state.loop = { a: null, b: null }));
  for (const hand of ["L", "R"]) {
    $(`hand-${hand}`).addEventListener("change", (e) => {
      state.hands[hand] = e.target.checked;
      if (state.sound === "notes") stopPiano(); // the notes of a hand switched off go quiet now
    });
  }
  window.addEventListener("keydown", (e) => {
    if (e.target.tagName === "SELECT" || e.target.tagName === "INPUT" && e.target.type !== "checkbox" && e.target.type !== "range") return;
    if (computerKey(e, true) || livePage) return;
    const actions = {
      " ": togglePlay,
      ArrowLeft: () => seek(state.t - 5),
      ArrowRight: () => seek(state.t + 5),
      "[": () => setLoop("a"),
      "]": () => setLoop("b"),
      Escape: () => (state.loop = { a: null, b: null }),
      Enter: () => state.practice?.skip(), // practice: skip a step (e.g. a mis-transcribed note)
      h: hearNow, // the step practice mode waits for, else the chord now
      H: hearNow,
    };
    if (actions[e.key]) {
      e.preventDefault();
      actions[e.key]();
    }
  });
  // the drawing area also changes when the controls bar wraps onto another row (e.g. on connecting the piano)
  if (typeof ResizeObserver === "function") new ResizeObserver(resize).observe(canvas);
  else window.addEventListener("resize", resize);
  resize();
  requestAnimationFrame(frame);
  // Browsers stop animation frames while the page isn't on screen (another tab, minimized,
  // covered). Playback, loops, practice mode and the piano keep going on a background tick.
  backgroundTicker(() => {
    if (performance.now() - state.lastFrame > BACKGROUND_AFTER_MS) step(performance.now());
  });
}

const TRACK_DRIFT = 0.12; // s a hand track may drift from the song before it's put back in place
const TRACK_SETTLE_MS = 1000; // after putting a track in place, give it this long before checking again

/**
 * What a hand track (the song re-played for one hand; an audio element's {paused, currentTime,
 * duration}) must do to follow the song: "pause", "start" (from the song's time), "seek" (it
 * drifted), or null (all is well). A track ends after its hand's last note; past that it rests.
 */
export function trackAction(songPlaying, songTime, track, msSinceFix) {
  const over = songTime >= track.duration; // NaN (not loaded yet) is never over
  if (!songPlaying || over) return track.paused ? null : "pause";
  if (track.paused) return "start";
  return Math.abs(track.currentTime - songTime) > TRACK_DRIFT && msSinceFix > TRACK_SETTLE_MS ? "seek" : null;
}

const BACKGROUND_AFTER_MS = 150; // no animation frame for this long: the page is off screen
const SESSION_SAVE_EVERY = 30; // s between saves of a practice session to the app's history

/**
 * Calls `tick` about every `ms` milliseconds, also while the page is hidden. A hidden page's own
 * timers are slowed to once a second (once a minute after a while); a worker's timer is not.
 */
export function backgroundTicker(tick, ms = 50) {
  try {
    const code = `setInterval(() => postMessage(0), ${ms});`;
    const worker = new Worker(URL.createObjectURL(new Blob([code], { type: "text/javascript" })));
    worker.onmessage = () => tick();
    return () => worker.terminate();
  } catch {
    const id = setInterval(tick, ms); // no workers here: the page's own (throttled) timer
    return () => clearInterval(id);
  }
}

if (typeof document !== "undefined" && document.getElementById("score-data")) start();
