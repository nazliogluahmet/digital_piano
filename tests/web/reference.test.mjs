// Unit tests for the reference sounds. Run: node --test tests/web/*.test.mjs (also run by pytest).
import { test } from "node:test";
import assert from "node:assert/strict";
import { LaptopPiano, backingNotes, chordHitAt, chordPitches, heldAt, keyAt } from "../../src/pianoviz/web/reference.js";
import { PianoScheduler } from "../../src/pianoviz/web/midi.js";
import { frameGeometry, keyboardLayout } from "../../src/pianoviz/web/player.js";

const chord = (start, end, label, root, quality, bass = root) => ({ start, end, label, root, quality, bass });

test("chordPitches: a bass note, then the tones close together around middle C", () => {
  assert.deepEqual(chordPitches(chord(0, 1, "C", 0, "maj")), [36, 55, 60, 64], "C: bass C2, then G3 C4 E4");
  assert.deepEqual(chordPitches(chord(0, 1, "Am7", 9, "m7")), [45, 55, 57, 60, 64], "Am7: A2 bass, G3 A3 C4 E4");
  assert.deepEqual(chordPitches(chord(0, 1, "C/E", 0, "maj", 4)), [40, 55, 60, 64], "slash chord: E in the bass");
  assert.deepEqual(chordPitches(chord(0, 1, "B", 11, "maj")), [47, 59, 63, 66], "B: B3 D#4 F#4, inside G3..F#4");
  assert.deepEqual(chordPitches(chord(0, 1, "N.C.", null, null)), [], "no chord: no notes");
  assert.deepEqual(chordPitches(null), []);
  assert.deepEqual(chordPitches(chord(0, 1, "?", 2, "nonsense")), [38, 62], "unknown quality: the root alone");
  for (const root of [0, 3, 6, 9, 11]) {
    const [bass, ...tones] = chordPitches(chord(0, 1, "x", root, "maj7"));
    assert.ok(bass >= 36 && bass <= 47, "bass within C2..B2");
    assert.ok(tones.every((p) => p >= 55 && p <= 66), "tones within G3..F#4");
  }
});

test("backingNotes: a block chord on each change, struck again on bar lines inside the chord", () => {
  const song = {
    chords: [chord(0, 4, "C", 0, "maj"), chord(4, 6, "N.C.", null, null), chord(6, 7, "G", 7, "maj")],
    downbeats: [0, 2, 4, 6],
  };
  const notes = backingNotes(song);
  const strikes = [...new Set(notes.map((n) => n.onset))];
  assert.deepEqual(strikes, [0, 2, 6], "C at 0 and again at 2 (the bar line at 4 is where C ends); nothing during N.C.");
  const first = notes.filter((n) => n.onset === 0);
  assert.deepEqual(first.map((n) => n.pitch), [36, 55, 60, 64]);
  assert.ok(first.every((n) => n.offset > 1.9 && n.offset < 2), "let go just before the next strike");
  assert.ok(first.every((n) => n.hand === null), "no hand: the scheduler plays it whatever the hands");
  assert.ok(first[0].velocity > first[1].velocity, "the bass a little firmer");
  assert.ok(notes.filter((n) => n.onset === 2).every((n) => Math.abs(n.offset - 3.97) < 1e-9), "the second strike until the chord ends");
  assert.ok(notes.every((n, i) => i === 0 || notes[i - 1].onset <= n.onset), "sorted by onset");
});

test("backingNotes: no bar lines, or a bar line right at a chord's edge, strike once; long chords are let go", () => {
  const once = backingNotes({ chords: [chord(1, 3, "Am", 9, "min")], downbeats: [] });
  assert.equal(new Set(once.map((n) => n.onset)).size, 1);
  const edge = backingNotes({ chords: [chord(1, 3, "Am", 9, "min")], downbeats: [1.1, 2.9] });
  assert.equal(new Set(edge.map((n) => n.onset)).size, 1, "bar lines within 0.25 s of an edge don't strike again");
  const long = backingNotes({ chords: [chord(0, 30, "C", 0, "maj")], downbeats: [] });
  assert.ok(long.every((n) => n.offset === 6), "held at most 6 s");
  assert.deepEqual(backingNotes({ chords: [] }), []);
});

test("backing notes play through PianoScheduler like the song's own notes", () => {
  const sent = [];
  const scheduler = new PianoScheduler((bytes, at) => sent.push([...bytes, at]));
  const song = { notes: backingNotes({ chords: [chord(0, 2, "C", 0, "maj")], downbeats: [0] }), pedals: [] };
  scheduler.update(song, 0, 1, 1000, { L: true, R: true });
  const ons = sent.filter((m) => m[0] === 0x90);
  assert.deepEqual(ons.map((m) => m[1]), [36, 55, 60, 64]);
  assert.ok(ons.every((m) => m[3] === 1000), "all together, now");
});

test("heldAt: the chord struck a while ago and still held, to join it part way through", () => {
  const notes = backingNotes({ chords: [chord(0, 4, "C", 0, "maj"), chord(4, 8, "G", 7, "maj")], downbeats: [0, 2, 4, 6] });
  const pitchesAt = (t) => heldAt(notes, t).map((i) => notes[i].pitch);
  assert.deepEqual(pitchesAt(1), [36, 55, 60, 64], "a second into C: C is held");
  assert.deepEqual(pitchesAt(2.5), [36, 55, 60, 64], "the strike at 2 is also C");
  assert.deepEqual(heldAt(notes, 2.5).map((i) => notes[i].onset), [2, 2, 2, 2], "the latest strike, not the first");
  assert.deepEqual(pitchesAt(2.03), [], "just struck (the scheduler's own reach): nothing to join");
  assert.deepEqual(pitchesAt(3.9), [], "about to be let go");
  assert.deepEqual(pitchesAt(5), [43, 55, 59, 62], "a second into G: G2 bass, G3 B3 D4");
  assert.deepEqual(heldAt([], 3), []);
  assert.deepEqual(heldAt(backingNotes({ chords: [chord(0, 30, "C", 0, "maj")], downbeats: [] }), 20), [], "let go after 6 s");
});

test("keyAt: black keys cover the top of the keyboard, white keys all of it, nothing above it", () => {
  const W = 1280;
  const H = 720;
  const layout = keyboardLayout(W);
  const { kbTop, blackH } = frameGeometry(H);
  const mid = (p) => (layout.span(p)[0] + layout.span(p)[1]) / 2;
  assert.equal(keyAt(layout, kbTop, blackH, mid(61), kbTop + 5), 61, "C#4 at the top of the key");
  assert.equal(keyAt(layout, kbTop, blackH, mid(61), kbTop + blackH + 5), 60, "below the black key: the white key under it");
  assert.equal(keyAt(layout, kbTop, blackH, mid(60), kbTop + 5), 60);
  assert.equal(keyAt(layout, kbTop, blackH, mid(60), kbTop - 1), null, "above the keyboard");
  assert.equal(keyAt(layout, kbTop, blackH, mid(21), H - 1), 21, "lowest key");
  assert.equal(keyAt(layout, kbTop, blackH, mid(108), H - 1), 108, "highest key");
  assert.equal(keyAt(layout, kbTop, blackH, W + 10, H - 1), null, "right of the keyboard");
});

test("chordHitAt finds the clickable chord under the pointer", () => {
  const a = chord(0, 1, "C", 0, "maj");
  const b = chord(1, 2, "G", 7, "maj");
  const hits = [{ x0: 10, y0: 10, x1: 50, y1: 30, chord: a }, { x0: 60, y0: 0, x1: 100, y1: 30, chord: b }];
  assert.equal(chordHitAt(hits, 20, 20), a);
  assert.equal(chordHitAt(hits, 99, 0), b);
  assert.equal(chordHitAt(hits, 55, 20), null);
  assert.equal(chordHitAt([], 1, 1), null);
});

function fakeAudio() {
  const nodes = [];
  const param = () => ({
    log: [],
    setValueAtTime(v, t) { this.log.push(["set", v, t]); },
    linearRampToValueAtTime(v, t) { this.log.push(["ramp", v, t]); },
    setTargetAtTime(v, t, c) { this.log.push(["target", v, t, c]); },
    cancelScheduledValues(t) { this.log.push(["cancel", t]); },
  });
  const node = (kind) => {
    const n = { kind, gain: param(), frequency: { value: 0 }, stops: [], connect(to) { return to; } };
    n.start = (t) => (n.startedAt = t);
    n.stop = (t) => n.stops.push(t);
    nodes.push(n);
    return n;
  };
  const ctx = {
    currentTime: 10, state: "suspended", destination: {}, resumed: 0,
    resume() { this.resumed++; this.state = "running"; },
    createOscillator: () => node("osc"),
    createGain: () => node("gain"),
  };
  return { ctx, nodes, oscs: () => nodes.filter((n) => n.kind === "osc") };
}

test("LaptopPiano: note on and off become tones at the right times", () => {
  const { ctx, oscs } = fakeAudio();
  let made = 0;
  const piano = new LaptopPiano(() => (made++, ctx), () => 5000);
  piano.send([0x90, 69, 100], 5500); // A4 half a second from now
  assert.equal(made, 1);
  assert.equal(ctx.resumed, 1, "woken up (browsers start contexts suspended)");
  const [body, octave] = oscs();
  assert.equal(body.frequency.value, 440);
  assert.equal(octave.frequency.value, 880, "a quiet octave above");
  assert.equal(body.startedAt, 10.5, "0.5 s ahead on the audio clock");
  piano.send([0x80, 69, 0], 6500);
  assert.equal(body.stops.at(-1), 11.5 + 0.6, "stops after the release: 1.5 s from now");
  assert.deepEqual(body.stops.slice(0, 1), [18.5], "until then it would have rung at most 8 s");
  piano.send([0x90, 72, 0], 5000); // note on with velocity 0 is a note off (nothing held: ignored)
});

test("LaptopPiano: louder notes are louder, and low notes ring longer", () => {
  const { ctx, nodes } = fakeAudio();
  const piano = new LaptopPiano(() => ctx, () => 0);
  piano.send([0x90, 40, 120], 0);
  piano.send([0x90, 100, 40], 0);
  const gains = nodes.filter((n) => n.kind === "gain" && n.gain.log.length).filter((_, i) => i % 2 === 0);
  const peak = (g) => g.gain.log.find((l) => l[0] === "ramp")[1];
  const tau = (g) => g.gain.log.find((l) => l[0] === "target")[3];
  assert.ok(peak(gains[0]) > 2 * peak(gains[1]), "velocity 120 against 40");
  assert.ok(tau(gains[0]) > tau(gains[1]), "E2 decays slower than E7");
});

test("LaptopPiano: clear silences what rings and cancels what hasn't begun", () => {
  const { ctx, oscs } = fakeAudio();
  const piano = new LaptopPiano(() => ctx, () => 0);
  piano.send([0x90, 60, 80], 0); // now
  piano.send([0x90, 64, 80], 2000); // in 2 s
  piano.send([0xb0, 123, 0]); // all notes off
  const [ringing, , later] = oscs();
  assert.equal(ringing.stops.at(-1), 10.15, "fades out in a moment");
  assert.equal(later.stops.at(-1), 10, "stopped before its start: never sounds");
  piano.send([0x80, 60, 0], 1000); // its release arrives after the clear: harmless
  piano.clear();
});

test("LaptopPiano makes no audio context for messages that don't start a sound", () => {
  let made = 0;
  const piano = new LaptopPiano(() => (made++, fakeAudio().ctx));
  piano.send([0xb0, 64, 0]);
  piano.send([0xb0, 123, 0]);
  piano.send([0x80, 60, 0]);
  piano.clear();
  assert.equal(made, 0);
});
