// Unit tests for the Learn page's exercises. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { advance, chordPcs, startProgress, stepsOf } from "../../src/pianoviz/app/web/exercise.js";
import { LESSONS } from "../../src/pianoviz/app/web/lessons.js";

/** Play a list of events through an exercise: ["on", 60], ["off", 60], ["pedal", true]. */
function play(ex, events) {
  let prog = startProgress();
  const held = new Set();
  const ringing = new Set();
  let pedal = false;
  for (const [type, x] of events) {
    if (type === "on") { held.add(x); ringing.add(x); }
    if (type === "off") { held.delete(x); if (!pedal) ringing.delete(x); }
    if (type === "pedal") { pedal = x; if (!x) for (const p of [...ringing]) if (!held.has(p)) ringing.delete(p); }
    prog = advance(ex, prog, { event: { type, pitch: x }, held: [...held], sounding: [...ringing], pedal });
  }
  return prog;
}

test("chordPcs", () => {
  assert.deepEqual([...chordPcs(2, "min")].sort((a, b) => a - b), [2, 5, 9]);
  assert.deepEqual([...chordPcs(7, "7")].sort((a, b) => a - b), [2, 5, 7, 11]);
});

test("keys, any-key and interval exercises", () => {
  assert.ok(play({ type: "keys", pitches: [60] }, [["on", 60]]).done);
  assert.ok(!play({ type: "keys", pitches: [60] }, [["on", 72]]).done); // the wrong C
  assert.ok(play({ type: "any-key", pcs: [5] }, [["on", 53]]).done); // any F
  const miss = play({ type: "any-key", pcs: [5] }, [["on", 52]]);
  assert.ok(!miss.done && miss.message === "That was E.");
  assert.ok(play({ type: "interval", semitones: 4 }, [["on", 62], ["on", 66]]).done); // D-F# is a major third too
  assert.equal(play({ type: "interval", semitones: 4 }, [["on", 62], ["on", 65]]).message, "Those are 3 half steps apart.");
});

test("chord exercises: any inversion and octave; slash chords need their bass", () => {
  const dm = { type: "chord", root: 2, quality: "min" };
  assert.ok(play(dm, [["on", 53], ["on", 57], ["on", 62]]).done); // F A D: first inversion
  assert.ok(play(dm, [["on", 50], ["on", 62], ["on", 65], ["on", 69]]).done); // doubled root
  const wrong = play(dm, [["on", 50], ["on", 54], ["on", 57]]);
  assert.ok(!wrong.done && wrong.message.includes("D F# A") && wrong.message.includes("(D)"));
  const ce = { type: "chord", root: 0, quality: "maj", bass: 4 };
  assert.equal(play(ce, [["on", 48], ["on", 52], ["on", 55]]).message, "Right notes, but the lowest should be E.");
  assert.ok(play(ce, [["on", 52], ["on", 55], ["on", 60]]).done);
});

test("sequence: in order and upwards; a wrong note starts again", () => {
  const scale = { type: "sequence", pcs: [7, 9, 11, 0, 2, 4, 6, 7], ascending: true }; // G major
  const up = [55, 57, 59, 60, 62, 64, 66, 67].map((p) => ["on", p]);
  assert.ok(play(scale, up).done);
  const slip = play(scale, [["on", 55], ["on", 57], ["on", 59], ["on", 60], ["on", 62], ["on", 64], ["on", 65]]); // F instead of F#
  assert.ok(!slip.done && slip.step === 0 && slip.message === "F isn't next: start again from G.");
  const down = play(scale, [["on", 67], ["on", 57]]); // A, but below the G
  assert.ok(down.message.includes("keep going up"));
  assert.equal(stepsOf(scale), 8);
});

test("progression: chords one after another", () => {
  const pop = { type: "progression", chords: [{ root: 0, quality: "maj" }, { root: 7, quality: "maj" }, { root: 9, quality: "min" }, { root: 5, quality: "maj" }] };
  const chord = (...ps) => [...ps.map((p) => ["on", p]), ...ps.map((p) => ["off", p])];
  const half = play(pop, [...chord(60, 64, 67), ...chord(55, 59, 62)]);
  assert.deepEqual([half.step, half.done], [2, false]);
  assert.ok(play(pop, [...chord(60, 64, 67), ...chord(55, 59, 62), ...chord(57, 60, 64), ...chord(53, 57, 60)]).done);
});

test("pedal-chord: the chord keeps sounding after you let go", () => {
  const ex = { type: "pedal-chord", root: 0, quality: "maj" };
  assert.ok(play(ex, [["pedal", true], ["on", 60], ["on", 64], ["on", 67], ["off", 60], ["off", 64], ["off", 67]]).done);
  const noPedal = play(ex, [["on", 60], ["on", 64], ["on", 67]]);
  assert.equal(noPedal.message, "Now press the pedal before you let go.");
  assert.ok(!play(ex, [["on", 60], ["on", 64], ["on", 67], ["off", 60], ["off", 64], ["off", 67]]).done);
});

test("every lesson's exercises can be solved", () => {
  // play each exercise's own solution and check it counts: guards against typos in the lessons
  for (const lesson of LESSONS) {
    for (const ex of lesson.exercises) {
      if (ex.type === "choice") {
        assert.ok(ex.answer >= 0 && ex.answer < ex.options.length, `${lesson.id}: ${ex.text}`);
        continue;
      }
      assert.ok(ex.solution, `${lesson.id}: "${ex.text}" needs a solution`);
      assert.ok(play(ex, ex.solution).done, `${lesson.id}: "${ex.text}" not solved by its solution`);
    }
  }
});

test("a hint stays up after you let go of the key, until the next press", () => {
  const ex = { type: "any-key", pcs: [5] };
  assert.equal(play(ex, [["on", 52], ["off", 52]]).message, "That was E.");
  assert.equal(play(ex, [["on", 52], ["off", 52], ["on", 50]]).message, "That was D.");
});
