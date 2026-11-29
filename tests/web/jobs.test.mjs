// Unit tests for adding recordings and following jobs in the app. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  countSongs, estimateSeconds, fmtClock, fmtLeft, fmtSpan, jobLine, oneLongSong, timelineFor,
} from "../../src/pianoviz/app/web/jobs.js";

test("countSongs counts lines with a start time, like the Python song-list reader", () => {
  assert.equal(countSongs("1. Everglow 00:00\n2. Ink 02:00\n\n15. Hurts Like Heaven 1:02:04\nnot a song"), 3);
  assert.equal(countSongs("1:06:25 Something Just Like This\r\n2000 Miles - 1:10:54"), 2);
  assert.equal(countSongs("no times"), 0);
});

test("choosing a recording does not replace a song list you typed or pasted", () => {
  const withList = { timeline: "1. Daddy 00:00" };
  const without = { timeline: "" };
  const pasted = "1. Sunrise 00:00\n2. Higher Power 04:25";
  assert.equal(timelineFor(pasted, true, without), pasted, "yours stays, the recording has none");
  assert.equal(timelineFor(pasted, true, withList), pasted, "yours stays over a saved one");
  assert.equal(timelineFor("1. Daddy 00:00", false, without), "", "a saved list you did not type goes with its recording");
  assert.equal(timelineFor("", true, withList), "1. Daddy 00:00", "an emptied box takes the saved list");
  assert.equal(timelineFor("  \n", true, withList), "1. Daddy 00:00");
  assert.equal(timelineFor("", false, null), "");
});

test("a long recording with no song list is asked about first", () => {
  const hour = { duration: 5414 };
  assert.equal(oneLongSong(hour, ""), true);
  assert.equal(oneLongSong(hour, " \n"), true);
  assert.equal(oneLongSong(hour, "1. A 00:00"), false, "with a list it is split");
  assert.equal(oneLongSong({ duration: 240 }, ""), false, "a song-length recording is fine");
  assert.equal(oneLongSong(hour, "", true), false, "falling-notes videos never take a list");
  assert.equal(oneLongSong(null, ""), false);
});

test("estimates and time formats", () => {
  assert.equal(Math.round(estimateSeconds(1000)), 665);
  assert.equal(Math.round(estimateSeconds(1000, { video: true })), 1015);
  assert.equal(fmtSpan(45 * 60), "45 min");
  assert.equal(fmtSpan(150 * 60), "2 h 30 min");
  assert.equal(fmtSpan(120 * 60), "2 h");
  assert.equal(fmtClock(5414), "1:30:14");
  assert.equal(fmtClock(125), "2:05");
  assert.equal(fmtLeft(30), "less than a minute left");
  assert.equal(fmtLeft(3000), "about 50 min left");
});

test("jobLine says what a job is doing", () => {
  const running = { status: "running", progress: { song: 4, songs: 20, title: "Gravity", stage: "transcribe", fraction: 0.42, eta: 2880 } };
  assert.equal(jobLine(running), "Song 4 of 20 · Gravity · listening for notes 42% · about 48 min left");
  const single = { status: "running", progress: { song: 1, songs: 1, stage: "video", fraction: 0.5, eta: null } };
  assert.equal(jobLine(single), "making the video 50%");
  assert.equal(jobLine({ status: "queued", progress: null }), "Waiting");
  assert.equal(jobLine({ status: "queued", progress: { done: 7, songs: 20 } }), "Waiting to continue (7 of 20 songs done)");
  assert.equal(jobLine({ status: "done", progress: { songs: 20 }, started: 0, finished: 9000 }), "Done: 20 songs in 2 h 30 min");
  assert.equal(jobLine({ status: "failed", message: "could not read the recording" }), "could not read the recording");
});
