"""A small DevTools-protocol client: drive headless Chrome or Edge from the browser tests.

Browser tests load the real pages (the player, the app's library, its lesson and sheet pages) and check
what a person would see and hear: canvas pixels, the notes sent to a (fake) piano, the tones made through
the laptop, the clips on the examples page. They need Chrome or Edge, found in the usual places or from
the PIANOVIZ_CHROME environment variable, and are skipped when there is neither.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket  # websocket-client, a dev dependency

CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

# Records every oscillator the page makes (the laptop's tones) and the messages sent to a fake piano
# ("FP-10": one input, one output) that Web MIDI hands out when the page asks for MIDI access.
INIT_SCRIPT = """
window.__oscs = [];
const makeOscillator = AudioContext.prototype.createOscillator;
AudioContext.prototype.createOscillator = function () {
  const o = makeOscillator.call(this);
  const start = o.start.bind(o);
  o.start = (when) => {
    const audio = document.getElementById('audio');
    window.__oscs.push({ f: o.frequency.value, when, now: this.currentTime, song: audio ? audio.currentTime : 0 });
    return start(when);
  };
  return o;
};
window.__tracks = [];
const RealAudio = window.Audio;
window.Audio = function (src) { const a = new RealAudio(src); window.__tracks.push(a); return a; };
window.__sent = [];
const out = { id: 'o', name: 'FP-10', clear() {},
  send(bytes, ts) { window.__sent.push({ bytes: [...bytes], ts, wall: performance.now() }); } };
const inp = { id: 'i', name: 'FP-10', onmidimessage: null };
navigator.requestMIDIAccess = async () =>
  ({ inputs: new Map([['i', inp]]), outputs: new Map([['o', out]]), onstatechange: null });
"""


def find_browser() -> str | None:
    """$PIANOVIZ_CHROME, else Chrome or Edge in the usual places, else one on the PATH."""
    given = os.environ.get("PIANOVIZ_CHROME")
    if given and Path(given).is_file():
        return given
    for path in CANDIDATES:
        if Path(path).is_file():
            return path
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        if shutil.which(name):
            return shutil.which(name)
    return None


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Browser:
    """One headless browser process; open a Page per test."""

    def __init__(self, exe: str, size: tuple[int, int] = (1280, 800)):
        self.port = free_port()
        self.profile = tempfile.mkdtemp(prefix="pianoviz-browser-")
        self.proc = subprocess.Popen(
            [exe, "--headless=new", "--disable-gpu", f"--window-size={size[0]},{size[1]}",
             f"--user-data-dir={self.profile}", f"--remote-debugging-port={self.port}",
             f"--remote-allow-origins=http://127.0.0.1:{self.port}",
             "--autoplay-policy=no-user-gesture-required", "--no-first-run", "--mute-audio", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                self._get("/json/version")
                return
            except OSError:
                time.sleep(0.1)
        self.close()
        raise RuntimeError("the browser did not start")

    def _get(self, path: str, method: str = "GET"):
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method)
        with urllib.request.urlopen(request, timeout=10) as r:
            return json.loads(r.read() or b"null")

    def new_page(self) -> Page:
        tab = self._get("/json/new?about:blank", "PUT")
        return Page(self, tab["id"], tab["webSocketDebuggerUrl"])

    def close(self) -> None:
        self.proc.kill()
        self.proc.wait(timeout=10)
        shutil.rmtree(self.profile, ignore_errors=True)


class Page:
    """One tab. `errors` collects uncaught exceptions and console errors."""

    def __init__(self, browser: Browser, target_id: str, ws_url: str):
        self.browser, self.target_id = browser, target_id
        self.ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
        self.errors: list[str] = []
        self._id = 0
        self.call("Runtime.enable")
        self.call("Page.enable")
        self.call("Log.enable")

    def call(self, method: str, **params) -> dict:
        self._id += 1
        self.ws.send(json.dumps({"id": self._id, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("method") == "Runtime.exceptionThrown":
                detail = message["params"]["exceptionDetails"]
                self.errors.append(detail.get("exception", {}).get("description") or detail.get("text", ""))
            elif message.get("method") == "Log.entryAdded" and message["params"]["entry"]["level"] == "error":
                entry = message["params"]["entry"]
                if "favicon" not in entry.get("url", ""):
                    self.errors.append(f"{entry['text']} {entry.get('url', '')}".strip())
            if message.get("id") == self._id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})

    def add_init_script(self, source: str) -> None:
        """Run `source` in every page loaded from now on, before the page's own scripts."""
        self.call("Page.addScriptToEvaluateOnNewDocument", source=source)

    def goto(self, url: str) -> None:
        """Load `url` and wait until the new page has finished loading."""
        try:
            self.eval("window.__old_page = true")  # the new document won't have it
        except RuntimeError:
            pass
        self.call("Page.navigate", url=url)
        self.wait_for("window.__old_page === undefined && document.readyState === 'complete'", 20, f"{url} to load")

    def eval(self, expression: str):
        """The value of a JavaScript expression (a promise is awaited). Raises if it throws."""
        r = self.call("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", "JavaScript error"))
        return r["result"].get("value")

    def wait_for(self, expression: str, timeout: float = 10.0, what: str = ""):
        """Poll until the expression is truthy and return its value; fail with what it last was."""
        end, value = time.monotonic() + timeout, None
        while time.monotonic() < end:
            try:
                value = self.eval(expression)
            except RuntimeError as e:
                value = f"error: {e}"
            if value and not (isinstance(value, str) and value.startswith("error:")):
                return value
            time.sleep(0.05)
        raise AssertionError(f"timed out waiting for {what or expression}; last value: {value!r}")

    def frames(self, count: int = 2) -> None:
        """Wait for the page to draw `count` animation frames (so a change has reached the screen)."""
        for _ in range(count):
            self.eval("new Promise((resolve) => requestAnimationFrame(() => resolve(true)))")

    def click(self, x: float, y: float) -> None:
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

    def press(self, key: str) -> None:
        text = key if len(key) == 1 else ""
        for kind in ("keyDown", "keyUp"):
            self.call("Input.dispatchKeyEvent", type=kind, key=key, text=text if kind == "keyDown" else "")

    def screenshot(self) -> bytes:
        import base64

        return base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])

    def close(self) -> None:
        try:
            self.ws.close()
            self.browser._get(f"/json/close/{self.target_id}")
        except Exception:
            pass
