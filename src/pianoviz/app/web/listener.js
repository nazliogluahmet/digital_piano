// pianoviz app: the listener. One audio element plays the queue, song after song, with shuffle, repeat, volume
// and a sleep timer, and keeps your place for the next time. It has no page of its own: the audio element, the
// storage and the clock are given, so the node tests can fake them. The bar in shell.js shows its `state`.

import { Queue, audioFor, fadeFactor, listenable } from "./queue.js";

const KEY = "pianoviz.listen";
const SAVE_EVERY_MS = 4000;
export const REPEATS = ["off", "all", "one"];
// What you hear. "piano": your digital piano plays each song's notes (the recording, muted, only keeps time);
// "original": the recording; "both": the recording and your piano together; "generated": the app's own piano sound
// made from the notes (a small built-in piano: plainer than yours). Without a piano connected, "piano" and "both"
// play the recording as it is.
export const SOUNDS = ["piano", "original", "both", "generated"];
// the generated files are 8 to 17 dB louder than the recordings (median 11 dB over 10 songs): played this much softer
export const GENERATED_GAIN = 0.28;
// your digital piano can play the songs an octave or two up or down: the same key, only higher or lower
export const OCTAVES = [-2, -1, 0, 1, 2];

export class Listener {
  constructor({ audio, storage = null, random = Math.random, now = () => Date.now() }) {
    this.audio = audio;
    this.storage = storage;
    this.now = now;
    this.queue = new Queue(random);
    this.repeat = "all"; // background music goes round again by itself: after the last song, the first
    this.repeatChosen = false; // you chose the repeat yourself (an old saved "off" was only the old default)
    this.sound = "piano"; // your digital piano first
    this.volume = 0.8;
    this.sync = 0; // milliseconds the notes are sent to the piano early (negative: late)
    this.octave = 0; // octaves your digital piano plays the songs up (down), -2..2
    this.sleepAt = null; // when the sleep timer ends, in the clock's milliseconds
    this.notice = ""; // something worth telling: a song that couldn't be played, the sleep timer ending
    this.finished = false; // the queue played to its end
    this.startAt = 0; // where the song being loaded starts (restoring your place)
    this.failures = 0; // songs in a row that couldn't be played
    this.lastSave = 0;
    this.subscribers = new Set();

    const saved = this.#read();
    if (saved) {
      if (REPEATS.includes(saved.repeat) && saved.repeatChosen) {
        this.repeat = saved.repeat;
        this.repeatChosen = true;
      }
      if (SOUNDS.includes(saved.sound)) this.sound = saved.sound;
      else if (saved.piano === "with") this.sound = "both"; // kept by an earlier version: its "piano plays along" choice
      if (Number.isFinite(saved.volume)) this.volume = Math.max(0, Math.min(1, saved.volume));
      if (Number.isFinite(saved.sync)) this.sync = Math.max(-1000, Math.min(1000, saved.sync));
      if (OCTAVES.includes(saved.octave)) this.octave = saved.octave;
      this.queue.shuffle = Boolean(saved.queue?.shuffle);
    }
    audio.volume = this.volume;
    audio.addEventListener("ended", () => this.#ended());
    audio.addEventListener("error", () => this.#failed());
    audio.addEventListener("loadedmetadata", () => {
      if (this.startAt) audio.currentTime = Math.min(this.startAt, audio.duration || this.startAt);
      this.startAt = 0;
      this.emit();
    });
    audio.addEventListener("playing", () => {
      this.failures = 0;
      this.finished = false;
    });
    for (const e of ["play", "pause", "playing", "durationchange", "seeked"]) audio.addEventListener(e, () => this.emit());
  }

  // --- who is told what -----------------------------------------------------------------------
  /** `fn(state)` is called whenever something changes; returns the way to stop listening. */
  on(fn) {
    this.subscribers.add(fn);
    return () => this.subscribers.delete(fn);
  }

  emit() {
    const state = this.state;
    for (const fn of this.subscribers) fn(state);
  }

  get state() {
    const a = this.audio;
    const song = this.queue.current;
    return {
      song, time: a.currentTime || 0, playing: Boolean(song) && !a.paused && !a.ended,
      duration: Number.isFinite(a.duration) && a.duration > 0 ? a.duration : song?.duration || 0,
      shuffle: this.queue.shuffle, repeat: this.repeat, volume: this.volume, sync: this.sync,
      octave: this.octave, sound: this.sound, heard: song ? this.#heard(song) : null, // heard: the file playing, "original" or "generated"
      sleepLeft: this.sleepAt === null ? null : Math.max(0, this.sleepAt - this.now()),
      items: this.queue.items, index: this.queue.index, notice: this.notice, finished: this.finished,
    };
  }

  // --- playing --------------------------------------------------------------------------------
  /** Play these songs in order (or shuffled), from `startId` if given. Songs without audio are left out. */
  play(songs, startId = null, { shuffle } = {}) {
    const list = listenable(songs);
    if (!list.length) return false;
    this.queue.load(list, startId, shuffle ?? this.queue.shuffle);
    this.notice = "";
    this.finished = false;
    this.#load(this.queue.current, { play: true });
    this.save();
    return true;
  }

  /** Play or pause; a queue that has played to its end starts again from its first song. */
  toggle() {
    const song = this.queue.current;
    if (!song) return;
    if (!this.audio.paused && !this.audio.ended) return this.pause();
    if (this.finished) {
      this.queue.jump(0);
      this.finished = false;
      return this.#load(this.queue.current, { play: true });
    }
    this.notice = "";
    if (!this.audio.getAttribute("src")) return this.#load(song, { play: true });
    this.#start();
  }

  pause() {
    this.audio.pause();
    this.save();
  }

  next() {
    const song = this.queue.advance(this.repeat === "all" ? "all" : "off");
    if (song) this.#load(song, { play: true });
  }

  /** More than a few seconds into a song, this goes back to its start; otherwise to the song before. */
  previous() {
    if (!this.queue.current) return;
    if (this.audio.currentTime > 3 || this.queue.index === 0) {
      this.audio.currentTime = 0;
      if (this.audio.paused) this.#start();
      return;
    }
    this.#load(this.queue.previous(), { play: true });
  }

  jump(i) {
    const song = this.queue.jump(i);
    if (song) this.#load(song, { play: true });
  }

  remove(i) {
    const wasCurrent = i === this.queue.index;
    this.queue.remove(i);
    if (wasCurrent) {
      if (this.queue.current) this.#load(this.queue.current, { play: !this.audio.paused });
      else this.#clear();
    }
    this.save();
    this.emit();
  }

  seek(seconds) {
    const a = this.audio;
    if (!this.queue.current || !Number.isFinite(seconds)) return;
    const limit = Number.isFinite(a.duration) ? a.duration : seconds;
    a.currentTime = Math.max(0, Math.min(seconds, limit));
  }

  // --- the options ----------------------------------------------------------------------------
  setVolume(v) {
    this.volume = Math.max(0, Math.min(1, v));
    if (this.sleepAt === null) this.audio.volume = this.#level();
    this.save();
    this.emit();
  }

  setRepeat(repeat) {
    if (!REPEATS.includes(repeat)) return;
    this.repeat = repeat;
    this.repeatChosen = true;
    this.save();
    this.emit();
  }

  setShuffle(on) {
    this.queue.setShuffle(Boolean(on));
    this.save();
    this.emit();
  }

  /** What you hear (see SOUNDS). A change of file (recording <-> generated) carries on from the same moment. */
  setSound(sound) {
    if (!SOUNDS.includes(sound) || sound === this.sound) return;
    this.sound = sound;
    const song = this.queue.current;
    if (song && audioFor(song, sound) !== this.#current) this.#load(song, { play: !this.audio.paused, at: this.audio.currentTime });
    else this.audio.volume = this.#level();
    this.save();
    this.emit();
  }

  setSync(ms) {
    this.sync = Math.max(-1000, Math.min(1000, Math.round(Number(ms) || 0)));
    this.save();
    this.emit();
  }

  /** Your digital piano plays the songs this many octaves up (down); the recording stays as it is. */
  setOctave(octave) {
    if (!OCTAVES.includes(octave) || octave === this.octave) return;
    this.octave = octave;
    this.save();
    this.emit();
  }

  /** Stop the music after this many minutes, fading it out at the end; null cancels. */
  setSleep(minutes) {
    this.sleepAt = minutes ? this.now() + minutes * 60000 : null;
    this.audio.volume = this.#level();
    this.emit();
  }

  /** Call a few times a second: runs the sleep timer and keeps your place saved. */
  tick() {
    if (this.sleepAt !== null) {
      const left = this.sleepAt - this.now();
      if (left <= 0) {
        this.sleepAt = null;
        this.audio.pause();
        this.audio.volume = this.#level();
        this.notice = "The sleep timer stopped the music.";
        this.save();
        this.emit();
      } else {
        this.audio.volume = this.#level() * fadeFactor(left);
      }
    }
    if (!this.audio.paused && this.now() - this.lastSave >= SAVE_EVERY_MS) this.save();
  }

  // --- remembering ----------------------------------------------------------------------------
  save() {
    this.lastSave = this.now();
    if (!this.storage) return;
    try {
      this.storage.setItem(KEY, JSON.stringify({
        queue: this.queue.toJSON(), repeat: this.repeat, repeatChosen: this.repeatChosen, volume: this.volume,
        sound: this.sound, sync: this.sync, octave: this.octave, time: this.audio.currentTime || 0,
      }));
    } catch {}
  }

  #read() {
    try {
      return JSON.parse(this.storage?.getItem(KEY) ?? "null");
    } catch {
      return null;
    }
  }

  /** Bring back the queue and place you left, paused (the library is needed to know the songs). */
  restore(songs) {
    const saved = this.#read();
    if (!saved || !this.queue.restore(saved.queue, listenable(songs))) return false;
    this.#load(this.queue.current, { play: false, at: Number(saved.time) || 0 });
    this.emit();
    return true;
  }

  // --- inside ---------------------------------------------------------------------------------
  #current = null; // the file now loaded in the audio element

  /** "original" or "generated": which file of the song is (or would be) playing. */
  #heard(song) {
    const url = audioFor(song, this.sound);
    return !url ? null : url === song.piano ? "generated" : "original";
  }

  /** The audio element's volume: yours, and the generated files made as loud as the recordings. */
  #level() {
    const song = this.queue.current;
    return this.volume * (song && this.#heard(song) === "generated" ? GENERATED_GAIN : 1);
  }

  #load(song, { play, at = 0 }) {
    this.startAt = at;
    this.#current = audioFor(song, this.sound);
    this.audio.src = this.#current;
    if (this.sleepAt === null) this.audio.volume = this.#level();
    this.emit();
    if (play) this.#start();
  }

  #start() {
    const p = this.audio.play();
    if (p && p.catch) {
      p.catch((e) => {
        if (e && e.name === "AbortError") return; // another song was chosen meanwhile
        this.notice = "Press play to start the music.";
        this.emit();
      });
    }
  }

  #clear() {
    this.audio.pause();
    this.audio.removeAttribute("src");
    this.audio.load?.();
    this.emit();
  }

  #ended() {
    if (this.repeat === "one") {
      this.audio.currentTime = 0;
      return this.#start();
    }
    const song = this.queue.advance(this.repeat);
    if (song) return this.#load(song, { play: true });
    this.finished = true;
    this.save();
    this.emit();
  }

  #failed() {
    if (!this.audio.getAttribute("src")) return; // we emptied it ourselves
    const song = this.queue.current;
    this.failures++;
    this.notice = `“${song?.title ?? "A song"}” couldn't be played.`;
    const next = this.failures < this.queue.items.length ? this.queue.advance(this.repeat === "off" ? "off" : "all") : null;
    if (next) return this.#load(next, { play: true });
    this.audio.pause(); // a broken file leaves the element "playing": it must stop looking so
    this.emit();
  }
}
