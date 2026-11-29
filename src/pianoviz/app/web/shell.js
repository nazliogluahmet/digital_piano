// pianoviz app: the shell. The side menu, the page (in a frame) and the music bar live here, so the music goes on
// while you move between pages: the pages come and go inside the frame, this page stays. Pages reach the music
// through `window.parent.pianoviz.player` (the Listener, see listener.js).

import { mountNav } from "./nav.js";
import { Listener, OCTAVES, SOUNDS } from "./listener.js";
import { PianoAlong } from "./pianoalong.js";
import { SLEEP_MINUTES, clock, pianoPlan, usesPiano } from "./queue.js";
import { el } from "./figures.js";
import { channelVolume, openMidi, pickPort } from "../../web/midi.js";
import { backgroundTicker } from "../../web/player.js";

const $ = (id) => document.getElementById(id);

const svg = (inner) => `<svg viewBox="0 0 24 24" aria-hidden="true">${inner}</svg>`;
export const ICONS = {
  play: svg('<path class="fill" d="M8 5v14l11-7z"/>'),
  pause: svg('<path class="fill" d="M7 5h4v14H7zM13 5h4v14h-4z"/>'),
  prev: svg('<path class="fill" d="M6 5h2v14H6zM19 5v14L9 12z"/>'),
  next: svg('<path class="fill" d="M16 5h2v14h-2zM5 5v14l10-7z"/>'),
  shuffle: svg('<path d="M3 7h3c5 0 5 10 10 10h5M3 17h3c1.6 0 2.7-.8 3.6-2M13.4 9c.9-1.2 2-2 3.6-2h4"/><path d="m18 4 3 3-3 3M18 14l3 3-3 3"/>'),
  repeat: svg('<path d="M4 11V9a3 3 0 0 1 3-3h13M20 13v2a3 3 0 0 1-3 3H4"/><path d="m17 3 3 3-3 3M7 15l-3 3 3 3"/>'),
  queue: svg('<path d="M4 6h12M4 12h12M4 18h7"/><path class="fill" d="m18 14 4 3-4 3z"/>'),
  piano: svg('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 5v14M12 5v14M16 5v14"/>'),
  sleep: svg('<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>'),
  watch: svg('<rect x="3" y="5" width="18" height="14" rx="2"/><path class="fill" d="m10 9 5 3-5 3z"/>'),
  volume: svg('<path d="M4 10v4h4l5 4V6l-5 4z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/>'),
};

// what you hear (listener.js SOUNDS): the pill shows the name, the "What you hear" panel both
export const SOUND_NAMES = { piano: "My digital piano", original: "Original recording", both: "Recording + my piano", generated: "Built-in piano sound" };
// the octave your digital piano plays the songs in: on the pill when it isn't where they were written
export const octaveText = (n) => (n ? `${n > 0 ? "+" : "−"}${Math.abs(n)} oct` : "As written");
export const SOUND_TIPS = {
  piano: "Your digital piano (the FP-10) plays each song's notes; the recording is muted.",
  original: "The recording, as it is.",
  both: "The recording, with your digital piano playing the notes along with it.",
  generated: "The app's own piano made from the notes, through the computer: a small built-in piano sound, plainer than yours.",
};

function storage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** "Ab major" -> "A♭ major". */
const prettyKey = (key) => (key || "").replace(/^([A-G])b /, "$1♭ ").replace(/^([A-G])# /, "$1♯ ");

/** A song's score, where its notes are (for the piano). */
const scoreUrl = (song) => `/out/${song.id.split("/").map(encodeURIComponent).join("/")}`;

function start() {
  const audio = $("music");
  const frame = $("page");
  const listener = new Listener({ audio, storage: storage() });
  const midi = { access: null, output: null, name: null, connecting: false };
  const along = new PianoAlong({ fetchScore: (song) => fetch(scoreUrl(song)).then((r) => r.json()) });
  let place = { pathname: "/", search: "", hash: "" };
  let open = null; // the panel shown above the bar: "queue", "piano", "sleep"
  let dragging = false;
  let lastJobs = [];

  const isPlayerPath = (p) => p.startsWith("/out/") && !p.startsWith("/out/live/"); // a song's own player

  function navigate(href) {
    frame.src = href;
  }

  // what pages may use: `window.parent.pianoviz` (nav.js also uses it to see that it is in the shell)
  window.pianoviz = {
    player: listener,
    navigate,
    place: () => place,
    piano: () => ({ connected: Boolean(midi.output), name: midi.name, connecting: midi.connecting }),
    pedalTest: () => pedalTest(),
    connectPiano: () => connectPiano(),
    chooseSound: (sound) => chooseSound(sound), // what you hear; your digital piano is looked for when chosen
  };

  // --- the menu and the frame ---------------------------------------------------------------
  mountNav({ host: { place: () => place, navigate } });

  window.addEventListener("message", (e) => {
    if (e.origin !== location.origin || e.source !== frame.contentWindow || e.data?.type !== "pianoviz-place") return;
    const before = place;
    place = { pathname: e.data.pathname, search: e.data.search, hash: e.data.hash };
    window.dispatchEvent(new Event("pianoviz-place")); // the menu follows
    // a song's own player has its own sound: the music in the bar pauses when one opens
    if (isPlayerPath(place.pathname) && !isPlayerPath(before.pathname) && listener.state.playing) listener.pause();
    render(); // and the bar steps aside while it is open
  });

  // the jobs the menu keeps watching go to the page in the frame too (it listens for them)
  const forwardJobs = () => {
    try {
      const w = frame.contentWindow;
      w.dispatchEvent(new w.CustomEvent("pianoviz-jobs", { detail: lastJobs }));
    } catch {}
  };
  window.addEventListener("pianoviz-jobs", (e) => {
    lastJobs = e.detail;
    forwardJobs();
  });
  frame.addEventListener("load", () => {
    forwardJobs();
    try {
      frame.contentWindow.focus(); // keys go to the page, not to the menu you just clicked
    } catch {}
  });

  const go = new URLSearchParams(location.search).get("go") || "/";
  frame.src = go.startsWith("/") && !go.startsWith("//") ? go : "/";

  // --- the bar --------------------------------------------------------------------------------
  $("b-shuffle").innerHTML = ICONS.shuffle;
  $("b-prev").innerHTML = ICONS.prev;
  $("b-next").innerHTML = ICONS.next;
  $("b-repeat").innerHTML = ICONS.repeat + '<span class="badge" hidden>1</span>';
  $("b-watch").innerHTML = ICONS.watch;
  $("b-piano").innerHTML = ICONS.piano;
  $("b-sleep").innerHTML = ICONS.sleep + '<span class="sleep-left" hidden></span>';
  $("b-queue").innerHTML = ICONS.queue;
  $("b-vol-icon").innerHTML = ICONS.volume;

  $("b-shuffle").addEventListener("click", () => listener.setShuffle(!listener.state.shuffle));
  $("b-prev").addEventListener("click", () => listener.previous());
  $("b-play").addEventListener("click", () => listener.toggle());
  $("b-next").addEventListener("click", () => listener.next());
  $("b-repeat").addEventListener("click", () => {
    const order = ["off", "all", "one"];
    listener.setRepeat(order[(order.indexOf(listener.repeat) + 1) % 3]);
  });
  $("b-watch").addEventListener("click", () => {
    const s = listener.state;
    if (!s.song?.player) return;
    navigate(`${s.song.player}?app=1&t=${Math.floor(s.time)}`); // its own player, at this moment (which pauses the bar)
  });
  for (const [id, kind] of [["b-piano", "piano"], ["b-sleep", "sleep"], ["b-queue", "queue"]]) {
    $(id).addEventListener("click", () => togglePanel(kind));
  }
  // the pill: the recording, or your digital piano playing the notes (the panel behind the keys icon has all four)
  $("b-source").addEventListener("click", () => chooseSound(listener.sound === "original" ? "piano" : "original"));
  $("b-volume").addEventListener("input", (e) => listener.setVolume(Number(e.target.value)));
  const seek = $("b-seek");
  seek.addEventListener("input", () => {
    dragging = true;
    $("b-time").textContent = clock(Number(seek.value));
  });
  seek.addEventListener("change", () => {
    listener.seek(Number(seek.value));
    dragging = false;
  });

  function render(s = listener.state) {
    // a song's own player has its own controls: no second set below it (the bar comes back, paused, after it)
    const shown = Boolean(s.song) && !isPlayerPath(place.pathname);
    $("bar").hidden = !shown;
    if (!shown && open) { open = null; renderPanel(); }
    document.body.classList.toggle("bar-on", shown);
    $("bar-title").textContent = s.song?.title ?? "";
    const sub = $("bar-sub");
    // your digital piano was chosen but isn't connected: the recording plays meanwhile, and the bar says so
    const missing = s.song && usesPiano(s.sound) && !midi.output
      ? (midi.connecting ? "looking for your digital piano…" : "digital piano not connected: the recording plays (keys icon to connect)") : null;
    sub.classList.toggle("notice", Boolean(s.notice || missing));
    sub.textContent = s.notice || missing || [s.song?.set, prettyKey(s.song?.key)].filter(Boolean).join(" · ");
    const source = $("b-source");
    source.textContent = SOUND_NAMES[s.sound] + (usesPiano(s.sound) && s.octave ? ` · ${octaveText(s.octave)}` : "");
    source.classList.toggle("on", s.sound !== "original");
    source.title = SOUND_TIPS[s.sound];
    $("b-play").innerHTML = s.playing ? ICONS.pause : ICONS.play;
    $("b-play").setAttribute("aria-label", s.playing ? "Pause" : "Play");
    $("b-shuffle").classList.toggle("on", s.shuffle);
    $("b-repeat").classList.toggle("on", s.repeat !== "off");
    $("b-repeat").querySelector(".badge").hidden = s.repeat !== "one";
    $("b-repeat").title = { off: "Repeat: off", all: "Repeat: all songs", one: "Repeat: this song" }[s.repeat];
    $("b-piano").classList.toggle("on", usesPiano(s.sound) && Boolean(midi.output));
    $("b-queue").classList.toggle("on", open === "queue");
    $("b-watch").disabled = !s.song?.player;
    $("b-next").disabled = !s.song || (s.index >= s.items.length - 1 && s.repeat !== "all");
    if (document.activeElement !== $("b-volume")) $("b-volume").value = String(s.volume);
    progress(s);
    if (open === "queue") renderPanel();
    mediaSession(s);
  }

  function progress(s = listener.state) {
    if (!dragging) {
      seek.max = String(Math.max(1, Math.floor(s.duration)));
      seek.value = String(Math.floor(s.time));
      $("b-time").textContent = clock(s.time);
    }
    $("b-length").textContent = clock(s.duration);
    const left = $("b-sleep").querySelector(".sleep-left");
    left.hidden = s.sleepLeft === null;
    $("b-sleep").classList.toggle("on", s.sleepLeft !== null);
    if (s.sleepLeft !== null) left.textContent = `${Math.max(1, Math.ceil(s.sleepLeft / 60000))} min`;
  }

  // keyboard media keys and the system's media controls
  let shownSong = null;
  function mediaSession(s) {
    if (!("mediaSession" in navigator)) return;
    try {
      if (s.song && s.song.id !== shownSong) {
        shownSong = s.song.id;
        navigator.mediaSession.metadata = new MediaMetadata({ title: s.song.title, artist: s.song.set || "pianoviz", album: "pianoviz" });
      }
      navigator.mediaSession.playbackState = s.playing ? "playing" : "paused";
    } catch {}
  }
  try {
    const handlers = { play: () => listener.toggle(), pause: () => listener.pause(), nexttrack: () => listener.next(),
      previoustrack: () => listener.previous(), seekto: (d) => listener.seek(d.seekTime) };
    // the keyboard's media keys steer the bar, not while a song's own player (and its sound) is open
    for (const [action, fn] of Object.entries(handlers)) {
      navigator.mediaSession.setActionHandler(action, (d) => isPlayerPath(place.pathname) || fn(d));
    }
  } catch {}

  // --- the panels above the bar ---------------------------------------------------------------
  function togglePanel(kind) {
    open = open === kind ? null : kind;
    renderPanel();
    $("b-queue").classList.toggle("on", open === "queue");
    if (open === "queue") $("panel").querySelector(".now")?.scrollIntoView({ block: "nearest" });
  }

  const pianoVolume = () => {
    const saved = storage()?.getItem("pianoviz.pianoVolume"); // the player's setting too: 0..127
    const v = saved === null || saved === undefined || saved === "" ? NaN : Number(saved);
    return Number.isFinite(v) && v >= 0 && v <= 127 ? v : 100;
  };

  function renderPanel() {
    const panel = $("panel");
    panel.hidden = !open;
    if (!open) return;
    panel.dataset.kind = open;
    panel.replaceChildren(...{ queue: queuePanel, piano: pianoPanel, sleep: sleepPanel }[open](listener.state).filter(Boolean));
  }

  function queuePanel(s) {
    return [el("h3", {}, `The queue · ${s.items.length} song${s.items.length === 1 ? "" : "s"}`),
      ...s.items.map((song, i) => el("div", { class: `queue-row${i === s.index ? " now" : ""}`, "data-i": i, onclick: () => listener.jump(i) },
        el("span", { class: "n" }, i === s.index ? "▶" : String(i + 1)), el("span", { class: "t", title: song.title }, song.title),
        el("span", { class: "d" }, clock(song.duration)),
        el("button", { class: "x", title: "Take it out of the queue", "aria-label": `Remove ${song.title}`,
          onclick: (e) => { e.stopPropagation(); listener.remove(i); } }, "✕")))];
  }

  function pianoPanel(s) {
    const connected = Boolean(midi.output);
    const mode = (value) => el("button", { class: `opt${s.sound === value ? " on" : ""}`, "data-mode": value,
      onclick: () => chooseSound(value) }, el("strong", {}, SOUND_NAMES[value]), el("small", {}, SOUND_TIPS[value]));
    const sync = el("span", {}, `${s.sync > 0 ? "+" : ""}${s.sync} ms`);
    return [el("h3", {}, "What you hear"),
      el("div", { class: "opts" }, ...SOUNDS.map(mode)),
      el("p", { class: "dim" }, connected ? `Digital piano: ${midi.name}` : midi.connecting ? "Looking for your digital piano…" : "No digital piano is connected."),
      connected ? null : el("div", { class: "row" }, el("button", { class: "primary", id: "p-connect", onclick: () => connectPiano() }, "Connect piano")),
      connected ? el("div", { class: "row" }, el("button", { id: "p-pedal-test", onclick: pedalTest }, "Test the pedal"),
        el("small", { class: "dim" }, " a chord held 3 s by the pedal, then the same chord without it")) : null,
      usesPiano(s.sound) && !connected ? el("p", { class: "dim" }, "Until it is connected, the recording plays as it is.") : null,
      el("div", { class: "octaves" }, el("span", {}, "Octave on your piano"),
        el("span", { class: "segmented", role: "radiogroup", "aria-label": "Octave" }, ...OCTAVES.map((n) => el("button", {
          class: s.octave === n ? "on" : "", "data-octave": n, role: "radio", "aria-checked": String(s.octave === n),
          title: n ? `${Math.abs(n)} octave${Math.abs(n) === 1 ? "" : "s"} ${n > 0 ? "higher" : "lower"}: the same key` : "Where the song was written",
          onclick: () => listener.setOctave(n) }, n ? `${n > 0 ? "+" : "−"}${Math.abs(n)}` : "0")))),
      el("label", { class: "slider" }, el("span", {}, "Timing: send the notes earlier (+) or later (−) ", sync),
        el("input", { type: "range", min: -500, max: 500, step: 10, value: s.sync, id: "p-sync", "aria-label": "Piano timing",
          oninput: (e) => { listener.setSync(Number(e.target.value)); sync.textContent = `${listener.sync > 0 ? "+" : ""}${listener.sync} ms`; } })),
      el("label", { class: "slider" }, "Piano volume",
        el("input", { type: "range", min: 0, max: 127, step: 1, value: pianoVolume(), id: "p-volume", "aria-label": "Piano volume",
          oninput: (e) => { storage()?.setItem("pianoviz.pianoVolume", e.target.value); midi.output?.send(channelVolume(Number(e.target.value))); } }))];
  }

  function sleepPanel(s) {
    const left = s.sleepLeft === null ? "The music plays until you stop it."
      : `The music stops in ${Math.max(1, Math.ceil(s.sleepLeft / 60000))} min, fading out at the end.`;
    return [el("h3", {}, "Sleep timer"), el("p", { class: "dim" }, left),
      el("div", { class: "opts" }, ...SLEEP_MINUTES.map((m) => el("button", { class: "opt", "data-minutes": m,
        onclick: () => { listener.setSleep(m); renderPanel(); } }, el("strong", {}, `${m} minutes`)))),
      s.sleepLeft === null ? null : el("button", { id: "sleep-off", onclick: () => { listener.setSleep(null); renderPanel(); } }, "Cancel the timer")];
  }

  document.addEventListener("pointerdown", (e) => {
    if (open && !e.target.closest("#panel, #bar")) togglePanel(open);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && open) togglePanel(open);
  });
  // a click inside the page in the frame also closes a panel
  frame.addEventListener("load", () => {
    try {
      frame.contentDocument.addEventListener("pointerdown", () => open && togglePanel(open));
    } catch {}
  });

  // --- your piano ---------------------------------------------------------------------------
  function attachPiano() {
    const out = pickPort([...midi.access.outputs.values()]);
    midi.output = out;
    midi.name = out?.name ?? null;
    along.setOutput(out);
    if (out) out.send(channelVolume(pianoVolume())); // your last setting
    if (open === "piano") renderPanel();
    listener.emit(); // the bar (and the Songs page) show it at once
  }

  async function connectPiano() {
    if (midi.access) return attachPiano();
    midi.connecting = true;
    listener.emit();
    try {
      const { access } = await openMidi();
      if (access) {
        midi.access = access;
        access.onstatechange = attachPiano; // a piano switched on or plugged in later is found then
        attachPiano();
      }
    } catch {
      /* permission denied: the panel keeps saying no piano is connected */
    } finally {
      midi.connecting = false;
      listener.emit();
    }
  }

  /** Choose what you hear; a sound that needs your digital piano looks for it at once. */
  /**
   * Does your piano take the pedal from the app? A C chord whose keys come up at once while the pedal holds it for
   * 3 s, then the same chord without the pedal. The music pauses first (pausing lets go of the pedal and the keys).
   */
  function pedalTest() {
    const out = midi.output;
    if (!out) return;
    listener.pause();
    setTimeout(() => {
      const at = performance.now() + 100;
      const chord = (on, ms) => { for (const p of [48, 60, 64, 67]) out.send(on ? [0x90, p, 80] : [0x80, p, 0], at + ms); };
      out.send([0xb0, 64, 127], at);
      chord(true, 50);
      chord(false, 350);
      out.send([0xb0, 64, 0], at + 3300);
      chord(true, 4300);
      chord(false, 4600);
    }, 200);
  }

  function chooseSound(sound) {
    listener.setSound(sound);
    if (usesPiano(sound) && !midi.output) connectPiano();
    if (open === "piano") renderPanel();
  }

  // your digital piano is the first choice: look for it right away when it is what you hear (the window allows
  // the app's own pages to use MIDI without asking), else only if this browser already allowed it
  if (usesPiano(listener.sound)) connectPiano();
  else navigator.permissions?.query({ name: "midi" }).then((p) => p.state === "granted" && connectPiano()).catch(() => {});

  // --- the clock: the piano follows the audio, the sleep timer runs, your place is saved ------------
  let beats = 0;
  backgroundTicker(() => {
    const s = listener.state;
    const plan = pianoPlan(listener.sound, Boolean(midi.output));
    audio.muted = plan.mute;
    along.update({ song: s.song, t: s.time, playing: s.playing, sync: listener.sync, octave: listener.octave }, plan.piano);
    if (++beats % 5 === 0) listener.tick();
  }, 50);
  setInterval(() => progress(), 250);

  listener.on(render);
  render();
  fetch("/api/songs").then((r) => r.json()).then(({ songs }) => listener.restore(songs)).catch(() => {});
}

if (typeof document !== "undefined" && document.getElementById("page")) start();
