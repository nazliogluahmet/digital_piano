// pianoviz app: your practice per day as small bars (the Home and Practice pages), and the link that
// opens a song's player ready to practise. The pure helpers are exported for the node tests.

const SVG = "http://www.w3.org/2000/svg";
const DAY_LETTERS = ["S", "M", "T", "W", "T", "F", "S"];
const MIN_SCALE = 10; // minutes: the bars never fill the chart for a short session

/** Where each day's bar goes. `days` = [{date: "2026-10-24", minutes, sessions}], oldest first. */
export function barLayout(days, { width = 320, height = 96, gap = 4, top = 6, bottom = 16 } = {}) {
  const max = Math.max(MIN_SCALE, ...days.map((d) => d.minutes));
  const w = (width - gap * (days.length - 1)) / days.length;
  const h = height - top - bottom;
  return {
    width, height, max, base: height - bottom,
    bars: days.map((day, i) => {
      const bar = day.minutes > 0 ? Math.max(3, (day.minutes / max) * h) : 0;
      return { x: i * (w + gap), width: w, height: bar, y: height - bottom - bar, day };
    }),
  };
}

/** "Mon 20 Oct" for a date written as 2026-10-20 (no time zone: it is already the local date). */
export function dayName(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}

export function dayLetter(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return DAY_LETTERS[new Date(y, m - 1, d).getDay()];
}

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

/** The chart as an SVG element. */
export function activityChart(days, options = {}) {
  const layout = barLayout(days, options);
  const chart = svg("svg", { viewBox: `0 0 ${layout.width} ${layout.height}`, class: "activity-chart", role: "img",
    "aria-label": `Minutes practised per day, last ${days.length} days` });
  chart.append(svg("line", { x1: 0, x2: layout.width, y1: layout.base + 0.5, y2: layout.base + 0.5, stroke: "#262a38", "stroke-width": 1 }));
  const every = days.length > 10 ? 2 : 1; // letters under every other bar when there are many
  layout.bars.forEach((b, i) => {
    const tip = `${dayName(b.day.date)}: ${b.day.minutes ? `${b.day.minutes} min` : "no practice"}${b.day.sessions ? ` (${b.day.sessions} session${b.day.sessions === 1 ? "" : "s"})` : ""}`;
    chart.append(svg("rect", { x: b.x, y: b.y, width: b.width, height: b.height, rx: 2, fill: "#56c4f8" }, svg("title", {}, tip)));
    if (!b.height) chart.append(svg("rect", { x: b.x, y: layout.base - 2, width: b.width, height: 2, rx: 1, fill: "#262a38" }, svg("title", {}, tip)));
    if (i % every === (days.length - 1) % every) {
      chart.append(svg("text", { x: b.x + b.width / 2, y: layout.height - 3, "text-anchor": "middle", fill: "#868ca0", "font-size": 10 }, dayLetter(b.day.date)));
    }
  });
  return chart;
}

/** A song's player, opened to practise: ?practice=R|L|both, ?speed=0.75, ?hear=1 (all handled by the player). */
export function practiceUrl(player, { hand = "R", speed = 1, hearFirst = false } = {}) {
  const query = new URLSearchParams({ app: "1", practice: hand });
  if (speed !== 1) query.set("speed", String(speed));
  if (hearFirst) query.set("hear", "1");
  return `${player}?${query}`;
}
