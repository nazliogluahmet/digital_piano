// pianoviz app: the Listen page. Choose what to hear (everything, favourites, a recording, a setlist) and the music
// bar in the app's shell plays it song after song. The page only chooses; the playing is the shell's (listener.js).

import { inShell } from "./nav.js";
import { clock, describeSongs, groupBySet, listenable, needsRestart } from "./queue.js";
import { el } from "./figures.js";

/**
 * What can be played, in the order shown: everything, favourites, each recording (then songs from no recording)
 * and each setlist, as [{kind, name, songs}] with only the songs that have audio. Empty ones are left out.
 */
export function listenSources(songs, setlists = []) {
  const ready = listenable(songs);
  const byId = new Map(ready.map((s) => [s.id, s]));
  const out = [{ kind: "all", name: "All your songs", songs: ready },
    { kind: "favourites", name: "Favourites", songs: ready.filter((s) => s.favourite) }];
  for (const g of groupBySet(ready)) out.push({ kind: g.name ? "set" : "single", name: g.name ?? "Songs on their own", songs: g.songs });
  for (const l of setlists) out.push({ kind: "setlist", name: l.name, songs: (l.songs || []).map((id) => byId.get(id)).filter(Boolean) });
  return out.filter((s) => s.songs.length);
}

function start() {
  const $ = (id) => document.getElementById(id);
  const player = window.parent.pianoviz.player;

  const card = (source) => {
    const play = (shuffle, startId = null) => player.play(source.songs, startId, { shuffle });
    return el("div", { class: "card source", "data-kind": source.kind },
      el("h2", {}, { all: "Everything", favourites: "Favourites", set: "A recording", single: "No recording", setlist: "Setlist" }[source.kind]),
      el("div", { class: "big small", title: source.name }, source.name),
      el("span", { class: "dim" }, describeSongs(source.songs)),
      el("div", { class: "row" },
        el("button", { class: "primary play-all", onclick: () => play(false) }, "▶ Play in order"),
        el("button", { class: "shuffle-all", onclick: () => play(true) }, "⇄ Shuffle")),
      source.songs.length > 1 ? el("details", {}, el("summary", { class: "dim" }, "Start from a song…"),
        el("div", { class: "song-list" }, ...source.songs.map((s) => el("div", { class: "song-item" },
          el("button", { class: "link-button", title: `Play from here: ${s.title}`, onclick: () => play(player.queue.shuffle, s.id) }, `▶ ${s.title}`),
          el("span", { class: "song-meta dim" }, clock(s.duration))))))
        : null);
  };

  const nowPlaying = () => {
    const s = player.state;
    const box = $("listen-now");
    box.hidden = !s.song;
    if (!s.song) return;
    box.replaceChildren(el("h2", {}, s.playing ? "Playing now" : "Paused"), el("div", { class: "big small" }, s.song.title),
      el("span", { class: "dim" }, `Song ${s.index + 1} of ${s.items.length} in the queue${s.shuffle ? " · shuffled" : ""}`));
  };
  window.addEventListener("pagehide", player.on(nowPlaying)); // this page goes; the music bar stays
  nowPlaying();

  Promise.all([fetch("/api/songs").then((r) => r.json()), fetch("/api/setlists").then((r) => r.json())]).then(([{ songs }, { setlists }]) => {
    const sources = listenSources(songs, setlists);
    const group = (kinds) => sources.filter((s) => kinds.includes(s.kind));
    $("listen-all").replaceChildren(...group(["all", "favourites"]).map(card));
    $("listen-sets").replaceChildren(...group(["set", "single"]).map(card));
    $("h-sets").hidden = !group(["set", "single"]).length;
    $("listen-setlists").replaceChildren(...group(["setlist"]).map(card));
    $("h-setlists").hidden = !group(["setlist"]).length;
    const all = sources[0];
    $("listen-summary").textContent = all ? describeSongs(all.songs) : "";
    $("listen-restart").hidden = !(needsRestart(songs) && all); // (nothing to play at all: the message in the card says it)
    if (!all) {
      $("listen-all").replaceChildren(needsRestart(songs)
        ? el("p", { class: "restart-note" }, "pianoviz needs to be closed and opened again before it can play music: "
          + "this window started before listening was added to the app. Your songs and audio files are fine.")
        : el("p", { class: "dim" }, "No song has audio yet. Process a recording in Create and it shows up here."));
      return;
    }
    const without = songs.length - all.songs.length;
    $("listen-missing").hidden = !without;
    $("listen-missing").textContent = `${without} song${without === 1 ? " has" : "s have"} no audio file and can't be played here.`;
  });
}

if (typeof document !== "undefined" && document.getElementById("listen-page")) {
  if (inShell()) start();
  // the music lives in the app's shell: opened on its own, this page goes there
  else location.replace(`/app/shell.html?go=${encodeURIComponent(location.pathname + location.search + location.hash)}`);
}
