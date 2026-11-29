// Unit tests for the metronome and ear training. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { LEVELS, afterAnswer, makeQuestion, optionName, playedBack } from "../../src/pianoviz/app/web/ear.js";
import { songClicks, steadyTicks, tapBpm } from "../../src/pianoviz/web/metronome.js";

test("songClicks: the song's beats in the window, accented on bar starts", () => {
  const beats = [0, 0.5, 1, 1.5, 2, 2.5];
  const downbeats = new Set([0, 2].map((b) => b.toFixed(4)));
  assert.deepEqual(songClicks(beats, downbeats, 0.5, 2), [{ t: 1, accent: false }, { t: 1.5, accent: false }, { t: 2, accent: true }]);
});

test("steadyTicks and tapBpm", () => {
  const ticks = steadyTicks(120, 4, 10, 10, 12); // from 10 s, after 10 s, up to 12 s
  assert.deepEqual(ticks.map((t) => [t.t, t.accent]), [[10.5, false], [11, false], [11.5, false], [12, true]]);
  assert.equal(tapBpm([1, 1.5, 2.0, 2.52, 3.0]), 120);
  assert.equal(tapBpm([1]), null);
});

test("questions draw from the level's answers and play them in a comfortable range", () => {
  let i = 0;
  const seq = [0.99, 0.0];
  const q = makeQuestion("intervals", 0, () => seq[i++ % 2]);
  assert.equal(q.answer, 12);
  assert.deepEqual(q.pitches, [55, 67]);
  const c = makeQuestion("chords", 2, () => 0.7); // the 4th of maj, min, 7, maj7, m7; root C4
  assert.equal(c.answer, "maj7");
  assert.deepEqual(c.pitches, [60, 64, 67, 71]);
  assert.equal(optionName("chords", "maj7"), "Major 7th");
  assert.equal(optionName("intervals", 7), "Perfect 5th");
});

test("playing it back: same notes in any octave; an interval keeps its size", () => {
  const third = { kind: "intervals", answer: 4, pitches: [60, 64] };
  assert.ok(playedBack(third, [72, 76]));
  assert.ok(!playedBack(third, [64, 72])); // the same notes, but a minor sixth
  const dim = { kind: "chords", answer: "dim", pitches: [57, 60, 63] };
  assert.ok(playedBack(dim, [60, 63, 69]));
  assert.ok(!playedBack(dim, [57, 60, 64]));
});

test("8 of the last 10 right moves you up a level, never past the last", () => {
  let state = { level: 0, recent: [] };
  for (const right of [true, true, false, true, true, true, true, false, true]) {
    state = afterAnswer("intervals", state.level, state.recent, right);
    assert.equal(state.up, false);
  }
  state = afterAnswer("intervals", state.level, state.recent, true); // 8 of 10
  assert.deepEqual(state, { level: 1, recent: [], up: true });
  const top = LEVELS.chords.length - 1;
  assert.equal(afterAnswer("chords", top, Array(10).fill(true), true).level, top);
});
