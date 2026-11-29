// Unit tests for the app's side navigation and the Home, Practice and Settings pages (their pure helpers).
import { test } from "node:test";
import assert from "node:assert/strict";
import { SECTIONS, activeSection, finishedCount, jobSummary, wantsSlim } from "../../src/pianoviz/app/web/nav.js";
import { barLayout, dayLetter, practiceUrl } from "../../src/pianoviz/app/web/activity.js";
import { continueSong, earLines, greeting, libraryTotals, nextLesson, recentSongs } from "../../src/pianoviz/app/web/home.js";
import { practisedRows, songGroups } from "../../src/pianoviz/app/web/practice.js";
import { SETTINGS, readSetting, writeSetting } from "../../src/pianoviz/app/web/settings.js";
import { LESSONS } from "../../src/pianoviz/app/web/lessons.js";

test("every page belongs to one section of the menu", () => {
  const cases = [
    ["/", "", "home"], ["/index.html", "", "home"], ["/app/library.html", "", "songs"], ["/app/sheet.html", "", "songs"],
    ["/app/video.html", "", "songs"], ["/app/create.html", "", "create"], ["/app/practice.html", "", "practice"],
    ["/app/learn.html", "", "learn"], ["/app/learn.html", "#major-scale", "learn"], ["/app/learn.html", "#your-songs", "learn"],
    ["/app/learn.html", "#ear", "ear"], ["/app/learn.html", "#metronome", "ear"], ["/app/settings.html", "", "settings"],
    ["/app/book.html", "", "book"], ["/app/book.html", "#minor", "book"], ["/app/listen.html", "", "listen"],
    ["/out/Vol%202/01%20First/First.html", "", "songs"], ["/out/live/live.html", "", "live"], ["/app/unknown.html", "", null],
  ];
  for (const [path, hash, want] of cases) assert.equal(activeSection(path, hash), want, `${path}${hash}`);
  for (const s of SECTIONS) assert.ok(s.href && s.label && s.hint, s.id); // each has somewhere to go and a tooltip
  assert.equal(new Set(SECTIONS.map((s) => s.id)).size, SECTIONS.length);
});

test("the menu is slim in a player and in narrow windows, else as you left it", () => {
  assert.equal(wantsSlim({ inPlayer: true, width: 2000, saved: "full" }), true);
  assert.equal(wantsSlim({ inPlayer: false, width: 1400, saved: null }), false);
  assert.equal(wantsSlim({ inPlayer: false, width: 800, saved: null }), true);
  assert.equal(wantsSlim({ inPlayer: false, width: 800, saved: "full" }), false, "your choice beats the window width");
  assert.equal(wantsSlim({ inPlayer: false, width: 1800, saved: "slim" }), true);
});

const job = (status, extra = {}) => ({ status, name: "Vol. 3.mp4", progress: null, ...extra });

test("finished songs are counted across jobs, so the library knows when to refresh", () => {
  assert.equal(finishedCount([]), 0);
  assert.equal(finishedCount([job("done"), job("running", { progress: { done: 3 } }), job("failed"), job("done", { progress: { done: 2 } })]), 1 + 3 + 3);
});

test("the processing note says what is running, how far, and what waits", () => {
  assert.equal(jobSummary([job("done"), job("failed")]), null);
  const busy = jobSummary([job("queued", { name: "b.wav" }), job("running", { progress: { overall: 0.4286, eta: 750 } })]);
  assert.deepEqual([busy.name, busy.percent, busy.waiting], ["Vol. 3.mp4", 43, 1]);
  assert.equal(busy.text, "43% · about 13 min left");
  assert.equal(jobSummary([job("running", { progress: { overall: 0.1, eta: 7260 } })]).text, "10% · about 2 h 01 min left");
  assert.equal(jobSummary([job("queued")]).text, "Waiting to start");
  assert.equal(jobSummary([job("running", { progress: { overall: 0.5 } })]).text, "50%");
});

test("the bars scale to the busiest day, never below ten minutes", () => {
  const days = [{ date: "2026-10-23", minutes: 0, sessions: 0 }, { date: "2026-10-24", minutes: 30, sessions: 2 }, { date: "2026-10-25", minutes: 15, sessions: 1 }];
  const layout = barLayout(days, { width: 100, height: 100, gap: 10, top: 10, bottom: 10 });
  const [none, most, half] = layout.bars;
  assert.equal(none.height, 0);
  assert.equal(most.height, 80);
  assert.equal(half.height, 40);
  assert.equal(most.y + most.height, layout.base, "bars stand on the baseline");
  assert.ok(most.x > none.x && half.x > most.x && half.x + half.width <= 100.001);
  const short = barLayout([{ date: "2026-10-24", minutes: 2, sessions: 1 }], { height: 96 }).bars[0];
  assert.ok(short.height < 20, "two minutes is a short bar, not a full one");
  assert.ok(barLayout([{ date: "2026-10-24", minutes: 0.2, sessions: 1 }]).bars[0].height >= 3, "but it is visible");
});

test("day letters and the practice link", () => {
  assert.equal(dayLetter("2026-10-24"), "S"); // a Saturday
  assert.equal(dayLetter("2026-10-26"), "M");
  assert.equal(practiceUrl("/out/a/a.html"), "/out/a/a.html?app=1&practice=R");
  assert.equal(practiceUrl("/out/a/a.html", { hand: "both", speed: 0.75, hearFirst: true }), "/out/a/a.html?app=1&practice=both&speed=0.75&hear=1");
});

test("Home greets by the hour", () => {
  assert.deepEqual([2, 8, 13, 19].map(greeting), ["Late night", "Good morning", "Good afternoon", "Good evening"]);
});

test("Home suggests the first lesson with exercises left", () => {
  const first = nextLesson({});
  assert.equal(first.next.id, LESSONS[0].id);
  assert.deepEqual([first.next.number, first.next.done, first.next.of, first.finished, first.total], [1, 0, LESSONS[0].exercises.length, 0, LESSONS.length]);
  const all = Object.fromEntries(LESSONS.map((l) => [l.id, l.exercises.map((_, i) => i)]));
  assert.equal(nextLesson(all).next, null);
  assert.equal(nextLesson(all).finished, LESSONS.length);
  const part = { ...all, [LESSONS[2].id]: [0] };
  const next = nextLesson(part).next;
  assert.deepEqual([next.id, next.number, next.done], [LESSONS[2].id, 3, 1]);
  assert.equal(nextLesson({ [LESSONS[0].id]: [99] }).next.done, 0, "an exercise number that no longer exists counts for nothing");
});

const SONGS = [
  { id: "a", title: "A", player: "/out/a/a.html", modified: 10, favourite: false, duration: 3600, set: null },
  { id: "b", title: "B", player: "/out/b/b.html", modified: 30, favourite: true, duration: 1800, set: "Vol" },
  { id: "c", title: "C", player: null, modified: 99, favourite: true, duration: 60, set: null },
  { id: "d", title: "D", player: "/out/d/d.html", modified: 20, favourite: false, duration: 90, set: null, practice: { sessions: 2, minutes: 12, last: 500, best: 0.9 }, recordings: 1 },
];

test("Home lists the newest songs that can be played, and carries on where you stopped", () => {
  assert.deepEqual(recentSongs(SONGS, 2).map((s) => s.id), ["b", "d"]);
  assert.equal(continueSong([{ song: "gone", hand: "R", last: 1 }, { song: "d", hand: "L", last: 400 }], SONGS).song.id, "d");
  assert.equal(continueSong([{ song: "c", hand: "R", last: 1 }], SONGS), null, "a song without a player can't be practised");
  assert.equal(continueSong(undefined, SONGS), null);
  assert.deepEqual(libraryTotals(SONGS), { count: 4, hours: 1, minutes: 33 });
});

test("Home summarises ear training only for what you have tried", () => {
  assert.deepEqual(earLines({}), []);
  assert.deepEqual(earLines({ intervals: { level: 1, asked: 40, right: 31 }, chords: { level: 0, asked: 0, right: 0 } }), ["Intervals: level 2, 78% right of 40"]);
});

test("the Practice chooser puts what you practised first, then favourites, each song once", () => {
  const groups = songGroups(SONGS, [{ song: "d" }, { song: "gone" }]);
  assert.deepEqual(groups.map((g) => [g.label, g.songs.map((s) => s.id)]),
    [["Practised recently", ["d"]], ["Favourites", ["b"]], ["All songs", ["a"]]]);
  assert.deepEqual(songGroups(SONGS.slice(0, 1)).map((g) => g.label), ["All songs"]);
  assert.deepEqual(songGroups([]), []);
});

test("the Practice table lists practised songs, newest first", () => {
  const more = [...SONGS, { ...SONGS[0], id: "e", practice: { sessions: 1, minutes: 3, last: 900, best: null } }];
  assert.deepEqual(practisedRows(more).map((r) => [r.song.id, r.sessions, r.takes]), [["e", 1, 0], ["d", 2, 1]]);
});

test("settings are read with their defaults and survive a storage that refuses", () => {
  const store = new Map();
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  assert.equal(readSetting(storage, "look"), "plain");
  assert.equal(readSetting(storage, "ringing"), "on");
  assert.equal(writeSetting(storage, "look", "glow"), true);
  assert.equal(readSetting(storage, "look"), "glow");
  assert.equal(store.get("pianoviz.look"), "glow", "the key the player reads");
  const broken = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } };
  assert.equal(readSetting(broken, "nav"), "");
  assert.equal(writeSetting(broken, "nav", "slim"), false);
  assert.equal(SETTINGS.videoLook.key, "pianoviz.videoLook");
});
