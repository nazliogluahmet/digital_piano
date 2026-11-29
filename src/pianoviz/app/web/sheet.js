// pianoviz app: a song as sheet music, drawn by OpenSheetMusicDisplay (vendor/, BSD licence)
// from the MusicXML the app writes for it.

const params = new URLSearchParams(location.search);
const song = params.get("song") || "";
const title = params.get("title") || "Sheet music";
const $ = (id) => document.getElementById(id);
const source = `/api/sheet?song=${encodeURIComponent(song)}`;

$("title").textContent = title;
document.title = `${title} · sheet music · pianoviz`;
$("download").href = `${source}&download=1`;

async function show() {
  const res = await fetch(source);
  if (!res.ok) {
    $("sheet-status").textContent = "This song has no score to write sheet music from.";
    return;
  }
  const osmd = new opensheetmusicdisplay.OpenSheetMusicDisplay($("sheet"), {
    autoResize: true, backend: "svg", drawTitle: true, drawComposer: false, drawPartNames: false,
  });
  await osmd.load(await res.text());
  let zoom = 1;
  try {
    zoom = Number(localStorage.getItem("pianoviz.sheetZoom")) || 1;
  } catch {}
  const draw = () => {
    osmd.zoom = zoom;
    osmd.render();
    try {
      localStorage.setItem("pianoviz.sheetZoom", String(zoom));
    } catch {}
  };
  draw();
  $("sheet-status").hidden = true;
  $("zoom-in").addEventListener("click", () => { zoom = Math.min(2, zoom + 0.1); draw(); });
  $("zoom-out").addEventListener("click", () => { zoom = Math.max(0.5, zoom - 0.1); draw(); });
}

show().catch((err) => ($("sheet-status").textContent = `Couldn't draw the sheet music: ${err.message}`));
