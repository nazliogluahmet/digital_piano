// pianoviz app: the listening queue (plain logic, no page): which songs play in which order, shuffle, repeat,
// what comes next, and a few helpers for the Listen page and the bar. Exported for the node tests.

/** The songs that can be listened to (those with a piano version or an audio file), in the library's order. */
export const listenable = (songs) => songs.filter((s) => s.piano || s.audio);

/**
 * The file the audio element plays for a song: the recording, except for the "generated" sound (the app's own piano
 * made from the notes, `song.piano`). Each stands in for the other when missing; null when neither exists. With your
 * digital piano playing, the recording still plays (muted) as the clock the notes follow.
 */
export function audioFor(song, sound = "original") {
  const [first, second] = sound === "generated" ? [song.piano, song.audio] : [song.audio, song.piano];
  return first || second || null;
}

/** The sounds that need your digital piano. */
export const usesPiano = (sound) => sound === "piano" || sound === "both";

/**
 * True when the running app is older than the piano versions: its songs carry no `piano` field (the pages are
 * served fresh from disk, the Python side only when the app starts). Closing and reopening pianoviz fixes it.
 */
export const needsRestart = (songs) => songs.length > 0 && songs.every((s) => !("piano" in s));

/** A shuffled copy (Fisher–Yates); `random` is injectable so a test can choose. */
export function shuffled(items, random = Math.random) {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

export class Queue {
  constructor(random = Math.random) {
    this.random = random;
    this.original = []; // the order the songs were given in (what shuffle off goes back to)
    this.items = []; // the order they play in
    this.index = -1;
    this.shuffle = false;
  }

  get current() {
    return this.items[this.index] ?? null;
  }

  /** A new queue. `startId` plays first (shuffle then mixes the rest); without it the first song, or a random one. */
  load(songs, startId = null, shuffle = this.shuffle) {
    this.shuffle = shuffle;
    this.original = [...songs];
    const at = startId === null ? -1 : songs.findIndex((s) => s.id === startId);
    if (!shuffle) {
      this.items = [...songs];
      this.index = songs.length ? Math.max(0, at) : -1;
    } else {
      const first = at >= 0 ? songs[at] : null;
      const rest = shuffled(first ? songs.filter((s) => s !== first) : songs, this.random);
      this.items = first ? [first, ...rest] : rest;
      this.index = songs.length ? 0 : -1;
    }
    return this.current;
  }

  /** Shuffle on: the song playing stays, the others are mixed after it. Off: back to the given order. */
  setShuffle(on) {
    if (on === this.shuffle) return;
    const now = this.current;
    this.shuffle = on;
    if (on) {
      this.items = now ? [now, ...shuffled(this.items.filter((s) => s !== now), this.random)] : shuffled(this.items, this.random);
      this.index = this.items.length ? 0 : -1;
    } else {
      this.items = [...this.original];
      this.index = Math.max(0, this.items.indexOf(now));
      if (!this.items.length) this.index = -1;
    }
  }

  /** Go to the next song: the new current song, or null at the end of the queue (repeat "all" starts over). */
  advance(repeat = "off") {
    if (this.index + 1 < this.items.length) {
      this.index++;
    } else if (repeat === "all" && this.items.length) {
      if (this.shuffle) this.items = shuffled(this.original, this.random);
      this.index = 0;
    } else {
      return null;
    }
    return this.current;
  }

  /** Go back one song (the first stays the first). */
  previous() {
    if (this.index > 0) this.index--;
    return this.current;
  }

  jump(i) {
    if (i < 0 || i >= this.items.length) return null;
    this.index = i;
    return this.current;
  }

  /** Take a song out of the queue; the song playing keeps playing (its place in the queue moves up). */
  remove(i) {
    if (i < 0 || i >= this.items.length) return;
    const [gone] = this.items.splice(i, 1);
    this.original = this.original.filter((s) => s !== gone);
    if (i < this.index) this.index--;
    else if (i === this.index) this.index = Math.min(this.index, this.items.length - 1);
  }

  /** The songs after the current one. */
  upNext(count = 20) {
    return this.items.slice(this.index + 1, this.index + 1 + count);
  }

  /** What to keep so the same queue can be rebuilt later. */
  toJSON() {
    return { ids: this.items.map((s) => s.id), original: this.original.map((s) => s.id), index: this.index, shuffle: this.shuffle };
  }

  /** Rebuild from toJSON() against the songs that exist now; false when nothing of the queue is left. */
  restore(saved, songs) {
    const byId = new Map(songs.map((s) => [s.id, s]));
    const pick = (ids) => (Array.isArray(ids) ? ids.map((id) => byId.get(id)).filter(Boolean) : []);
    const items = pick(saved?.ids);
    if (!items.length) return false;
    const was = saved.ids[saved.index];
    this.items = items;
    this.original = pick(saved.original).length ? pick(saved.original) : [...items];
    this.shuffle = Boolean(saved.shuffle);
    this.index = Math.max(0, items.findIndex((s) => s.id === was));
    return true;
  }
}

// --- small helpers ---------------------------------------------------------------------------

/** 187 -> "3:07", 3725 -> "1:02:05"; "–:––" for something that isn't a time. */
export function clock(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "–:––";
  const s = Math.floor(seconds);
  const [h, m, r] = [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60];
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}` : `${m}:${String(r).padStart(2, "0")}`;
}

/** "20 songs · 1 h 30 min" */
export function describeSongs(songs) {
  const total = songs.reduce((sum, s) => sum + (s.duration || 0), 0);
  const mins = Math.round(total / 60);
  const length = mins >= 60 ? `${Math.floor(mins / 60)} h ${String(mins % 60).padStart(2, "0")} min` : `${mins} min`;
  return `${songs.length} song${songs.length === 1 ? "" : "s"} · ${length}`;
}

/** Songs grouped by the recording they come from, in library order; songs from no recording go last as one group. */
export function groupBySet(songs) {
  const sets = new Map();
  const single = [];
  for (const s of songs) {
    if (!s.set) single.push(s);
    else if (sets.has(s.set)) sets.get(s.set).push(s);
    else sets.set(s.set, [s]);
  }
  return [...[...sets].map(([name, list]) => ({ name, songs: list })), ...(single.length ? [{ name: null, songs: single }] : [])];
}

/** How loud the music is while a sleep timer runs out: full, then fading over its last `fadeMs`. */
export function fadeFactor(remainingMs, fadeMs = 12000) {
  return Math.max(0, Math.min(1, remainingMs / fadeMs));
}

/** What your piano does for a sound, given whether one is connected: the recording is muted only when the piano
 * replaces it ("piano"); without a piano the recording plays as it is. */
export function pianoPlan(sound, connected) {
  const on = connected && usesPiano(sound);
  return { piano: on, mute: on && sound === "piano" };
}

/** The minutes the sleep timer offers. */
export const SLEEP_MINUTES = [15, 30, 45, 60, 90, 120];

/** A score's notes and pedals as the piano scheduler wants them: sorted by when they start. */
export function pianoSong(score) {
  const byOnset = (a, b) => a.onset - b.onset;
  return { notes: [...(score.notes || [])].sort(byOnset), pedals: [...(score.pedals || [])].sort(byOnset) };
}

/** The song `octaves` octaves up (down), leaving out notes that would fall off the 88 keys (A0..C8). */
export function shiftOctaves(song, octaves) {
  if (!octaves) return song;
  const notes = song.notes.map((n) => ({ ...n, pitch: n.pitch + 12 * octaves })).filter((n) => n.pitch >= 21 && n.pitch <= 108);
  return { ...song, notes };
}
