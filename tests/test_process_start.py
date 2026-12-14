"""Tests for /process/start wait_for_window real-window resolution (Task 4)."""
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_process


class FakeGov:
    def check_app(self, name):
        return (True, "")
    def check_budget(self, name):
        return (True, "")
    def record_block(self, *a, **k):
        pass


class FakeProc:
    pid = 4242


def _client(monkeypatch):
    monkeypatch.setattr(routes_process, "get_governor", lambda: FakeGov())
    monkeypatch.setattr(routes_process.subprocess, "Popen", lambda *a, **k: FakeProc())
    monkeypatch.setattr(routes_process, "_snapshot_top_windows", lambda: {})
    app = Flask(__name__)
    routes_process.register_routes(app, state=None, require_auth=lambda f: f)
    return app.test_client()


def _win(hwnd=200, pid=25120, title="Calculator"):
    return {"hwnd": hwnd, "pid": pid, "title": title,
            "rect": {"left": 0, "top": 0, "right": 400, "bottom": 300}}


# ── helper unit tests ─────────────────────────────────────────────────

def test_launched_name_strips_exe_and_dir():
    assert routes_process._launched_name(["calc.exe"]) == "calc"
    assert routes_process._launched_name([r"C:\Windows\System32\notepad.exe"]) == "notepad"
    assert routes_process._launched_name([]) == ""


def test_find_window_matches_by_process_tree(monkeypatch):
    monkeypatch.setattr(routes_process, "_pid_tree", lambda pid: {4242, 9999})
    monkeypatch.setattr(routes_process, "_snapshot_top_windows", lambda: {200: _win(pid=9999)})
    monkeypatch.setattr(routes_process, "_process_name", lambda pid: "some.exe")
    result = routes_process._find_window_after_launch({}, 4242, "calc", 1.0)
    assert result is not None and result["pid"] == 9999


def test_find_window_matches_by_process_name_when_pid_differs(monkeypatch):
    # UWP launcher stub: spawned pid 4242, window pid 25120 (different)
    monkeypatch.setattr(routes_process, "_pid_tree", lambda pid: {4242})
    monkeypatch.setattr(routes_process, "_snapshot_top_windows",
                        lambda: {200: _win(pid=25120, title="Calculator")})
    monkeypatch.setattr(routes_process, "_process_name", lambda pid: "calculatorapp.exe")
    result = routes_process._find_window_after_launch({}, 4242, "calc", 1.0)
    assert result is not None and result["pid"] == 25120


def test_find_window_matches_by_title_when_pid_differs(monkeypatch):
    monkeypatch.setattr(routes_process, "_pid_tree", lambda pid: {4242})
    monkeypatch.setattr(routes_process, "_snapshot_top_windows",
                        lambda: {200: _win(pid=25120, title="Calculator")})
    monkeypatch.setattr(routes_process, "_process_name", lambda pid: "unrelated.exe")
    result = routes_process._find_window_after_launch({}, 4242, "calc", 1.0)
    assert result is not None and result["hwnd"] == 200


def test_find_window_ignores_preexisting_windows(monkeypatch):
    # window 200 already existed before launch -> must not be matched
    before = {200: _win(pid=25120, title="Calculator")}
    monkeypatch.setattr(routes_process, "_pid_tree", lambda pid: {4242, 25120})
    monkeypatch.setattr(routes_process, "_snapshot_top_windows", lambda: dict(before))
    result = routes_process._find_window_after_launch(before, 4242, "calc", 0.2)
    assert result is None


def test_find_window_times_out_with_no_new_window(monkeypatch):
    monkeypatch.setattr(routes_process, "_pid_tree", lambda pid: {4242})
    monkeypatch.setattr(routes_process, "_snapshot_top_windows", lambda: {})
    monkeypatch.setattr(routes_process.time, "sleep", lambda s: None)
    result = routes_process._find_window_after_launch({}, 4242, "calc", 0.05)
    assert result is None


# ── route-level tests ─────────────────────────────────────────────────

def test_process_start_no_wait_window_preserves_old_shape(monkeypatch):
    c = _client(monkeypatch)
    r = c.post("/process/start", json={"path": "calc.exe"})
    assert r.status_code == 200
    data = r.get_json()
    assert data["status"] == "started"
    assert data["pid"] == 4242
    assert "window" not in data  # backward compatible


def test_process_start_with_wait_window_returns_window(monkeypatch):
    c = _client(monkeypatch)
    win = _win()
    monkeypatch.setattr(routes_process, "_find_window_after_launch", lambda *a, **k: win)
    r = c.post("/process/start", json={"path": "calc.exe", "wait_for_window": 5})
    assert r.status_code == 200
    data = r.get_json()
    assert data["window"]["hwnd"] == 200
    assert data["window"]["pid"] == 25120


def test_process_start_with_wait_window_returns_null_when_not_found(monkeypatch):
    c = _client(monkeypatch)
    monkeypatch.setattr(routes_process, "_find_window_after_launch", lambda *a, **k: None)
    r = c.post("/process/start", json={"path": "calc.exe", "wait_for_window": 5})
    data = r.get_json()
    assert data["window"] is None
    assert "window_reason" in data


def test_process_start_invalid_wait_for_window(monkeypatch):
    c = _client(monkeypatch)
    r = c.post("/process/start", json={"path": "calc.exe", "wait_for_window": "abc"})
    assert r.status_code == 400
