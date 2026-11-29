// pianoviz app: Settings. Each choice is saved the moment you make it, in the same places the
// player and the Create page read them from.

/** The settings kept in the browser storage: [key in storage, its default, how the page shows it]. */
export const SETTINGS = {
  look: { key: "pianoviz.look", fallback: "plain" },
  ringing: { key: "pianoviz.ringing", fallback: "on" }, // "on" | "off"
  makeVideos: { key: "pianoviz.makeVideos", fallback: "off" },
  videoLook: { key: "pianoviz.videoLook", fallback: "plain" },
  nav: { key: "pianoviz.nav", fallback: "" }, // "slim" | "full" | "" (decided by the window's width)
};

/** The stored value of a setting, or its default. `storage` is localStorage (or anything like it). */
export function readSetting(storage, name) {
  const { key, fallback } = SETTINGS[name];
  try {
    return storage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

export function writeSetting(storage, name, value) {
  try {
    storage.setItem(SETTINGS[name].key, value);
    return true;
  } catch {
    return false;
  }
}

if (typeof document !== "undefined" && document.getElementById("s-look")) {
  const $ = (id) => document.getElementById(id);
  const flash = (text) => {
    $("saved").textContent = text;
    clearTimeout(flash.timer);
    flash.timer = setTimeout(() => ($("saved").textContent = ""), 1800);
  };
  const save = (name, value) => flash(writeSetting(localStorage, name, value) ? "Saved" : "Couldn't save this here");

  const select = (id, name) => {
    const box = $(id);
    const value = readSetting(localStorage, name);
    if (![...box.options].some((o) => o.value === value)) box.add(new Option("Custom", value)); // a combination from ?looks=
    box.value = value;
    box.addEventListener("change", () => save(name, box.value));
  };
  select("s-look", "look");
  select("s-video-look", "videoLook");
  const tick = (id, name) => {
    $(id).checked = readSetting(localStorage, name) === "on";
    $(id).addEventListener("change", () => save(name, $(id).checked ? "on" : "off"));
  };
  tick("s-ringing", "ringing");
  tick("s-videos", "makeVideos");

  // inside the app's shell the menu is up there, not in this page
  const menuWindow = (() => {
    try {
      return window.parent !== window && window.parent.pianoviz ? window.parent : window;
    } catch {
      return window;
    }
  })();
  const marks = () => {
    const saved = readSetting(localStorage, "nav") || (menuWindow.document.body.classList.contains("nav-slim") ? "slim" : "full");
    for (const b of document.querySelectorAll("#s-nav button")) {
      b.classList.toggle("on", b.dataset.nav === saved);
      b.setAttribute("aria-checked", String(b.dataset.nav === saved));
    }
  };
  for (const b of document.querySelectorAll("#s-nav button")) {
    b.addEventListener("click", () => {
      save("nav", b.dataset.nav);
      menuWindow.dispatchEvent(new menuWindow.Event("pianoviz-nav")); // the menu follows at once
      marks();
    });
  }
  setTimeout(marks, 0); // after the menu has decided

  for (const b of document.querySelectorAll("button[data-folder]")) {
    b.addEventListener("click", () => fetch("/api/open-folder", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Pianoviz": "1" },
      body: JSON.stringify({ folder: b.dataset.folder }),
    }));
  }
  fetch("/api/about").then((r) => r.json()).then((about) => {
    $("f-songs").textContent = about.songs;
    $("f-out").textContent = about.out;
    $("f-data").textContent = about.data;
    $("about").textContent = `${about.count} song${about.count === 1 ? "" : "s"} in your library · pianoviz ${about.version}`;
  }).catch(() => {});
}
