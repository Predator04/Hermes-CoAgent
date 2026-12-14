"""Tests for the unified POST /wait endpoint."""
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_wait


def _app():
    app = Flask(__name__)
    routes_wait.register_routes(app, None, require_auth=lambda f: f)
    return app


def test_wait_window_match_immediate(monkeypatch):
    monkeypatch.setattr(routes_wait, "_window_matches",
                        lambda d: {"hwnd": 1, "title": "Calculator", "pid": 2})
    d = _app().test_client().post(
        "/wait", json={"condition": "window", "title": "Calculator", "timeout_ms": 5000}
    ).get_json()
    assert d["matched"] is True
    assert d["condition"] == "window"
    assert d["window"]["title"] == "Calculator"


def test_wait_window_timeout(monkeypatch):
    monkeypatch.setattr(routes_wait, "_window_matches", lambda d: None)
    d = _app().test_client().post(
        "/wait", json={"condition": "window", "title": "Nope", "timeout_ms": 1000, "interval_ms": 50}
    ).get_json()
    assert d["matched"] is False
    assert d["condition"] == "window"
    assert d["timeout_ms"] == 1000


def test_wait_bad_condition():
    d = _app().test_client().post(
        "/wait", json={"condition": "unicorn", "title": "x"}
    ).get_json()
    assert d["ok"] is False
    assert d["code"] == "BAD_WAIT_CONDITION"


def test_wait_window_missing_title():
    d = _app().test_client().post(
        "/wait", json={"condition": "window"}
    ).get_json()
    assert d["ok"] is False
    assert d["http"] == 400


def test_wait_condition_inferred(monkeypatch):
    monkeypatch.setattr(routes_wait, "_window_matches",
                        lambda d: {"hwnd": 7, "title": "Inferred", "pid": 8})
    d = _app().test_client().post(
        "/wait", json={"title": "Inferred", "timeout_ms": 3000}
    ).get_json()
    assert d["matched"] is True
    assert d["condition"] == "window"
