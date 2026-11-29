// pianoviz app: a song's practice history: accuracy per session as a chart, and the sessions as a table.
// The pure helpers are exported for the node tests.

// the player's hand hues, one step darker so they sit in the dark-surface lightness band
// (checked with the dataviz palette validator against the panel colour #161925: all checks pass)
export const HAND_COLOURS = { R: "#309ad6", L: "#cf8020", both: "#9678ff" };
export const HAND_NAMES = { R: "Right hand", L: "Left hand", both: "Both hands" };
export const MIN_NOTES_TO_DRAW = 5; // shorter sessions say little about accuracy: listed, not drawn
const PANEL = "#161925";
const GRID = "#262a38";
const DIM = "#868ca0";
const SVG = "http://www.w3.org/2000/svg";

export function pct(x) {
  return x == null ? "–" : `${Math.round(x * 100)}%`;
}

/** "today", "yesterday", "3 days ago", "2 weeks ago", else the date. */
export function fmtAgo(ts, now = Date.now() / 1000) {
  const days = Math.floor(now / 86400) - Math.floor(ts / 86400);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 14) return `${days} days ago`;
  if (days < 60) return `${Math.floor(days / 7)} weeks ago`;
  return new Date(ts * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function fmtMinutes(seconds) {
  const m = Math.round(seconds / 60);
  return m < 1 ? "<1 min" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

/** The library's one-line summary of a song's practice ("" if never practised). */
export function summaryText(p, now) {
  if (!p) return "";
  const parts = [`Practised ${p.sessions}×`, fmtMinutes(p.minutes * 60), `last ${fmtAgo(p.last, now)}`];
  if (p.best != null) parts.push(`best ${pct(p.best)} right`);
  return parts.join(" · ");
}

/**
 * Where each session goes in the chart: x by session order (evenly spaced: practice happens in
 * bursts, real dates would bunch up), y by accuracy (0 at the bottom). Sessions with fewer than
 * MIN_NOTES_TO_DRAW notes played (a quick try, only skipped steps) aren't plotted.
 */
export function chartLayout(sessions, { width = 640, height = 170, left = 40, right = 12, top = 12, bottom = 26 } = {}) {
  const w = width - left - right;
  const h = height - top - bottom;
  const n = sessions.length;
  const points = [];
  sessions.forEach((s, i) => {
    if (s.accuracy == null || s.played < MIN_NOTES_TO_DRAW) return;
    const x = left + (n === 1 ? w / 2 : (i * w) / (n - 1));
    points.push({ x, y: top + (1 - s.accuracy) * h, session: s, index: i });
  });
  const hands = ["R", "L", "both"].filter((hand) => points.some((p) => p.session.hand === hand));
  const series = Object.fromEntries(hands.map((hand) => [hand, points.filter((p) => p.session.hand === hand)]));
  const grid = [0, 0.5, 1].map((v) => ({ value: v, y: top + (1 - v) * h }));
  return { width, height, left, right, top, bottom, points, series, hands, grid };
}

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

function html(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c != null));
  return node;
}

function sessionDate(s) {
  return new Date(s.started * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function swatch(hand) {
  return html("span", { class: "swatch", style: `background: ${HAND_COLOURS[hand]}` });
}

/** "40 ms late", "on the beat" */
export function fmtTiming(offset) {
  if (offset == null) return "–";
  const ms = Math.round(Math.abs(offset) * 1000);
  return ms < 10 ? "on the beat" : `${ms} ms ${offset < 0 ? "early" : "late"}`;
}

function recordingsTable(recordings) {
  const rows = [...recordings].reverse().map((r) => html("tr", {},
    html("td", {}, sessionDate(r)),
    html("td", { class: "num" }, String(r.notes)),
    html("td", { class: "num" }, r.targets ? `${r.hit} of ${r.targets} (${pct(r.hit / r.targets)})` : "–"),
    html("td", { class: "num" }, r.hit ? String(r.on_time) : "–"),
    html("td", { class: "num" }, r.extra != null ? String(r.extra) : "–"),
    html("td", {}, fmtTiming(r.mean_offset)),
    html("td", { class: "num" }, fmtMinutes(r.seconds)),
    html("td", {}, r.url ? html("a", { href: r.url, download: "" }, ".mid") : "–")));
  return html("div", {},
    html("h4", {}, "Your recordings"),
    html("table", { class: "sessions" },
      html("thead", {}, html("tr", {}, ...["When", "Notes", "Song notes hit", "On time", "Extra", "Timing", "Length", "File"].map((h) => html("th", {}, h)))),
      html("tbody", {}, ...rows)));
}

/** The history panel for one song: its practice sessions and recordings (each oldest first). */
export function historyView(sessions, recordings = []) {
  const box = html("div", { class: "history" });
  if (!sessions.length) {
    box.append(html("p", { class: "dim" }, recordings.length ? "No practice sessions yet."
      : "No practice yet. Turn on Practice or ● Record in the player (inside the app) and it appears here."));
    if (recordings.length) box.append(recordingsTable(recordings));
    return box;
  }
  const total = sessions.reduce((t, s) => t + s.seconds, 0);
  box.append(html("p", { class: "dim" },
    `${sessions.length} session${sessions.length === 1 ? "" : "s"} · ${fmtMinutes(total)} in all · `
    + `accuracy = notes played ÷ (notes played + wrong keys); sessions under ${MIN_NOTES_TO_DRAW} notes are only listed`));

  const layout = chartLayout(sessions);
  if (layout.points.length) {
    if (layout.hands.length > 1) {
      box.append(html("div", { class: "legend" },
        ...layout.hands.map((hand) => html("span", {}, swatch(hand), HAND_NAMES[hand]))));
    }
    const chart = svg("svg", { viewBox: `0 0 ${layout.width} ${layout.height}`, class: "history-chart", role: "img",
      "aria-label": `Accuracy per practice session, ${layout.points.length} sessions; details in the table below` });
    for (const g of layout.grid) {
      chart.append(
        svg("line", { x1: layout.left, x2: layout.width - layout.right, y1: g.y, y2: g.y, stroke: GRID, "stroke-width": 1 }),
        svg("text", { x: layout.left - 8, y: g.y + 4, "text-anchor": "end", fill: DIM, "font-size": 11 }, pct(g.value)));
    }
    const first = sessions[0];
    const last = sessions[sessions.length - 1];
    const baseline = layout.height - 8;
    chart.append(svg("text", { x: layout.left, y: baseline, fill: DIM, "font-size": 11 }, sessionDate(first).split(",")[0]));
    if (sessions.length > 1) {
      chart.append(svg("text", { x: layout.width - layout.right, y: baseline, "text-anchor": "end", fill: DIM, "font-size": 11 },
        sessionDate(last).split(",")[0]));
    }
    const cross = svg("line", { y1: layout.top, y2: layout.height - layout.bottom, stroke: DIM, "stroke-width": 1, visibility: "hidden" });
    chart.append(cross);
    for (const hand of layout.hands) {
      const pts = layout.series[hand];
      if (pts.length > 1) {
        chart.append(svg("polyline", { points: pts.map((p) => `${p.x},${p.y}`).join(" "), fill: "none",
          stroke: HAND_COLOURS[hand], "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
      }
    }
    const dots = layout.points.map((p) => {
      const dot = svg("circle", { cx: p.x, cy: p.y, r: 4, fill: HAND_COLOURS[p.session.hand], stroke: PANEL, "stroke-width": 2 });
      chart.append(dot);
      return dot;
    });
    const tip = html("div", { class: "chart-tip", hidden: "" });
    // hover: a column per session, wider than its dot, shows the crosshair and the details
    const step = layout.points.length > 1 ? (layout.points[1].x - layout.points[0].x) : layout.width;
    layout.points.forEach((p, k) => {
      const hit = svg("rect", { x: p.x - Math.max(step, 16) / 2, y: 0, width: Math.max(step, 16), height: layout.height, fill: "transparent" });
      hit.addEventListener("mouseenter", () => {
        cross.setAttribute("x1", p.x);
        cross.setAttribute("x2", p.x);
        cross.setAttribute("visibility", "visible");
        dots.forEach((d, j) => d.setAttribute("r", j === k ? 6 : 4));
        const s = p.session;
        tip.replaceChildren(
          html("strong", {}, sessionDate(s)),
          html("div", {}, swatch(s.hand), `${HAND_NAMES[s.hand]} · ${s.speed ? `${s.speed}×` : ""}`),
          html("div", {}, `${pct(s.accuracy)} right · ${s.played} of ${s.steps} notes · ${s.wrong} wrong`),
          html("div", { class: "dim" }, fmtMinutes(s.seconds)));
        tip.hidden = false;
        const box2 = chart.getBoundingClientRect();
        const scale = box2.width / layout.width;
        tip.style.left = `${Math.min(p.x * scale + 12, box2.width - 220)}px`;
        tip.style.top = `${Math.max(0, p.y * scale - 20)}px`;
      });
      hit.addEventListener("mouseleave", () => {
        cross.setAttribute("visibility", "hidden");
        dots[k].setAttribute("r", 4);
        tip.hidden = true;
      });
      chart.append(hit);
    });
    box.append(html("div", { class: "chart-wrap" }, chart, tip));
  }

  const rows = [...sessions].reverse().map((s) => html("tr", {},
    html("td", {}, sessionDate(s)),
    html("td", {}, swatch(s.hand), HAND_NAMES[s.hand]),
    html("td", { class: "num" }, s.speed ? `${s.speed}×` : "–"),
    html("td", { class: "num" }, `${s.played} / ${s.steps}`),
    html("td", { class: "num" }, String(s.wrong)),
    html("td", { class: "num" }, pct(s.accuracy)),
    html("td", { class: "num" }, fmtMinutes(s.seconds))));
  box.append(html("table", { class: "sessions" },
    html("thead", {}, html("tr", {}, ...["When", "Hand", "Speed", "Notes played", "Wrong keys", "Accuracy", "Time"].map((h) => html("th", {}, h)))),
    html("tbody", {}, ...rows)));
  if (recordings.length) box.append(recordingsTable(recordings));
  return box;
}
