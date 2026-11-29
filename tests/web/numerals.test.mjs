// Unit tests for turning Roman numerals back into chords. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { loopChords, parseKey, parseNumeral, voicing } from "../../src/pianoviz/app/web/numerals.js";

test("parseKey and parseNumeral (same tables as roman.py)", () => {
  assert.deepEqual(parseKey("Ab major"), { tonic: 8, mode: "major", flats: true });
  assert.deepEqual(parseKey("G# minor"), { tonic: 8, mode: "minor", flats: false });
  assert.equal(parseKey("x"), null);
  assert.deepEqual(parseNumeral("vi"), { interval: 9, quality: "min" });
  assert.deepEqual(parseNumeral("♭VII"), { interval: 10, quality: "maj" });
  assert.deepEqual(parseNumeral("vii°"), { interval: 11, quality: "dim" });
  assert.deepEqual(parseNumeral("III", "minor"), { interval: 3, quality: "maj" });
  assert.deepEqual(parseNumeral("♯IV"), { interval: 6, quality: "maj" });
});

test("loopChords names a loop in a song's key", () => {
  assert.deepEqual(loopChords(["I", "vi", "V", "IV"], parseKey("Ab major")), ["Ab", "Fm", "Eb", "Db"]);
  assert.deepEqual(loopChords(["I", "V", "vi", "IV"], parseKey("C major")), ["C", "G", "Am", "F"]);
  assert.deepEqual(loopChords(["i", "VI", "III", "VII"], parseKey("Bb minor")), ["Bbm", "Gb", "Db", "Ab"]);
});

test("voicing keeps chords near middle C", () => {
  assert.deepEqual(voicing(0, "maj"), [60, 64, 67]);
  assert.deepEqual(voicing(7, "maj"), [55, 59, 62]);
  assert.deepEqual(voicing(9, "min"), [57, 60, 64]);
});
