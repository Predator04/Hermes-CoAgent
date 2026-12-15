"""Tests for the narrator module: /narrate API + history + bubble state."""
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_narrator


def _app(monkeypatch=None):
    # Stub the ctypes overlay so tests stay platform-independent.
    if monkeypatch is not None:
        def _fake_show(agent, what, why):
            with routes_narrator._BUBBLE_LOCK:
                routes_narrator._BUBBLE_STATE["agent"] = agent or "unknown"
                routes_narrator._BUBBLE_STATE["text"] = what or ""
                routes_narrator._BUBBLE_STATE["why"] = why or ""
                routes_narrator._BUBBLE_STATE["visible"] = True
                return dict(routes_narrator._BUBBLE_STATE)

        def _fake_hide():
            with routes_narrator._BUBBLE_LOCK:
                routes_narrator._BUBBLE_STATE["visible"] = False
                return dict(routes_narrator._BUBBLE_STATE)

        monkeypatch.setattr(routes_narrator, "_bubble_show", _fake_show)
        monkeypatch.setattr(routes_narrator, "_bubble_hide", _fake_hide)

    # Reset in-memory state so one test can't leak into the next.
    routes_narrator._HISTORY.clear()
    with routes_narrator._BUBBLE_LOCK:
        routes_narrator._BUBBLE_STATE.update(
            visible=False, text="", agent="unknown", why="", last_shown=0.0
        )

    app = Flask(__name__)
    routes_narrator.register_routes(app, type("S", (), {})(), require_auth=lambda f: f)
    return app


def test_narrate_posts_entry_and_history(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate", json={"agent": "muse", "what": "opening Notepad",
                                 "why": "user asked"})
    d = r.get_json()
    assert d["ok"] is True
    entry = d["entry"]
    assert entry["agent"] == "muse"
    assert entry["what"] == "opening Notepad"
    assert entry["why"] == "user asked"
    assert isinstance(entry["ts"], float)

    hist = c.get("/narrate/history").get_json()
    assert hist["ok"] is True
    assert hist["count"] == 1
    assert hist["entries"][-1]["what"] == "opening Notepad"


def test_narrate_current_tracks_latest(monkeypatch):
    c = _app(monkeypatch).test_client()
    # Empty state returns an empty entry.
    cur0 = c.get("/narrate/current").get_json()
    assert cur0["ok"] is True
    assert cur0["entry"] == {}

    c.post("/narrate", json={"agent": "hermes", "what": "first", "why": ""})
    c.post("/narrate", json={"agent": "claude", "what": "second", "why": "newer"})
    cur = c.get("/narrate/current").get_json()
    assert cur["entry"]["what"] == "second"
    assert cur["entry"]["agent"] == "claude"


def test_narrate_defaults_agent_from_header(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate", json={"what": "no agent in body"},
               headers={"X-Agent": "Hermes"})
    assert r.get_json()["entry"]["agent"] == "hermes"


def test_narrate_requires_what(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate", json={"agent": "muse", "what": ""})
    assert r.status_code == 400
    body = r.get_json()
    assert body["ok"] is False
    assert body["code"] == "MISSING_PARAM"


def test_narrate_history_limit(monkeypatch):
    c = _app(monkeypatch).test_client()
    for i in range(5):
        c.post("/narrate", json={"agent": "muse", "what": f"step-{i}"})
    r = c.get("/narrate/history?limit=3").get_json()
    assert r["count"] == 3
    assert [e["what"] for e in r["entries"]] == ["step-2", "step-3", "step-4"]


def test_narrate_history_deque_bounded(monkeypatch):
    # The deque's maxlen bounds history regardless of request count.
    c = _app(monkeypatch).test_client()
    for i in range(routes_narrator._HISTORY_MAX + 20):
        c.post("/narrate", json={"agent": "muse", "what": f"n-{i}"})
    r = c.get("/narrate/history?limit=500").get_json()
    assert r["count"] == routes_narrator._HISTORY_MAX


def test_bubble_show_hide_state(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/show", json={"agent": "claude", "what": "reading file",
                                      "why": "diagnose bug"}).get_json()
    assert r["ok"] is True
    assert r["bubble"]["visible"] is True
    assert r["bubble"]["agent"] == "claude"
    assert r["bubble"]["text"] == "reading file"

    g = c.get("/narrate/bubble").get_json()
    assert g["visible"] is True
    assert g["agent"] == "claude"
    assert g["text"] == "reading file"

    h = c.post("/narrate/hide").get_json()
    assert h["ok"] is True
    assert h["bubble"]["visible"] is False

    g2 = c.get("/narrate/bubble").get_json()
    assert g2["visible"] is False


def test_bubble_show_requires_what(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/show", json={"agent": "muse"})
    assert r.status_code == 400
    body = r.get_json()
    assert body["ok"] is False
    assert body["code"] == "MISSING_PARAM"


def test_narrate_broadcasts_sse(monkeypatch):
    seen = []
    monkeypatch.setattr(routes_narrator, "sse_broadcast",
                        lambda ev, data: seen.append((ev, data)))
    c = _app(monkeypatch).test_client()
    c.post("/narrate", json={"agent": "muse", "what": "ping"})
    assert ("narration", seen[0][1]) == ("narration", seen[0][1])  # tuple shape
    assert seen[0][0] == "narration"
    assert seen[0][1]["what"] == "ping"
    assert seen[0][1]["agent"] == "muse"
