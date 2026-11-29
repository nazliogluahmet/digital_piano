// pianoviz app: the side navigation every page shares (a full list with labels, or a slim column of icons).
// The pure helpers are exported for the node tests; mountNav builds it in a browser.

const ICONS = {
  home: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
  songs: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  create: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  practice: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  learn: '<path d="M10 6h10M10 12h10M10 18h10"/><path d="m3.5 6 1.5 1.5L7.5 5M3.5 12l1.5 1.5 2.5-2.5M3.5 18l1.5 1.5 2.5-2.5"/>',
  book: '<path d="M2.5 5.5C5 4 8.5 4 12 6c3.5-2 7-2 9.5-.5v13c-2.5-1.5-6-1.5-9.5.5-3.5-2-7-2-9.5-.5z"/><path d="M12 6v13"/>',
  ear: '<path d="M4 12v0M8 8v8M12 4v16M16 8v8M20 11v2"/>',
  live: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 5v14M12 5v14M16 5v14"/>',
  listen: '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><path d="M4 15h3v5H4zM17 15h3v5h-3z"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  collapse: '<path d="m14 7-5 5 5 5"/>',
  expand: '<path d="m10 7 5 5-5 5"/>',
};

export const SECTIONS = [
  { id: "home", label: "Home", href: "/", hint: "What to do next" },
  { id: "songs", label: "Songs", href: "/app/library.html", hint: "Your library: play, favourites, setlists" },
  { id: "listen", label: "Listen", href: "/app/listen.html", hint: "Play your songs one after another, in the background" },
  { id: "create", label: "Create", href: "/app/create.html", hint: "Turn recordings into songs, videos and exports" },
  { id: "practice", label: "Practice", href: "/app/practice.html", hint: "Practise a song and see your progress" },
  { id: "learn", label: "Learn", href: "/app/learn.html", hint: "Lessons with exercises your piano checks" },
  { id: "book", label: "Book", href: "/app/book.html", hint: "Music theory to read: sound, scales, chords, rhythm" },
  { id: "ear", label: "Ear & rhythm", href: "/app/learn.html#ear", hint: "Ear training and the metronome" },
  { id: "live", label: "Live piano", href: "/live", hint: "Play your piano and see the keys and chords" },
  { id: "settings", label: "Settings", href: "/app/settings.html", hint: "Folders and how things look" },
];
const BOTTOM = new Set(["settings"]);
const FULL = 212;
const SLIM = 56;

/** Which section a page belongs to (null for a page that isn't one of them). */
export function activeSection(pathname, hash = "") {
  if (pathname === "/" || pathname === "/index.html") return "home";
  if (pathname.startsWith("/out/live/")) return "live";
  if (pathname.startsWith("/out/")) return "songs"; // a song's player
  const page = pathname.replace(/^\/app\//, "").replace(/\.html$/, "");
  if (page === "learn") return /^#(ear|metronome)/.test(hash) ? "ear" : "learn";
  if (["library", "sheet", "video"].includes(page)) return "songs";
  return SECTIONS.some((s) => s.id === page) ? page : null;
}

/** Finished songs across jobs: it changes whenever more songs are done (the library then refreshes). */
export function finishedCount(jobs) {
  return jobs.reduce((n, j) => n + (j.progress?.done || 0) + (j.status === "done" ? 1 : 0), 0);
}

/** What is being processed, for people: null when nothing is queued or running. */
export function jobSummary(jobs) {
  const active = jobs.filter((j) => j.status === "queued" || j.status === "running");
  if (!active.length) return null;
  const now = active.find((j) => j.status === "running") || active[0];
  const p = now.progress || {};
  const percent = Math.round((now.status === "running" ? p.overall || 0 : 0) * 100);
  const mins = p.eta != null ? Math.max(1, Math.round(p.eta / 60)) : null;
  const left = mins == null ? "" : mins >= 60 ? ` · about ${Math.floor(mins / 60)} h ${String(mins % 60).padStart(2, "0")} min left` : ` · about ${mins} min left`;
  return {
    name: now.name, percent, waiting: active.length - 1, fraction: percent / 100,
    text: now.status === "running" ? `${percent}%${left}` : "Waiting to start",
  };
}

// --- the nav ----------------------------------------------------------------------------------

const icon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;

function remember(value) {
  try {
    if (value === undefined) return localStorage.getItem("pianoviz.nav");
    localStorage.setItem("pianoviz.nav", value);
  } catch {
    return null;
  }
}

/** Slim in a song's player (the notes need the width) and in narrow windows; otherwise as you left it. */
export function wantsSlim({ inPlayer, width, saved }) {
  if (inPlayer) return true;
  if (saved === "slim" || saved === "full") return saved === "slim";
  return width < 1000;
}

/** Is this page shown inside the app's shell (shell.html), which has the menu and the music bar of its own? */
export function inShell() {
  try {
    return window.parent !== window && Boolean(window.parent.pianoviz);
  } catch {
    return false; // another origin's page above us
  }
}

/**
 * Build the side navigation. In the shell (`host` is its frame: {place(), navigate(href)}) the menu follows the
 * page shown inside the frame and its links open pages there, so the music in the shell never stops. A page
 * inside the shell builds nothing: it only tells the shell where it is.
 */
export function mountNav({ host = null } = {}) {
  if (document.getElementById("appnav")) return;
  if (!host && inShell()) return reportPlace();
  if (!document.querySelector('link[href="/app/nav.css"]')) {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "/app/nav.css";
    document.head.append(link);
  }
  const placeNow = () => (host ? host.place() : { pathname: location.pathname, hash: location.hash });
  const isPlayer = () => placeNow().pathname.startsWith("/out/"); // a song's player (and the live page) needs the width
  const inPlayer = isPlayer();
  const nav = document.createElement("nav");
  nav.id = "appnav";
  nav.setAttribute("aria-label", "pianoviz");
  const item = (s) => {
    const a = document.createElement("a");
    a.className = "item";
    a.href = s.href;
    a.dataset.section = s.id;
    a.title = `${s.label}: ${s.hint}`;
    a.innerHTML = `${icon(s.id)}<span class="label">${s.label}</span><i class="dot" hidden></i>`;
    return a;
  };
  const brand = document.createElement("a");
  brand.className = "nav-brand";
  brand.href = "/";
  brand.title = "pianoviz: Home";
  brand.innerHTML = '<span class="logo"></span><span class="label">pianoviz</span>';
  const chip = document.createElement("a");
  chip.className = "job-chip";
  chip.href = "/app/create.html";
  chip.hidden = true;
  chip.innerHTML = '<span class="job-title"></span><span class="job-text"></span><span class="job-bar"><i></i></span>';
  const toggle = document.createElement("button");
  toggle.className = "nav-toggle";
  const spacer = document.createElement("div");
  spacer.className = "nav-spacer";
  nav.append(brand, ...SECTIONS.filter((s) => !BOTTOM.has(s.id)).map(item), spacer, chip,
    ...SECTIONS.filter((s) => BOTTOM.has(s.id)).map(item));
  if (!inPlayer || host) nav.append(toggle); // in the shell the page changes under it: hidden while a player is shown
  document.body.prepend(nav);
  document.body.classList.add("has-nav");
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add("nav-ready")));
  if (host) { // its links open pages in the frame, so the music keeps playing
    nav.addEventListener("click", (e) => {
      const a = e.target.closest("a[href]");
      if (!a || e.button || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      host.navigate(a.getAttribute("href"));
    });
  }

  const setSlim = (slim) => {
    document.documentElement.style.setProperty("--nav-w", `${slim ? SLIM : FULL}px`);
    document.body.classList.toggle("nav-slim", slim);
    toggle.innerHTML = icon(slim ? "expand" : "collapse") + '<span class="label">Hide labels</span>';
    toggle.title = slim ? "Show the names" : "Show only the icons";
    toggle.setAttribute("aria-label", toggle.title);
  };
  const decide = () => {
    toggle.hidden = isPlayer();
    setSlim(wantsSlim({ inPlayer: isPlayer(), width: window.innerWidth, saved: remember() }));
  };
  decide();
  window.addEventListener("pianoviz-nav", decide); // Settings changed the choice
  toggle.addEventListener("click", () => {
    const slim = !document.body.classList.contains("nav-slim");
    remember(slim ? "slim" : "full");
    setSlim(slim);
  });

  const mark = () => {
    const place = placeNow();
    const section = activeSection(place.pathname, place.hash);
    for (const a of nav.querySelectorAll("a.item")) {
      const on = a.dataset.section === section;
      a.classList.toggle("on", on);
      if (on) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    }
  };
  mark();
  window.addEventListener("hashchange", mark);
  window.addEventListener("pianoviz-place", () => { // pages that change their own hash (the lessons); in the shell, any page change
    mark();
    if (host) decide(); // a song's player wants the slim menu, the others as you left it
  });

  // what is being processed: a note at the bottom and a dot on Create; other pages hear about it too
  let timer = null;
  async function watch() {
    let jobs = [];
    try {
      jobs = (await fetch("/api/jobs").then((r) => r.json())).jobs;
    } catch {}
    window.dispatchEvent(new CustomEvent("pianoviz-jobs", { detail: jobs }));
    const busy = jobSummary(jobs);
    chip.hidden = !busy;
    nav.querySelector('[data-section="create"] .dot').hidden = !busy;
    if (busy) {
      chip.querySelector(".job-title").textContent = busy.waiting ? `Processing (+${busy.waiting} waiting)` : "Processing";
      chip.querySelector(".job-text").textContent = `${busy.name}: ${busy.text}`;
      chip.querySelector(".job-bar i").style.width = `${Math.round(busy.fraction * 100)}%`;
    }
    clearTimeout(timer);
    timer = setTimeout(watch, busy ? 4000 : isPlayer() ? 20000 : 10000);
  }
  watch();
}

/** A page inside the shell tells it where it is, so the menu can follow. */
function reportPlace() {
  const tell = () => window.parent.postMessage(
    { type: "pianoviz-place", pathname: location.pathname, search: location.search, hash: location.hash }, location.origin);
  tell();
  window.addEventListener("hashchange", tell);
  window.addEventListener("pianoviz-place", tell); // pages that change their own hash (the lessons)
}

if (typeof document !== "undefined" && document.body && !document.body.hasAttribute("data-no-nav")) mountNav();
