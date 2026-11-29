// Unit tests for listening: the queue, the listener that plays it (with a fake audio element) and your piano
// playing along (with a fake MIDI output). Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  Queue, audioFor, clock, describeSongs, fadeFactor, groupBySet, listenable, needsRestart, pianoPlan, pianoSong, shiftOctaves, shuffled, usesPiano,
} from "../../src/pianoviz/app/web/queue.js";
import { GENERATED_GAIN, Listener } from "../../src/pianoviz/app/web/listener.js";
import { PianoAlong } from "../../src/pianoviz/app/web/pianoalong.js";

const song = (n, extra = {}) => ({ id: `s${n}.score.json`, title: `Song ${n}`, audio: `/out/s${n}.m4a`, duration: 100 + n, set: null, ...extra });
const songs = (n) => Array.from({ length: n }, (_, i) => song(i + 1));
const ids = (list) => list.map((s) => s.id.replace(".score.json", ""));
const fixed = (values) => { let i = 0; return () => values[i++ % values.length]; }; // a "random" that repeats these

// --- the queue --------------------------------------------------------------------------------

test("only songs with audio can be listened to", () => {
  const list = [song(1), song(2, { audio: null }), song(3)];
  assert.deepEqual(ids(listenable(list)), ["s1", "s3"]);
});

test("an app that started before piano versions were added is told apart from songs that just have none", () => {
  assert.equal(needsRestart([{ id: "a" }, { id: "b" }]), true, "no song carries a piano field at all: an old app");
  assert.equal(needsRestart([{ id: "a", audio: "/out/a.m4a" }]), true, "an app that knows audio but not piano versions");
  assert.equal(needsRestart([{ id: "a", audio: null, piano: null }, { id: "b", audio: "/out/b.m4a", piano: null }]), false, "a field that says 'none' is a new app");
  assert.equal(needsRestart([]), false, "no songs: nothing to say");
});

test("which file plays for each sound", () => {
  const both = { piano: "/out/a.piano.m4a", audio: "/out/a.m4a" };
  assert.equal(audioFor(both), "/out/a.m4a", "the recording");
  assert.equal(audioFor(both, "piano"), "/out/a.m4a", "your digital piano plays: the recording, muted, keeps time");
  assert.equal(audioFor(both, "both"), "/out/a.m4a");
  assert.equal(audioFor(both, "generated"), "/out/a.piano.m4a", "the app's own piano sound");
  assert.equal(audioFor({ audio: "/out/a.m4a" }, "generated"), "/out/a.m4a", "none made yet: the recording");
  assert.equal(audioFor({ piano: "/out/a.piano.m4a", audio: null }, "original"), "/out/a.piano.m4a", "no recording: the generated one");
  assert.equal(audioFor({ piano: null, audio: null }), null);
  assert.deepEqual(ids(listenable([{ id: "a.score.json", piano: "/p" }, { id: "b.score.json" }, { id: "c.score.json", audio: "/a" }])), ["a", "c"]);
});

test("shuffling keeps every song once and is the random's choice", () => {
  const out = shuffled([1, 2, 3, 4, 5], fixed([0.99, 0.5, 0.2, 0]));
  assert.deepEqual([...out].sort(), [1, 2, 3, 4, 5]);
  assert.notDeepEqual(out, [1, 2, 3, 4, 5]);
  assert.deepEqual(shuffled([1, 2, 3], fixed([0.99])), [1, 2, 3], "a random that always says 'last' changes nothing");
  assert.deepEqual(shuffled([]), []);
});

test("a queue plays in order, from any song, and ends (or starts over with repeat all)", () => {
  const q = new Queue();
  assert.equal(q.load(songs(4), "s3.score.json").id, "s3.score.json");
  assert.deepEqual(ids(q.upNext()), ["s4"]);
  assert.equal(q.advance().id, "s4.score.json");
  assert.equal(q.advance("off"), null, "the end");
  assert.equal(q.current.id, "s4.score.json", "still on the last song");
  assert.equal(q.advance("all").id, "s1.score.json", "repeat all starts over");
  assert.equal(q.previous().id, "s1.score.json", "the first has nothing before it");
  assert.equal(q.jump(2).id, "s3.score.json");
  assert.equal(q.jump(9), null);
  assert.equal(new Queue().load([]), null);
});

test("shuffle keeps the song playing and mixes the rest; turning it off goes back to the order", () => {
  const q = new Queue(fixed([0, 0.3, 0.6, 0.9]));
  q.load(songs(5), "s3.score.json");
  q.setShuffle(true);
  assert.equal(q.current.id, "s3.score.json");
  assert.equal(q.index, 0);
  assert.deepEqual(ids(q.items).sort(), ["s1", "s2", "s3", "s4", "s5"]);
  q.advance();
  const second = q.current.id;
  q.setShuffle(false);
  assert.deepEqual(ids(q.items), ["s1", "s2", "s3", "s4", "s5"]);
  assert.equal(q.current.id, second, "the song playing keeps playing");
  const again = new Queue(fixed([0.5]));
  assert.equal(again.load(songs(4), "s2.score.json", true).id, "s2.score.json", "a song chosen plays first even when shuffled");
  assert.equal(again.items.length, 4);
  assert.equal(new Queue(fixed([0])).load(songs(3), null, true) !== null, true, "shuffled from nothing: some song first");
});

test("repeat all with shuffle mixes again for the next round", () => {
  const q = new Queue(fixed([0, 0.5, 0.2, 0.9, 0.1]));
  q.load(songs(4), null, true);
  while (q.advance()) { /* to the end */ }
  const before = ids(q.items).join();
  assert.ok(q.advance("all"));
  assert.equal(q.index, 0);
  assert.deepEqual(ids(q.items).sort(), ["s1", "s2", "s3", "s4"], `a new order of the same songs (was ${before})`);
});

test("removing songs from the queue", () => {
  const q = new Queue();
  q.load(songs(5), "s3.score.json");
  q.remove(0);
  assert.deepEqual([q.index, q.current.id], [1, "s3.score.json"], "before the current: the current keeps its song");
  q.remove(3);
  assert.deepEqual(ids(q.items), ["s2", "s3", "s4"]);
  q.remove(1);
  assert.equal(q.current.id, "s4.score.json", "the playing song removed: the next takes its place");
  q.remove(1);
  assert.equal(q.current.id, "s2.score.json", "the last one removed: the one before");
  q.remove(7);
  assert.equal(q.items.length, 1);
});

test("a queue is kept and brought back, minus songs that are gone", () => {
  const q = new Queue(fixed([0.4, 0.8]));
  q.load(songs(4), "s2.score.json", true);
  q.advance();
  const saved = JSON.parse(JSON.stringify(q));
  const back = new Queue();
  assert.equal(back.restore(saved, songs(4)), true);
  assert.deepEqual([ids(back.items), back.index, back.shuffle], [ids(q.items), q.index, true]);
  assert.equal(back.current.id, q.current.id);
  const fewer = new Queue();
  assert.equal(fewer.restore(saved, songs(4).filter((s) => s.id !== q.current.id)), true);
  assert.equal(fewer.items.length, 3, "the missing song is dropped");
  assert.equal(new Queue().restore(saved, []), false);
  assert.equal(new Queue().restore(null, songs(2)), false);
});

test("times, lengths, groups and the piano's plan", () => {
  assert.deepEqual([187, 3725, 0, 59.9, NaN, -1].map(clock), ["3:07", "1:02:05", "0:00", "0:59", "–:––", "–:––"]);
  assert.equal(describeSongs([song(1, { duration: 1800 }), song(2, { duration: 2000 })]), "2 songs · 63 min".replace("63 min", "1 h 03 min"));
  assert.equal(describeSongs([song(1, { duration: 200 })]), "1 song · 3 min");
  const groups = groupBySet([song(1, { set: "Vol 1" }), song(2), song(3, { set: "Vol 2" }), song(4, { set: "Vol 1" })]);
  assert.deepEqual(groups.map((g) => [g.name, ids(g.songs)]), [["Vol 1", ["s1", "s4"]], ["Vol 2", ["s3"]], [null, ["s2"]]]);
  assert.deepEqual([fadeFactor(30000), fadeFactor(6000), fadeFactor(0), fadeFactor(-5)], [1, 0.5, 0, 0]);
  assert.deepEqual(pianoPlan("original", true), { piano: false, mute: false });
  assert.deepEqual(pianoPlan("generated", true), { piano: false, mute: false });
  assert.deepEqual(pianoPlan("both", true), { piano: true, mute: false });
  assert.deepEqual(pianoPlan("piano", true), { piano: true, mute: true }, "your piano instead of the recording");
  assert.deepEqual(pianoPlan("piano", false), { piano: false, mute: false }, "no piano: the recording plays as it is");
  assert.deepEqual(["piano", "both", "original", "generated"].map(usesPiano), [true, true, false, false]);
  const ordered = pianoSong({ notes: [{ onset: 2 }, { onset: 1 }], pedals: [{ onset: 5 }, { onset: 3 }] });
  assert.deepEqual([ordered.notes.map((n) => n.onset), ordered.pedals.map((p) => p.onset)], [[1, 2], [3, 5]]);
});

// --- the listener -----------------------------------------------------------------------------

class FakeAudio extends EventTarget {
  constructor() {
    super();
    this.srcValue = null;
    this.paused = true;
    this.ended = false;
    this.currentTime = 0;
    this.duration = NaN;
    this.volume = 1;
    this.plays = 0;
  }
  set src(v) { this.srcValue = v; this.currentTime = 0; this.ended = false; this.paused = true; this.duration = NaN; }
  getAttribute(name) { return name === "src" ? this.srcValue : null; }
  removeAttribute() { this.srcValue = null; }
  load() {}
  play() {
    this.plays++;
    this.paused = false;
    this.ended = false;
    this.dispatchEvent(new Event("play"));
    if (this.broken === true || this.broken?.has(this.srcValue)) { // a file that can't be played: an error, never "playing"
      this.dispatchEvent(new Event("error"));
      return Promise.resolve();
    }
    this.dispatchEvent(new Event("playing"));
    return Promise.resolve();
  }
  pause() { if (!this.paused) { this.paused = true; this.dispatchEvent(new Event("pause")); } }
  finish() { this.paused = true; this.ended = true; this.dispatchEvent(new Event("ended")); }
  fail() { this.dispatchEvent(new Event("error")); }
  metadata(duration) { this.duration = duration; this.dispatchEvent(new Event("loadedmetadata")); }
}

function listener(extra = {}) {
  const audio = new FakeAudio();
  const store = new Map();
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  const clockState = { now: 1_000_000 };
  const l = new Listener({ audio, storage, now: () => clockState.now, random: fixed([0.3, 0.7, 0.1]), ...extra });
  return { l, audio, store, storage, clockState };
}

test("play starts the first song; when it ends the next begins by itself, and with repeat off the end stops", () => {
  const { l, audio } = listener();
  assert.equal(l.repeat, "all", "background music goes round again unless you say otherwise");
  l.setRepeat("off");
  assert.equal(l.play(songs(3)), true);
  assert.equal(audio.srcValue, "/out/s1.m4a");
  assert.equal(l.state.playing, true);
  audio.finish();
  assert.equal(audio.srcValue, "/out/s2.m4a");
  assert.equal(l.state.playing, true, "playing the second song without a click");
  audio.finish();
  audio.finish();
  assert.equal(l.state.playing, false, "the end of the queue stops");
  assert.equal(l.state.finished, true);
  assert.equal(audio.srcValue, "/out/s3.m4a");
  l.toggle();
  assert.equal(audio.srcValue, "/out/s1.m4a", "play again starts the queue over");
  assert.equal(l.state.playing, true);
});

test("your digital piano is the first choice; the sound can be switched without losing the place", () => {
  const withPiano = (n) => song(n, { piano: `/out/s${n}.piano.m4a` });
  const { l, audio } = listener();
  assert.equal(l.sound, "piano", "your digital piano, with nothing chosen");
  l.play([withPiano(1), song(2), withPiano(3)]);
  assert.equal(audio.srcValue, "/out/s1.m4a", "the recording plays as the clock the piano follows");
  assert.deepEqual([l.state.sound, l.state.heard], ["piano", "original"]);
  audio.finish();
  audio.finish();
  audio.currentTime = 41;
  l.setSound("generated");
  assert.equal(audio.srcValue, "/out/s3.piano.m4a", "the app's own piano sound");
  assert.equal(l.state.heard, "generated");
  assert.equal(l.state.playing, true, "still playing");
  audio.metadata(200);
  assert.equal(audio.currentTime, 41, "from the same moment");
  assert.ok(Math.abs(audio.volume - 0.8 * GENERATED_GAIN) < 1e-9, "made as loud as the recordings");
  l.jump(1);
  assert.deepEqual([audio.srcValue, audio.volume], ["/out/s2.m4a", 0.8], "none made for song 2: its recording, at your volume");
  l.pause();
  audio.currentTime = 7;
  l.setSound("original");
  assert.equal(audio.srcValue, "/out/s2.m4a");
  l.jump(0);
  l.pause();
  audio.currentTime = 7;
  l.setSound("generated");
  assert.equal(audio.srcValue, "/out/s1.piano.m4a");
  assert.equal(l.state.playing, false, "paused stays paused");
  audio.metadata(180);
  assert.equal(audio.currentTime, 7);
  l.setSound("both");
  assert.deepEqual([audio.srcValue, audio.volume], ["/out/s1.m4a", 0.8]);
  l.setSound("bogus");
  assert.equal(l.sound, "both", "not an option: ignored");
  const stored = (saved) => new Listener({ audio: new FakeAudio(), storage: { getItem: () => JSON.stringify(saved), setItem() {} } });
  assert.equal(stored({ sound: "original" }).sound, "original", "your choice is remembered");
  assert.equal(stored({ source: "piano", piano: "off" }).sound, "piano", "an earlier version's settings: your digital piano now");
  assert.equal(stored({ piano: "with" }).sound, "both", "an earlier 'recording and my piano'");
  assert.equal(stored({ repeat: "off" }).repeat, "all", "an old saved 'off' was only the old default");
  assert.equal(stored({ repeat: "off", repeatChosen: true }).repeat, "off", "but one you chose stays");
});

test("songs without audio are skipped; nothing to play says so", () => {
  const { l, audio } = listener();
  assert.equal(l.play([song(1, { audio: null }), song(2), song(3, { audio: null })]), true);
  assert.deepEqual(ids(l.state.items), ["s2"]);
  assert.equal(audio.srcValue, "/out/s2.m4a");
  assert.equal(l.play([song(1, { audio: null })]), false);
});

test("repeat: off, all, one", () => {
  const { l, audio } = listener();
  l.play(songs(2));
  l.setRepeat("one");
  audio.currentTime = 50;
  audio.finish();
  assert.equal(audio.srcValue, "/out/s1.m4a", "the same song again");
  assert.equal(audio.currentTime, 0);
  assert.equal(l.state.playing, true);
  l.next();
  assert.equal(audio.srcValue, "/out/s2.m4a", "a click on next still moves on");
  l.setRepeat("all");
  audio.finish();
  assert.equal(audio.srcValue, "/out/s1.m4a", "round again");
  l.setRepeat("sideways");
  assert.equal(l.repeat, "all", "not an option: ignored");
});

test("next, previous (a restart when well into a song) and jumping in the queue", () => {
  const { l, audio } = listener();
  l.setRepeat("off");
  l.play(songs(4), "s2.score.json");
  l.next();
  assert.equal(audio.srcValue, "/out/s3.m4a");
  audio.currentTime = 10;
  l.previous();
  assert.deepEqual([audio.srcValue, audio.currentTime], ["/out/s3.m4a", 0], "10 s in: back to the start of this song");
  audio.currentTime = 1;
  l.previous();
  assert.equal(audio.srcValue, "/out/s2.m4a", "at the start: the song before");
  l.jump(3);
  assert.equal(audio.srcValue, "/out/s4.m4a");
  l.next();
  assert.equal(audio.srcValue, "/out/s4.m4a", "next at the end of the queue does nothing (repeat is off)");
  l.jump(0);
  l.previous();
  assert.equal(audio.srcValue, "/out/s1.m4a", "nothing before the first song");
});

test("pause, play, seek and volume", () => {
  const { l, audio } = listener();
  assert.equal(l.state.song, null);
  l.toggle(); // nothing queued: nothing happens
  assert.equal(audio.plays, 0);
  l.play(songs(2));
  l.toggle();
  assert.equal(l.state.playing, false);
  l.toggle();
  assert.equal(l.state.playing, true);
  audio.metadata(200);
  assert.equal(l.state.duration, 200);
  l.seek(500);
  assert.equal(audio.currentTime, 200, "not past the end");
  l.seek(-4);
  assert.equal(audio.currentTime, 0);
  l.setVolume(2);
  assert.deepEqual([l.volume, audio.volume], [1, 1]);
  l.setVolume(0.25);
  assert.equal(audio.volume, 0.25);
});

test("a song that can't be played is told about and skipped, but not forever", () => {
  const { l, audio } = listener();
  audio.broken = new Set(["/out/s1.m4a"]);
  l.play(songs(3));
  assert.equal(audio.srcValue, "/out/s2.m4a", "the broken one is skipped");
  assert.match(l.state.notice, /Song 1.*couldn't be played/);
  assert.equal(l.state.playing, true);
  const all = listener(); // every file broken, with repeat all: one round of tries, then it stops
  all.audio.broken = true;
  all.l.play(songs(3));
  assert.equal(all.audio.plays, 3, "each song tried once");
  assert.equal(all.l.state.playing, false, "it stops instead of trying for ever");
});

test("the sleep timer fades the music out, then stops it", () => {
  const { l, audio, clockState } = listener();
  l.play(songs(2));
  l.setSleep(30);
  assert.equal(l.state.sleepLeft, 30 * 60000);
  clockState.now += 29 * 60000;
  l.tick();
  assert.equal(audio.volume, 0.8, "full volume until the last seconds");
  clockState.now += 54_000; // 6 s left
  l.tick();
  assert.ok(Math.abs(audio.volume - 0.4) < 1e-9, `half way through the fade (${audio.volume})`);
  clockState.now += 7000;
  l.tick();
  assert.equal(l.state.playing, false);
  assert.equal(audio.volume, 0.8, "the volume is back for next time");
  assert.equal(l.state.sleepLeft, null);
  assert.match(l.state.notice, /sleep timer/i);
  l.setSleep(15);
  l.setSleep(null);
  assert.equal(l.state.sleepLeft, null, "cancelled");
});

test("your place and your choices are kept, and come back paused", () => {
  const first = listener();
  first.l.play(songs(4), "s2.score.json", { shuffle: false });
  first.l.setRepeat("all");
  first.l.setSound("both");
  first.l.setSync(-120);
  first.l.setOctave(-1);
  first.l.setOctave(5); // not offered: ignored
  first.l.setVolume(0.5);
  first.audio.currentTime = 42;
  first.l.save();
  const second = listener();
  second.store.set("pianoviz.listen", first.store.get("pianoviz.listen"));
  const again = new Listener({ audio: second.audio, storage: second.storage, now: () => 0 });
  assert.deepEqual([again.repeat, again.sound, again.sync, again.octave, again.volume], ["all", "both", -120, -1, 0.5]);
  assert.equal(again.restore(songs(4)), true);
  assert.equal(second.audio.srcValue, "/out/s2.m4a");
  assert.equal(again.state.playing, false, "paused");
  second.audio.metadata(180);
  assert.equal(second.audio.currentTime, 42, "at the same place");
  assert.equal(new Listener({ audio: new FakeAudio(), storage: { getItem: () => "{broken", setItem() {} } }).repeat, "all", "unreadable settings: the defaults");
  assert.equal(new Listener({ audio: new FakeAudio() }).restore(songs(2)), false, "nothing was kept");
});

test("a bar that listens is told about every change", () => {
  const { l, audio } = listener();
  const seen = [];
  const stop = l.on((s) => seen.push([s.song?.id ?? null, s.playing]));
  l.play(songs(2));
  assert.ok(seen.some(([id, playing]) => id === "s1.score.json" && playing));
  const count = seen.length;
  stop();
  audio.finish();
  assert.equal(seen.length, count, "stopped listening");
});

// --- the piano playing along -------------------------------------------------------------------

function fakePiano() {
  const sent = [];
  return { sent, send: (bytes, at) => sent.push([...bytes, at]), clear: () => sent.push("clear") };
}

const score = { notes: [{ pitch: 60, onset: 1, offset: 2, press: 1.5, velocity: 80, hand: "R" }, { pitch: 64, onset: 1.2, offset: 2, velocity: 70, hand: "L" },
  { pitch: 67, onset: 40, offset: 41, velocity: 60, hand: "R" }], pedals: [{ onset: 0.9, offset: 2 }] };

async function along(extra = {}) {
  const piano = fakePiano();
  const clockMs = { now: 10_000 };
  const a = new PianoAlong({ fetchScore: async () => score, now: () => clockMs.now, ...extra });
  a.setOutput(piano);
  const s1 = song(1);
  a.update({ song: s1, t: 0.2, playing: true }, true); // asks for the notes
  await a.loading;
  await new Promise((r) => setTimeout(r, 0));
  return { a, piano, clockMs, s1 };
}

test("the piano gets the song's notes just ahead of the audio clock, with the finger's lift and the pedal", async () => {
  const { a, piano, clockMs, s1 } = await along();
  assert.deepEqual(piano.sent, [], "nothing until the notes are in");
  a.update({ song: s1, t: 0.95, playing: true }, true); // 0.3 s ahead: the notes at 1.0 and 1.2 s
  const on = piano.sent.filter((m) => m[0] === 0x90);
  assert.deepEqual(on.map((m) => [m[1], m[2], Math.round(m[3] - clockMs.now)]), [[60, 80, 50], [64, 70, 250]]);
  assert.ok(piano.sent.some((m) => m[0] === 0xb0 && m[1] === 64 && m[2] === 127), "the pedal goes down");
  assert.equal(piano.sent.filter((m) => m[0] === 0x90).length, 2);
  clockMs.now += 50;
  a.update({ song: s1, t: 1.0, playing: true }, true);
  assert.equal(piano.sent.filter((m) => m[0] === 0x90).length, 2, "each note is sent once");
  clockMs.now += 250;
  a.update({ song: s1, t: 1.25, playing: true }, true);
  const off = piano.sent.filter((m) => m[0] === 0x80);
  assert.equal(Math.round(off.find((m) => m[1] === 60)[3] - clockMs.now), 250, "the finger lifts at its press, sent once it is near");
});

test("the piano is early or late by the sync setting", async () => {
  const { a, piano, clockMs, s1 } = await along();
  a.update({ song: s1, t: 0.8, playing: true, sync: 150 }, true);
  const first = piano.sent.find((m) => m[0] === 0x90);
  assert.equal(Math.round(first[3] - clockMs.now), 50, "sent 150 ms earlier: 200 - 150");
});

test("pausing, a seek, another song, the mode off or no piano all silence it", async () => {
  const { a, piano, clockMs, s1 } = await along();
  a.update({ song: s1, t: 0.8, playing: true }, true);
  piano.sent.length = 0;
  a.update({ song: s1, t: 0.9, playing: false }, true);
  assert.ok(piano.sent.some((m) => m[0] === 0xb0 && m[1] === 123), "all notes off when paused");
  a.update({ song: s1, t: 0.9, playing: true }, true);
  piano.sent.length = 0;
  clockMs.now += 100;
  a.update({ song: s1, t: 30, playing: true }, true); // jumped from 0.9 to 30 in 100 ms: a seek
  assert.ok(piano.sent.some((m) => m[0] === 0xb0 && m[1] === 123), "a seek silences what rang");
  piano.sent.length = 0;
  a.update({ song: s1, t: 30.1, playing: true }, false);
  a.update({ song: s1, t: 30.2, playing: true }, true);
  assert.ok(!piano.sent.some((m) => m[0] === 0x90), "switched off and on: it picks up from the next notes");
  a.setOutput(null);
  a.update({ song: s1, t: 40, playing: true }, true);
  assert.deepEqual(piano.sent.filter((m) => m[0] === 0x90), [], "no piano, no notes");
  const other = song(2);
  a.setOutput(piano);
  a.update({ song: other, t: 0.1, playing: true }, true);
  assert.equal(a.song, null, "another song: its own notes are fetched");
});

test("a song whose pedal is already down when its notes arrive gets the pedal at once", async () => {
  const { a, piano, clockMs, s1 } = await along();
  a.update({ song: s1, t: 1.2, playing: true }, true); // the notes came in late: the pedal (0.9 to 2 s) began before
  const down = piano.sent.find((m) => m[0] === 0xb0 && m[1] === 64 && m[2] === 127);
  assert.ok(down, "the pedal goes down");
  assert.equal(down[3], clockMs.now, "now, not never");
});

test("your piano plays the song an octave or two up or down, and a change stops what rang in the old octave", async () => {
  const { a, piano, s1 } = await along();
  a.update({ song: s1, t: 0.95, playing: true, octave: 1 }, true);
  assert.deepEqual(piano.sent.filter((m) => m[0] === 0x90).map((m) => m[1]), [72, 76], "an octave up");
  piano.sent.length = 0;
  a.update({ song: s1, t: 1.0, playing: true, octave: -2 }, true);
  assert.ok(piano.sent.some((m) => m[0] === 0xb0 && m[1] === 123), "all notes off first");
  assert.ok(piano.sent.some((m) => m[0] === 0xb0 && m[1] === 64 && m[2] === 127), "the pedal held again");
  assert.deepEqual(shiftOctaves({ notes: [{ pitch: 30 }, { pitch: 100 }], pedals: [] }, 1).notes.map((n) => n.pitch), [42],
    "a note pushed past the top of the 88 keys is left out");
  assert.deepEqual(shiftOctaves({ notes: [{ pitch: 30 }], pedals: [] }, -1).notes, [], "and past the bottom");
});
