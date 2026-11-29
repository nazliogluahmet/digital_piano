// Your recorded playing (a "take") compared with the song: the notes you hit (on time, early or
// late), the ones you missed, and keys you added. Times are song time in seconds, so a take played
// along at a slower speed still lines up with the song.

export const MATCH_WINDOW = 0.3; // s: a key played this close to a song note on the same key is that note
export const ON_TIME = 0.08; // s: closer than this counts as on time
export const TAKE_COLOURS = { "on-time": "#4ade80", early: "#fde047", late: "#fde047", extra: "#f87171", missed: "#f87171" };

const comparedHand = (hands, hand) => (hand ? hands[hand] !== false : true); // (unique name: the player bundles these files)

/** The raw MIDI bytes for one of the player's key messages (for the .mid file). */
export function messageBytes(msg) {
  if (msg.type === "on") return [0x90, msg.pitch, Math.max(1, Math.min(127, msg.velocity ?? 80))];
  if (msg.type === "off") return [0x80, msg.pitch, 0];
  if (msg.type === "pedal") return [0xb0, 64, msg.down ? 127 : 0];
  return null;
}

/** Notes from timed key events [{type: "on"|"off", pitch, velocity, t}]; keys still down end at `end`. */
export function takeNotes(events, end) {
  const open = new Map();
  const notes = [];
  const close = (pitch, t) => {
    const n = open.get(pitch);
    open.delete(pitch);
    notes.push({ ...n, offset: Math.max(t, n.onset + 0.05) });
  };
  for (const e of events) {
    if (e.type === "on") {
      if (open.has(e.pitch)) close(e.pitch, e.t);
      open.set(e.pitch, { pitch: e.pitch, onset: e.t, velocity: e.velocity ?? 80 });
    } else if (e.type === "off" && open.has(e.pitch)) {
      close(e.pitch, e.t);
    }
  }
  for (const pitch of [...open.keys()]) close(pitch, end);
  return notes.sort((a, b) => a.onset - b.onset || a.pitch - b.pitch);
}

/**
 * Compare a take with the song's notes of the chosen hands over the recorded stretch of the song:
 * `range` {from, to} in song time (from pressing Record to Stop), else from your first to your
 * last note. Each song note pairs with at most one played note and the other way round, closest
 * first. Not comparable when the song stood still while you played (free playing).
 */
export function compareTake(songNotes, take, hands = { L: true, R: true }, range = null) {
  if (!take.length) return null;
  const from = range ? range.from : take[0].onset;
  const to = range ? range.to : take[take.length - 1].onset + MATCH_WINDOW;
  if (to - from < 1) return { comparable: false, played: take.length };
  const targets = songNotes.filter((n) => comparedHand(hands, n.hand) && n.onset >= from - MATCH_WINDOW && n.onset <= to);
  const byPitch = new Map();
  targets.forEach((n, j) => byPitch.set(n.pitch, [...(byPitch.get(n.pitch) || []), j]));
  const candidates = [];
  take.forEach((n, i) => {
    for (const j of byPitch.get(n.pitch) || []) {
      const dt = n.onset - targets[j].onset;
      if (Math.abs(dt) <= MATCH_WINDOW) candidates.push([Math.abs(dt), i, j, dt]);
    }
  });
  candidates.sort((a, b) => a[0] - b[0]);
  const usedTake = new Map();
  const usedSong = new Set();
  for (const [, i, j, dt] of candidates) {
    if (usedTake.has(i) || usedSong.has(j)) continue;
    usedTake.set(i, dt);
    usedSong.add(j);
  }
  // `timing`: seconds early (-) or late (+); not `offset`, which is when the note ends
  const notes = take.map((n, i) => {
    if (!usedTake.has(i)) return { ...n, result: "extra", timing: null };
    const dt = usedTake.get(i);
    return { ...n, result: Math.abs(dt) < ON_TIME ? "on-time" : dt < 0 ? "early" : "late", timing: dt };
  });
  const offsets = [...usedTake.values()];
  const mean = offsets.length ? offsets.reduce((s, x) => s + x, 0) / offsets.length : null;
  const spread = offsets.length > 1
    ? Math.sqrt(offsets.reduce((s, x) => s + (x - mean) ** 2, 0) / (offsets.length - 1)) : null;
  return {
    comparable: true, notes, missed: targets.filter((_, j) => !usedSong.has(j)),
    targets: targets.length, hit: offsets.length, onTime: notes.filter((n) => n.result === "on-time").length,
    extra: notes.filter((n) => n.result === "extra").length, meanOffset: mean, spread,
  };
}

/** One line on how the take went. */
export function takeSummary(c) {
  if (!c) return "Nothing recorded";
  if (!c.comparable) return `Recorded ${c.played} notes (the song wasn't playing, so nothing to compare)`;
  const parts = [`You hit ${c.hit} of ${c.targets} notes (${c.onTime} on time)`, `${c.targets - c.hit} missed`, `${c.extra} extra`];
  if (c.meanOffset != null && Math.abs(c.meanOffset) >= 0.01) {
    parts.push(`on average ${Math.round(Math.abs(c.meanOffset) * 1000)} ms ${c.meanOffset < 0 ? "early" : "late"}`);
  } else if (c.meanOffset != null) {
    parts.push("right on the beat on average");
  }
  return parts.join(" · ");
}
