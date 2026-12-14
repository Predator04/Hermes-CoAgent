"""Tests for the read-only GET /session/snapshot endpoint."""
import sys
from pathlib import Path
from types import SimpleNamespace

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_session
import routes_mouse


def _windows():
    return [
        {"hwnd": 1, "pid": 100, "title": "Notepad", "visible": True, "minimized": False,
         "maximized": False, "foreground": True, "class_name": "Notepad",
         "rect": {"left": 0, "top": 0, "right": 800, "bottom": 600}},
        {"hwnd": 2, "pid": 200, "title": "Calculator", "visible": True, "minimized": False,
         "maximized": False, "foreground": False, "class_name": "Calc",
         "rect": {"left": 100, "top": 100, "right": 500, "bottom": 400}},
    ]


def test_session_snapshot(monkeypatch):
    monkeypatch.setattr(routes_session, "_enumerate_session_windows", _windows)
    monkeypatch.setattr(routes_session, "_pid_names",
                        lambda pids: {100: "notepad.exe", 200: "calc.exe"})
    monkeypatch.setattr(routes_mouse, "_fg_window_info",
                        lambda: {"hwnd": 1, "title": "Notepad", "pid": 100, "proc": "notepad.exe"})
    app = Flask(__name__)
    routes_session.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    d = app.test_client().get("/session/snapshot").get_json()
    assert d["ok"] is True
    assert d["window_count"] == 2
    assert d["app_count"] == 2
    assert d["windows"][0]["proc"] == "notepad.exe"
    assert d["foreground"]["title"] == "Notepad"
    assert any(a["name"] == "calc.exe" for a in d["apps"])
