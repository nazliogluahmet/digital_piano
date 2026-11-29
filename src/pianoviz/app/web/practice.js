// pianoviz app: the Practice page. Choose a song, a hand and a speed, and see how your practice is going.
// The pure helpers are exported for the node tests; the page wiring runs in a browser.
import { activityChart, practiceUrl } from "./activity.js";
import { HAND_NAMES, fmtAgo, fmtMinutes, pct } from "./history.js";

/** The songs for the chooser: those you practised (newest first), then favourites, then the rest. */
export function songGroups(songs, recent = []) {
  const playable = songs.filter((s) => s.player);
  const byId = new Map(playable.map((s) => [s.id, s]));
  const used = new Set();
  const take = (list) => list.filter((s) => s && !used.has(s.id) && used.add(s.id));
  const groups = [
    { label: "Practised recently", songs: take(recent.map((r) => byId.get(r.song))) },
    { label: "Favourites", songs: take(playable.filter((s) => s.favourite)) },
    { label: "All songs", songs: take(playable) },
  ];
  return groups.filter((g) => g.songs.length);
}

/** The songs you have practised, newest first, with their totals. */
export function practisedRows(songs) {
  return songs.filter((s) => s.practice).map((s) => ({
    song: s, sessions: s.practice.sessions, minutes: s.practice.minutes, last: s.practice.last,
    best: s.practice.best, takes: s.recordings || 0,
  })).sort((a, b) => b.last - a.last);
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

async function start() {
  const $ = (id) => document.getElementById(id);
  const getJson = (url) => fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const [library, activity] = await Promise.all([getJson("/api/songs"), getJson("/api/activity")]);
  const songs = library?.songs || [];
  const byId = new Map(songs.map((s) => [s.id, s]));
  const groups = songGroups(songs, activity?.recent);

  $("p-song").replaceChildren(...groups.map((g) => el("optgroup", { label: g.label },
    ...g.songs.map((s) => el("option", { value: s.id }, s.set ? `${s.title} (${s.set})` : s.title)))));
  const wanted = new URLSearchParams(location.search).get("song");
  const first = groups[0]?.songs[0];
  if (wanted && byId.has(wanted)) $("p-song").value = wanted;
  else if (first) $("p-song").value = first.id;

  const choice = { hand: ["R", "L", "both"].includes(remember("practiceHand")) ? remember("practiceHand") : "R" };
  const speed = remember("practiceSpeed");
  if ([...$("p-speed").options].some((o) => o.value === speed)) $("p-speed").value = speed;
  $("p-hear").checked = remember("practiceHear") === "on";

  function update() {
    const song = byId.get($("p-song").value);
    for (const b of document.querySelectorAll("#p-hand button")) {
      b.classList.toggle("on", b.dataset.hand === choice.hand);
      b.setAttribute("aria-checked", String(b.dataset.hand === choice.hand));
    }
    const go = $("p-start");
    go.classList.toggle("disabled", !song);
    go.setAttribute("aria-disabled", String(!song));
    go.href = song ? practiceUrl(song.player, { hand: choice.hand, speed: Number($("p-speed").value), hearFirst: $("p-hear").checked }) : "#";
    const best = song?.practice?.best;
    $("p-note").textContent = !song ? "Add a recording first (Create)."
      : song.practice ? `Practised ${song.practice.sessions}× · ${fmtMinutes(song.practice.minutes * 60)}${best != null ? ` · best ${pct(best)} right` : ""}`
      : `${HAND_NAMES[choice.hand]}: not practised yet.`;
    remember("practiceHand", choice.hand);
    remember("practiceSpeed", $("p-speed").value);
    remember("practiceHear", $("p-hear").checked ? "on" : "off");
  }
  for (const b of document.querySelectorAll("#p-hand button")) {
    b.addEventListener("click", () => { choice.hand = b.dataset.hand; update(); });
  }
  for (const id of ["p-song", "p-speed", "p-hear"]) $(id).addEventListener("change", update);
  update();

  // how it is going
  const days = activity?.days || [];
  const week = activity?.week || { minutes: 0, sessions: 0 };
  $("p-stats").replaceChildren(
    el("div", {}, el("div", { class: "big" }, week.minutes ? fmtMinutes(week.minutes * 60) : "0 min"), el("div", { class: "dim" }, "this week")),
    el("div", {}, el("div", { class: "big" }, String(week.sessions)), el("div", { class: "dim" }, "sessions this week")),
    el("div", {}, el("div", { class: "big" }, String(activity?.streak || 0)), el("div", { class: "dim" }, "days in a row")));
  if (days.length) $("p-chart").replaceChildren(activityChart(days, { width: 640, height: 120 }));

  const rows = practisedRows(songs);
  $("p-empty").hidden = rows.length > 0;
  $("p-table").hidden = rows.length === 0;
  if (rows.length) {
    $("p-table").replaceChildren(
      el("thead", {}, el("tr", {}, ...["Song", "Times", "Time", "Last", "Best", "Takes", ""].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((r) => el("tr", {},
        el("td", {}, r.song.title, r.song.set ? el("span", { class: "dim" }, ` · ${r.song.set}`) : null),
        el("td", { class: "num" }, `${r.sessions}×`),
        el("td", { class: "num" }, fmtMinutes(r.minutes * 60)),
        el("td", {}, fmtAgo(r.last)),
        el("td", { class: "num" }, pct(r.best)),
        el("td", { class: "num", title: "Recordings of your playing, kept with the song" }, r.takes ? String(r.takes) : "–"),
        el("td", { class: "row-actions" },
          el("a", { class: "button", href: `/app/practice.html?song=${encodeURIComponent(r.song.id)}`, title: "Choose this song above" }, "Practise"),
          el("a", { class: "button", href: `/app/library.html?open=${encodeURIComponent(r.song.id)}&tab=history`, title: "Charts and takes" }, "History"))))));
  }
}

if (typeof document !== "undefined" && document.getElementById("p-song")) start();
