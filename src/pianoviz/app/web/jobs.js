// pianoviz app: adding recordings and following their processing (the Create page).
// The pure helpers are exported for the node tests; setupJobs wires the page.
import { finishedCount } from "./nav.js";

// seconds of work per second of audio (same as COST in jobs.py), for the estimate before starting
const COST = { transcribe: 0.6, readVideo: 0.07, analyze: 0.06, player: 0.005, video: 0.35 };
const STAGE_NAMES = {
  transcribe: "listening for notes",
  "read-video": "reading the falling bars",
  analyze: "finding beats and chords",
  player: "writing the player",
  video: "making the video",
};
const CLOCK = /(?<![\d:])(?:\d{1,2}:)?\d{1,2}:\d{2}(?![\d:])/;

/** Songs in a song list: lines with a start time (like parse_timeline in split.py). */
export function countSongs(text) {
  return text.split(/\r?\n/).filter((line) => CLOCK.test(line)).length;
}

/** The song list to show after choosing `file`: one you typed or pasted stays (`typed`), else the file's saved one. */
export function timelineFor(current, typed, file) {
  return typed && current.trim() ? current : file?.timeline || "";
}

const LONG_RECORDING = 20 * 60; // s: a recording this long with no song list is most likely a compilation

/** Whether starting `file` with this song list would turn a long recording into a single song (worth asking first). */
export function oneLongSong(file, text, notesFromVideo = false) {
  return Boolean(file) && !text.trim() && !notesFromVideo && file.duration > LONG_RECORDING;
}

export function estimateSeconds(duration, { video = false, notesFromVideo = false } = {}) {
  const perSecond = COST.transcribe + COST.analyze + COST.player + (video ? COST.video : 0) + (notesFromVideo ? COST.readVideo : 0);
  return duration * perSecond;
}

export function fmtSpan(seconds) {
  const m = Math.max(1, Math.round(seconds / 60));
  if (m < 60) return `${m} min`;
  return `${Math.floor(m / 60)} h${m % 60 ? ` ${String(m % 60).padStart(2, "0")} min` : ""}`;
}

/** 5414 -> "1:30:14", 125 -> "2:05" */
export function fmtClock(seconds) {
  const s = Math.max(0, Math.round(seconds));
  const ss = String(s % 60).padStart(2, "0");
  const m = Math.floor((s % 3600) / 60);
  return s >= 3600 ? `${Math.floor(s / 3600)}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

export function fmtLeft(seconds) {
  if (seconds == null) return "";
  return seconds < 60 ? "less than a minute left" : `about ${fmtSpan(seconds)} left`;
}

/** One line on what a job is doing, for people. */
export function jobLine(job) {
  const p = job.progress || {};
  if (job.status === "queued") return p.done ? `Waiting to continue (${p.done} of ${p.songs} songs done)` : "Waiting";
  if (job.status === "cancelled") return "Cancelled";
  if (job.status === "failed") return job.message || "Stopped with an error";
  if (job.status === "done") {
    const took = job.started != null && job.finished != null ? ` in ${fmtSpan(job.finished - job.started)}` : "";
    return `Done: ${p.songs || 1} song${p.songs === 1 ? "" : "s"}${took}`;
  }
  const parts = [];
  if (p.songs > 1 && p.song) parts.push(`Song ${p.song} of ${p.songs}${p.title ? ` · ${p.title}` : ""}`);
  if (p.stage) parts.push(`${STAGE_NAMES[p.stage] || p.stage} ${Math.round((p.fraction || 0) * 100)}%`);
  if (p.eta != null) parts.push(fmtLeft(p.eta));
  return parts.join(" · ") || "Starting…";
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

async function api(path, body, method = "POST") {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-Pianoviz": "1" },
    body: JSON.stringify(body ?? {}),
  });
  const data = res.headers.get("Content-Type")?.startsWith("application/json") ? await res.json() : {};
  if (!res.ok) throw new Error(data.error || `${method} ${path}: ${res.status}`);
  return data;
}

function fmtSize(bytes) {
  return bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(bytes / 1e6))} MB`;
}

/** `onSongsDone()` is called whenever more songs are finished, to refresh the library. */
export function setupJobs({ onSongsDone }) {
  const $ = (id) => document.getElementById(id);
  const ui = { files: [], chosen: null, jobs: [], openLogs: new Set(), doneCount: null, timer: null,
    typed: false, keptOver: false, warned: false };

  function chosenFile() {
    return ui.files.find((f) => f.path === ui.chosen) || null;
  }

  function renderFiles() {
    $("file-list").replaceChildren(...ui.files.map((f) => {
      const row = el("div", {
        class: `file${f.path === ui.chosen ? " on" : ""}`, role: "radio", tabindex: "0",
        "aria-checked": String(f.path === ui.chosen), title: f.path,
        onclick: () => choose(f.path),
        onkeydown: (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), choose(f.path)),
      },
      el("span", { class: "name" }, f.path),
      f.duration ? el("span", { class: "dim" }, fmtClock(f.duration)) : null,
      el("span", { class: "dim" }, fmtSize(f.size)),
      f.timeline ? el("span", { class: "badge" }, `song list: ${countSongs(f.timeline)}`) : null,
      f.processed ? el("span", { class: "badge done" }, "processed") : null);
      return row;
    }));
    if (!ui.files.length) {
      $("file-list").append(el("div", { class: "file dim" }, "No recordings yet: put audio or video files in the songs folder, then Refresh."));
    }
  }

  function choose(path) {
    ui.chosen = path;
    ui.warned = false;
    const f = chosenFile();
    const box = $("timeline");
    const text = timelineFor(box.value, ui.typed, f); // a list you pasted is not replaced by choosing a recording
    ui.keptOver = Boolean(f?.timeline) && text !== f.timeline;
    if (text !== box.value) {
      box.value = text;
      ui.typed = false;
    }
    $("opt-falling").checked = false;
    renderFiles();
    updateForm();
  }

  function updateForm() {
    const f = chosenFile();
    const songs = countSongs($("timeline").value);
    const hasList = $("timeline").value.trim().length > 0;
    $("timeline-info").textContent = (!hasList ? "No song list: the whole recording becomes one song."
      : songs ? `${songs} song${songs === 1 ? "" : "s"} found.` : "No start times found yet (e.g. “1. Daddy 00:00”).")
      + (ui.keptOver ? " Your list is kept; this recording has another saved one (clear the box to use it)." : "");
    $("opt-look").disabled = !$("opt-video").checked;
    $("opt-falling").disabled = !f?.video || hasList;
    if ($("opt-falling").disabled) $("opt-falling").checked = false;
    $("start-job").disabled = !f || (hasList && !songs);
    const est = f?.duration ? estimateSeconds(f.duration, { video: $("opt-video").checked, notesFromVideo: $("opt-falling").checked }) : null;
    $("estimate").textContent = f ? (est ? `Takes about ${fmtSpan(est)} on this laptop.` : "") : "Choose a recording first.";
  }

  async function loadFiles() {
    ui.files = (await fetch("/api/files").then((r) => r.json())).files;
    if (ui.chosen && !chosenFile()) ui.chosen = null;
    renderFiles();
    updateForm();
  }

  function renderJobs() {
    const visible = ui.jobs.slice(0, 6);
    $("jobs").hidden = !visible.length;
    if ($("no-jobs")) $("no-jobs").hidden = visible.length > 0;
    $("jobs").replaceChildren(...visible.map((job) => {
      const active = job.status === "queued" || job.status === "running";
      const overall = job.status === "done" ? 1 : job.progress?.overall || 0;
      const actions = el("span", { class: "job-actions" },
        el("button", {
          onclick: async () => {
            ui.openLogs.has(job.id) ? ui.openLogs.delete(job.id) : ui.openLogs.add(job.id);
            await refreshJobs();
          },
        }, ui.openLogs.has(job.id) ? "Hide details" : "Details"),
        active
          ? el("button", { class: "danger", onclick: async () => { await api(`/api/jobs/${job.id}/cancel`); await refreshJobs(); } }, "Cancel")
          : el("button", { title: "Remove from this list (the songs stay)", onclick: async () => { await api(`/api/jobs/${job.id}`, {}, "DELETE"); await refreshJobs(); } }, "✕"));
      const card = el("div", { class: `job ${job.status}` },
        el("div", { class: "job-name", title: job.file }, job.name, el("span", { class: "badge" }, job.status)),
        actions,
        el("div", { class: "job-line" }, jobLine(job)),
        el("div", { class: "bar", role: "progressbar", "aria-valuenow": String(Math.round(overall * 100)), "aria-valuemin": "0", "aria-valuemax": "100" },
          el("div", { style: `width: ${(overall * 100).toFixed(1)}%` })));
      if (ui.openLogs.has(job.id)) card.append(el("pre", { "data-log": job.id }, "…"));
      return card;
    }));
    for (const pre of document.querySelectorAll("#jobs pre[data-log]")) {
      fetch(`/api/jobs/${pre.dataset.log}/log`).then((r) => r.text()).then((t) => {
        pre.textContent = t || "(nothing yet)";
        pre.scrollTop = pre.scrollHeight;
      });
    }
  }

  async function refreshJobs() {
    ui.jobs = (await fetch("/api/jobs").then((r) => r.json())).jobs;
    renderJobs();
    const done = finishedCount(ui.jobs);
    if (ui.doneCount !== null && done !== ui.doneCount) onSongsDone();
    ui.doneCount = done;
    const active = ui.jobs.some((j) => j.status === "queued" || j.status === "running");
    clearTimeout(ui.timer);
    ui.timer = setTimeout(refreshJobs, active ? 1500 : 10000);
  }

  $("refresh-files").addEventListener("click", loadFiles);
  $("open-songs").addEventListener("click", () => api("/api/open-folder", { folder: "songs" }));
  $("timeline").addEventListener("input", () => {
    ui.typed = true;
    ui.keptOver = ui.warned = false;
    updateForm();
  });
  $("opt-video").addEventListener("change", updateForm);
  $("opt-falling").addEventListener("change", updateForm);
  $("start-job").addEventListener("click", async () => {
    const f = chosenFile();
    if (!f) return;
    if (oneLongSong(f, $("timeline").value, $("opt-falling").checked) && !ui.warned) {
      ui.warned = true; // the second click goes on
      $("add-error").textContent = `This recording is ${fmtClock(f.duration)} long and has no song list, so it becomes one song. `
        + "Paste its song list above, or click Start again to go on as one song.";
      $("add-error").hidden = false;
      return;
    }
    $("add-error").hidden = true;
    try {
      await api("/api/jobs", {
        file: f.path, timeline: $("timeline").value, video: $("opt-video").checked,
        notes_from_video: $("opt-falling").checked,
        effects: $("opt-video").checked && $("opt-look").value !== "plain" ? $("opt-look").value : "",
      });
      ui.chosen = null; // ready for the next one
      $("timeline").value = "";
      ui.typed = ui.keptOver = ui.warned = false;
      renderFiles();
      updateForm();
      await refreshJobs();
      $("jobs").scrollIntoView({ block: "nearest" });
    } catch (err) {
      $("add-error").textContent = err.message;
      $("add-error").hidden = false;
    }
  });
  try { // your usual choices from Settings
    const look = localStorage.getItem("pianoviz.videoLook");
    if (look && [...$("opt-look").options].some((o) => o.value === look)) $("opt-look").value = look;
    $("opt-video").checked = localStorage.getItem("pianoviz.makeVideos") === "on";
  } catch {}
  loadFiles();
  refreshJobs();
  return { refresh: refreshJobs };
}
