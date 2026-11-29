// pianoviz app: the Learn page. Lessons with keyboard pictures you can hear, and exercises your
// piano (or the computer keys) answers. Pure helpers are exported for the node tests.

import { COMPUTER_KEYS, openMidi, parseMidi, pickPort } from "../../web/midi.js";
import { detectChord } from "../../web/theory.js";
import { advance, startProgress, stepsOf } from "./exercise.js";
import { LESSONS } from "./lessons.js";
import { backgroundTicker } from "../../web/player.js";
import { playClick, steadyTicks, tapBpm } from "../../web/metronome.js";
import { LEVELS, afterAnswer, makeQuestion, optionName, playedBack } from "./ear.js";
import { loopChords, parseNumeral, voicing } from "./numerals.js";
import { KNOWN_LOOPS } from "./theory-view.js";
import { el, keyboardSvg, longLabels, staffFigure } from "./figures.js";
import { playGroups, setOutput } from "./sound.js";
import { CHAPTERS, chapterLabel } from "./chapters.js";

const YOUR_SONGS = "your-songs"; // the page about your own songs' loops, first in the list

/**
 * The sound of a solution: groups of keys pressed together (a group ends when every key is up
 * again), with the pedal state at that moment. press(C, E, G) is one group; one key after
 * another is a group each.
 */
export function soundGroups(events) {
  const groups = [];
  let current = null;
  let pedal = false;
  const down = new Set();
  for (const [type, x] of events) {
    if (type === "pedal") {
      pedal = x;
      continue;
    }
    if (type === "on") {
      if (!current) current = { pitches: [], pedal };
      current.pitches.push(x);
      down.add(x);
    } else {
      down.delete(x);
      if (!down.size && current) {
        groups.push(current);
        current = null;
      }
    }
  }
  if (current) groups.push(current);
  return groups;
}

// --- the page ---------------------------------------------------------------------------------

function start() {
  const $ = (id) => document.getElementById(id);
  const state = {
    progress: {}, // lesson id -> [done exercise indices]
    lesson: null,
    active: 0, // the exercise being checked
    prog: startProgress(),
    picked: {}, // choice exercises: wrong answers picked
    held: new Set(),
    ringing: new Set(),
    pedal: false,
    computerKeys: false,
    midi: { access: null },
    tool: null, // a page other than a lesson: "songs", "ear" or "metronome"
    ear: { kind: "intervals", stats: {}, q: null, answered: null },
    metro: { bpm: 80, perBar: 4, running: false, ctx: null, start: 0, until: 0, stopTicker: null, taps: [] },
  };

  // --- sound (sound.js): on the piano when connected, else a simple tone through the laptop
  function playFigure(fig) {
    const pitches = Object.keys(fig.marks).map(Number).sort((a, b) => a - b);
    playGroups(fig.play === "up" ? pitches.map((p) => ({ pitches: [p], pedal: false })) : [{ pitches, pedal: false }]);
  }

  // --- progress
  const doneOf = (lesson) => new Set(state.progress[lesson.id] || []);

  async function save(lesson) {
    await fetch("/api/lessons", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Pianoviz": "1" },
      body: JSON.stringify({ lesson: lesson.id, done: [...doneOf(lesson)] }),
    }).catch(() => {});
  }

  function firstOpen(lesson) {
    const done = doneOf(lesson);
    const i = lesson.exercises.findIndex((_, k) => !done.has(k));
    return i < 0 ? lesson.exercises.length : i;
  }

  function complete(index) {
    const lesson = state.lesson;
    state.progress[lesson.id] = [...doneOf(lesson), index];
    save(lesson);
    state.active = firstOpen(lesson);
    state.prog = startProgress();
    render();
  }

  /** Leave whatever page was open (the metronome stops) and show another tool page. */
  function openTool(tool, hash) {
    stopMetronome();
    state.lesson = null;
    state.tool = tool;
    history.replaceState(null, "", `#${hash}`);
    window.dispatchEvent(new Event("pianoviz-place")); // the navigation follows (Learn / Ear & rhythm)
    window.scrollTo(0, 0);
  }

  // --- ear training
  const earStats = (kind) => (state.ear.stats[kind] ??= { level: 0, recent: [], asked: 0, right: 0 });

  function openEar(kind = state.ear.kind) {
    openTool("ear", "ear");
    state.ear.kind = kind;
    newEarQuestion();
  }

  function newEarQuestion() {
    state.ear.q = makeQuestion(state.ear.kind, earStats(state.ear.kind).level);
    state.ear.answered = null;
    renderEar();
    playEar();
  }

  function playEar() {
    const q = state.ear.q;
    playGroups(q.kind === "intervals"
      ? [{ pitches: [q.pitches[0]], pedal: false }, { pitches: [q.pitches[1]], pedal: false }, { pitches: q.pitches, pedal: false }]
      : [{ pitches: q.pitches, pedal: false }]);
  }

  function answerEar(option, how = "clicked") {
    const { q } = state.ear;
    if (!q || state.ear.answered) return;
    const right = option === q.answer;
    const s = earStats(q.kind);
    s.asked++;
    if (right) s.right++;
    const next = afterAnswer(q.kind, s.level, s.recent, right);
    s.level = next.level;
    s.recent = next.recent;
    state.ear.answered = { option, right, up: next.up, how };
    fetch("/api/ear", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Pianoviz": "1" },
      body: JSON.stringify({ kind: q.kind, ...s }),
    }).catch(() => {});
    renderEar();
  }

  function renderEar() {
    renderList();
    const { kind, q, answered } = state.ear;
    const s = earStats(kind);
    const levels = LEVELS[kind];
    const feedback = !answered ? "Listen, then choose, or play it back on your piano (any octave)."
      : answered.right ? `Right: ${optionName(kind, q.answer).toLowerCase()}.${answered.how === "played" ? " You played it back." : ""}`
        + (answered.up ? ` Level up! Now also: ${LEVELS[kind][s.level].filter((o) => !LEVELS[kind][s.level - 1].includes(o)).map((o) => optionName(kind, o)).join(", ")}.` : "")
      : `It was ${optionName(kind, q.answer).toLowerCase()}. Listen again, then go on.`;
    $("lesson").replaceChildren(
      el("h1", {}, "Ear training"),
      el("div", { class: "tabs" }, ...[["intervals", "Intervals"], ["chords", "Chords"]].map(([k, label]) =>
        el("button", { class: k === kind ? "on" : "", onclick: () => openEar(k) }, label))),
      el("p", { class: "dim" }, `Level ${s.level + 1} of ${levels.length}: ${levels[s.level].map((o) => optionName(kind, o)).join(", ")}.`
        + ` 8 of your last 10 right opens the next level.`),
      el("div", { class: "row" }, el("button", { class: "primary", onclick: playEar }, "▶ Play again"),
        el("span", { class: "dim" }, s.asked ? `${s.right} of ${s.asked} right so far` : "")),
      el("div", { class: "ear-options" }, ...levels[s.level].map((o) => el("button", {
        class: answered && o === q.answer ? "on" : answered && o === answered.option ? "wrong" : "",
        disabled: Boolean(answered), onclick: () => answerEar(o),
      }, optionName(kind, o)))),
      el("p", { class: answered ? (answered.right ? "ear-right" : "ear-wrong") : "dim" }, feedback),
      answered ? el("button", { class: "primary", onclick: newEarQuestion }, "Next ▶") : null,
    );
  }

  // --- metronome
  const metro = state.metro;

  function openMetronome() {
    openTool("metronome", "metronome");
    renderMetronome();
  }

  function scheduleTicks() {
    if (!metro.running) return;
    const to = metro.ctx.currentTime + 0.2;
    for (const tick of steadyTicks(metro.bpm, metro.perBar, metro.start, metro.until, to)) playClick(metro.ctx, tick.t, tick.accent);
    metro.until = to;
  }

  function startMetronome() {
    metro.ctx ??= new AudioContext();
    metro.start = metro.ctx.currentTime + 0.1;
    metro.until = metro.start - 0.001;
    metro.running = true;
    metro.stopTicker = backgroundTicker(scheduleTicks, 25); // keeps clicking when the window is in the background
    requestAnimationFrame(drawBeat);
    renderMetronome();
  }

  function stopMetronome() {
    metro.running = false;
    metro.stopTicker?.();
    metro.stopTicker = null;
    if (state.tool === "metronome") renderMetronome();
  }

  function setBpm(bpm) {
    metro.bpm = Math.max(30, Math.min(220, Math.round(bpm)));
    if (metro.running) { // carry on at the new tempo from the next tick
      metro.start = metro.ctx.currentTime + 0.05;
      metro.until = metro.start - 0.001;
    }
    renderMetronome();
  }

  function tap() {
    const now = performance.now() / 1000;
    if (metro.taps.length && now - metro.taps[metro.taps.length - 1] > 2) metro.taps = [];
    metro.taps = [...metro.taps, now].slice(-6);
    const bpm = tapBpm(metro.taps);
    if (bpm) setBpm(bpm);
  }

  function drawBeat() {
    if (!metro.running || state.tool !== "metronome") return;
    const beat = Math.floor((metro.ctx.currentTime - metro.start) / (60 / metro.bpm));
    document.querySelectorAll(".beat-dot").forEach((d, i) => d.classList.toggle("on", beat >= 0 && beat % metro.perBar === i));
    requestAnimationFrame(drawBeat);
  }

  function renderMetronome() {
    renderList();
    const slider = el("input", { type: "range", min: 30, max: 220, value: metro.bpm, "aria-label": "Tempo" });
    slider.addEventListener("input", (e) => setBpm(Number(e.target.value)));
    const perBar = el("select", { "aria-label": "Beats per bar" }, ...[2, 3, 4, 6].map((n) =>
      el("option", { value: n, selected: n === metro.perBar }, `${n} beats per bar`)));
    perBar.addEventListener("change", (e) => {
      metro.perBar = Number(e.target.value);
      renderMetronome();
    });
    $("lesson").replaceChildren(
      el("h1", {}, "Metronome"),
      el("p", { class: "dim" }, "Space starts and stops it; T taps the tempo. In a song's player, tick Click to hear the song's own beats instead."),
      el("div", { class: "metro" },
        el("div", { class: "row" },
          el("button", { onclick: () => setBpm(metro.bpm - 1), "aria-label": "Slower" }, "−"),
          el("span", { class: "bpm" }, String(metro.bpm)), el("span", { class: "dim" }, "BPM"),
          el("button", { onclick: () => setBpm(metro.bpm + 1), "aria-label": "Faster" }, "+")),
        slider,
        el("div", { class: "row" }, perBar,
          el("button", { class: "primary", onclick: () => (metro.running ? stopMetronome() : startMetronome()) }, metro.running ? "■ Stop" : "▶ Start"),
          el("button", { onclick: tap, title: "Tap a few times in the tempo you want" }, "Tap")),
        el("div", { class: "beats" }, ...Array.from({ length: metro.perBar }, (_, i) => el("span", { class: `beat-dot${i === 0 ? " accent" : ""}` })))),
    );
  }

  function openYourSongs() {
    openTool("songs", YOUR_SONGS);
    renderList();
    $("lesson").replaceChildren(el("h1", {}, "Loops in your songs"), el("p", { class: "dim" }, "Looking through your songs…"));
    fetch("/api/progressions").then((r) => r.json()).then(({ progressions }) => {
      const roman = LESSONS.find((l) => l.id === "roman");
      $("lesson").replaceChildren(
        el("h1", {}, "Loops in your songs"),
        el("p", {}, "Chord loops that several of your songs repeat. Written as Roman numerals they line up whatever key each song is in. ",
          el("a", { href: `#${roman.id}`, onclick: (e) => { e.preventDefault(); openLesson(roman.id); } }, `Lesson: ${roman.title}`)),
        ...(progressions.length ? progressions.map(loopCard)
          : [el("p", { class: "dim" }, "No loop is shared by two songs yet. Process a few more songs and come back.")]));
    });
  }

  function loopCard(item) {
    const inC = { tonic: 0, mode: item.mode, flats: item.mode === "minor" };
    const chords = item.loop.map((n) => parseNumeral(n, item.mode)).filter(Boolean);
    const hear = () => playGroups(chords.map((c) => ({ pitches: voicing(c.interval, c.quality), pedal: false })));
    const known = KNOWN_LOOPS[item.loop.join(" ")];
    return el("div", { class: "exercise loop-card" },
      el("div", { class: "ex-head" }, el("strong", {}, item.loop.join(" – ")),
        el("span", { class: "dim" }, known ? ` · ${known}` : "")),
      el("div", { class: "row" },
        el("span", { class: "dim" }, `In C${item.mode === "minor" ? " minor" : ""}: ${loopChords(item.loop, inC).join(" – ")}`),
        el("button", { onclick: hear }, "▶ Hear it")),
      el("div", { class: "row song-links" }, el("span", { class: "dim" }, `${item.songs.length} songs:`),
        ...item.songs.map((s) => s.player // the player opens where the loop first comes round
          ? el("a", { href: `${s.player}?app=1${s.at ? `&t=${Math.floor(s.at)}` : ""}`, title: s.set || "" }, s.title)
          : el("span", {}, s.title))));
  }

  function openLesson(id) {
    if (id === YOUR_SONGS) return openYourSongs();
    if (id === "ear") return openEar();
    if (id === "metronome") return openMetronome();
    stopMetronome();
    state.tool = null;
    state.lesson = LESSONS.find((l) => l.id === id) || LESSONS[0];
    state.active = firstOpen(state.lesson);
    state.prog = startProgress();
    state.picked = {};
    try {
      localStorage.setItem("pianoviz.lesson", state.lesson.id);
    } catch {}
    history.replaceState(null, "", `#${state.lesson.id}`);
    window.dispatchEvent(new Event("pianoviz-place"));
    render();
    window.scrollTo(0, 0);
  }

  // --- drawing
  function renderList() {
    const tool = (id, mark, title, open) => el("button", { class: `lesson-link${state.tool === id ? " on" : ""}`, onclick: () => open() },
      el("span", { class: "dim" }, mark), el("span", { class: "lesson-title" }, title), el("span", {}));
    $("lesson-list").replaceChildren(tool("songs", "♪", "Loops in your songs", openYourSongs),
    ...LESSONS.map((l, i) => {
      const done = doneOf(l).size;
      const all = l.exercises.length;
      return el("button", { class: `lesson-link${l === state.lesson ? " on" : ""}`, onclick: () => openLesson(l.id) },
        el("span", { class: "dim" }, `${i + 1}.`), el("span", { class: "lesson-title" }, l.title),
        el("span", { class: `badge${done === all ? " done" : ""}` }, done === all ? "✓" : `${done}/${all}`));
    }), el("div", { class: "list-gap" }), tool("ear", "♫", "Ear training", () => openEar()),
    tool("metronome", "♩", "Metronome", openMetronome));
  }

  function exerciseCard(ex, k) {
    const done = doneOf(state.lesson).has(k);
    const active = k === state.active;
    const card = el("div", { class: `exercise${done ? " done" : ""}${active ? " active" : ""}` },
      el("div", { class: "ex-head" }, el("span", { class: "ex-mark" }, done ? "✓" : String(k + 1)), el("span", {}, ex.text)),
      ex.staff ? staffFigure(ex.staff, true) : null);
    if (ex.type === "choice") {
      card.append(el("div", { class: "row" }, ...ex.options.map((o, i) => el("button", {
        class: done && i === ex.answer ? "on" : state.picked[k]?.includes(i) ? "wrong" : "",
        disabled: done,
        onclick: () => {
          if (i === ex.answer) complete(k);
          else {
            state.picked[k] = [...(state.picked[k] || []), i];
            render();
          }
        },
      }, o))));
    } else if (!done) {
      const steps = stepsOf(ex);
      card.append(el("div", { class: "row" },
        el("button", { onclick: () => playGroups(soundGroups(ex.solution)), title: "Hear the answer" }, "▶ Show me"),
        active ? el("span", { class: "dim" }, steps > 1 ? `${state.prog.step} / ${steps}` : "Waiting for you…") : null,
        active ? el("span", { class: "ex-message" }, state.prog.message) : null,
        active ? el("button", { class: "push-right", onclick: () => { state.active = k + 1; state.prog = startProgress(); render(); } }, "Skip") : null));
    }
    if (!active && !done && ex.type !== "choice") {
      card.addEventListener("click", (e) => {
        if (e.target.tagName === "BUTTON") return;
        state.active = k;
        state.prog = startProgress();
        render();
      });
    }
    return card;
  }

  function render() {
    renderList();
    const lesson = state.lesson;
    const index = LESSONS.indexOf(lesson);
    const finished = doneOf(lesson).size === lesson.exercises.length;
    const next = LESSONS[index + 1];
    const chapter = CHAPTERS.find((c) => c.id === lesson.book);
    $("lesson").replaceChildren(
      el("h1", {}, lesson.title),
      chapter ? el("p", { class: "read-more" }, el("a", { href: `/app/book.html#${chapter.id}` },
        `Why it works: Book, ${chapterLabel(chapter)}. ${chapter.title} →`)) : null,
      ...lesson.sections.map((s) => el("section", { class: "lesson-section" },
        ...s.text.map((t) => el("p", {}, t)),
        s.figure ? el("div", { class: "figure" }, keyboardSvg(s.figure.from, s.figure.to, { marks: s.figure.marks }),
          el("button", { onclick: () => playFigure(s.figure) }, "▶ Hear it")) : null,
        s.figure && longLabels(s.figure) ? el("p", { class: "figure-caption" }, longLabels(s.figure)) : null,
        s.staff ? staffFigure(s.staff) : null)),
      el("h2", {}, "Try it on your piano"),
      ...lesson.exercises.map(exerciseCard),
      finished ? el("p", { class: "lesson-done" }, "Lesson done. ",
        next ? el("button", { class: "primary", onclick: () => openLesson(next.id) }, `Next: ${next.title} →`) : "That was the last lesson.") : null,
    );
  }

  function renderKeys() {
    const shown = new Set([...state.held, ...(state.pedal ? state.ringing : [])]);
    $("your-keyboard").replaceChildren(keyboardSvg(48, 84, { held: shown }));
    $("your-chord").textContent = detectChord([...shown]) || "";
  }

  // --- your playing
  /** Keep track of the keys you hold and the ones ringing under the pedal; false if not a key message. */
  function feedKeys(msg) {
    if (msg.type === "on") {
      state.held.add(msg.pitch);
      state.ringing.add(msg.pitch);
    } else if (msg.type === "off") {
      state.held.delete(msg.pitch);
      if (!state.pedal) state.ringing.delete(msg.pitch);
    } else if (msg.type === "pedal") {
      state.pedal = msg.down;
      if (!msg.down) state.ringing = new Set(state.held);
    } else {
      return false;
    }
    renderKeys();
    return true;
  }

  function handle(msg) {
    if (!msg || !feedKeys(msg)) return;
    if (state.tool === "ear") {
      const q = state.ear.q;
      if (msg.type === "on" && q && !state.ear.answered && playedBack(q, [...state.held])) answerEar(q.answer, "played");
      return;
    }
    if (!state.lesson) return; // other pages: your keys still show in the strip
    const ex = state.lesson.exercises[state.active];
    if (!ex || ex.type === "choice") return;
    const event = msg.type === "pedal" ? { type: "pedal", pitch: msg.down } : msg;
    state.prog = advance(ex, state.prog, { event, held: [...state.held], sounding: [...state.ringing], pedal: state.pedal });
    if (state.prog.done) complete(state.active);
    else render();
  }

  function setMidiStatus(text, connected) {
    $("piano-status").textContent = text;
    $("piano-status").classList.toggle("connected", connected);
    $("piano-connect").hidden = connected;
    $("computer-keys-label").hidden = connected;
  }

  function attach() {
    const inputs = [...state.midi.access.inputs.values()];
    const input = pickPort(inputs);
    for (const port of inputs) port.onmidimessage = port === input ? (e) => handle(parseMidi(e.data)) : null;
    setOutput(pickPort([...state.midi.access.outputs.values()]));
    setMidiStatus(input ? `Piano: ${input.name}` : "Piano: none found", Boolean(input));
  }

  async function connect() {
    try {
      const { access } = await openMidi();
      if (!access) return setMidiStatus("No MIDI here", false);
      state.midi.access = access;
      access.onstatechange = attach;
      attach();
    } catch {
      setMidiStatus("Piano: permission denied", false);
    }
  }

  $("piano-connect").addEventListener("click", connect);
  navigator.permissions?.query({ name: "midi" }).then((p) => p.state === "granted" && connect()).catch(() => {});
  if (typeof navigator.requestMIDIAccess === "function") $("piano-connect").hidden = false;
  $("computer-keys").addEventListener("change", (e) => (state.computerKeys = e.target.checked));
  const computerKey = (e, down) => {
    if (!state.computerKeys || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
    const pitch = COMPUTER_KEYS[e.key.toLowerCase()];
    if (pitch === undefined) return;
    e.preventDefault();
    handle(down ? { type: "on", pitch, velocity: 80 } : { type: "off", pitch });
  };
  window.addEventListener("keydown", (e) => {
    if (state.tool === "metronome" && !e.repeat && e.target.tagName !== "SELECT") {
      if (e.key === " ") {
        e.preventDefault();
        return metro.running ? stopMetronome() : startMetronome();
      }
      if (e.key.toLowerCase() === "t" && !state.computerKeys) return tap(); // with computer keys on, T is a note
    }
    computerKey(e, true);
  });
  window.addEventListener("keyup", (e) => computerKey(e, false));

  Promise.all([fetch("/api/lessons").then((r) => r.json()), fetch("/api/ear").then((r) => r.json())]).then(([{ progress }, ear]) => {
    state.progress = progress;
    state.ear.stats = ear.stats;
    let first = location.hash.slice(1);
    try {
      first ||= localStorage.getItem("pianoviz.lesson") || "";
    } catch {}
    openLesson(first);
    renderKeys();
  });
}

if (typeof document !== "undefined" && document.getElementById("lesson")) start();
