"""The app's window: its own "pianoviz" window on Windows' built-in Edge engine (WebView2, through
pywebview), or a Chrome app window if that isn't available. Blocks until the window is closed."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from ..system import NO_WINDOW
from . import taskbar

TITLE = "pianoviz"
DEFAULT_SIZE = (1360, 860)
MIN_SIZE = (900, 600)
CHROME = [Path(os.environ.get(v, "")) / "Google/Chrome/Application/chrome.exe"
          for v in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData")]
# MidiManagerWinrt: Web MIDI through Windows' newer MIDI interface, which also lists Bluetooth MIDI
# pianos (tested 2026-10-22 with the FP-10). The rest keeps pywebview's own setting.
# Autoplay: the music bar goes on to the next song by itself, also after you have been away from the window.
BROWSER_ARGUMENTS = ("--enable-features=MidiManagerWinrt --disable-features=ElasticOverscroll "
                     "--autoplay-policy=no-user-gesture-required")
# The first page: the shell, which holds the menu and the music bar and shows every other page in a frame, so
# the music keeps playing while you move around (see web/shell.js).
START_PAGE = "/app/shell.html"


def icon_file(data_dir: Path) -> Path:
    """The app icon (a few piano keys), drawn once into the data folder."""
    path = data_dir / "pianoviz.ico"
    if path.is_file():
        return path
    from PIL import Image, ImageDraw

    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, size - 8, size - 8), radius=48, fill=(16, 18, 26, 255))
    d.rounded_rectangle((44, 40, size - 44, 84), radius=12, fill=(86, 196, 248, 255))  # a falling note
    top, bottom, x0, w = 104, size - 40, 40, (size - 80) / 4
    for i in range(4):
        d.rectangle((x0 + i * w + 3, top, x0 + (i + 1) * w - 3, bottom), fill=(240, 240, 236, 255))
    for i in (1, 2, 3):
        cx = x0 + i * w
        d.rectangle((cx - w * 0.28, top, cx + w * 0.28, top + (bottom - top) * 0.6), fill=(22, 22, 26, 255))
    data_dir.mkdir(parents=True, exist_ok=True)
    img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return path


def storage_folder(data_dir: Path) -> Path:
    """Where the window keeps what pages remember (settings, the music bar's queue, the piano's permission): in the
    data folder, as an absolute path. A relative one made WebView2 put it beside the Python program instead."""
    return (Path(data_dir) / "webview").resolve()


def move_old_storage(new: Path, olds: list[Path]) -> Path | None:
    """Once: copy the window's storage from where earlier versions left it (beside the Python program) into `new`,
    leaving out the caches, so nothing remembered is lost. Returns the folder copied from, if any."""
    if (new / "EBWebView").exists():
        return None
    for old in olds:
        if (old / "EBWebView").is_dir() and old.resolve() != new:
            import shutil

            shutil.copytree(old / "EBWebView", new / "EBWebView", dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("Cache", "Code Cache", "GPUCache", "DawnCache", "GrShaderCache",
                                                          "ShaderCache", "LOCK", "lockfile"))
            return old
    return None


def _old_storage_places(data_dir: Path) -> list[Path]:
    """Where a relative `data_dir/webview` ended up: next to the Python program that started the window."""
    if Path(data_dir).is_absolute():
        return []
    return [Path(p).parent / data_dir / "webview" for p in dict.fromkeys([sys.executable, Path(sys.base_prefix) / "pythonw.exe"])]


def _load_geometry(path: Path) -> dict:
    try:
        g = json.loads(path.read_text(encoding="utf-8"))
        return {k: int(g[k]) for k in ("width", "height", "x", "y") if k in g}
    except (OSError, ValueError, TypeError):
        return {}


def fits(g: dict, area: tuple[int, int, int, int]) -> bool:
    """Does a saved window (width, height, x, y) lie within a screen's usable area (x, y, width, height)?
    A window reaching under the taskbar hides the player's controls."""
    if not {"width", "height", "x", "y"} <= g.keys():
        return False
    ax, ay, aw, ah = area
    return ax <= g["x"] and ay <= g["y"] and g["x"] + g["width"] <= ax + aw and g["y"] + g["height"] <= ay + ah


def _usable_areas(webview) -> list[tuple[int, int, int, int]]:
    """Each screen's area above the taskbar, in the logical pixels pywebview sizes windows in."""
    try:
        return [(s.frame.X, s.frame.Y, s.frame.Width, s.frame.Height) for s in webview.screens]
    except Exception:  # other platforms describe screens differently
        return []


def open_window(url: str, data_dir: Path, busy=lambda: None, start: str = START_PAGE) -> None:
    """`busy()` says what is being processed (or None); closing then asks first. `url` is the server's
    address; the window opens its `start` page."""
    origin = url.rstrip("/")
    try:
        import webview
    except ImportError:
        return _chrome_window(origin + start, data_dir)
    geometry_file = data_dir / "window.json"
    g = _load_geometry(geometry_file)
    # as you left it if it still fits the screen; otherwise (and the first time) maximized
    restore = any(fits(g, area) for area in _usable_areas(webview))
    state = {"maximized": not restore}
    window = webview.create_window(TITLE, origin + start, width=g["width"] if restore else DEFAULT_SIZE[0],
                                   height=g["height"] if restore else DEFAULT_SIZE[1],
                                   x=g["x"] if restore else None, y=g["y"] if restore else None,
                                   maximized=not restore, min_size=MIN_SIZE, background_color="#10121A")
    window.events.maximized += lambda: state.update(maximized=True)
    window.events.restored += lambda: state.update(maximized=False)
    icon = icon_file(data_dir)

    def allow_piano(sender, args) -> None:
        # the embedded browser asks the app (not you) for MIDI; allow it for our own pages only
        if str(args.Uri).startswith(origin):
            from Microsoft.Web.WebView2.Core import CoreWebView2PermissionState

            args.State = CoreWebView2PermissionState.Allow

    def on_loaded() -> None:
        window.events.loaded -= on_loaded  # once
        from System import Action
        from System.Drawing import Icon

        form = window.native

        def setup() -> None:  # WebView2 objects may only be touched on the window's own thread
            form.browser.webview.CoreWebView2.PermissionRequested += allow_piano
            form.Icon = Icon(str(icon))
            try:  # what pinning this window to the taskbar means: pianoviz, our icon, how to start it
                program, arguments = taskbar.start_command(taskbar.ensure_launcher(Path.cwd(), data_dir))
                taskbar.identify_window(form.Handle.ToInt64(), f'"{program}" {arguments}', icon.resolve())
            except Exception as e:  # cosmetic: never stop the app for it
                print(f"taskbar identity not set: {e}", file=sys.stderr)

        form.Invoke(Action(setup))

    def on_closing():
        working = busy()
        if working and sys.platform == "win32":
            import ctypes

            text = (f"pianoviz is still processing {working}.\n\nClose anyway? It will continue where it "
                    "stopped the next time you open pianoviz.")
            try:
                owner = window.native.Handle.ToInt64()  # the box stays on top of our window
            except Exception:
                owner = 0
            if ctypes.windll.user32.MessageBoxW(owner, text, TITLE, 0x4 | 0x30) != 6:  # Yes/No, warning; 6 = Yes
                return False  # stay open
        try:
            if state["maximized"]:
                saved = {"maximized": True}
            elif window.x < -10000:  # closed while minimized: keep the last good placement
                return
            else:
                saved = {"width": window.width, "height": window.height, "x": window.x, "y": window.y}
            geometry_file.write_text(json.dumps(saved), encoding="utf-8")
        except Exception:  # never block closing
            pass

    window.events.loaded += on_loaded
    window.events.closing += on_closing
    taskbar.set_process_id()  # group under our own icon in the taskbar, not Python's
    # Windows' newer MIDI interface: finds the piano over Bluetooth MIDI too, not only over USB
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = BROWSER_ARGUMENTS
    storage = storage_folder(data_dir)
    try:
        moved = move_old_storage(storage, _old_storage_places(data_dir))
        if moved:
            print(f"window storage moved from {moved} to {storage}", file=sys.stderr)
    except OSError as e:  # never stop the app for it: it starts with fresh settings instead
        print(f"window storage not moved: {e}", file=sys.stderr)
    webview.start(private_mode=False, storage_path=str(storage))


def _chrome_window(url: str, data_dir: Path) -> None:
    exe = next((p for p in CHROME if p.is_file()), None)
    if exe is None:
        import webbrowser

        webbrowser.open(url)
        print(f"Opened {url} in your browser; press Ctrl+C here to stop the app.", file=sys.stderr)
        try:
            while True:
                input()
        except (KeyboardInterrupt, EOFError):
            return
    subprocess.run([str(exe), f"--app={url}", f"--user-data-dir={data_dir / 'chrome'}",
                    f"--window-size={DEFAULT_SIZE[0]},{DEFAULT_SIZE[1]}", *BROWSER_ARGUMENTS.split()])


def make_shortcut(project: Path, data_dir: Path) -> list[Path]:
    """'pianoviz' shortcuts on the desktop and in the Start menu (so Windows search finds the app too),
    opening it without a console window. They carry the app's icon and ID, so pinning either to the
    taskbar gives the one pianoviz button."""
    program, arguments = taskbar.start_command(taskbar.ensure_launcher(project, data_dir))
    script = (
        "foreach ($folder in 'Desktop', 'Programs') {"
        "  $path = Join-Path ([Environment]::GetFolderPath($folder)) 'pianoviz.lnk';"
        "  $s = (New-Object -ComObject WScript.Shell).CreateShortcut($path);"
        "  $s.TargetPath = $env:PV_TARGET; $s.Arguments = $env:PV_ARGS;"
        "  $s.WorkingDirectory = $env:PV_DIR; $s.IconLocation = $env:PV_ICON;"
        "  $s.Description = 'pianoviz: your songs, practice and theory'; $s.Save(); Write-Output $path }"
    )
    env = {**os.environ, "PV_TARGET": str(program), "PV_ARGS": arguments, "PV_DIR": str(project.resolve()),
           "PV_ICON": f"{icon_file(data_dir).resolve()},0"}
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, env=env, check=True, creationflags=NO_WINDOW)
    paths = [Path(line.strip()) for line in out.stdout.splitlines() if line.strip()]
    for path in paths:
        taskbar.identify_shortcut(path)
    return paths
