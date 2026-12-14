"""Tests for state diffing/ETag: screenshot etag + /screen/hash + window list since-diff."""
import ctypes
import io
import sys
from pathlib import Path

import pytest
from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_mouse
import routes_ocr

Image = pytest.importorskip("PIL.Image")


def _png_bytes(w=40, h=30):
    img = Image.new("RGB", (w, h), "white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class FakeUser32:
    def __init__(self, windows, fg=1):
        self.windows = windows
        self.fg = fg

    def _get(self, h):
        return next((w for w in self.windows if w["hwnd"] == h), None)

    def EnumWindows(self, cb, lp):
        for w in list(self.windows):
            if not cb(w["hwnd"], 0):
                break
        return True

    def GetWindowTextLengthW(self, h):
        w = self._get(h)
        return len(w["title"]) if w else 0

    def GetWindowTextW(self, h, b, l):
        w = self._get(h)
        if w:
            b.value = w["title"]
        return 0

    def GetWindowThreadProcessId(self, h, r):
        w = self._get(h)
        if w and r is not None:
            ctypes.cast(r, ctypes.POINTER(ctypes.c_ulong))[0] = w["pid"]
        return 0

    def GetWindowRect(self, h, r):
        w = self._get(h)
        if w:
            rr = ctypes.cast(r, ctypes.POINTER(ctypes.wintypes.RECT))[0]
            rr.left, rr.top, rr.right, rr.bottom = w["rect"]
        return True

    def IsWindowVisible(self, h):
        return bool(self._get(h) and self._get(h)["visible"])

    def IsIconic(self, h):
        return bool(self._get(h) and self._get(h).get("minimized"))

    def IsZoomed(self, h):
        return bool(self._get(h) and self._get(h).get("maximized"))

    def GetClassNameW(self, h, b, c):
        w = self._get(h)
        if w:
            b.value = w["cls"]
        return 0

    def GetForegroundWindow(self):
        return self.fg


class FakeWindll:
    def __init__(self, windows, fg=1):
        self.user32 = FakeUser32(windows, fg)


def _win(hwnd, title, pid=100, cls="Notepad"):
    return {"hwnd": hwnd, "title": title, "pid": pid, "visible": True,
            "minimized": False, "maximized": False, "cls": cls,
            "rect": (0, 0, 500, 500)}


def test_window_state_hash_deterministic_and_sensitive():
    a = [{"hwnd": 1, "title": "A", "rect": {"left": 0, "top": 0}}]
    b = [{"hwnd": 1, "title": "A", "rect": {"left": 0, "top": 0}}]
    assert routes_mouse._window_state_hash(a) == routes_mouse._window_state_hash(b)
    c = [{"hwnd": 2, "title": "A", "rect": {"left": 0, "top": 0}}]
    assert routes_mouse._window_state_hash(a) != routes_mouse._window_state_hash(c)


def test_window_list_since_diff(monkeypatch):
    routes_mouse._WINDOW_SNAPSHOTS.clear()
    base = [_win(1, "App A"), _win(2, "App B")]
    monkeypatch.setattr(ctypes, "windll", FakeWindll(base, fg=1), raising=False)
    app = Flask(__name__)
    routes_mouse.register_routes(app, None, require_auth=lambda f: f)
    c = app.test_client()

    etag = c.get("/window/list").get_json()["etag"]

    # unchanged state -> changed false, no diff
    r2 = c.get(f"/window/list?since={etag}").get_json()
    assert r2["changed"] is False
    assert r2["added"] == [] and r2["removed"] == []

    # add a window -> changed true, diff shows it
    base.append(_win(3, "App C"))
    r3 = c.get(f"/window/list?since={etag}").get_json()
    assert r3["changed"] is True
    assert [w["hwnd"] for w in r3["added"]] == [3]
    assert r3["removed"] == []

    # If-None-Match on the current state -> 304
    cur = c.get("/window/list").get_json()["etag"]
    r4 = c.get("/window/list", headers={"If-None-Match": cur})
    assert r4.status_code == 304


def test_window_list_since_unknown_token(monkeypatch):
    routes_mouse._WINDOW_SNAPSHOTS.clear()
    monkeypatch.setattr(ctypes, "windll", FakeWindll([_win(1, "A")], fg=1), raising=False)
    app = Flask(__name__)
    routes_mouse.register_routes(app, None, require_auth=lambda f: f)
    c = app.test_client()
    r = c.get('/window/list?since="bogus"').get_json()
    assert r["changed"] is True
    assert "diff_note" in r
    assert "windows" in r  # full list still returned


def test_screen_base64_etag_and_304(monkeypatch):
    png = _png_bytes()
    monkeypatch.setattr(routes_ocr, "_capture_raw", lambda force=False, monitor_index=0: png)
    app = Flask(__name__)

    class State:
        pass

    routes_ocr.register_routes(app, State(), require_auth=lambda f: f)
    c = app.test_client()
    r = c.get("/screen/base64").get_json()
    assert "etag" in r
    r2 = c.get("/screen/base64", headers={"If-None-Match": r["etag"]})
    assert r2.status_code == 304


def test_screen_hash_changed_flag(monkeypatch):
    png = _png_bytes()
    monkeypatch.setattr(routes_ocr, "_capture_raw", lambda force=False, monitor_index=0: png)
    app = Flask(__name__)

    class State:
        pass

    routes_ocr.register_routes(app, State(), require_auth=lambda f: f)
    c = app.test_client()
    r1 = c.get("/screen/hash").get_json()
    assert r1["ok"] is True and "etag" in r1
    assert r1["changed"] is True  # no since -> always "changed"
    r2 = c.get(f"/screen/hash?since={r1['etag']}").get_json()
    assert r2["changed"] is False
