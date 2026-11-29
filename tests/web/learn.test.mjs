// Unit tests for the Learn page's helpers. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { soundGroups } from "../../src/pianoviz/app/web/learn.js";
import { keyboardGeometry, longLabels } from "../../src/pianoviz/app/web/figures.js";

test("keyboardGeometry starts and ends on white keys and places black keys between them", () => {
  const g = keyboardGeometry(61, 64); // C#4..E4 widens to C4..E4
  assert.deepEqual(g.whites.map((w) => w.pitch), [60, 62, 64]);
  assert.deepEqual(g.blacks.map((b) => b.pitch), [61, 63]);
  assert.equal(g.blacks[0].x, 26 - 8); // centred on the line between C and D
  assert.equal(g.width, 3 * 26);
});

test("soundGroups: keys pressed together sound together, one after another one by one", () => {
  const chord = [["on", 60], ["on", 64], ["on", 67], ["off", 60], ["off", 64], ["off", 67]];
  assert.deepEqual(soundGroups(chord), [{ pitches: [60, 64, 67], pedal: false }]);
  const scale = [["on", 60], ["off", 60], ["on", 62], ["off", 62]];
  assert.deepEqual(soundGroups(scale).map((g) => g.pitches), [[60], [62]]);
  assert.deepEqual(soundGroups([["pedal", true], ...chord]), [{ pitches: [60, 64, 67], pedal: true }]);
});

test("longLabels go in the caption, left to right", () => {
  assert.equal(longLabels({ marks: { 64: "E: major third", 60: "C", 67: "G: fifth" } }), "E: major third · G: fifth");
  assert.equal(longLabels({ marks: { 60: "C", 62: "D" } }), "");
});
