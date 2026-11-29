// pianoviz app: pictures for the Learn and Book pages: keyboards with marked keys, and small staffs drawn by
// the sheet music's notation library. The pure helpers are exported for the node tests.

import { staffXml } from "./staff.js";

const BLACK = new Set([1, 3, 6, 8, 10]);
export const isBlack = (p) => BLACK.has(p % 12);
const SVG = "http://www.w3.org/2000/svg";
const WHITE_W = 26;
const WHITE_H = 104;
const BLACK_W = 16;
const BLACK_H = 64;

/** White and black keys between two pitches (widened to start and end on white keys), with x positions. */
export function keyboardGeometry(from, to) {
  const lo = isBlack(from) ? from - 1 : from;
  const hi = isBlack(to) ? to + 1 : to;
  const whites = [];
  const blacks = [];
  for (let p = lo; p <= hi; p++) {
    if (isBlack(p)) blacks.push({ pitch: p, x: whites.length * WHITE_W - BLACK_W / 2 });
    else whites.push({ pitch: p, x: whites.length * WHITE_W });
  }
  return { whites, blacks, width: whites.length * WHITE_W, height: WHITE_H };
}

/** Labels too long for a key go in a caption under the picture, left to right. */
export function longLabels(figure) {
  return Object.entries(figure.marks).sort((a, b) => a[0] - b[0]).map(([, label]) => label)
    .filter((label) => label.length > 3).join(" · ");
}

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

function svgEl(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

/** A keyboard picture: marked keys in the accent colour with labels, held keys in green. */
export function keyboardSvg(from, to, { marks = {}, held = new Set() } = {}) {
  const g = keyboardGeometry(from, to);
  const fill = (p, base) => (held.has(p) ? "#4ade80" : marks[p] !== undefined ? "#56c4f8" : base);
  const svg = svgEl("svg", { viewBox: `0 0 ${g.width + 1} ${g.height + 1}`, class: "keys-svg", role: "img",
    "aria-label": Object.keys(marks).length ? `Keys: ${Object.values(marks).join(", ")}` : "Keyboard" });
  for (const w of g.whites) {
    svg.append(svgEl("rect", { x: w.x + 0.5, y: 0.5, width: WHITE_W - 1, height: WHITE_H, rx: 3, fill: fill(w.pitch, "#f0f0ec"), stroke: "#46464c" }));
  }
  for (const b of g.blacks) {
    svg.append(svgEl("rect", { x: b.x, y: 0.5, width: BLACK_W, height: BLACK_H, rx: 2, fill: fill(b.pitch, "#16161a"), stroke: "#46464c" }));
  }
  for (const [p, label] of Object.entries(marks)) {
    const key = [...g.whites, ...g.blacks].find((k) => k.pitch === Number(p));
    if (!key || !label) continue;
    const black = isBlack(Number(p));
    const x = key.x + (black ? BLACK_W : WHITE_W) / 2;
    const short = label.length <= 3;
    svg.append(svgEl("text", { x, y: black ? BLACK_H - 8 : WHITE_H - 10, "text-anchor": "middle",
      "font-size": short ? 12 : 9, fill: black ? "#ffffff" : "#10121a", "font-weight": 600 }, short ? label : ""));
  }
  return svg;
}

let notation = null; // the notation library, loaded the first time a staff picture is needed

function loadNotation() {
  notation ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/app/vendor/opensheetmusicdisplay-2.2.0.min.js";
    script.onload = resolve;
    script.onerror = reject;
    document.head.append(script);
  });
  return notation;
}

/** A small staff picture (see staff.js), drawn once the notation library is there. */
export function staffFigure(spec, small = false) {
  const box = el("div", { class: `staff-figure${small ? " small" : ""}`, role: "img", "aria-label": "Notes on a staff" });
  loadNotation().then(async () => {
    const osmd = new opensheetmusicdisplay.OpenSheetMusicDisplay(box, {
      autoResize: false, backend: "svg", drawTitle: false, drawPartNames: false, drawMeasureNumbers: false,
      drawTimeSignatures: Boolean(spec.time), drawMetronomeMarks: false, autoBeam: true, // a time signature only when given
    });
    await osmd.load(staffXml(spec));
    osmd.zoom = small ? 0.7 : 0.85;
    osmd.render();
  }).catch(() => box.replaceChildren(el("span", { class: "dim" }, "(the staff picture couldn't be drawn)")));
  return box;
}
