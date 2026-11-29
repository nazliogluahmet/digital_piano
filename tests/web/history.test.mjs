// Unit tests for the practice history view's helpers. Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { chartLayout, fmtAgo, fmtMinutes, pct, summaryText } from "../../src/pianoviz/app/web/history.js";

const DAY = 86400;

test("summaryText, fmtAgo, fmtMinutes, pct", () => {
  const now = 100 * DAY + 3600;
  assert.equal(fmtAgo(now - 60, now), "today");
  assert.equal(fmtAgo(now - DAY, now), "yesterday");
  assert.equal(fmtAgo(now - 3 * DAY, now), "3 days ago");
  assert.equal(fmtAgo(now - 20 * DAY, now), "2 weeks ago");
  assert.equal(fmtMinutes(20), "<1 min");
  assert.equal(fmtMinutes(25 * 60), "25 min");
  assert.equal(fmtMinutes(95 * 60), "1 h 35 min");
  assert.equal(pct(0.916), "92%");
  assert.equal(pct(null), "–");
  assert.equal(summaryText({ sessions: 3, minutes: 24, last: now - DAY, best: 0.92 }, now),
    "Practised 3× · 24 min · last yesterday · best 92% right");
  assert.equal(summaryText({ sessions: 1, minutes: 2, last: now, best: null }, now), "Practised 1× · 2 min · last today");
  assert.equal(summaryText(null), "");
});

test("chartLayout: sessions evenly spaced, accuracy upwards, one series per hand", () => {
  const sessions = [
    { hand: "R", accuracy: 0.5, played: 20 }, { hand: "L", accuracy: 1, played: 30 },
    { hand: "R", accuracy: 0, played: 0 }, { hand: "R", accuracy: 0.8, played: 4 }, { hand: "R", accuracy: 0, played: 12 },
  ];
  const L = chartLayout(sessions, { width: 440, height: 140, left: 40, right: 0, top: 20, bottom: 20 });
  // sessions with under 5 notes played are left out; the rest keep their place in the order
  assert.deepEqual(L.points.map((p) => [p.x, p.y]), [[40, 70], [140, 20], [440, 120]]);
  assert.deepEqual(L.hands, ["R", "L"]);
  assert.equal(L.series.R.length, 2);
  assert.deepEqual(L.grid.map((g) => g.y), [120, 70, 20]);
  const one = chartLayout([{ hand: "both", accuracy: 1, played: 9 }], { width: 340, left: 40, right: 0 });
  assert.equal(one.points[0].x, 190); // a single session sits in the middle
});
