"""How Windows recognises the app: its own name, icon and start command, instead of Python's.

Pinning a running window to the taskbar makes Windows pin the program that runs it, which here is
`pythonw.exe` (Python's icon, and no way to start pianoviz). A window can say otherwise through its
"relaunch" properties, and a shortcut can carry the same app ID so the two are one taskbar button.
"""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

APP_ID = "pianoviz.app"
NAME = "pianoviz"
# Not "pianoviz.pyw": Python puts a script's own folder first on its module path, and a file of that name
# there would be imported as the pianoviz package, so the app would never start (and say nothing).
LAUNCHER = "start-pianoviz.pyw"

# System.AppUserModel.*: the property set Windows reads for the taskbar button
_FORMAT = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"
RELAUNCH_COMMAND, RELAUNCH_ICON, RELAUNCH_NAME, ID = 2, 3, 4, 5
_PROPERTY_STORE = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"
_VT_LPWSTR = 31
_GPS_READWRITE = 2


def launcher_text(project: Path, packages: str) -> str:
    """The tiny script the shortcuts and the taskbar run: the project's packages, its folder, the app."""
    return ("import os, site, sys\n"
            "here = os.path.dirname(os.path.abspath(__file__))\n"
            "sys.path[:] = [p for p in sys.path if os.path.abspath(p or '.') != here]  # its folder holds no modules\n"
            f"site.addsitedir(r'{packages}')\nos.chdir(r'{project}')\n"
            "from pianoviz.app.__main__ import main\nmain()\n")


def ensure_launcher(project: Path, data_dir: Path) -> Path:
    """`data/start-pianoviz.pyw`, written from the project's own Python. When the app was itself started from
    that file (the base Python, which doesn't know the project's packages) it is left as it is."""
    import sysconfig

    (Path(data_dir) / "pianoviz.pyw").unlink(missing_ok=True)  # the first version: its name broke the import
    path = Path(data_dir) / LAUNCHER
    if sys.prefix != sys.base_prefix or not path.is_file():
        text = launcher_text(project.resolve(), sysconfig.get_paths()["purelib"])
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return path


def start_command(launcher: Path) -> tuple[Path, str]:
    """(program, arguments) that start the app with no console window: the base Python's own
    pythonw.exe (uv's copy in the environment is a launcher that opens a console) running the launcher."""
    return Path(sys.base_prefix) / "pythonw.exe", f'"{launcher.resolve()}"'


# --- Windows' property store (only used on Windows) ------------------------------------------------

if sys.platform == "win32":
    from ctypes import wintypes

    class _Guid(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    class _Key(ctypes.Structure):
        _fields_ = [("format", _Guid), ("pid", wintypes.DWORD)]

    class _Variant(ctypes.Structure):  # a PROPVARIANT: the type, then 16 bytes, of which we use a text pointer
        _fields_ = [("vt", ctypes.c_ushort), ("pad", ctypes.c_ushort * 3), ("text", ctypes.c_void_p), ("more", ctypes.c_void_p)]

    def _guid(text: str) -> _Guid:
        guid = _Guid()
        ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(guid))
        return guid

    _Fn = ctypes.WINFUNCTYPE
    _GET = _Fn(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_Key), ctypes.POINTER(_Variant))
    _COMMIT = _Fn(ctypes.c_long, ctypes.c_void_p)
    _RELEASE = _Fn(ctypes.c_ulong, ctypes.c_void_p)

    class PropertyStore:
        """IPropertyStore of a window or a file: text properties of System.AppUserModel."""

        def __init__(self, pointer: ctypes.c_void_p):
            self.pointer = pointer
            self._table = ctypes.cast(ctypes.cast(pointer, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))

        def get(self, pid: int) -> str | None:
            key, value = _Key(_guid(_FORMAT), pid), _Variant()
            _GET(self._table[5])(self.pointer, ctypes.byref(key), ctypes.byref(value))
            text = ctypes.wstring_at(value.text) if value.vt == _VT_LPWSTR and value.text else None
            ctypes.windll.ole32.PropVariantClear(ctypes.byref(value))
            return text

        def set(self, pid: int, text: str) -> None:
            key, value = _Key(_guid(_FORMAT), pid), _Variant()
            buffer = ctypes.create_unicode_buffer(text)  # copied by SetValue; alive until then
            value.vt, value.text = _VT_LPWSTR, ctypes.cast(buffer, ctypes.c_void_p).value
            code = _GET(self._table[6])(self.pointer, ctypes.byref(key), ctypes.byref(value))
            if code < 0:  # an HRESULT: 0 and 1 (S_FALSE: already so) are both fine, only negatives are errors
                raise OSError(f"SetValue failed ({code & 0xFFFFFFFF:#x})")

        def save(self) -> None:
            _COMMIT(self._table[7])(self.pointer)

        def close(self) -> None:
            _RELEASE(self._table[2])(self.pointer)

    def _of_window(hwnd: int) -> PropertyStore:
        pointer = ctypes.c_void_p()
        shell32 = ctypes.windll.shell32
        shell32.SHGetPropertyStoreForWindow.argtypes = [wintypes.HWND, ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_void_p)]
        code = shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(_guid(_PROPERTY_STORE)), ctypes.byref(pointer))
        if code < 0:
            raise OSError(f"no property store for the window ({code & 0xFFFFFFFF:#x})")
        return PropertyStore(pointer)

    def _of_file(path: Path) -> PropertyStore:
        ctypes.windll.ole32.CoInitialize(None)
        pointer = ctypes.c_void_p()
        shell32 = ctypes.windll.shell32
        shell32.SHGetPropertyStoreFromParsingName.argtypes = [
            wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_void_p)]
        code = shell32.SHGetPropertyStoreFromParsingName(str(path), None, _GPS_READWRITE,
                                                         ctypes.byref(_guid(_PROPERTY_STORE)), ctypes.byref(pointer))
        if code < 0:
            raise OSError(f"no property store for {path} ({code & 0xFFFFFFFF:#x})")
        return PropertyStore(pointer)

    def set_process_id() -> None:
        """Windows groups a program's windows under this ID rather than under python's."""
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)

    def identify_window(hwnd: int, command: str, icon: Path) -> None:
        """Say what pinning this window means: pianoviz, its icon, and how to start it again."""
        store = _of_window(hwnd)
        try:
            store.set(ID, APP_ID)
            store.set(RELAUNCH_COMMAND, command)
            store.set(RELAUNCH_ICON, f"{icon},0")
            store.set(RELAUNCH_NAME, NAME)
            store.save()
        finally:
            store.close()

    def window_identity(hwnd: int) -> dict[str, str | None]:
        store = _of_window(hwnd)
        try:
            return {"id": store.get(ID), "command": store.get(RELAUNCH_COMMAND),
                    "icon": store.get(RELAUNCH_ICON), "name": store.get(RELAUNCH_NAME)}
        finally:
            store.close()

    def identify_shortcut(path: Path) -> None:
        """Give a .lnk file the app ID, so it and the running window are one taskbar button."""
        store = _of_file(path)
        try:
            store.set(ID, APP_ID)
            store.save()
        finally:
            store.close()

    def shortcut_id(path: Path) -> str | None:
        store = _of_file(path)
        try:
            return store.get(ID)
        finally:
            store.close()
else:  # nothing to do elsewhere
    def set_process_id() -> None: ...
    def identify_window(hwnd: int, command: str, icon: Path) -> None: ...
    def identify_shortcut(path: Path) -> None: ...
    def shortcut_id(path: Path) -> str | None:
        return None
    def window_identity(hwnd: int) -> dict[str, str | None]:
        return {}
