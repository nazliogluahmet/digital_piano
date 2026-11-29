"""The app's identity for Windows' taskbar: its own name and icon, and a way to start it again."""

import subprocess
import sys
from pathlib import Path

import pytest

from pianoviz.app import taskbar
from pianoviz.system import NO_WINDOW

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows' taskbar")


def test_the_launcher_goes_to_the_project_and_loads_its_packages(tmp_path):
    text = taskbar.launcher_text(tmp_path / "proj", r"C:\venv\Lib\site-packages")
    assert r"site.addsitedir(r'C:\venv\Lib\site-packages')" in text
    assert "os.chdir(r'" + str(tmp_path / "proj") + "')" in text
    assert "from pianoviz.app.__main__ import main" in text
    compile(text, taskbar.LAUNCHER, "exec")  # a valid script


def test_the_launcher_is_written_once_and_kept_the_same(tmp_path):
    data = tmp_path / "data"
    first = taskbar.ensure_launcher(tmp_path, data)
    stamp = first.stat().st_mtime_ns
    assert first.name == taskbar.LAUNCHER and first.parent == data
    assert taskbar.ensure_launcher(tmp_path, data) == first and first.stat().st_mtime_ns == stamp, "unchanged: not rewritten"


def test_the_start_command_uses_the_real_pythonw_not_the_environments_launcher(tmp_path):
    program, arguments = taskbar.start_command(tmp_path / "data" / taskbar.LAUNCHER)
    assert program.name == "pythonw.exe" and str(program.parent) == sys.base_prefix
    assert arguments == f'"{(tmp_path / "data" / taskbar.LAUNCHER).resolve()}"'


def _shortcut(path, target):
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:PV_PATH);"
              "$s.TargetPath = $env:PV_TARGET; $s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], check=True, capture_output=True,
                   env={**__import__("os").environ, "PV_PATH": str(path), "PV_TARGET": str(target)}, creationflags=NO_WINDOW)


@windows_only
def test_a_shortcut_gets_the_app_id_so_it_and_the_window_are_one_taskbar_button(tmp_path):
    lnk = tmp_path / "pianoviz.lnk"
    _shortcut(lnk, sys.executable)
    assert taskbar.shortcut_id(lnk) is None
    taskbar.identify_shortcut(lnk)
    assert taskbar.shortcut_id(lnk) == taskbar.APP_ID == "pianoviz.app"
    taskbar.identify_shortcut(lnk)  # again, as when the shortcuts are rewritten: Windows says "already so", not an error
    assert taskbar.shortcut_id(lnk) == taskbar.APP_ID


@windows_only
def test_a_window_says_what_pinning_it_means(tmp_path):
    tk = pytest.importorskip("tkinter")
    import ctypes

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.withdraw()
        root.update()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        icon = tmp_path / "pianoviz.ico"
        taskbar.identify_window(hwnd, '"C:\\Python\\pythonw.exe" "C:\\p\\data\\pianoviz.pyw"', icon)
        got = taskbar.window_identity(hwnd)
    finally:
        root.destroy()
    assert got == {"id": "pianoviz.app", "command": '"C:\\Python\\pythonw.exe" "C:\\p\\data\\pianoviz.pyw"',
                   "icon": f"{icon},0", "name": "pianoviz"}


@pytest.mark.parametrize("name", [taskbar.LAUNCHER, "pianoviz.pyw"])
def test_the_launcher_starts_the_app_run_as_a_script_even_beside_files_named_like_modules(tmp_path, name):
    """Run for real, as the shortcut does (a script: its folder goes first on the module path). A launcher
    named pianoviz.pyw used to be imported as the pianoviz package, and the app never opened."""
    project, data, packages = tmp_path / "project", tmp_path / "project" / "data", tmp_path / "site"
    (packages / "pianoviz" / "app").mkdir(parents=True)
    (packages / "pianoviz" / "__init__.py").write_text("", encoding="utf-8")
    (packages / "pianoviz" / "app" / "__init__.py").write_text("", encoding="utf-8")
    (packages / "pianoviz" / "app" / "__main__.py").write_text(
        "import os\ndef main():\n    open('started.txt', 'w').write(os.getcwd())\n", encoding="utf-8")
    data.mkdir(parents=True)
    script = data / name
    script.write_text(taskbar.launcher_text(project, str(packages)), encoding="utf-8")
    # the base Python, as the shortcut uses: it doesn't have pianoviz installed, so only the stub in `site` can answer
    python = Path(sys.base_prefix) / ("python.exe" if sys.platform == "win32" else "bin/python3")
    done = subprocess.run([str(python), str(script)], capture_output=True, text=True, creationflags=NO_WINDOW, timeout=60)
    assert done.returncode == 0, done.stderr
    assert (project / "started.txt").read_text(encoding="utf-8") == str(project), "the app started, in the project's folder"
