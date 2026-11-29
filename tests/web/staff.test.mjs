// Unit tests for the reading lessons' staff pictures. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { noteType, staffXml } from "../../src/pianoviz/app/web/staff.js";

test("staffXml: one bar per note, clef, labels, sharps", () => {
  const xml = staffXml({ clef: "bass", notes: [43, 54], labels: ["G2", "F#3"] });
  assert.equal((xml.match(/<measure /g) || []).length, 2);
  assert.ok(xml.includes("<sign>F</sign><line>4</line>"));
  assert.ok(xml.includes("<step>G</step><octave>2</octave>"));
  assert.ok(xml.includes("<step>F</step><alter>1</alter><octave>3</octave>") && xml.includes("<accidental>sharp</accidental>"));
  assert.ok(xml.includes("<lyric><text>F#3</text></lyric>"));
});

test("staffXml: bars with chords, flats, a printed time signature and bracketed triplets", () => {
  const xml = staffXml({ flats: true, time: [3, 4], bars: [[[[60, 63, 67], "half"], [null, "quarter"]],
    [[70, "eighth3"], [72, "eighth3"], [74, "eighth3"], [60, "half"]]] });
  assert.equal((xml.match(/<measure /g) || []).length, 2);
  assert.ok(xml.includes("<time><beats>3</beats><beat-type>4</beat-type></time>"), "printed");
  assert.ok(xml.includes("<chord/><pitch><step>E</step><alter>-1</alter>") && xml.includes("<accidental>flat</accidental>"), "E♭, not D♯");
  assert.ok(xml.includes("<rest/><duration>12</duration><type>quarter</type>"));
  assert.equal((xml.match(/<time-modification>/g) || []).length, 3);
  assert.ok(xml.includes('<tuplet type="start" bracket="yes"/>') && xml.includes('<tuplet type="stop" bracket="yes"/>'));
  assert.ok(xml.includes("<duration>4</duration><type>eighth</type>"), "a triplet eighth is a third of a beat");
  assert.deepEqual(noteType("half."), { base: "half", dotted: true, triplet: false, length: 36 });
  assert.equal(noteType("breve"), null);
  assert.ok(staffXml({ notes: [60] }).includes('<time print-object="no">'), "no time signature unless asked");
});

test("staffXml: a chord is one bar of stacked notes", () => {
  const xml = staffXml({ notes: [60, 64, 67], chord: true });
  assert.equal((xml.match(/<measure /g) || []).length, 1);
  assert.equal((xml.match(/<chord\/>/g) || []).length, 2);
  assert.ok(xml.includes("<sign>G</sign><line>2</line>"));
});
