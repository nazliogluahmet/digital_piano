// Unit tests for the web player. Run: node --test tests/web/*.test.mjs (also run by pytest).
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  LIVE_COLOUR, PRACTICE_RGB, THEME, applyMidi, backgroundTicker, chordAt, createLive, drawFrame, fmtTime, frameGeometry,
  handsFor, LOOKS, REPEAT_GAP, hash01, liftOf, loudColour, loudness, parseLooks, velocityRange,
  isBlack, keyboardLayout, liveChord, loopJump, practiceInfo, prepareSong, pyRound, risingBars, songHasPitchNear, trackAction,
  visibleNotes,
} from "../../src/pianoviz/web/player.js";
import { Practice } from "../../src/pianoviz/web/practice.js";
import { REFERENCE_COLOUR, chordHitAt } from "../../src/pianoviz/web/reference.js";

const SCORE = {
  source: "C:\\songs\\demo song.mp3", duration: 10, tempo: 120, meter: 4, key: "C major",
  notes: [
    { pitch: 60, onset: 1, offset: 2, velocity: 80, hand: "R" },
    { pitch: 48, onset: 1, offset: 3, velocity: 70, hand: "L" },
    { pitch: 61, onset: 4, offset: 4.5, velocity: 80, hand: "R" },
    { pitch: 10, onset: 0, offset: 1, velocity: 80, hand: "L" }, // below the piano: dropped
  ],
  pedals: [{ onset: 0.5, offset: 2.5 }],
  beats: [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4],
  downbeats: [0, 2, 4],
  chords: [
    { start: 0, end: 1, label: "N.C." },
    { start: 1, end: 4, label: "C" },
    { start: 4, end: 10, label: "C#m" },
  ],
};

function fakeCtx() {
  const calls = [];
  return {
    calls, fillStyle: "", font: "", textAlign: "", textBaseline: "",
    fillRect(x, y, w, h) { calls.push({ style: this.fillStyle, x, y, w, h }); },
    fillText(text, x, y) { calls.push({ style: this.fillStyle, text, x, y }); },
    measureText(text) { return { width: text.length * 8 }; },
    save() {}, restore() {}, translate() {}, scale() {}, beginPath() {}, rect() {},
    roundRect(x, y, w, h, radii) { calls.push({ op: "roundRect", x, y, w, h, radii }); },
    arc(x, y, r) { calls.push({ op: "arc", x, y, r, style: this.fillStyle }); },
    fill() { calls.push({ op: "fill", style: this.fillStyle }); },
    createLinearGradient() { calls.push({ op: "linear" }); return { addColorStop() {} }; },
    createRadialGradient() { calls.push({ op: "radial" }); return { addColorStop() {} }; },
  };
}

test("keyboard: 52 white keys tile the width, 36 black keys", () => {
  const kb = keyboardLayout(1920);
  assert.equal(kb.whites.length, 52);
  assert.equal(kb.blacks.length, 36);
  const spans = kb.whites.map((p) => kb.span(p));
  assert.equal(spans[0][0], 0);
  assert.equal(spans.at(-1)[1], 1920);
  spans.slice(1).forEach((s, i) => assert.equal(s[0], spans[i][1]));
  assert.deepEqual([21, 22, 60, 61, 108].map(isBlack), [false, true, false, true, false]);
});

test("pyRound rounds halves to even like Python", () => {
  assert.deepEqual([2.5, 3.5, 2.4, 2.6, 0.5].map(pyRound), [2, 4, 2, 3, 0]);
});

test("prepareSong drops out-of-range notes and takes the title from the file name", () => {
  const s = prepareSong(SCORE);
  assert.deepEqual(s.notes.map((n) => n.pitch), [48, 60, 61]);
  assert.equal(s.title, "demo song");
  assert.equal(s.maxDuration, 2);
});

test("visibleNotes returns falling and held notes", () => {
  const s = prepareSong(SCORE);
  assert.deepEqual(visibleNotes(s, 0.5, 2.5).map((n) => n.pitch), [48, 60]);
  assert.deepEqual(visibleNotes(s, 2.5, 2.5).map((n) => n.pitch), [48, 61]);
  assert.deepEqual(visibleNotes(s, 9, 2.5), []);
});

test("chordAt gives the current chord and the next real chord", () => {
  assert.deepEqual([chordAt(SCORE.chords, 0.5).current.label, chordAt(SCORE.chords, 0.5).next.label], ["N.C.", "C"]);
  assert.deepEqual([chordAt(SCORE.chords, 1).current.label, chordAt(SCORE.chords, 1).next.label], ["C", "C#m"]);
  assert.equal(chordAt(SCORE.chords, 12).current, null);
  assert.equal(chordAt(SCORE.chords, 12).next, null);
});

test("loopJump returns to A only after passing B", () => {
  const loop = { a: 2, b: 5 };
  assert.equal(loopJump(4.9, loop), null);
  assert.equal(loopJump(5, loop), 2);
  assert.equal(loopJump(6, { a: 2, b: null }), null);
  assert.equal(loopJump(6, { a: 5, b: 2 }), null);
});

test("fmtTime", () => {
  assert.deepEqual([0, 9.9, 61, 600].map(fmtTime), ["0:00", "0:09", "1:01", "10:00"]);
});

test("drawFrame lights held keys in hand colours and hides switched-off hands", () => {
  const s = prepareSong(SCORE);
  const W = 1280;
  const H = 720;
  const layout = keyboardLayout(W);
  const kbTop = H - Math.round(H * 0.17);
  const lit = (ctx, pitch, colour) => ctx.calls.some(
    (c) => c.style === colour && c.x === layout.span(pitch)[0] + 2 && c.y === kbTop);

  let ctx = fakeCtx();
  drawFrame(ctx, s, 1.5, W, H, { layout, lookahead: 2.5, hands: { L: true, R: true } });
  assert.ok(lit(ctx, 60, THEME.hands.R[0]), "C4 lit in right-hand colour");
  assert.ok(lit(ctx, 48, THEME.hands.L[0]), "C3 lit in left-hand colour");
  assert.ok(ctx.calls.some((c) => c.text === "C"), "current chord drawn");
  assert.ok(ctx.calls.some((c) => c.text === "C#m"), "next chord drawn");

  ctx = fakeCtx();
  drawFrame(ctx, s, 1.5, W, H, { layout, lookahead: 2.5, hands: { L: false, R: true } });
  assert.ok(!ctx.calls.some((c) => c.style === THEME.hands.L[0]), "left hand hidden");
  assert.ok(lit(ctx, 60, THEME.hands.R[0]));
});

test("applyMidi tracks held keys, pedal sustain and history", () => {
  const live = createLive();
  applyMidi(live, { type: "on", pitch: 60, velocity: 80 }, 1.0);
  applyMidi(live, { type: "on", pitch: 64, velocity: 70 }, 1.0);
  applyMidi(live, { type: "pedal", down: true }, 1.1);
  applyMidi(live, { type: "off", pitch: 60 }, 1.5);
  assert.deepEqual([...live.held.keys()], [64]);
  assert.deepEqual([...live.sustained], [60], "released under the pedal: still sounding");
  assert.equal(live.history[0].offset, 1.5);
  applyMidi(live, { type: "on", pitch: 67, velocity: 90 }, 1.6);
  assert.equal(liveChord(live), "C", "held E and G plus pedal-sustained C");
  applyMidi(live, { type: "pedal", down: false }, 2.0);
  assert.equal(live.sustained.size, 0);
  assert.equal(liveChord(live), null, "E and G alone are not a chord");
  applyMidi(live, { type: "off", pitch: 99 }, 2.1); // never pressed: ignored
  applyMidi(live, { type: "alloff" }, 2.2);
  assert.equal(live.held.size, 0);
  assert.ok(live.history.every((n) => n.offset !== null));
});

test("risingBars: held notes grow from the keyboard, released ones float up and leave", () => {
  const history = [
    { pitch: 60, onset: 9.0, offset: null }, // held for 1 s
    { pitch: 62, onset: 9.0, offset: 9.5 }, // released 0.5 s ago
    { pitch: 64, onset: 0.0, offset: 1.0 }, // long gone
  ];
  const bars = risingBars(history, 10.0, 600, 80, 100);
  assert.deepEqual(bars, [
    { pitch: 60, yTop: 496, yBot: 596 },
    { pitch: 62, yTop: 496, yBot: 546 }, // 0.5 s long: 50 px
  ]);
});

test("drawFrame shows your keys in green, and your chord on the live page", () => {
  const W = 1280;
  const H = 720;
  const layout = keyboardLayout(W);
  const kbTop = H - Math.round(H * 0.17);
  const blackH = Math.round(Math.round(H * 0.17) * 0.62);
  const live = createLive();
  for (const p of [60, 64, 67]) applyMidi(live, { type: "on", pitch: p, velocity: 80 }, 0);
  const liveOpts = { ...live, chord: liveChord(live), status: "Piano: test", now: 1 };

  let ctx = fakeCtx();
  drawFrame(ctx, prepareSong(SCORE), 1.5, W, H, { layout, lookahead: 2.5, hands: { L: true, R: true }, live: liveOpts });
  const greenAt = (pitch, y) => ctx.calls.some(
    (c) => c.style === LIVE_COLOUR && c.x === layout.span(pitch)[0] + 2 && c.y === y && c.h > 0);
  assert.ok(greenAt(60, kbTop + blackH + 2), "C4 lit by the song and by you: split, your green below");
  assert.ok(greenAt(67, kbTop), "G4 only pressed by you: the whole key is green");
  assert.ok(!greenAt(60, kbTop), "the song's colour keeps the top of a split key");
  assert.ok(!greenAt(67, kbTop - 4), "the red hit line stays red above your keys");
  assert.ok(ctx.calls.some((c) => c.text === "C" && c.style === LIVE_COLOUR), "your chord in the header");

  ctx = fakeCtx();
  const livePage = prepareSong({ source: "live", duration: 0, notes: [] });
  drawFrame(ctx, livePage, 0, W, H, { layout, lookahead: 2.5, hands: { L: true, R: true }, live: liveOpts });
  assert.ok(ctx.calls.some((c) => c.text === "C" && c.style === LIVE_COLOUR && c.x < 50), "big chord on the left");
  assert.ok(ctx.calls.some((c) => c.text === "Live"));
  assert.ok(ctx.calls.some((c) => c.style === LIVE_COLOUR && c.y < kbTop - 4 && c.w > 0), "rising bars above the keys");
});

test("practiceInfo shows the keys to play and the counts", () => {
  const p = new Practice([{ time: 1.0, pitches: new Set([60, 64]) }, { time: 2.0, pitches: new Set([63]) }]);
  assert.equal(practiceInfo(null), "");
  assert.equal(practiceInfo(p), "0 / 2 played · 0 wrong");
  p.update(1.0);
  assert.equal(practiceInfo(p), "Play C4 E4 · 0 / 2 played · 0 wrong");
  p.press(60, 1.0);
  p.press(64, 1.0);
  p.update(2.0);
  assert.equal(practiceInfo(p, true), "Play Eb4 · 1 / 2 played · 0 wrong", "flat spelling in flat keys");
  p.press(63, 2.0);
  assert.equal(practiceInfo(p), "Finished: 2 / 2 played · 0 wrong");
});

test("songHasPitchNear finds notes sounding or starting close to t, in any hand", () => {
  const s = prepareSong(SCORE); // 48 (L) and 60 (R) from 1 s, 61 (R) at 4 s
  assert.ok(songHasPitchNear(s, 48, 2.5), "held left-hand note");
  assert.ok(songHasPitchNear(s, 61, 3.8), "starts 0.2 s later");
  assert.ok(!songHasPitchNear(s, 61, 3.0), "starts 1 s later: too far");
  assert.ok(!songHasPitchNear(s, 62, 1.0), "not in the song");
});

test("drawFrame outlines the keys practice mode waits for", () => {
  const W = 1280;
  const H = 720;
  const layout = keyboardLayout(W);
  const kbTop = H - Math.round(H * 0.17);
  const ctx = fakeCtx();
  drawFrame(ctx, prepareSong(SCORE), 1.0, W, H,
    { layout, lookahead: 2.5, hands: { L: true, R: true }, practice: { missing: [60, 61], pulse: 1 } });
  const outline = ctx.calls.filter((c) => String(c.style).startsWith(`rgba(${PRACTICE_RGB}, 1.00`));
  assert.equal(outline.length, 8, "four edges for each of the two keys");
  assert.ok(outline.some((c) => c.x === layout.span(60)[0] + 2 && c.y === kbTop), "white key: top edge");
  assert.ok(outline.some((c) => c.x === layout.span(61)[0] && c.y === kbTop), "black key: top edge");
});

test("handsFor maps the hand menus", () => {
  assert.deepEqual(["off", "L", "R", "both"].map(handsFor),
    [{ L: false, R: false }, { L: true, R: false }, { L: false, R: true }, { L: true, R: true }]);
});

test("backgroundTicker keeps ticking until stopped (here without workers: the page timer)", async () => {
  let ticks = 0;
  const stop = backgroundTicker(() => ticks++, 10);
  await new Promise((resolve) => setTimeout(resolve, 400)); // generous: the machine may be busy
  stop();
  const after = ticks;
  assert.ok(after >= 3, `only ${after} ticks`);
  await new Promise((resolve) => setTimeout(resolve, 50));
  assert.equal(ticks, after);
});

test("trackAction: a hand track follows the song's play, pause, jumps and end", () => {
  const track = (paused, currentTime, duration = 100) => ({ paused, currentTime, duration });
  assert.equal(trackAction(false, 10, track(true, 3)), null); // both resting
  assert.equal(trackAction(false, 10, track(false, 10)), "pause");
  assert.equal(trackAction(true, 10, track(true, 3)), "start"); // starts from the song's time
  assert.equal(trackAction(true, 10, track(false, 10.05), 5000), null); // close enough
  assert.equal(trackAction(true, 10, track(false, 12), 5000), "seek"); // drifted (or the song jumped)
  assert.equal(trackAction(true, 10, track(false, 12), 200), null); // just put in place: let it settle
  assert.equal(trackAction(true, 10, track(false, 12), Infinity), "seek");
  assert.equal(trackAction(true, 120, track(true, 100)), null); // past the track's end: it rests
  assert.equal(trackAction(true, 120, track(false, 99.9)), "pause");
  assert.equal(trackAction(true, 10, track(true, 0, NaN)), "start"); // not loaded yet: start anyway
});

test("drawFrame lights the keys the player itself sounds and reports the chords as clickable areas", () => {
  const s = prepareSong(SCORE);
  const W = 1280;
  const H = 720;
  const layout = keyboardLayout(W);
  const { kbTop, headerH } = frameGeometry(H);
  const hits = [{ stale: true }];
  let ctx = fakeCtx();
  drawFrame(ctx, s, 1.5, W, H, { layout, lookahead: 2.5, hands: { L: true, R: true }, hear: [67, 61], hits });
  assert.ok(ctx.calls.some((c) => c.style === REFERENCE_COLOUR && c.x === layout.span(67)[0] + 2 && c.y === kbTop),
    "G4 lit in the reference colour");
  assert.ok(ctx.calls.some((c) => c.style === REFERENCE_COLOUR && c.x === layout.span(61)[0] + 2), "and C#4, a black key");
  assert.deepEqual(hits.map((h) => h.chord.label), ["C", "C#m"], "the header's chord now and the next one; stale entry gone");
  assert.ok(hits.every((h) => h.y0 === 0 && h.y1 === headerH && h.x1 > h.x0), "both in the header");
  assert.equal(chordHitAt(hits, hits[1].x0 + 1, 5)?.label, "C#m");

  ctx = fakeCtx();
  drawFrame(ctx, s, 3.0, W, H, { layout, lookahead: 2.5, hands: { L: true, R: true }, hits });
  assert.deepEqual(hits.map((h) => h.chord.label), ["C#m", "C", "C#m"], "C#m's marker on the way down, then the header");
  assert.ok(hits[0].y0 > headerH && hits[0].y1 < kbTop, "the marker is between the header and the keyboard");
  assert.ok(!ctx.calls.some((c) => c.style === REFERENCE_COLOUR), "nothing is lit unless sounded");

  ctx = fakeCtx();
  drawFrame(ctx, s, 0.5, W, H, { layout, lookahead: 2.5, hands: { L: true, R: true }, hits });
  assert.deepEqual(hits.map((h) => h.chord.label), ["C", "C"], "before the first chord (N.C.): only the marker and next");
});

test("parseLooks: names, all, and nothing for plain or unknown", () => {
  assert.deepEqual([...parseLooks("glow, Sparks")], ["glow", "sparks"]);
  assert.deepEqual([...parseLooks("all")].sort(), [...LOOKS].sort());
  assert.equal(parseLooks("plain").size, 0);
  assert.equal(parseLooks("shiny,glow").size, 1, "an unknown name is ignored, never an error");
  assert.equal(parseLooks(null).size, 0);
});

test("loudness is relative to the song, and colours go dim to bright", () => {
  const notes = [40, 60, 70, 80, 100].map((velocity) => ({ velocity }));
  const range = velocityRange(notes);
  assert.deepEqual(range, { lo: 40, hi: 80 }, "the 5th and 95th percentiles of five notes");
  const song = { velocity: range };
  assert.deepEqual([30, 40, 60, 80, 120].map((v) => loudness(song, v)), [0, 0, 0.5, 1, 1]);
  const flat = velocityRange([64, 64, 64].map((velocity) => ({ velocity })));
  assert.equal(flat.hi - flat.lo, 10, "no dynamics: a narrow band, not blown-up noise");
  assert.deepEqual(velocityRange([]), { lo: 0, hi: 127 });
  assert.equal(loudColour("#ffffff", 0), "#9e9e9e", "the softest at 62 % brightness");
  const sum = (hex) => parseInt(hex.slice(1, 3), 16) + parseInt(hex.slice(3, 5), 16) + parseInt(hex.slice(5, 7), 16);
  const blue = (k) => sum(loudColour("#56c4f8", k));
  assert.ok(blue(0) < blue(0.6) && blue(0.6) < blue(1));
  assert.ok(blue(1) > sum("#56c4f8"), "the loudest are lifted toward white");
});

test("hash01 is fixed per number and spread over 0..1", () => {
  assert.equal(hash01(12345), hash01(12345));
  const values = Array.from({ length: 500 }, (_, i) => hash01(i));
  assert.ok(values.every((v) => v >= 0 && v < 1));
  assert.ok(new Set(values.map((v) => v.toFixed(6))).size > 490, "hardly any repeats");
  const mean = values.reduce((a, b) => a + b, 0) / values.length;
  assert.ok(mean > 0.4 && mean < 0.6, "roughly even: " + mean);
});

test("looks: with none set, drawing is exactly the plain frame", () => {
  const s = prepareSong(SCORE);
  const layout = keyboardLayout(1280);
  const draw = (looks) => {
    const ctx = fakeCtx();
    drawFrame(ctx, s, 1.5, 1280, 720, { layout, lookahead: 2.5, hands: { L: true, R: true }, looks });
    return JSON.stringify(ctx.calls);
  };
  assert.equal(draw(undefined), draw(new Set()));
  assert.equal(draw(new Set()), draw(parseLooks("plain")));
  assert.notEqual(draw(new Set()), draw(parseLooks("glow")));
});

test("look glow: light above the hit line for each sounding key, painted before the red line", () => {
  const s = prepareSong(SCORE);
  const ctx = fakeCtx();
  drawFrame(ctx, s, 1.5, 1280, 720, { layout: keyboardLayout(1280), lookahead: 2.5, hands: { L: true, R: true }, looks: new Set(["glow"]) });
  const lights = ctx.calls.map((c, i) => (c.op === "radial" ? i : -1)).filter((i) => i >= 0);
  assert.equal(lights.length, 2, "C4 and C3 sound at 1.5 s");
  const hitLine = ctx.calls.findIndex((c) => c.style === THEME.hit && c.h === 4 && c.w === 1280);
  assert.ok(hitLine > lights[1], "the red hit line is drawn after, so it stays red");
  const quiet = fakeCtx();
  drawFrame(quiet, s, 0.2, 1280, 720, { layout: keyboardLayout(1280), lookahead: 2.5, hands: { L: true, R: true }, looks: new Set(["glow"]) });
  assert.equal(quiet.calls.filter((c) => c.op === "radial").length, 0, "nothing sounds yet");
});

test("look press: a held white key gets a shadow at its top edge, a held black key drops its back end", () => {
  const s = prepareSong({ ...SCORE, notes: [...SCORE.notes, { pitch: 61, onset: 1, offset: 3, velocity: 80, hand: "R" }] });
  const layout = keyboardLayout(1280);
  const { kbTop, kbH } = frameGeometry(720);
  const sink = Math.round(kbH * 0.05);
  const at = (ctx, pitch, style) => ctx.calls.some((c) => c.style === style && c.x === layout.span(pitch)[0] + 2 && c.y === kbTop && c.h === sink);
  const pressed = fakeCtx();
  drawFrame(pressed, s, 1.5, 1280, 720, { layout, lookahead: 2.5, hands: { L: true, R: true }, looks: new Set(["press"]) });
  assert.ok(at(pressed, 60, "#34343a"), "C4");
  assert.ok(at(pressed, 48, "#34343a"), "C3");
  assert.ok(pressed.calls.some((c) => c.style === THEME.whiteShade && c.x === layout.span(61)[0] && c.y === kbTop && c.h === sink), "C#4");
  const plain = fakeCtx();
  drawFrame(plain, s, 1.5, 1280, 720, { layout, lookahead: 2.5, hands: { L: true, R: true } });
  assert.ok(!at(plain, 60, "#34343a"));
});

test("look rounded: rounded bars, with square ends where a bar is cut off", () => {
  const s = prepareSong(SCORE);
  const ctx = fakeCtx();
  drawFrame(ctx, s, 2.0, 1280, 720, { layout: keyboardLayout(1280), lookahead: 2.5, hands: { L: true, R: true }, looks: new Set(["rounded"]) });
  const outlines = ctx.calls.filter((c) => c.op === "roundRect").filter((_, i) => i % 2 === 0); // each bar: its outline, then its body
  const r = Math.max(2, Math.round(720 * 0.006));
  const sounding = outlines.find((c) => c.h > 150 && c.w < 20); // C3: began at 1 s and sounds until 3 s
  assert.deepEqual(sounding.radii, [r, r, 0, 0], "its bottom meets the keys: square there");
  assert.ok(outlines.some((c) => c.radii.every((x) => x === r)), "C#4 has not started: rounded at both ends");
  assert.equal(ctx.calls.filter((c) => c.op === "linear").length, outlines.length, "a gradient for each bar");
});

test("look loudness: key and bar colours follow each note's velocity", () => {
  const notes = [{ pitch: 60, onset: 1, offset: 3, velocity: 100, hand: "R" }, { pitch: 64, onset: 1, offset: 3, velocity: 40, hand: "R" },
    { pitch: 67, onset: 1, offset: 3, velocity: 70, hand: "R" },
    { pitch: 72, onset: 6, offset: 7, velocity: 20, hand: "R" }, { pitch: 74, onset: 6, offset: 7, velocity: 110, hand: "R" }]; // set the song's range
  const s = prepareSong({ ...SCORE, notes });
  const layout = keyboardLayout(1280);
  const { kbTop } = frameGeometry(720);
  const ctx = fakeCtx();
  drawFrame(ctx, s, 1.5, 1280, 720, { layout, lookahead: 2.5, hands: { L: true, R: true }, looks: new Set(["loudness"]) });
  const keyColour = (pitch) => ctx.calls.find((c) => c.x === layout.span(pitch)[0] + 2 && c.y === kbTop && c.h > 50).style;
  const sum = (hex) => parseInt(hex.slice(1, 3), 16) + parseInt(hex.slice(3, 5), 16) + parseInt(hex.slice(5, 7), 16);
  assert.ok(sum(keyColour(64)) < sum(keyColour(67)) && sum(keyColour(67)) < sum(keyColour(60)), "soft, middle, loud");
  assert.equal(keyColour(60), loudColour(THEME.hands.R[0], 1));
});

test("look sparks: a burst as a note starts, gone after its life, the same every time", () => {
  const s = prepareSong(SCORE);
  const draw = (t, looks = new Set(["sparks"])) => {
    const ctx = fakeCtx();
    drawFrame(ctx, s, t, 1280, 720, { layout: keyboardLayout(1280), lookahead: 2.5, hands: { L: true, R: true }, looks });
    return ctx.calls.filter((c) => c.op === "arc");
  };
  const { kbTop } = frameGeometry(720);
  const burst = draw(1.2);
  assert.ok(burst.length >= 6, "sparks from C4 and C3: " + burst.length);
  assert.ok(burst.every((a) => a.y < kbTop - 2 && a.r >= 1.5), "above the keyboard, a few pixels across");
  assert.deepEqual(draw(1.2), burst, "a frame is drawn the same every time");
  assert.equal(draw(0.9).length, 0, "none before the notes");
  assert.equal(draw(1.95).length, 0, "all gone after 0.9 s");
  assert.equal(draw(1.2, new Set()).length, 0, "and none unless the look is on");
  const hidden = fakeCtx();
  drawFrame(hidden, s, 1.2, 1280, 720, { layout: keyboardLayout(1280), lookahead: 2.5, hands: { L: false, R: true }, looks: new Set(["sparks"]) });
  assert.ok(hidden.calls.filter((c) => c.op === "arc").length < burst.length, "a hand switched off throws no sparks");
});

test("liftOf: a key struck again is shown lifted for a moment before", () => {
  assert.equal(REPEAT_GAP, 0.08);
  assert.equal(liftOf(0, 1, 1), 0.92, "notes that touch");
  assert.equal(liftOf(0, 1.5, 1), 0.92, "one still ringing when the next begins");
  assert.ok(Math.abs(liftOf(0, 1, 1.05) - 0.97) < 1e-9, "a gap of 50 ms becomes one of 80 ms");
  assert.equal(liftOf(0, 1, 3), 1, "a real gap is left alone");
  assert.equal(liftOf(0, 1, 1.08), 1, "exactly enough");
  assert.equal(liftOf(0, 1, Infinity), 1, "no repeat");
  assert.ok(Math.abs(liftOf(0, 0.1, 0.1) - 0.06) < 1e-9, "quick repeats: a gap of 40 % of the time between");
  assert.equal(liftOf(0, 0.03, 0.05), 0.04, "never shorter than 0.04 s");
});

test("prepareSong gives each note the end it is drawn with, and keeps the data as it was", () => {
  const score = { notes: [{ pitch: 60, onset: 0, offset: 1, velocity: 80, hand: "R" }, { pitch: 60, onset: 1, offset: 2, velocity: 80, hand: "R" },
    { pitch: 64, onset: 0, offset: 2, velocity: 80, hand: "R" }], duration: 3 };
  const s = prepareSong(score);
  assert.deepEqual(s.notes.map((n) => [n.pitch, n.lift]), [[60, 0.92], [64, 2], [60, 2]]);
  assert.equal(score.notes[0].offset, 1);
  assert.ok(!("lift" in score.notes[0]), "the score itself is not changed");
});

test("a repeated key goes dark between two strikes, and the bars have a gap", () => {
  const s = prepareSong({ duration: 3, notes: [{ pitch: 60, onset: 0, offset: 1, velocity: 80, hand: "R" }, { pitch: 60, onset: 1, offset: 2, velocity: 80, hand: "R" }] });
  const layout = keyboardLayout(1280);
  const { kbTop } = frameGeometry(720);
  const litAt = (t) => {
    const ctx = fakeCtx();
    drawFrame(ctx, s, t, 1280, 720, { layout, lookahead: 2.5, hands: { L: true, R: true } });
    return ctx.calls.some((c) => c.style === THEME.hands.R[0] && c.x === layout.span(60)[0] + 2 && c.y === kbTop && c.h > 50);
  };
  assert.ok(litAt(0.5) && !litAt(0.96) && litAt(1.05));
});

test("ringing: bright while the key is down, a faint tail and key while the pedal holds the note on", () => {
  const s = prepareSong({ duration: 4, notes: [{ pitch: 60, onset: 0, offset: 2, press: 0.5, velocity: 80, hand: "R" }] });
  assert.deepEqual([s.notes[0].lift, s.notes[0].ring, s.hasRinging], [0.5, 2, true]);
  assert.equal(prepareSong(SCORE).hasRinging, false, "no presses known: nothing to show apart");
  const layout = keyboardLayout(1280);
  const { kbTop } = frameGeometry(720);
  const [x0, x1] = layout.span(60);
  const draw = (t, ringing) => {
    const ctx = fakeCtx();
    drawFrame(ctx, s, t, 1280, 720, { layout, lookahead: 2.5, hands: { L: true, R: true }, ringing });
    return ctx.calls;
  };
  const keyFill = (calls) => calls.find((c) => c.x === x0 + 2 && c.y === kbTop && c.h > 50)?.style ?? null;
  const sum = (hex) => parseInt(hex.slice(1, 3), 16) + parseInt(hex.slice(3, 5), 16) + parseInt(hex.slice(5, 7), 16);
  assert.equal(keyFill(draw(0.3)), THEME.hands.R[0], "held: lit in the hand colour");
  const tint = keyFill(draw(1.0));
  assert.ok(tint && tint !== THEME.hands.R[0] && sum(tint) > sum(THEME.hands.R[0]), "ringing: a paler tint");
  assert.equal(keyFill(draw(1.0, false)), null, "with ringing off the key is shown up");
  assert.equal(keyFill(draw(2.1)), null, "silent: up");
  const tail = draw(0.3).filter((c) => c.x === x0 + 5 && c.w === x1 - x0 - 10 && c.y < kbTop);
  assert.equal(tail.length, 1, "a narrower tail above the bright bar");
  assert.ok(!draw(1.0).some((c) => c.x === x0 + 2 && c.y === kbTop - 4), "the red hit line is not lit for a ringing key");
});
