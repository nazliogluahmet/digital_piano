// pianoviz app: a song's chords in Roman numerals (the Chords tab of a song's details).

import { loopChords, parseKey } from "./numerals.js";

// well-known loops, by their numerals (as roman.py names them: starting on I or i)
export const KNOWN_LOOPS = {
  "I V vi IV": "the four-chord pop progression",
  "I vi IV V": "the '50s progression",
  "I vi V IV": "a softer turn of the pop progression",
  "I IV V IV": "the rock-and-roll turnaround",
  "i VI III VII": "a favourite minor-key loop",
  "i VII VI VII": "a minor-key rock loop",
};

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

function clock(t) {
  const s = Math.floor(t);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function chordsView(theory) {
  const key = parseKey(theory.key);
  if (!key) return el("p", { class: "dim" }, "No key was found for this song, so there are no numerals.");
  const tonic = key.mode === "minor" ? "i" : "I";
  const home = loopChords([tonic], key)[0];
  const box = el("div", { class: "theory" },
    el("p", {}, `In ${theory.key.replace("b ", "♭ ").replace("# ", "♯ ")}, `, el("strong", {}, home),
      ` is home (${tonic}). Numerals count up the scale from it; capitals are major chords, small letters minor. `,
      el("a", { href: "/app/book.html#harmony" }, "What do the numbers mean?")));

  if (theory.share.length) {
    box.append(el("h4", {}, "Chords it uses most"), el("div", { class: "chips" },
      ...theory.share.filter((s) => s.share >= 0.01).slice(0, 8).map((s) => el("span", { class: "chip" },
        el("strong", {}, s.numeral), ` ${loopChords([s.numeral], key)[0]} `, el("span", { class: "dim" }, `${Math.round(s.share * 100)}%`)))));
  }

  box.append(el("h4", {}, "Loops it repeats"));
  if (theory.loops.length) {
    box.append(el("ul", { class: "loops" }, ...theory.loops.slice(0, 4).map((l) => {
      const known = KNOWN_LOOPS[l.loop.join(" ")];
      return el("li", {}, el("strong", {}, l.loop.join(" – ")), ` = ${loopChords(l.loop, key).join(" – ")}`,
        el("span", { class: "dim" }, ` · played ${l.times} times in a row${known ? ` · ${known}` : ""}`));
    })));
  } else {
    box.append(el("p", { class: "dim" }, "No four-chord loop comes round twice in a row in this song."));
  }

  box.append(el("h4", {}, "Chord by chord"), el("div", { class: "chord-list" },
    ...theory.chords.map((c) => el("span", { class: "chord-cell", title: clock(c.start) },
      el("span", { class: "dim" }, clock(c.start)), el("strong", {}, c.label), el("span", {}, c.numeral)))));
  return box;
}
