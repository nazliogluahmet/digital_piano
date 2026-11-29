// Tests for the FP-10 logic modules (not yet wired into the player): live chord names,
// MIDI parsing / scheduling / recording, and practice (wait) mode.
import { test } from "node:test";
import assert from "node:assert/strict";
import { detectChord, keyUsesFlats, noteName } from "../../src/pianoviz/web/theory.js";
import {
  COMPUTER_KEYS, PianoScheduler, Recorder, channelVolume, parseMidi, pickPort, writeMidiFile,
} from "../../src/pianoviz/web/midi.js";
import { IDLE_AFTER, Practice, SessionClock, buildSteps, sessionRecord } from "../../src/pianoviz/web/practice.js";

test("detectChord names held keys like the Python chord detector", () => {
  assert.equal(detectChord([60, 64, 67]), "C");
  assert.equal(detectChord([52, 60, 67]), "C/E");
  assert.equal(detectChord([57, 60, 64, 67]), "Am7");
  assert.equal(detectChord([47, 50, 53, 55]), "G7/B");
  assert.equal(detectChord([60, 65, 67]), "Csus4");
  assert.equal(detectChord([60, 62, 67]), "Csus2");
  assert.equal(detectChord([51, 55, 58], true), "Eb");
  assert.equal(detectChord([60, 64]), null, "two pitch classes are not a chord");
  assert.equal(detectChord([60, 61, 62]), null, "a cluster is not a chord");
});

test("key spelling and note names", () => {
  assert.deepEqual(["Eb major", "F major", "D minor", "G major", "C major", null].map(keyUsesFlats),
    [true, true, true, false, false, false]);
  assert.equal(noteName(60), "C4");
  assert.equal(noteName(61, true), "Db4");
});

test("parseMidi decodes notes, pedal and all-notes-off on any channel", () => {
  assert.deepEqual(parseMidi([0x90, 60, 100]), { type: "on", pitch: 60, velocity: 100 });
  assert.deepEqual(parseMidi([0x93, 60, 0]), { type: "off", pitch: 60 });
  assert.deepEqual(parseMidi([0x80, 60, 64]), { type: "off", pitch: 60 });
  assert.deepEqual(parseMidi([0xb0, 64, 127]), { type: "pedal", down: true });
  assert.deepEqual(parseMidi([0xb0, 64, 10]), { type: "pedal", down: false });
  assert.deepEqual(parseMidi([0xb3, 123, 0]), { type: "alloff" });
  assert.equal(parseMidi([0xb0, 7, 100]), null);
  assert.equal(parseMidi([0xf8]), null);
});

test("pickPort prefers the Roland piano", () => {
  assert.equal(pickPort([{ name: "Microsoft GS Wavetable" }, { name: "FP-10" }]).name, "FP-10");
  // over Bluetooth, through Windows' newer MIDI interface
  assert.equal(pickPort([{ name: "Microsoft GS Wavetable Synth" }, { name: "FP-10 (Bluetooth MIDI OUT)" }]).name,
    "FP-10 (Bluetooth MIDI OUT)");
  assert.equal(pickPort([{ name: "Other" }]).name, "Other");
  assert.equal(pickPort([]), null);
});

test("PianoScheduler sends the chosen hand ahead of time, once, and stops cleanly", () => {
  const song = {
    notes: [
      { pitch: 48, onset: 1.0, offset: 2.0, velocity: 70, hand: "L" },
      { pitch: 60, onset: 1.0, offset: 1.5, velocity: 80, hand: "R" },
      { pitch: 62, onset: 2.0, offset: 2.4, velocity: 90, hand: "R" },
    ],
    pedals: [{ onset: 0.9, offset: 1.9 }],
  };
  const sent = [];
  let cleared = 0;
  const s = new PianoScheduler((bytes, at) => sent.push([bytes, at]), () => cleared++);
  s.update(song, 0.8, 1, 1000, { L: false, R: true });
  assert.deepEqual(sent, [[[0xb0, 64, 127], 1100], [[0x90, 60, 80], 1200]], "the pedal, then the right hand's note");
  s.update(song, 0.8, 1, 1000, { L: false, R: true });
  assert.equal(sent.length, 2, "nothing is sent twice");
  s.update(song, 1.3, 1, 1100, { L: false, R: true });
  assert.deepEqual(sent.slice(2), [[[0x80, 60, 0], 1300]], "the key comes up only once it is near");
  s.update(song, 1.8, 0.5, 1200, { L: false, R: true });
  assert.deepEqual(sent.slice(3).map(([b, at]) => [b, Math.round(at)]), [[[0xb0, 64, 0], 1400]], "at half speed 0.2 s of song is 0.4 s away: beyond the 0.3 s horizon");
  s.update(song, 1.9, 0.5, 1300, { L: false, R: true });
  assert.deepEqual(sent.slice(4).map(([b, at]) => [b, Math.round(at)]), [[[0x90, 62, 90], 1500]], "half speed doubles the gaps");
  s.stop();
  assert.equal(cleared, 1);
  assert.deepEqual(sent.slice(-2).map((x) => x[0]), [[0xb0, 64, 0], [0xb0, 123, 0]]);
  const before = sent.length;
  s.update(song, 2.5, 1, 4000, { L: false, R: true });
  assert.equal(sent.length, before, "stopped: the key-up queued for 62 is forgotten (all notes off took it)");
  s.update(song, 0.8, 1, 5000, { L: false, R: true });
  assert.ok(sent.some(([b, at]) => b[0] === 0x90 && b[1] === 60 && at === 5200), "re-sent after stop");
});

test("PianoScheduler presses a pedal that is already down where playback starts or jumps to", () => {
  const sent = [];
  const s = new PianoScheduler((bytes, at) => sent.push([...bytes, at]));
  const song = { notes: [{ pitch: 60, onset: 5.0, offset: 6, velocity: 80, hand: "R" }], pedals: [{ onset: 0.01, offset: 10 }, { onset: 10.1, offset: 12 }] };
  s.update(song, 4.0, 1, 1000, { L: true, R: true });
  assert.deepEqual(sent, [[0xb0, 64, 127, 1000]], "down at once: the song's first pedal began before the music reached the piano");
  s.update(song, 4.05, 1, 1050, { L: true, R: true });
  assert.equal(sent.length, 1, "pressed once");
  s.stop();
  sent.length = 0;
  s.update(song, 11, 1, 3000, { L: true, R: true });
  assert.deepEqual(sent, [[0xb0, 64, 127, 3000]], "a jump into the second pedal presses it too");
  sent.length = 0;
  s.update(song, 11.9, 1, 3900, { L: true, R: true });
  assert.deepEqual(sent.map((m) => m.map(Math.round)), [[0xb0, 64, 0, 4000]], "and it comes up where it ends");
});

test("PianoScheduler: a key struck again before its earlier note came up is lifted first, then struck", () => {
  const sent = [];
  const s = new PianoScheduler((bytes, at) => sent.push([...bytes, at]));
  const song = { notes: [{ pitch: 60, onset: 0, offset: 1, press: 0.25, velocity: 80 }, { pitch: 60, onset: 0.2, offset: 1, press: 0.6, velocity: 80 }], pedals: [] };
  s.update(song, 0, 1, 1000, { L: true, R: true });
  assert.deepEqual(sent, [[0x90, 60, 80, 1000], [0x80, 60, 0, 1200], [0x90, 60, 80, 1200]]);
});

test("Recorder keeps note and pedal messages and writes a MIDI file", () => {
  const r = new Recorder();
  r.add([0x90, 60, 100], 0); // not recording yet: ignored
  r.begin(1000);
  r.add([0x91, 60, 100], 1500); // channel 2 is normalised to channel 1
  r.add([0xb0, 64, 127], 1250);
  r.add([0xfe], 1300); // active sensing: ignored
  r.add([0x80, 60, 0], 2500);
  assert.equal(r.events.length, 3);
  assert.deepEqual(r.events.map((e) => e.bytes[0]), [0x90, 0xb0, 0x80]);
  const file = r.end();
  assert.equal(r.recording, false);
  assert.equal(String.fromCharCode(...file.slice(0, 4)), "MThd");
  assert.equal(String.fromCharCode(...file.slice(14, 18)), "MTrk");
});

test("writeMidiFile encodes delta times as variable-length quantities", () => {
  const file = writeMidiFile([{ time: 1.0, bytes: [0x90, 60, 100] }]); // 1 s = 960 ticks = 0x87 0x40
  const bytes = [...file];
  const i = bytes.indexOf(0x90);
  assert.deepEqual(bytes.slice(i - 2, i), [0x87, 0x40]);
});

test("computer keyboard rows map to C3.. and C4..", () => {
  assert.deepEqual(["z", "s", "m", ",", "q", "2", "p"].map((k) => COMPUTER_KEYS[k]), [48, 49, 59, 60, 60, 61, 76]);
});

test("buildSteps groups chord notes and keeps only the chosen hand", () => {
  const notes = [
    { pitch: 48, onset: 1.0, hand: "L" },
    { pitch: 60, onset: 1.0, hand: "R" },
    { pitch: 64, onset: 1.03, hand: "R" },
    { pitch: 62, onset: 2.0, hand: "R" },
  ];
  const steps = buildSteps(notes, { L: false, R: true });
  assert.deepEqual(steps.map((s) => [s.time, [...s.pitches]]), [[1.0, [60, 64]], [2.0, [62]]]);
  assert.deepEqual(steps.map((s) => s.last), [1.03, 2.0], "last onset of each step (where playback holds)");
  assert.equal(buildSteps(notes, { L: true, R: true })[0].pitches.size, 3);
});

test("Practice waits for the right keys, counts wrong ones, accepts early presses", () => {
  const p = new Practice([{ time: 1.0, pitches: new Set([60, 64]) }, { time: 2.0, pitches: new Set([62]) }]);
  assert.equal(p.update(0.5), false);
  assert.equal(p.update(1.0), true, "holds at the step");
  p.press(60, 1.0);
  assert.equal(p.waiting, true, "one of two keys is not enough");
  p.press(61, 1.0);
  assert.equal(p.stats.wrong, 1);
  p.press(64, 1.0);
  assert.equal(p.waiting, false);
  assert.equal(p.index, 1);
  p.press(62, 1.8); // 0.2 s early: counts for the step at 2.0
  assert.equal(p.update(2.0), false, "no hold needed");
  assert.equal(p.finished, true);
  assert.deepEqual(p.stats, { done: 2, wrong: 1, skipped: 0 });
});

test("Practice ignores presses far too early, and can seek and skip", () => {
  const p = new Practice([{ time: 1.0, pitches: new Set([60]) }, { time: 2.0, pitches: new Set([62]) }]);
  p.press(60, 0.5); // 0.5 s early: too early
  assert.equal(p.update(1.0), true);
  p.skip();
  assert.equal(p.index, 1);
  assert.equal(p.stats.done, 0, "a skipped step is not counted as played");
  p.seek(0.0);
  assert.equal(p.index, 0);
  p.seek(1.5);
  assert.equal(p.index, 1);
});

test("Practice: the other hand's notes are neutral, and missing lists the keys still needed", () => {
  const p = new Practice([{ time: 1.0, pitches: new Set([60, 64, 67]) }]);
  assert.deepEqual(p.missing, [], "nothing missing before the step");
  p.update(1.0);
  assert.deepEqual(p.missing, [60, 64, 67]);
  p.press(64, 1.0);
  assert.deepEqual(p.missing, [60, 67]);
  p.press(48, 1.0, true); // the left hand's bass while practising the right hand
  assert.equal(p.stats.wrong, 0);
  p.press(50, 1.0); // not in the song here
  assert.equal(p.stats.wrong, 1);
});

test("detectChord knows add9, m(add9) and dim7, like the Python side", () => {
  assert.equal(detectChord([60, 62, 64, 67]), "Cadd9");
  assert.equal(detectChord([57, 59, 60, 64]), "Am(add9)");
  assert.equal(detectChord([61, 64, 67, 70]), "C#dim7");
  assert.equal(detectChord([60, 62, 67]), "Csus2", "no third: still sus2");
  assert.equal(detectChord([60, 64, 67]), "C");
});

test("channelVolume: a CC7 message, clamped to 0..127", () => {
  assert.deepEqual(channelVolume(37), [0xb0, 7, 37]);
  assert.deepEqual(channelVolume("100"), [0xb0, 7, 100]);
  assert.deepEqual(channelVolume(200), [0xb0, 7, 127]);
  assert.deepEqual(channelVolume(-5), [0xb0, 7, 0]);
});

test("SessionClock counts playing and pressing keys, not stepping away", () => {
  const clock = new SessionClock(0);
  for (let t = 0.5; t <= 10; t += 0.5) clock.tick(t, true); // 10 s of playback
  assert.equal(clock.seconds, 10);
  for (let t = 10.5; t <= 10 + IDLE_AFTER + 30; t += 0.5) clock.tick(t, false); // waiting at a step, no keys
  const idle = clock.seconds;
  assert.ok(Math.abs(idle - (10 + IDLE_AFTER)) <= 0.5, `${idle}`); // the first minute counts (thinking), then it stops
  clock.tick(500, true); // back after a long break: the gap itself never counts whole
  assert.equal(clock.seconds, idle + 1);
});

test("sessionRecord: what the app keeps, nothing until something was played", () => {
  const practice = new Practice([{ time: 1, last: 1, pitches: new Set([60]) }, { time: 2, last: 2, pitches: new Set([62]) }]);
  const session = { id: "s1", song: "a/a.score.json", hand: "R", started: 1000, clock: { seconds: 61.4 } };
  assert.equal(sessionRecord(session, practice, { speed: 0.75, loop: null }), null);
  practice.update(1);
  practice.press(61, 1); // wrong
  practice.press(60, 1);
  practice.skip(); // gave up on the second step
  assert.deepEqual(sessionRecord(session, practice, { speed: 0.75, loop: [0.5, 3] }), {
    id: "s1", song: "a/a.score.json", hand: "R", started: 1000, seconds: 61, speed: 0.75, loop: [0.5, 3],
    steps: 2, played: 1, wrong: 1, skipped: 1,
  });
});

test("PianoScheduler lifts the key at the press and leaves the sound to the pedal events", () => {
  const sent = [];
  const s = new PianoScheduler((bytes, at) => sent.push([...bytes, at]));
  const song = {
    notes: [{ pitch: 60, onset: 0.0, offset: 2.0, press: 0.4, velocity: 80, hand: "R" },
      { pitch: 64, onset: 0.0, offset: 1.0, velocity: 80, hand: "R" }],
    pedals: [{ onset: 0, offset: 2.0 }],
  };
  for (let t = 0; t <= 2; t += 0.05) s.update(song, t, 1, 1000 + t * 1000, { L: true, R: true });
  const off = (pitch) => sent.find((m) => m[0] === 0x80 && m[1] === pitch)[3];
  assert.equal(Math.round(off(60)), 1400, "the finger lifts at 0.4 s");
  assert.equal(Math.round(off(64)), 2000, "no press known: the note ends where the sound does");
  assert.ok(sent.some((m) => m[0] === 0xb0 && m[1] === 64 && m[2] === 0 && Math.round(m[3]) === 3000), "and the pedal lifts at 2 s");
});
