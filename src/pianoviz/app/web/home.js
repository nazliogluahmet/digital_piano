// pianoviz app: Home. What to do next: carry on practising, the week so far, what is processing, the next
// lesson, your newest songs. The pure helpers are exported for the node tests; the page wiring runs in a browser.
import { activityChart, practiceUrl } from "./activity.js";
import { HAND_NAMES, fmtAgo, fmtMinutes, pct } from "./history.js";
import { LESSONS } from "./lessons.js";
import { jobSummary } from "./nav.js";

const EAR_NAMES = { intervals: "Intervals", chords: "Chords" };

export function greeting(hour) {
  return hour < 5 ? "Late night" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

/** The first lesson with exercises left, and how many lessons are finished. `progress` is {lesson: [done exercise numbers]}. */
export function nextLesson(progress, lessons = LESSONS) {
  const done = (l) => (progress[l.id] || []).filter((i) => i < l.exercises.length).length;
  const next = lessons.find((l) => done(l) < l.exercises.length);
  return {
    finished: lessons.filter((l) => done(l) >= l.exercises.length).length, total: lessons.length,
    next: next ? { id: next.id, title: next.title, number: lessons.indexOf(next) + 1, done: done(next), of: next.exercises.length } : null,
  };
}

/** The newest songs that can be played. */
export function recentSongs(songs, count = 6) {
  return songs.filter((s) => s.player).sort((a, b) => b.modified - a.modified).slice(0, count);
}

/** The song you practised last that is still in the library: {song, hand, last}, or null. */
export function continueSong(recent, songs) {
  const byId = new Map(songs.filter((s) => s.player).map((s) => [s.id, s]));
  for (const r of recent || []) if (byId.has(r.song)) return { song: byId.get(r.song), hand: r.hand, last: r.last };
  return null;
}

/** One line per ear-training kind you have tried. */
export function earLines(stats) {
  return Object.entries(EAR_NAMES).filter(([k]) => stats?.[k]?.asked).map(([k, name]) => {
    const s = stats[k];
    return `${name}: level ${s.level + 1}, ${pct(s.right / s.asked)} right of ${s.asked}`;
  });
}

export function libraryTotals(songs) {
  const seconds = songs.reduce((t, s) => t + (s.duration || 0), 0);
  return { count: songs.length, hours: Math.floor(seconds / 3600), minutes: Math.round((seconds % 3600) / 60) };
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

const link = (href, text, cls = "button") => el("a", { class: cls, href }, text);
const getJson = (url) => fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);

function card(title, ...body) {
  return el("section", { class: "card" }, el("h2", {}, title), ...body);
}

function songRow(song) {
  const meta = [song.set, song.key].filter(Boolean).join(" · ");
  return el("div", { class: "song-item" },
    el("a", { class: "song-name", href: `${song.player}?app=1`, title: "Play" }, song.title),
    el("span", { class: "dim song-meta" }, meta),
    link(`${song.player}?app=1`, "Play"));
}

function start() {
  const $ = (id) => document.getElementById(id);
  $("greeting").textContent = greeting(new Date().getHours());
  const processing = el("div", {});

  function processingCard(jobs) {
    const busy = jobs ? jobSummary(jobs) : null;
    processing.replaceChildren(card("Processing",
      busy ? el("div", { class: "big small" }, busy.name) : el("div", { class: "dim" }, "Nothing is processing."),
      busy ? el("div", { class: "dim" }, `${busy.text}${busy.waiting ? ` · ${busy.waiting} waiting` : ""}`) : null,
      busy ? el("div", { class: "bar" }, el("div", { style: `width: ${Math.round(busy.fraction * 100)}%` })) : null,
      el("div", { class: "row" }, link("/app/create.html", busy ? "See details" : "+ Add a recording", busy ? "button" : "button primary"))));
  }

  async function load() {
    const [library, jobs, lessons, ear, activity] = await Promise.all([
      getJson("/api/songs"), getJson("/api/jobs"), getJson("/api/lessons"), getJson("/api/ear"), getJson("/api/activity")]);
    const songs = library?.songs || [];
    const totals = libraryTotals(songs);
    $("summary").textContent = totals.count
      ? `${totals.count} songs · ${totals.hours ? `${totals.hours} h ` : ""}${totals.minutes} min of music` : "";

    const cards = [];
    const last = continueSong(activity?.recent, songs);
    cards.push(last
      ? card("Continue practising",
        el("div", { class: "big small" }, last.song.title),
        el("div", { class: "dim" }, `${HAND_NAMES[last.hand] || "Both hands"} · ${fmtAgo(last.last)}`),
        el("div", { class: "row" },
          link(practiceUrl(last.song.player, { hand: last.hand }), "Practise again", "button primary"),
          link(`${last.song.player}?app=1`, "Just play")))
      : card("Start practising",
        el("div", { class: "dim" }, "Pick a song and a hand: the player waits for each note you play on your piano."),
        el("div", { class: "row" }, link("/app/practice.html", "Choose a song", "button primary"))));

    const week = activity?.week || { minutes: 0, sessions: 0 };
    cards.push(card("This week",
      el("div", { class: "big" }, week.minutes ? fmtMinutes(week.minutes * 60) : "0 min"),
      el("div", { class: "dim" }, `${week.sessions} session${week.sessions === 1 ? "" : "s"}${activity?.streak ? ` · ${activity.streak} day${activity.streak === 1 ? "" : "s"} in a row` : ""}`),
      activity?.days ? activityChart(activity.days.slice(-7)) : null));

    cards.push(processing);
    processingCard(jobs?.jobs);

    const { next, finished, total } = nextLesson(lessons?.progress || {});
    cards.push(next
      ? card("Learn next",
        el("div", { class: "big small" }, `${next.number}. ${next.title}`),
        el("div", { class: "dim" }, `${next.done} of ${next.of} exercises done · ${finished} of ${total} lessons finished`),
        el("div", { class: "row" }, link(`/app/learn.html#${next.id}`, next.done ? "Continue the lesson" : "Start the lesson", "button primary")))
      : card("Learn", el("div", { class: "big small" }, "All lessons finished"), el("div", { class: "dim" }, `${total} of ${total}`),
        el("div", { class: "row" }, link("/app/learn.html", "Open Learn"))));

    const lines = earLines(ear?.stats);
    cards.push(card("Ear and rhythm",
      ...(lines.length ? lines.map((t) => el("div", {}, t)) : [el("div", { class: "dim" }, "Hear an interval or a chord and name it, or keep time with the metronome.")]),
      el("div", { class: "row" }, link("/app/learn.html#ear", "Ear training", "button primary"), link("/app/learn.html#metronome", "Metronome"))));

    $("cards").replaceChildren(...cards);

    const recent = recentSongs(songs);
    $("recent-songs").replaceChildren(...(recent.length ? recent.map(songRow)
      : [el("p", { class: "dim" }, "No songs yet: add a recording in Create.")]));
    const favourites = songs.filter((s) => s.favourite && s.player).slice(0, 6);
    $("favourite-songs").replaceChildren(...(favourites.length ? favourites.map(songRow)
      : [el("p", { class: "dim" }, "Click ★ next to a song in Songs and it appears here.")]));
  }

  window.addEventListener("pianoviz-jobs", (e) => processingCard(e.detail));
  load();
}

if (typeof document !== "undefined" && document.getElementById("cards")) start();
