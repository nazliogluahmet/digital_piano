// pianoviz app: the Create page.
import { setupJobs } from "./jobs.js";

const jobs = setupJobs({ onSongsDone() {} });

// --- a song you already have: take its files, or make a new video of it
const $ = (id) => document.getElementById(id);
const VIDEO_SECONDS_PER_SECOND = 0.355; // the player and the video (see COST in jobs.js)

function songLabel(song) {
  return song.set ? `${song.title} (${song.set})` : song.title;
}

async function start() {
  const { songs } = await fetch("/api/songs").then((r) => r.json());
  const byId = new Map(songs.map((s) => [s.id, s]));
  const sets = new Map();
  for (const s of songs) sets.set(s.set || "Songs", [...(sets.get(s.set || "Songs") || []), s]);
  $("c-song").replaceChildren(...[...sets].map(([name, list]) => {
    const group = document.createElement("optgroup");
    group.label = name;
    group.append(...list.map((s) => new Option(s.title, s.id)));
    return group;
  }));
  try {
    const look = localStorage.getItem("pianoviz.videoLook");
    if (look && [...$("c-look").options].some((o) => o.value === look)) $("c-look").value = look;
  } catch {}

  function update() {
    const song = byId.get($("c-song").value);
    const link = (id, href, title = "") => {
      $(id).hidden = !href;
      if (href) $(id).href = href;
      if (title) $(id).title = title;
    };
    link("c-midi", song?.midi);
    link("c-sheet", song ? `/api/sheet?song=${encodeURIComponent(song.id)}&download=1` : null);
    link("c-watch", song?.video ? `/app/video.html?src=${encodeURIComponent(song.video)}&title=${encodeURIComponent(song.title)}` : null);
    $("c-video").disabled = !song;
    $("c-note").textContent = song ? `Takes about ${Math.max(1, Math.round((song.duration * VIDEO_SECONDS_PER_SECOND) / 60))} min.${song.video ? " Replaces the video it has." : ""}` : "";
  }
  $("c-song").addEventListener("change", update);
  $("c-video").addEventListener("click", async () => {
    const song = byId.get($("c-song").value);
    if (!song) return;
    $("c-error").hidden = true;
    try {
      const res = await fetch("/api/jobs", {
        method: "POST", headers: { "Content-Type": "application/json", "X-Pianoviz": "1" },
        body: JSON.stringify({ song: song.id, effects: $("c-look").value === "plain" ? "" : $("c-look").value }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `${res.status}`);
      await jobs.refresh();
      $("jobs").scrollIntoView({ block: "nearest" });
    } catch (err) {
      $("c-error").textContent = err.message;
      $("c-error").hidden = false;
    }
  });
  update();
}

if (document.getElementById("c-song")) start();
