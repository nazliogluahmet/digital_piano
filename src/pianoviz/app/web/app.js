// pianoviz app: the song library (search, favourites, setlists, notes).
// The pure helpers are exported for the node tests; the page wiring runs only in a browser.
import { historyView, pct, summaryText } from "./history.js";
import { chordsView } from "./theory-view.js";
import { finishedCount, inShell } from "./nav.js";
import { needsRestart } from "./queue.js";

const SINGLE_SONGS = "Songs";

/** The music bar's player when this page is shown inside the app's shell (null when opened on its own). */
const musicPlayer = () => (inShell() ? window.parent.pianoviz.player : null);

export function fmtDuration(seconds) {
  const s = Math.max(0, Math.round(seconds));
  const mm = String(Math.floor((s % 3600) / 60));
  const ss = String(s % 60).padStart(2, "0");
  return s >= 3600 ? `${Math.floor(s / 3600)}:${mm.padStart(2, "0")}:${ss}` : `${mm}:${ss}`;
}

/** Every word of the query appears in the title, set, key, chords or your note. */
export function matches(song, query) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const text = [song.title, song.set, song.key, song.chords, song.note].filter(Boolean).join(" ").toLowerCase();
  return words.every((w) => text.includes(w));
}

/** The songs to show: all, favourites, or a setlist in its own order; then the search. */
export function selectSongs(songs, { query = "", view = "all", setlist = null } = {}) {
  let chosen = songs;
  if (view === "favourites") chosen = songs.filter((s) => s.favourite);
  if (view === "setlist" && setlist) {
    const byId = new Map(songs.map((s) => [s.id, s]));
    chosen = setlist.songs.map((id) => byId.get(id)).filter(Boolean);
  }
  return chosen.filter((s) => matches(s, query));
}

/** Songs grouped by the recording they were cut from (sets by name), single songs last. */
export function groupSongs(songs) {
  const groups = new Map();
  for (const s of songs) {
    const name = s.set ?? SINGLE_SONGS;
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(s);
  }
  const named = [...groups.keys()].filter((n) => n !== SINGLE_SONGS).sort((a, b) => a.localeCompare(b));
  if (groups.has(SINGLE_SONGS)) named.push(SINGLE_SONGS);
  return named.map((name) => ({ name, songs: groups.get(name) }));
}

/** A list with the item at `i` moved by `step` (±1), or unchanged at the ends. */
export function moved(list, i, step) {
  const j = i + step;
  if (j < 0 || j >= list.length) return list;
  const out = [...list];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}

// --- the page ---------------------------------------------------------------------------------

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

function remember(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(`pianoviz.${key}`);
    localStorage.setItem(`pianoviz.${key}`, value);
  } catch {
    return null;
  }
}

async function api(path, body, method = "POST") {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-Pianoviz": "1" },
    body: JSON.stringify(body ?? {}),
  });
  if (!res.ok) throw new Error(`${method} ${path}: ${res.status}`);
  return res.json();
}

function start() {
  const $ = (id) => document.getElementById(id);
  const state = {
    songs: [],
    setlists: [],
    view: remember("view") || "all",
    setlistId: Number(remember("setlist")) || null,
    query: "",
    shown: [], // the songs on the page now, in order: what Listen plays
    open: null, // the song whose details are shown: {id, tab: "notes" | "chords" | "history"}
  };
  const toggleDetails = (song, tab) => {
    state.open = state.open?.id === song.id && state.open.tab === tab ? null : { id: song.id, tab };
    render();
  };
  const currentSetlist = () => state.setlists.find((l) => l.id === state.setlistId) || null;

  async function load() {
    const [library, lists] = await Promise.all([
      fetch("/api/songs").then((r) => r.json()),
      fetch("/api/setlists").then((r) => r.json()),
    ]);
    state.songs = library.songs;
    state.setlists = lists.setlists;
    if (state.view === "setlist" && !currentSetlist()) state.view = "all";
    const wanted = new URLSearchParams(location.search); // ?open=<song id>&tab=history: from the Practice page
    if (wanted.has("open") && state.songs.some((s) => s.id === wanted.get("open"))) {
      state.query = "";
      state.view = "all";
      state.open = { id: wanted.get("open"), tab: ["notes", "chords", "history"].includes(wanted.get("tab")) ? wanted.get("tab") : "notes" };
      wanted.delete("open");
      history.replaceState(null, "", wanted.size ? `?${wanted}` : location.pathname); // not again on the next refresh
    }
    render();
    if (state.open) document.querySelector(`.song[data-id="${CSS.escape(state.open.id)}"]`)?.scrollIntoView({ block: "center" });
  }

  async function saveSetlist(list, changes) {
    await api(`/api/setlists/${list.id}`, changes);
    Object.assign(list, changes);
    render();
  }

  async function newSetlist() {
    const name = prompt("Name of the new setlist:", "My setlist");
    if (!name) return null;
    const { id } = await api("/api/setlists", { name });
    const list = { id, name, songs: [] };
    state.setlists.push(list);
    return list;
  }

  function songRow(song, index, list) {
    const inSetlist = state.view === "setlist" && list;
    const star = el("button", {
      class: `star${song.favourite ? " on" : ""}`, title: "Favourite", "aria-pressed": String(song.favourite),
      onclick: async () => {
        song.favourite = !song.favourite;
        render();
        await api("/api/favourite", { song: song.id, on: song.favourite });
      },
    }, "★");
    const play = () => song.player && (location.href = `${song.player}?app=1`);
    const listen = () => musicPlayer()?.play(state.shown, song.id, { shuffle: false }); // from here, the songs after it follow
    const p = song.practice;
    const takes = song.recordings ? `${song.recordings} recording${song.recordings === 1 ? "" : "s"}` : "";
    const practised = (p || song.recordings > 0) ? el("button", {
      class: "badge-button",
      title: `${[summaryText(p), takes].filter(Boolean).join(" · ")}. Click for your practice history.`,
      onclick: () => toggleDetails(song, "history"),
    }, p ? (p.best != null ? `✓ ${pct(p.best)}` : `✓ ${p.sessions}×`) : `● ${song.recordings}`) : null;
    const actions = el("span", { class: "actions" },
      practised,
      (song.piano || song.audio) && musicPlayer() ? el("button", { class: "listen-from", title: "Listen from this song: the songs after it follow, in the background", onclick: listen }, "♪") : null,
      el("button", { onclick: play, disabled: !song.player }, "Play"),
      song.video && el("button", {
        onclick: () => (location.href = `/app/video.html?src=${encodeURIComponent(song.video)}&title=${encodeURIComponent(song.title)}`),
      }, "Video"),
      el("button", {
        class: state.open?.id === song.id ? "on" : "", title: "Your notes, the chords as Roman numerals, your practice",
        onclick: () => (state.open?.id === song.id ? (state.open = null, render()) : toggleDetails(song, "notes")),
      }, "Details"),
    );
    if (inSetlist) {
      const ids = list.songs;
      const at = ids.indexOf(song.id);
      actions.append(
        el("button", { title: "Move up", onclick: () => saveSetlist(list, { songs: moved(ids, at, -1) }) }, "↑"),
        el("button", { title: "Move down", onclick: () => saveSetlist(list, { songs: moved(ids, at, 1) }) }, "↓"),
        el("button", { title: "Remove from this setlist", onclick: () => saveSetlist(list, { songs: ids.filter((i) => i !== song.id) }) }, "✕"),
      );
    } else {
      const add = el("select", { "aria-label": "Add to a setlist" },
        el("option", { value: "" }, "+ Setlist"),
        ...state.setlists.map((l) => el("option", { value: l.id }, l.name)),
        el("option", { value: "new" }, "New setlist…"));
      add.addEventListener("change", async () => {
        const choice = add.value;
        add.value = "";
        const target = choice === "new" ? await newSetlist() : state.setlists.find((l) => String(l.id) === choice);
        if (target && !target.songs.includes(song.id)) await saveSetlist(target, { songs: [...target.songs, song.id] });
      });
      actions.append(add);
    }
    const meta = [song.key, song.tempo ? `${Math.round(song.tempo)} BPM` : null,
      song.match != null ? `sound ${Math.round(song.match * 100)}%` : null].filter(Boolean).join(" · ");
    const row = el("div", { class: "song", "data-id": song.id },
      star,
      el("span", { class: "num" }, inSetlist ? String(index + 1) : song.number != null ? String(song.number) : ""),
      el("span", { class: "title", title: song.note || "Play", onclick: play },
        song.title, song.note ? el("span", { class: "note-mark", title: song.note }, "✎") : null),
      el("span", { class: "len" }, fmtDuration(song.duration)),
      el("span", { class: "meta", title: song.match != null
        ? "Sound: how closely the notes, played back, sound like your recording (0 to 100 %; about 60 is typical for a "
          + "reverby cover, 80 for a clean recording). Compare a song with itself, not with others." : "" }, meta),
      el("span", { class: "chords", title: song.chords }, song.chords),
      actions,
    );
    if (state.open?.id === song.id) row.append(details(song, state.open.tab));
    return row;
  }

  /** A song's details under its row: your notes, its chords in Roman numerals, your practice. */
  function details(song, tab) {
    const tabs = el("div", { class: "tabs", role: "tablist" },
      ...[["notes", "Notes"], ["chords", "Chords"], ["history", "History"]].map(([id, label]) =>
        el("button", { role: "tab", class: tab === id ? "on" : "", "aria-selected": String(tab === id),
          onclick: () => { state.open = { id: song.id, tab: id }; render(); } }, label)),
      el("a", { class: "button", title: "Experimental: the notes as sheet music, rhythms rounded to the beat",
        href: `/app/sheet.html?song=${encodeURIComponent(song.id)}&title=${encodeURIComponent(song.title)}` }, "Sheet music"));
    const body = el("div", { class: "tab-body" });
    const q = encodeURIComponent(song.id);
    if (tab === "notes") {
      const box = el("textarea", { placeholder: "Your notes on this song: fingering, tricky bars, what to practise…" });
      box.value = song.note || "";
      box.addEventListener("change", async () => {
        song.note = box.value;
        await api("/api/note", { song: song.id, text: box.value });
        render();
      });
      body.append(box);
      queueMicrotask(() => box.focus());
    } else if (tab === "chords") {
      body.append(el("p", { class: "dim" }, "Loading…"));
      fetch(`/api/theory?song=${q}`).then((r) => r.json()).then((theory) => body.replaceChildren(chordsView(theory)));
    } else {
      body.append(el("p", { class: "dim" }, "Loading your practice history…"));
      Promise.all([fetch(`/api/practice?song=${q}`).then((r) => r.json()), fetch(`/api/recordings?song=${q}`).then((r) => r.json())])
        .then(([{ sessions }, { recordings }]) => body.replaceChildren(historyView(sessions, recordings)));
    }
    return el("div", { class: "note-row details" }, tabs, body);
  }

  function render() {
    for (const b of document.querySelectorAll("#views button")) b.classList.toggle("on", b.dataset.view === state.view);
    const pick = $("setlist-view");
    pick.replaceChildren(
      el("option", { value: "" }, state.setlists.length ? "Setlists…" : "Setlists"),
      ...state.setlists.map((l) => el("option", { value: l.id }, `${l.name} (${l.songs.length})`)),
      el("option", { value: "new" }, "New setlist…"),
    );
    pick.value = state.view === "setlist" && state.setlistId ? String(state.setlistId) : "";
    pick.classList.toggle("on", state.view === "setlist");

    const list = state.view === "setlist" ? currentSetlist() : null;
    $("setlist-bar").hidden = !list;
    if (list) $("setlist-name").textContent = list.name;
    const songs = selectSongs(state.songs, { query: state.query, view: state.view, setlist: list });
    state.shown = songs; // what "Listen" plays: the songs on this page, in this order
    // an app older than listening reports no audio for any song: say so instead of hiding the buttons
    const stale = needsRestart(state.songs) && !state.songs.some((s) => s.audio || s.piano);
    $("listen-buttons").hidden = !(musicPlayer() && (stale || songs.some((s) => s.piano || s.audio)));
    for (const b of $("listen-buttons").querySelectorAll("button")) {
      b.disabled = stale;
      b.title = stale ? "Close pianoviz and open it again to listen: this window started before listening was added"
        : b.id === "listen-list" ? "Play the songs shown here one after another, in the background (the bar at the bottom keeps playing as you move around)"
        : "The same, in a mixed-up order";
    }
    const groups = list ? [{ name: list.name, songs }] : groupSongs(songs);
    $("list").replaceChildren(...groups.map((g) => el("section", { class: "group" },
      el("h2", {}, g.name, el("span", { class: "dim" },
        `${g.songs.length} song${g.songs.length === 1 ? "" : "s"} · ${fmtDuration(g.songs.reduce((t, s) => t + s.duration, 0))}`),
        musicPlayer() && g.songs.some((s) => s.piano || s.audio) ? el("button", { class: "group-listen", title: "Listen to this recording, song after song",
          onclick: () => musicPlayer().play(g.songs, null, { shuffle: false }) }, "▶ Listen") : null),
      ...g.songs.map((s, i) => songRow(s, i, list)),
    )));
    const empty = $("empty");
    empty.hidden = songs.length > 0;
    empty.textContent = !state.songs.length ? "No songs yet: process a recording with pianoviz and it appears here."
      : state.query ? `Nothing matches “${state.query}”.`
      : state.view === "favourites" ? "No favourites yet: click ★ next to a song."
      : list ? "This setlist is empty: add songs with “+ Setlist” in All songs." : "";
    remember("view", state.view);
    remember("setlist", state.setlistId ?? "");
  }

  for (const b of document.querySelectorAll("#views button")) {
    b.addEventListener("click", () => {
      state.view = b.dataset.view;
      render();
    });
  }
  $("setlist-view").addEventListener("change", async (e) => {
    let id = e.target.value;
    if (id === "new") id = (await newSetlist())?.id ?? "";
    if (id) {
      state.view = "setlist";
      state.setlistId = Number(id);
    }
    render();
  });
  $("setlist-rename").addEventListener("click", async () => {
    const list = currentSetlist();
    const name = list && prompt("New name:", list.name);
    if (name) await saveSetlist(list, { name });
  });
  $("setlist-delete").addEventListener("click", async () => {
    const list = currentSetlist();
    if (!list || !confirm(`Delete the setlist “${list.name}”? The songs stay in your library.`)) return;
    await api(`/api/setlists/${list.id}`, {}, "DELETE");
    state.setlists = state.setlists.filter((l) => l !== list);
    state.view = "all";
    render();
  });
  $("search").addEventListener("input", (e) => {
    state.query = e.target.value;
    render();
  });
  // the songs shown, one after another, in the music bar of the app's shell
  $("listen-list").addEventListener("click", () => musicPlayer()?.play(state.shown, null, { shuffle: false }));
  $("shuffle-list").addEventListener("click", () => musicPlayer()?.play(state.shown, null, { shuffle: true }));
  // what you hear: the recording, or your digital piano playing the notes (the bar's pill and panel are the same choice)
  for (const b of document.querySelectorAll("#listen-sound button")) {
    b.addEventListener("click", () => window.parent.pianoviz.chooseSound(b.dataset.sound));
  }
  for (const b of document.querySelectorAll("#listen-octave button")) {
    b.addEventListener("click", () => musicPlayer()?.setOctave(Number(b.dataset.octave)));
  }
  const showSound = (s) => {
    for (const b of document.querySelectorAll("#listen-sound button")) {
      const on = b.dataset.sound === s.sound || (b.dataset.sound === "piano" && s.sound === "both");
      b.classList.toggle("on", on);
      b.setAttribute("aria-checked", String(on));
    }
    const piano = window.parent.pianoviz.piano();
    const wanted = s.sound === "piano" || s.sound === "both";
    $("listen-octave-box").hidden = !wanted; // the octave is your piano's: the recording can't move
    for (const b of document.querySelectorAll("#listen-octave button")) {
      const on = Number(b.dataset.octave) === (s.octave ?? 0);
      b.classList.toggle("on", on);
      b.setAttribute("aria-checked", String(on));
    }
    $("listen-piano").textContent = !wanted ? "" : piano.connected ? `on ${piano.name}`
      : piano.connecting ? "looking for your piano…" : "piano not connected: the recording plays";
    $("listen-piano").classList.toggle("warn", wanted && !piano.connected && !piano.connecting);
  };
  if (musicPlayer()) {
    const stop = musicPlayer().on(showSound);
    showSound(musicPlayer().state);
    window.addEventListener("pagehide", stop); // this page goes; the music bar stays
  }
  window.addEventListener("keydown", (e) => {
    if (e.key === "/" && document.activeElement?.tagName !== "INPUT" && document.activeElement?.tagName !== "TEXTAREA") {
      e.preventDefault();
      $("search").focus();
    }
  });
  // come back to the same place after playing a song
  window.addEventListener("pagehide", () => {
    try {
      sessionStorage.setItem("pianoviz.scroll", String(window.scrollY));
    } catch {}
  });
  load().then(() => {
    try {
      window.scrollTo(0, Number(sessionStorage.getItem("pianoviz.scroll")) || 0);
    } catch {}
  });
  // new songs appear as soon as they are finished (the navigation watches the jobs)
  let finished = null;
  window.addEventListener("pianoviz-jobs", (e) => {
    const now = finishedCount(e.detail);
    if (finished !== null && now !== finished) load();
    finished = now;
  });
}

if (typeof document !== "undefined" && document.getElementById("list")) start();
