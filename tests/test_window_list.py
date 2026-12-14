"""Tests for /window/list agent-friendly filtering (Task 3).

Default returns visible, on-screen, real top-level windows (taskbar/Alt-Tab
recognizable); helper classes, minimized, titleless, and zero-size windows are
excluded. ?all=true (and ?visible=false) returns everything. Every entry gets
foreground/minimized/maximized flags, z_order, and class_name, while keeping
hwnd/pid/rect/title/visible.
"""
import sys
import ctypes
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_mouse


class FakeUser32:
    def __init__(self, windows, fg_hwnd):
        # windows: list of dicts in z-order (top-most first)
        self.windows = windows
        self.fg_hwnd = fg_hwnd

    def _get(self, hwnd):
        for w in self.windows:
            if w["hwnd"] == hwnd:
                return w
        return None

    def EnumWindows(self, cb, lp):
        for w in list(self.windows):
            try:
                if not cb(w["hwnd"], 0):
                    break
            except Exception:
                break
        return True

    def GetWindowTextLengthW(self, hwnd):
        w = self._get(hwnd)
        return len(w["title"]) if w else 0

    def GetWindowTextW(self, hwnd, buff, length):
        w = self._get(hwnd)
        if w:
            buff.value = w["title"]
        return 0

    def GetWindowThreadProcessId(self, hwnd, pid_ref):
        w = self._get(hwnd)
        if w and pid_ref is not None:
            ctypes.cast(pid_ref, ctypes.POINTER(ctypes.c_ulong))[0] = w["pid"]
        return 1000 + hwnd if w else 0

    def GetWindowRect(self, hwnd, rect_ref):
        w = self._get(hwnd)
        if w:
            r = ctypes.cast(rect_ref, ctypes.POINTER(ctypes.wintypes.RECT))[0]
            r.left, r.top, r.right, r.bottom = w["rect"]
        return True

    def IsWindowVisible(self, hwnd):
        w = self._get(hwnd)
        return bool(w and w["visible"])

    def IsIconic(self, hwnd):
        w = self._get(hwnd)
        return bool(w and w["minimized"])

    def IsZoomed(self, hwnd):
        w = self._get(hwnd)
        return bool(w and w["maximized"])

    def GetClassNameW(self, hwnd, buff, count):
        w = self._get(hwnd)
        if w:
            buff.value = w["cls"]
        return 0

    def GetForegroundWindow(self):
        return self.fg_hwnd


class FakeWindll:
    def __init__(self, windows, fg_hwnd):
        self.user32 = FakeUser32(windows, fg_hwnd)


def _windows():
    return [
        {"hwnd": 1, "title": "Foreground App", "pid": 101, "visible": True,
         "minimized": False, "maximized": False, "cls": "Notepad", "rect": (100, 100, 900, 700)},
        {"hwnd": 2, "title": "Normal Window", "pid": 102, "visible": True,
         "minimized": False, "maximized": True, "cls": "Chrome_WidgetWin_1", "rect": (0, 0, 1920, 1080)},
        {"hwnd": 3, "title": "Minimized", "pid": 103, "visible": True,
         "minimized": True, "maximized": False, "cls": "Notepad", "rect": (-32000, -32000, -31600, -31700)},
        {"hwnd": 4, "title": "Invisible Helper", "pid": 104, "visible": False,
         "minimized": False, "maximized": False, "cls": "Notepad", "rect": (0, 0, 100, 100)},
        {"hwnd": 5, "title": "GDI Window", "pid": 105, "visible": True,
         "minimized": False, "maximized": False, "cls": "GDI+ Hook Window Class", "rect": (0, 0, 100, 100)},
        {"hwnd": 6, "title": "PopupHost", "pid": 106, "visible": True,
         "minimized": False, "maximized": False, "cls": "PopupHost", "rect": (0, 0, 0, 0)},
        {"hwnd": 7, "title": "", "pid": 107, "visible": True,
         "minimized": False, "maximized": False, "cls": "SomeClass", "rect": (0, 0, 100, 100)},
    ]


def _client(monkeypatch, fg_hwnd=1):
    fake = FakeWindll(_windows(), fg_hwnd)
    monkeypatch.setattr(ctypes, "windll", fake, raising=False)
    app = Flask(__name__)
    routes_mouse.register_routes(app, state=None, require_auth=lambda f: f)
    return app.test_client()


def _titles(r):
    return [w["title"] for w in r.get_json()["windows"]]


def test_window_list_default_filters_junk(monkeypatch):
    c = _client(monkeypatch)
    r = c.get("/window/list")
    assert r.status_code == 200
    data = r.get_json()
    assert data["count"] == 2  # only foreground + normal window
    assert _titles(r) == ["Foreground App", "Normal Window"]


def test_window_list_default_marks_single_foreground(monkeypatch):
    c = _client(monkeypatch)
    r = c.get("/window/list")
    fg = [w for w in r.get_json()["windows"] if w["foreground"]]
    assert len(fg) == 1
    assert fg[0]["hwnd"] == 1


def test_window_list_all_true_returns_everything(monkeypatch):
    c = _client(monkeypatch)
    r = c.get("/window/list?all=true")
    assert r.get_json()["count"] == 7


def test_window_list_visible_false_alias(monkeypatch):
    c = _client(monkeypatch)
    r = c.get("/window/list?visible=false")
    assert r.get_json()["count"] == 7


def test_window_list_entries_have_new_fields_and_keep_old(monkeypatch):
    c = _client(monkeypatch)
    r = c.get("/window/list?all=true")
    w = r.get_json()["windows"][0]
    for field in ("hwnd", "pid", "rect", "title", "visible"):
        assert field in w
    for field in ("foreground", "minimized", "maximized", "z_order", "class_name"):
        assert field in w


def test_window_list_z_order_preserved(monkeypatch):
    c = _client(monkeypatch)
    r = c.get("/window/list?all=true")
    ws = r.get_json()["windows"]
    zorders = [w["z_order"] for w in ws]
    assert zorders == list(range(len(ws)))
    assert ws[0]["hwnd"] == 1  # top-most first


def test_window_list_minimized_flagged_in_all(monkeypatch):
    c = _client(monkeypatch)
    r = c.get("/window/list?all=true")
    by_hwnd = {w["hwnd"]: w for w in r.get_json()["windows"]}
    assert by_hwnd[3]["minimized"] is True
    assert by_hwnd[5]["class_name"] == "GDI+ Hook Window Class"


def test_window_list_filters_shell_and_helper_windows(monkeypatch):
    windows = [
        {"hwnd": 1, "title": "Program Manager", "pid": 101, "visible": True,
         "minimized": False, "maximized": False, "cls": "Progman", "rect": (0, 0, 1920, 1080)},
        {"hwnd": 2, "title": "io.getgrass.desktop-siw", "pid": 102, "visible": True,
         "minimized": False, "maximized": False, "cls": "Tauri Window", "rect": (0, 0, 400, 300)},
        {"hwnd": 3, "title": "Shell Worker", "pid": 103, "visible": True,
         "minimized": False, "maximized": False, "cls": "WorkerW", "rect": (0, 0, 1920, 1080)},
        {"hwnd": 4, "title": "Real App", "pid": 104, "visible": True,
         "minimized": False, "maximized": False, "cls": "Chrome_WidgetWin_1", "rect": (100, 100, 900, 700)},
        {"hwnd": 5, "title": "Grass", "pid": 105, "visible": True,
         "minimized": False, "maximized": False, "cls": "Tauri Window", "rect": (0, 0, 800, 600)},
    ]
    fake = FakeWindll(windows, fg_hwnd=4)
    monkeypatch.setattr(ctypes, "windll", fake, raising=False)
    app = Flask(__name__)
    routes_mouse.register_routes(app, state=None, require_auth=lambda f: f)
    c = app.test_client()

    # Default: shell (Progman/WorkerW) + helper title (io.getgrass.desktop-siw)
    # filtered out; the legitimate "Grass" Tauri window is kept.
    r = c.get("/window/list")
    assert [w["title"] for w in r.get_json()["windows"]] == ["Real App", "Grass"]

    # ?all=true returns everything, unchanged.
    r = c.get("/window/list?all=true")
    assert r.get_json()["count"] == 5
