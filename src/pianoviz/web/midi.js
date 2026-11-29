// MIDI for the player: parse what the piano sends, schedule song notes to the piano, and record
// your playing to a standard MIDI file. Talks to the device through the Web MIDI API (Chrome/Edge).

/** Decode one MIDI message into {type: "on"|"off"|"pedal"|"alloff", ...}, or null if irrelevant. */
export function parseMidi(data) {
  const [status = 0, a = 0, b = 0] = data;
  const kind = status & 0xf0;
  if (kind === 0x90 && b > 0) return { type: "on", pitch: a, velocity: b };
  if (kind === 0x80 || (kind === 0x90 && b === 0)) return { type: "off", pitch: a };
  if (kind === 0xb0 && a === 64) return { type: "pedal", down: b >= 64 };
  if (kind === 0xb0 && (a === 120 || a === 123)) return { type: "alloff" };
  return null;
}

/** Ask the browser for MIDI access; resolves to {inputs, outputs} arrays (empty if unsupported). */
export async function openMidi() {
  if (typeof navigator === "undefined" || !navigator.requestMIDIAccess) return { access: null, inputs: [], outputs: [] };
  const access = await navigator.requestMIDIAccess({ sysex: false });
  return { access, inputs: [...access.inputs.values()], outputs: [...access.outputs.values()] };
}

/** Prefer a Roland / FP-10 port, else the first one. */
export function pickPort(ports) {
  return ports.find((p) => /fp-?10|roland/i.test(p.name || "")) || ports[0] || null;
}

function firstAtOrAfter(items, x, key) {
  let lo = 0;
  let hi = items.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (key(items[mid]) < x) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

const handOn = (hands, hand) => (hand ? hands[hand] : hands.L || hands.R);

/** Channel volume (CC7) for the notes sent to the piano: 0..127, finer than the piano's own buttons. */
export function channelVolume(value) {
  return [0xb0, 7, Math.max(0, Math.min(127, Math.round(Number(value) || 0)))];
}

// s of song: the last call's window still counts when it ended this far behind (nothing is skipped); and starting or
// jumping, what was struck this long ago still sounds (late, but not lost when the first call comes a moment after)
const LATE = 0.25;
const MAX_AHEAD = 1.5; // s: the furthest a seldom-called scheduler looks ahead

/**
 * Sends the song's notes for the chosen hands to the piano, a little ahead of time, using the
 * timestamped send of Web MIDI so timing does not depend on the frame rate.
 * `send(bytes, atMs)` is output.send; `clear()` drops anything queued.
 *
 * Every message is sent only shortly before it is due, key-ups and pedal-ups too: the browser can't take a message
 * back (Chrome has no MIDIOutput.clear), so one queued seconds ahead would still lift a key or the pedal after a
 * pause, a jump or in the next song. Starting (or jumping) into the middle of a pedal presses it at once.
 */
export class PianoScheduler {
  constructor(send, clear = () => {}, { endOf = (n) => n.press ?? n.offset } = {}) {
    this.send = send;
    this.clear = clear;
    this.endOf = endOf; // when a note's key comes up (the piano's own pedal holds the sound on)
    this.horizon = 0.3; // seconds of real (wall-clock) time scheduled ahead, at any playback speed
    this.sentNotes = new Set();
    this.sentPedals = new Set();
    this.lifts = []; // key-ups and pedal-ups still to come: {time, bytes}
    this.until = null; // song time up to which everything has been sent
    this.lastNow = null;
  }

  /** Silence the piano and forget what was scheduled (on pause, seek, speed change). */
  stop() {
    this.clear();
    this.send([0xb0, 64, 0]);
    this.send([0xb0, 123, 0]);
    this.sentNotes.clear();
    this.sentPedals.clear();
    this.lifts = [];
    this.until = null;
    this.lastNow = null;
  }

  update(song, t, speed, nowMs, hands) {
    if (!hands.L && !hands.R) return;
    // called seldom (a window in the background gets about one call a second): look further ahead
    const gap = this.lastNow === null ? 0 : (nowMs - this.lastNow) / 1000;
    this.lastNow = nowMs;
    const end = t + Math.min(MAX_AHEAD, Math.max(this.horizon, gap * 1.5)) * speed;
    const at = (time) => nowMs + Math.max(0, ((time - t) / speed) * 1000);
    // carry on where the last call stopped, so nothing falls between two calls; started or jumped: from just before
    const from = this.until !== null && this.until >= t - LATE && this.until <= end ? this.until : t - LATE;
    this.until = end;
    const lift = (upTo) => { // the key-ups and pedal-ups due by `upTo`, in time order
      const due = this.lifts.filter((l) => l.time <= upTo).sort((a, b) => a.time - b.time);
      if (!due.length) return;
      this.lifts = this.lifts.filter((l) => l.time > upTo);
      for (const l of due) this.send(l.bytes, at(l.time));
    };
    const pedals = song.pedals || [];
    const first = firstAtOrAfter(pedals, from, (p) => p.onset);
    const held = pedals[first - 1];
    if (held && held.offset > t + 0.05 && !this.sentPedals.has(first - 1)) { // the pedal is already down here
      lift(t);
      this.sentPedals.add(first - 1);
      this.send([0xb0, 64, 127], nowMs);
      this.lifts.push({ time: held.offset, bytes: [0xb0, 64, 0] });
    }
    const starts = [];
    for (let i = firstAtOrAfter(song.notes, from, (n) => n.onset); i < song.notes.length && song.notes[i].onset < end; i++) {
      if (!this.sentNotes.has(i) && handOn(hands, song.notes[i].hand)) starts.push({ time: song.notes[i].onset, note: i });
    }
    for (let i = first; i < pedals.length && pedals[i].onset < end; i++) {
      if (!this.sentPedals.has(i)) starts.push({ time: pedals[i].onset, pedal: i });
    }
    starts.sort((a, b) => a.time - b.time || (a.pedal !== undefined ? -1 : 1));
    for (const s of starts) {
      lift(s.time);
      if (s.pedal !== undefined) {
        this.sentPedals.add(s.pedal);
        this.send([0xb0, 64, 127], at(s.time));
        this.lifts.push({ time: pedals[s.pedal].offset, bytes: [0xb0, 64, 0] });
        continue;
      }
      const n = song.notes[s.note];
      this.sentNotes.add(s.note);
      // the same key still down from an earlier note (they overlap): it comes up first, then is struck again
      const k = this.lifts.findIndex((l) => l.bytes[0] === 0x80 && l.bytes[1] === n.pitch);
      if (k >= 0) this.send(this.lifts.splice(k, 1)[0].bytes, at(s.time));
      this.send([0x90, n.pitch, Math.max(1, Math.min(127, n.velocity))], at(s.time));
      this.lifts.push({ time: this.endOf(n), bytes: [0x80, n.pitch, 0] }); // the finger lifts; the pedal holds the sound
    }
    lift(end - 1e-9);
  }
}

/** Collects note and pedal messages with their times; `end()` returns a .mid file as bytes. */
export class Recorder {
  constructor() {
    this.events = [];
    this.startMs = null;
  }

  get recording() {
    return this.startMs !== null;
  }

  begin(nowMs) {
    this.events = [];
    this.startMs = nowMs;
  }

  add(data, nowMs) {
    if (!this.recording || !parseMidi(data)) return;
    const [status, a = 0, b = 0] = data;
    this.events.push({ time: Math.max(0, (nowMs - this.startMs) / 1000), bytes: [status & 0xf0, a, b] });
  }

  end() {
    this.startMs = null;
    return writeMidiFile(this.events);
  }
}

function varLen(value) {
  const bytes = [value & 0x7f];
  for (let v = value >> 7; v > 0; v >>= 7) bytes.unshift((v & 0x7f) | 0x80);
  return bytes;
}

/** Standard MIDI file, format 0, from [{time (s), bytes}]; 120 BPM so 1 beat = 0.5 s. */
export function writeMidiFile(events, { ppq = 480, tempo = 500000, name = "pianoviz recording" } = {}) {
  const ticksPerSecond = (ppq * 1e6) / tempo;
  const track = [0x00, 0xff, 0x51, 0x03, (tempo >> 16) & 0xff, (tempo >> 8) & 0xff, tempo & 0xff];
  const nameBytes = [...new TextEncoder().encode(name)];
  track.push(0x00, 0xff, 0x03, ...varLen(nameBytes.length), ...nameBytes);
  let last = 0;
  for (const e of [...events].sort((x, y) => x.time - y.time)) {
    const tick = Math.round(e.time * ticksPerSecond);
    track.push(...varLen(tick - last), ...e.bytes);
    last = tick;
  }
  track.push(0x00, 0xff, 0x2f, 0x00);
  const header = [0x4d, 0x54, 0x68, 0x64, 0, 0, 0, 6, 0, 0, 0, 1, (ppq >> 8) & 0xff, ppq & 0xff];
  const len = track.length;
  const chunk = [0x4d, 0x54, 0x72, 0x6b, (len >>> 24) & 0xff, (len >> 16) & 0xff, (len >> 8) & 0xff, len & 0xff];
  return new Uint8Array([...header, ...chunk, ...track]);
}

/** Computer keyboard as a piano (two rows, like a DAW): key -> MIDI pitch, C3..E5. */
export const COMPUTER_KEYS = (() => {
  const map = {};
  [..."zsxdcvgbhnjm,l."].forEach((k, i) => (map[k] = 48 + i)); // C3..D4
  [..."q2w3er5t6y7ui9o0p"].forEach((k, i) => (map[k] = 60 + i)); // C4..E5
  return map;
})();
