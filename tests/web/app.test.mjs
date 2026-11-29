// Unit tests for the app's library page helpers. Run: node --test tests/web/*.test.mjs (also run by pytest).
import { test } from "node:test";
import assert from "node:assert/strict";
import { fmtDuration, groupSongs, matches, moved, selectSongs } from "../../src/pianoviz/app/web/app.js";

const SONGS = [
  { id: "solo/solo.score.json", title: "Gymnopédie", set: null, key: "D major", chords: "G D", note: "", favourite: false, duration: 184 },
  { id: "v2/01 Daddy/Daddy.score.json", title: "Daddy", set: "Vol. 2", number: 1, key: "D major", chords: "D A Bm", note: "left hand slow", favourite: true, duration: 598 },
  { id: "v2/02 Lost/Lost.score.json", title: "Lost", set: "Vol. 2", number: 2, key: "A minor", chords: "Am F C G", note: "", favourite: false, duration: 401 },
  { id: "a/01 X/X.score.json", title: "X", set: "Another set", number: 1, key: null, chords: "", note: "", favourite: false, duration: 60 },
];

test("fmtDuration", () => {
  assert.equal(fmtDuration(65), "1:05");
  assert.equal(fmtDuration(598.4), "9:58");
  assert.equal(fmtDuration(6882), "1:54:42");
});

test("search matches every word in title, set, key, chords or note", () => {
  assert.ok(matches(SONGS[1], "daddy"));
  assert.ok(matches(SONGS[1], "vol bm"));
  assert.ok(matches(SONGS[1], "LEFT hand"));
  assert.ok(!matches(SONGS[1], "daddy minor"));
  assert.ok(matches(SONGS[0], ""));
});

test("selectSongs: favourites, a setlist in its own order (missing songs skipped), then search", () => {
  assert.deepEqual(selectSongs(SONGS, { view: "favourites" }).map((s) => s.title), ["Daddy"]);
  const setlist = { songs: ["v2/02 Lost/Lost.score.json", "gone.score.json", "solo/solo.score.json"] };
  assert.deepEqual(selectSongs(SONGS, { view: "setlist", setlist }).map((s) => s.title), ["Lost", "Gymnopédie"]);
  assert.deepEqual(selectSongs(SONGS, { view: "setlist", setlist, query: "minor" }).map((s) => s.title), ["Lost"]);
  assert.equal(selectSongs(SONGS, { query: "d major" }).length, 2);
});

test("groupSongs: sets by name, single songs last", () => {
  assert.deepEqual(groupSongs(SONGS).map((g) => [g.name, g.songs.length]), [["Another set", 1], ["Vol. 2", 2], ["Songs", 1]]);
});

test("moved swaps neighbours and stops at the ends", () => {
  assert.deepEqual(moved(["a", "b", "c"], 1, -1), ["b", "a", "c"]);
  assert.deepEqual(moved(["a", "b", "c"], 2, 1), ["a", "b", "c"]);
});
