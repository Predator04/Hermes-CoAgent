"""Tests for the batch/chain endpoint, process-list filters, and compact /help."""
import sys
from pathlib import Path

import pytest
from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_mouse
import routes_process
import routes_help
import routes_ocr


def _mouse_client(monkeypatch):
    app = Flask(__name__)

    class State:
        emergency_stop = False

    routes_mouse.register_routes(app, State(), require_auth=lambda fn: fn)
    return app.test_client()


def test_chain_type_short_is_trivial_blocked(monkeypatch):
    c = _mouse_client(monkeypatch)
    r = c.post("/chain", json={"actions": [{"type": "type", "text": "7*6="}]})
    data = r.get_json()
    assert data["failed"] == 1
    assert data["results"][0] == {"status": "blocked", "reason": "trivial_keystroke_blocked"}


def test_chain_screenshot_step_and_summary(monkeypatch):
    monkeypatch.setattr(
        routes_ocr,
        "_screen_payload",
        lambda **kw: {"ok": True, "data": "abc", "format": "jpeg", "width": 100, "height": 50},
    )
    c = _mouse_client(monkeypatch)
    r = c.post("/chain", json={"actions": [
        {"type": "screenshot", "width": 800, "quality": 40},
    ]})
    data = r.get_json()
    assert data["status"] == "ok"
    assert data["count"] == 1
    assert data["requested"] == 1
    assert data["failed"] == 0
    assert data["halted"] is False
    assert data["results"][0]["format"] == "jpeg"
    assert data["results"][0]["width"] == 100


def test_chain_halt_on_error_stops_at_first_failure(monkeypatch):
    calls = []

    def fake_screenshot(**kw):
        calls.append("screenshot")
        return {"ok": True, "data": "x", "format": "png", "width": 10, "height": 10}

    monkeypatch.setattr(routes_ocr, "_screen_payload", fake_screenshot)
    c = _mouse_client(monkeypatch)
    r = c.post("/chain", json={
        "actions": [
            {"type": "type", "text": "hi"},        # blocked (len<=5)
            {"type": "screenshot", "width": 10},   # must NOT run
        ],
        "halt_on_error": True,
    })
    data = r.get_json()
    assert data["failed"] == 1
    assert data["halted"] is True
    assert data["count"] == 1
    assert calls == []  # screenshot never executed


def test_chain_continue_on_error_without_halt(monkeypatch):
    def fake_screenshot(**kw):
        return {"ok": True, "data": "x", "format": "png", "width": 10, "height": 10}

    monkeypatch.setattr(routes_ocr, "_screen_payload", fake_screenshot)
    c = _mouse_client(monkeypatch)
    r = c.post("/chain", json={
        "actions": [
            {"type": "type", "text": "hi"},
            {"type": "screenshot", "width": 10},
        ],
        "halt_on_error": False,
    })
    data = r.get_json()
    assert data["failed"] == 1
    assert data["halted"] is False
    assert data["count"] == 2


def test_focus_chain_step_requires_target(monkeypatch):
    r = routes_mouse._focus_chain_step({})
    # returns a (dict, 400) tuple
    assert isinstance(r, tuple)
    payload = r[0]
    assert r[1] == 400
    assert payload["status"] == "error"


def test_chain_actions_must_be_list(monkeypatch):
    c = _mouse_client(monkeypatch)
    r = c.post("/chain", json={"actions": "not-a-list"})
    assert r.status_code == 400


def test_process_filter_sort_limit_fields():
    procs = [
        {"name": "chrome.exe", "pid": 10, "cpu_percent": 5.0, "memory_mb": 500.0, "window_title": ""},
        {"name": "notepad.exe", "pid": 20, "cpu_percent": 1.0, "memory_mb": 50.0, "window_title": "hi"},
        {"name": "chrome.exe", "pid": 30, "cpu_percent": 20.0, "memory_mb": 300.0, "window_title": ""},
        {"name": "python.exe", "pid": 40, "cpu_percent": 3.0, "memory_mb": 100.0, "window_title": ""},
    ]
    # name filter
    out = routes_process._filter_processes(procs, name="chrome")
    assert [p["pid"] for p in out] == [10, 30]  # mem desc
    # sort by cpu desc
    out = routes_process._filter_processes(procs, sort="cpu", limit=2)
    assert [p["pid"] for p in out] == [30, 10]
    # sort by name asc
    out = routes_process._filter_processes(procs, sort="name")
    assert [p["name"] for p in out] == ["chrome.exe", "chrome.exe", "notepad.exe", "python.exe"]
    # fields projection
    out = routes_process._filter_processes(procs, fields="name,pid", limit=1)
    assert out[0] == {"name": "chrome.exe", "pid": 10}


def _help_client():
    app = Flask(__name__)

    class State:
        pass

    routes_help.register_routes(app, State(), require_auth=lambda fn: fn)
    return app.test_client()


def test_help_compact_returns_flat_endpoint_list():
    c = _help_client()
    full = c.get("/help").get_json()
    compact = c.get("/help?compact=true").get_json()
    assert compact["compact"] is True
    assert isinstance(compact["endpoints"], list)
    assert compact["count"] == len(compact["endpoints"])
    assert compact["count"] > 0
    for ep in compact["endpoints"]:
        assert set(ep) == {"method", "path", "desc"}
    # full remains unchanged (still has features + governance)
    assert "features" in full
    assert "governance" in full
