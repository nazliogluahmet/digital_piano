// Practice ("wait") mode: playback stops at each group of notes for the chosen hand(s) until you
// press those keys. Keys pressed slightly early count, so you don't have to wait for the stop.

const inHands = (hands, hand) => (hand ? hands[hand] : hands.L || hands.R);

/**
 * Group the chosen hands' notes into steps: notes starting within `gap` seconds belong together.
 * A step is {time: first onset, last: last onset, pitches}; playback holds just after `last` so
 * every key of the step is already lit.
 */
export function buildSteps(notes, hands, gap = 0.06) {
  const steps = [];
  for (const n of notes) {
    if (!inHands(hands, n.hand)) continue;
    const prev = steps[steps.length - 1];
    if (prev && n.onset - prev.time <= gap) {
      prev.pitches.add(n.pitch);
      prev.last = Math.max(prev.last, n.onset);
    } else {
      steps.push({ time: n.onset, last: n.onset, pitches: new Set([n.pitch]) });
    }
  }
  return steps;
}

export class Practice {
  constructor(steps, { early = 0.3 } = {}) {
    this.steps = steps;
    this.early = early; // seconds before a step that a press still counts for it
    this.index = 0;
    this.waiting = false;
    this.got = new Set();
    this.recent = []; // presses since the last step, {pitch, t}
    this.stats = { done: 0, wrong: 0, skipped: 0 };
  }

  get current() {
    return this.steps[this.index] || null;
  }

  get finished() {
    return this.index >= this.steps.length;
  }

  /** Jump to the first step at or after song time t. */
  seek(t) {
    let i = 0;
    while (i < this.steps.length && this.steps[i].time < t - 0.01) i++;
    this.index = i;
    this.waiting = false;
    this.got.clear();
    this.recent = [];
  }

  /** Call every frame with the song time. Returns true while playback must hold at the current step. */
  update(t) {
    const step = this.current;
    if (!step || this.waiting) return this.waiting;
    if (t >= step.time) {
      this.waiting = true;
      this.got = new Set(
        this.recent.filter((r) => r.t >= step.time - this.early && step.pitches.has(r.pitch)).map((r) => r.pitch),
      );
      this.recent = [];
      if (this.satisfied()) this.advance();
    }
    return this.waiting;
  }

  /**
   * A key went down at song time t. `neutral` marks a key that belongs to the song at that moment
   * but not to the practised hand (e.g. the other hand's note): it is never counted as wrong.
   */
  press(pitch, t, neutral = false) {
    if (!this.waiting) {
      this.recent = this.recent.filter((r) => r.t >= t - this.early);
      this.recent.push({ pitch, t });
      return;
    }
    if (this.current.pitches.has(pitch)) {
      this.got.add(pitch);
      if (this.satisfied()) this.advance();
    } else if (!neutral) {
      this.stats.wrong++;
    }
  }

  /** Keys of the current step not pressed yet (empty when not waiting). */
  get missing() {
    if (!this.waiting) return [];
    return [...this.current.pitches].filter((p) => !this.got.has(p)).sort((a, b) => a - b);
  }

  /** Give up on the current step (e.g. a note the transcription got wrong). */
  skip() {
    if (!this.current) return;
    this.stats.skipped++;
    this.advance(false);
  }

  satisfied() {
    for (const p of this.current.pitches) if (!this.got.has(p)) return false;
    return true;
  }

  advance(counted = true) {
    this.waiting = false;
    this.got.clear();
    this.index++;
    if (counted) this.stats.done++;
  }
}

export const IDLE_AFTER = 60; // s without playback or a key press: you've stepped away, the time stops

/**
 * The time actually spent practising, for the history: it runs while the song plays or you press
 * keys, and stops a minute after the last of either.
 */
export class SessionClock {
  constructor(now) {
    this.seconds = 0;
    this.last = now;
    this.lastActive = now;
  }

  /** Call often (every frame or background tick), with `busy` true while the song plays. */
  tick(now, busy = false) {
    if (busy) this.lastActive = now;
    const dt = Math.min(Math.max(0, now - this.last), 1); // a long gap between ticks never counts whole
    if (now - this.lastActive < IDLE_AFTER) this.seconds += dt;
    this.last = now;
  }
}

/** What the app keeps of a practice session; null when nothing was played yet. */
export function sessionRecord(session, practice, { speed, loop }) {
  const { done, wrong, skipped } = practice.stats;
  if (done + wrong + skipped === 0) return null;
  return {
    id: session.id, song: session.song, hand: session.hand, started: session.started,
    seconds: Math.round(session.clock.seconds), speed, loop,
    steps: practice.steps.length, played: done, wrong, skipped,
  };
}
