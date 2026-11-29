// Unit tests for recording your playing and comparing it with the song. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { drawFrame, keyboardLayout, prepareSong } from "../../src/pianoviz/web/player.js";
import { TAKE_COLOURS, compareTake, messageBytes, takeNotes, takeSummary } from "../../src/pianoviz/web/take.js";

const SONG_NOTES = [
  { pitch: 60, onset: 1.0, offset: 1.5, hand: "R" },
  { pitch: 64, onset: 2.0, offset: 2.5, hand: "R" },
  { pitch: 67, onset: 3.0, offset: 3.5, hand: "R" },
  { pitch: 48, onset: 1.0, offset: 3.0, hand: "L" },
  { pitch: 72, onset: 9.0, offset: 9.5, hand: "R" }, // after the take: not counted as missed
];

test("messageBytes turns key messages into MIDI bytes", () => {
  assert.deepEqual(messageBytes({ type: "on", pitch: 60, velocity: 90 }), [0x90, 60, 90]);
  assert.deepEqual(messageBytes({ type: "off", pitch: 60 }), [0x80, 60, 0]);
  assert.deepEqual(messageBytes({ type: "pedal", down: true }), [0xb0, 64, 127]);
  assert.equal(messageBytes({ type: "alloff" }), null);
});

test("takeNotes pairs key down and up; a key still down ends with the take", () => {
  const notes = takeNotes([
    { type: "on", pitch: 60, velocity: 70, t: 1 }, { type: "off", pitch: 60, t: 1.4 },
    { type: "on", pitch: 64, velocity: 80, t: 2 }, { type: "on", pitch: 64, velocity: 60, t: 2.3 }, // pressed again
    { type: "off", pitch: 99, t: 2.5 }, // a release without a press: ignored
  ], 3);
  assert.deepEqual(notes.map((n) => [n.pitch, n.onset, n.offset, n.velocity]),
    [[60, 1, 1.4, 70], [64, 2, 2.3, 80], [64, 2.3, 3, 60]]);
});

test("compareTake: on time, early, late, extra and missed, closest pairs first", () => {
  const take = [
    { pitch: 60, onset: 1.02, offset: 1.4 }, // on time
    { pitch: 64, onset: 1.85, offset: 2.4 }, // early
    { pitch: 64, onset: 2.25, offset: 2.4 }, // the same key again: the first press already took that note
    { pitch: 65, onset: 2.6, offset: 2.9 }, // a key that isn't in the song there
  ];
  const c = compareTake(SONG_NOTES, take, { L: false, R: true }, { from: 0.5, to: 3.4 }); // right hand, Record at 0.5 s, Stop at 3.4 s
  assert.equal(c.comparable, true);
  assert.deepEqual(c.notes.map((n) => n.result), ["on-time", "early", "extra", "extra"]);
  assert.equal(Math.round(c.notes[1].timing * 100), -15);
  assert.equal(c.notes[1].offset, 2.4); // the note's end stays its end
  assert.deepEqual(c.missed.map((n) => n.pitch), [67]); // G4 at 3.0 was never played; C3 is the left hand's
  assert.deepEqual([c.targets, c.hit, c.onTime, c.extra], [3, 2, 1, 2]);
  assert.equal(takeSummary(c), "You hit 2 of 3 notes (1 on time) · 1 missed · 2 extra · on average 65 ms early");
});

test("a take played while the song stood still can't be compared", () => {
  const take = [{ pitch: 60, onset: 5, offset: 5.2 }, { pitch: 62, onset: 5, offset: 5.2 }, { pitch: 64, onset: 5.01, offset: 5.3 }];
  const c = compareTake(SONG_NOTES, take);
  assert.deepEqual(c, { comparable: false, played: 3 });
  assert.equal(takeSummary(c), "Recorded 3 notes (the song wasn't playing, so nothing to compare)");
  assert.equal(compareTake(SONG_NOTES, []), null);
  assert.equal(takeSummary(null), "Nothing recorded");
});

test("drawFrame draws your take over the song: thin bars by result, missed notes outlined", () => {
  const W = 1280;
  const H = 720;
  const layout = keyboardLayout(W);
  const calls = [];
  const ctx = {
    fillStyle: "", strokeStyle: "", lineWidth: 1, font: "", textAlign: "", textBaseline: "",
    fillRect(x, y, w, h) { calls.push({ op: "fill", style: this.fillStyle, x, y, w, h }); },
    strokeRect(x, y, w, h) { calls.push({ op: "stroke", style: this.strokeStyle, x, y, w, h }); },
    fillText() {}, measureText: (s) => ({ width: s.length * 8 }),
  };
  const song = prepareSong({ source: "x.mp3", duration: 10, notes: SONG_NOTES, pedals: [], beats: [], downbeats: [], chords: [] });
  const take = compareTake(SONG_NOTES, [{ pitch: 60, onset: 1.02, offset: 1.4 }, { pitch: 65, onset: 2.6, offset: 2.9 }], { L: false, R: true });
  drawFrame(ctx, song, 0.5, W, H, { layout, lookahead: 3, hands: { L: true, R: true }, take });
  const [c4x0, c4x1] = layout.span(60);
  assert.ok(calls.some((c) => c.op === "fill" && c.style === TAKE_COLOURS["on-time"] && c.x > c4x0 && c.x + c.w < c4x1), "C4 hit: a thin green bar inside its lane");
  assert.ok(calls.some((c) => c.op === "fill" && c.style === TAKE_COLOURS.extra), "F4 not in the song: red bar");
  assert.ok(calls.some((c) => c.op === "stroke" && c.style === TAKE_COLOURS.missed && c.x === layout.span(64)[0] + 2), "E4 missed: outlined");
});
