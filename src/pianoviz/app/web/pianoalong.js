// pianoviz app: your piano plays along with the music in the bar. It sends the playing song's notes to the piano
// (Web MIDI) a little ahead of the audio clock, the same way the song's player does, and goes quiet whenever the
// music pauses, jumps or changes song. Exported for the node tests (a fake output stands in for the piano).

import { PianoScheduler } from "../../web/midi.js";
import { pianoSong, shiftOctaves } from "./queue.js";

const JUMP_SECONDS = 0.6; // the audio clock moving further than real time says it was moved: a seek

export class PianoAlong {
  /** `fetchScore(song)` gives the song's score (notes and pedals); `now()` is wall-clock milliseconds. */
  constructor({ fetchScore, now = () => performance.now() }) {
    this.fetchScore = fetchScore;
    this.now = now;
    this.output = null; // a MIDI output port, or null
    this.scheduler = new PianoScheduler((bytes, at) => this.output?.send(bytes, at), () => this.output?.clear?.());
    this.songId = null;
    this.song = null; // the notes, once fetched
    this.base = null; // the notes as written (this.song may be octaves up or down)
    this.octave = 0;
    this.lastT = null;
    this.lastNow = 0;
    this.hands = { L: true, R: true };
  }

  /** The piano to play on (null: none). A new piano starts silent. */
  setOutput(output) {
    if (output === this.output) return;
    this.stop();
    this.output = output || null;
  }

  /** Silence the piano and forget what was scheduled. */
  stop() {
    if (this.scheduler.sentNotes.size || this.scheduler.sentPedals.size) this.scheduler.stop();
    this.lastT = null;
  }

  /**
   * Call often (every 50 ms or so). `song` is the music's song, `t` its audio clock in seconds, `playing` whether
   * it sounds; `active` says whether the piano should play at all (the mode, and a piano being connected).
   * `octave` moves the notes that many octaves up (down).
   */
  update({ song, t, playing, sync = 0, octave = 0 }, active) {
    if (!active || !this.output || !playing || !song) return this.stop();
    if (song.id !== this.songId) { // a new song: get its notes first
      this.stop();
      this.songId = song.id;
      this.song = null;
      this.fetchScore(song).then((score) => {
        if (this.songId !== song.id) return;
        this.base = pianoSong(score);
        this.song = shiftOctaves(this.base, this.octave);
      }).catch(() => {});
      return;
    }
    if (!this.song) return;
    if (octave !== this.octave) { // what rang was in the old octave: stop it and go on in the new one
      this.stop();
      this.octave = octave;
      this.song = shiftOctaves(this.base, octave);
    }
    const nowMs = this.now();
    if (this.lastT !== null && Math.abs(t - (this.lastT + (nowMs - this.lastNow) / 1000)) > JUMP_SECONDS) this.scheduler.stop();
    this.lastT = t;
    this.lastNow = nowMs;
    this.scheduler.update(this.song, t + sync / 1000, 1, nowMs, this.hands);
  }
}
