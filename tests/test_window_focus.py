"""Tests for /window/focus honesty and the /key/* foreground guards.

Task 1 of the Tailscale external-agent review: /window/focus used to return
{"status": "ok", "foreground_matches": false} while the target window was still
behind another window, so a following /key/type silently typed into the wrong
app. These tests pin the honest "focus_failed" status and the opt-in
require_foreground_title / require_foreground_pid guards (no keystrokes sent on
mismatch).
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
    def __init__(self):
        self.windows = []   # list of (hwnd, title, pid)
        self.fg_hwnd = 0

    def EnumWindows(self, cb, lparam):
        for hwnd, title, pid in list(self.windows):
            try:
                if not cb(hwnd, 0):
                    break
            except Exception:
                break
        return True

    def GetWindowTextLengthW(self, hwnd):
        for h, t, _p in self.windows:
            if h == hwnd:
                return len(t)
        return 0

    def GetWindowTextW(self, hwnd, buff, length):
        for h, t, _p in self.windows:
            if h == hwnd:
                buff.value = t
                return len(t)
        return 0

    def GetWindowThreadProcessId(self, hwnd, pid_ref):
        for h, _t, p in self.windows:
            if h == hwnd:
                if pid_ref is not None:
                    ctypes.cast(pid_ref, ctypes.POINTER(ctypes.c_ulong))[0] = p
                return 1000 + h  # fake thread id
        return 0

    def GetWindowRect(self, hwnd, rect):
        rect.left, rect.top, rect.right, rect.bottom = 0, 0, 800, 600
        return True

    def IsWindowVisible(self, hwnd):
        return True

    def GetForegroundWindow(self):
        return self.fg_hwnd

    def SetForegroundWindow(self, hwnd):
        return True

    def BringWindowToTop(self, hwnd):
        return True

    def ShowWindow(self, hwnd, cmd):
        return True

    def IsIconic(self, hwnd):
        return False

    def AttachThreadInput(self, a, b, attach):
        return True


class FakeKernel32:
    def GetCurrentThreadId(self):
        return 1

    def OpenProcess(self, *a, **k):
        return 0

    def QueryFullProcessImageNameW(self, *a, **k):
        return False

    def CloseHandle(self, h):
        return True


class FakeWindll:
    def __init__(self):
        self.user32 = FakeUser32()
        self.kernel32 = FakeKernel32()


def _client(monkeypatch):
    fake = FakeWindll()
    monkeypatch.setattr(ctypes, "windll", fake, raising=False)
    app = Flask(__name__)
    routes_mouse.register_routes(app, state=None, require_auth=lambda f: f)
    return app, app.test_client(), fake


def _fg(title="Notepad", pid=999, hwnd=111):
    return {"hwnd": hwnd, "title": title, "pid": pid, "proc": "notepad.exe",
            "rect": {"left": 0, "top": 0, "right": 800, "bottom": 600}}


# ── _foreground_guard unit tests ──────────────────────────────────────

def test_foreground_guard_noop_without_requirements(monkeypatch):
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg())
    ok, err = routes_mouse._foreground_guard({})
    assert ok and err is None


def test_foreground_guard_title_match_is_case_insensitive(monkeypatch):
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg(title="Calculator"))
    ok, err = routes_mouse._foreground_guard({"require_foreground_title": "calc"})
    assert ok and err is None


def test_foreground_guard_title_mismatch(monkeypatch):
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg(title="Notepad"))
    with Flask(__name__).app_context():
        ok, err = routes_mouse._foreground_guard({"require_foreground_title": "Calculator"})
    assert not ok
    resp, code = err
    assert code == 409
    data = resp.get_json()
    assert data["reason"] == "foreground_title_mismatch"
    assert data["keys_sent"] == 0
    assert data["foreground"]["title"] == "Notepad"


def test_foreground_guard_pid_mismatch(monkeypatch):
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg(pid=999))
    with Flask(__name__).app_context():
        ok, err = routes_mouse._foreground_guard({"require_foreground_pid": 123})
    assert not ok
    resp, code = err
    assert code == 409
    assert resp.get_json()["reason"] == "foreground_pid_mismatch"


def test_foreground_guard_pid_non_int(monkeypatch):
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg())
    with Flask(__name__).app_context():
        ok, err = routes_mouse._foreground_guard({"require_foreground_pid": "abc"})
    assert not ok
    resp, code = err
    assert code == 400


def test_foreground_guard_both_fields_must_match(monkeypatch):
    # title matches but pid does not → still blocks
    monkeypatch.setattr(routes_mouse, "_fg_window_info",
                        lambda: _fg(title="Calculator", pid=999))
    with Flask(__name__).app_context():
        ok, err = routes_mouse._foreground_guard(
            {"require_foreground_title": "Calculator", "require_foreground_pid": 123})
    assert not ok
    assert err[1] == 409


# ── /key/type and /key/press route guards ─────────────────────────────

def test_key_type_blocks_on_foreground_title_mismatch(monkeypatch):
    app, c, _fake = _client(monkeypatch)
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg(title="Notepad"))
    typed = {}
    monkeypatch.setattr(routes_mouse, "_type_unicode",
                        lambda text: typed.update(text=text) or {"success": True})
    r = c.post("/key/type", json={"text": "hello world", "require_foreground_title": "Calculator"})
    assert r.status_code == 409
    data = r.get_json()
    assert data["reason"] == "foreground_title_mismatch"
    assert data["keys_sent"] == 0
    assert "text" not in typed  # nothing was injected


def test_key_type_allows_on_foreground_title_match(monkeypatch):
    app, c, _fake = _client(monkeypatch)
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg(title="Calculator"))
    typed = {}
    monkeypatch.setattr(routes_mouse, "_type_unicode",
                        lambda text: typed.update(text=text) or {"success": True})
    r = c.post("/key/type", json={"text": "hello world", "require_foreground_title": "Calculator"})
    assert r.status_code == 200
    assert typed.get("text") == "hello world"


def test_key_press_blocks_on_foreground_pid_mismatch(monkeypatch):
    app, c, _fake = _client(monkeypatch)
    monkeypatch.setattr(routes_mouse, "_fg_window_info", lambda: _fg(pid=999))
    pressed = {}
    monkeypatch.setattr(routes_mouse.pyautogui, "hotkey",
                        lambda *keys: pressed.update(keys=keys))
    r = c.post("/key/press", json={"keys": ["ctrl", "c"], "require_foreground_pid": 123})
    assert r.status_code == 409
    assert "keys" not in pressed  # nothing was injected


# ── /window/focus honesty ─────────────────────────────────────────────

def test_window_focus_returns_focus_failed_when_not_foreground(monkeypatch):
    app, c, fake = _client(monkeypatch)
    fake.user32.windows = [(123, "Calculator", 456)]
    fake.user32.fg_hwnd = 999  # a different window is actually foreground
    monkeypatch.setattr(routes_mouse, "_activate_window_foreground", lambda hwnd: False)
    monkeypatch.setattr(routes_mouse, "_fg_window_info",
                        lambda: _fg(title="Some other window", pid=777, hwnd=999))
    r = c.post("/window/focus", json={"title": "Calculator"})
    assert r.status_code == 200
    data = r.get_json()
    assert data["status"] == "focus_failed"
    assert data["foreground_matches"] is False
    assert data["foreground"]["title"] == "Some other window"
    assert data["foreground"]["pid"] == 777


def test_window_focus_returns_ok_when_foreground_confirmed(monkeypatch):
    app, c, fake = _client(monkeypatch)
    fake.user32.windows = [(123, "Calculator", 456)]
    fake.user32.fg_hwnd = 123  # target is actually foreground
    monkeypatch.setattr(routes_mouse, "_activate_window_foreground", lambda hwnd: True)
    monkeypatch.setattr(routes_mouse, "_fg_window_info",
                        lambda: _fg(title="Calculator", pid=456, hwnd=123))
    r = c.post("/window/focus", json={"title": "Calculator"})
    assert r.status_code == 200
    data = r.get_json()
    assert data["status"] == "ok"
    assert data["foreground_matches"] is True
    assert data["hwnd"] == 123


def test_window_focus_404_when_no_match(monkeypatch):
    app, c, fake = _client(monkeypatch)
    fake.user32.windows = [(123, "Calculator", 456)]
    r = c.post("/window/focus", json={"title": "Definitely Not Open"})
    assert r.status_code == 404


# ── _activate_window_foreground helper ────────────────────────────────

def test_activate_window_foreground_returns_true_when_foreground(monkeypatch):
    fake = FakeWindll()
    fake.user32.fg_hwnd = 0
    monkeypatch.setattr(ctypes, "windll", fake, raising=False)

    def _set_fg(hwnd):
        fake.user32.fg_hwnd = hwnd
        return True

    fake.user32.SetForegroundWindow = _set_fg
    assert routes_mouse._activate_window_foreground(123) is True
    assert fake.user32.fg_hwnd == 123


def test_activate_window_foreground_returns_false_when_never_foreground(monkeypatch):
    fake = FakeWindll()
    fake.user32.fg_hwnd = 999  # never becomes 123
    fake.user32.SetForegroundWindow = lambda hwnd: True  # ignored
    fake.user32.GetWindowThreadProcessId = lambda hwnd, ref: 0  # no threads to attach
    monkeypatch.setattr(ctypes, "windll", fake, raising=False)
    assert routes_mouse._activate_window_foreground(123) is False
