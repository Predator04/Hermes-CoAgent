"""Tests for the ghost cursor overlay routes (routes_ghost.py).

Exercises the HTTP surface and SSE broadcasts without spinning up the native
Win32 overlay thread (which would pop a transparent window + depend on a
desktop session).
"""
import functools
import sys
from pathlib import Path

from flask import Flask, jsonify, request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_ghost
import shared


def _auth(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if request.headers.get("Authorization") != "Bearer test-token":
            return jsonify({"error": "Unauthorized"}), 401
        return fn(*args, **kwargs)
    return wrapper


def _allow(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)
    return wrapper


def _client(monkeypatch, require_auth=_allow):
    # Keep the native overlay thread out of tests.
    monkeypatch.setattr(routes_ghost, "_ensure_overlay", lambda: None)
    routes_ghost._GHOST_STATE.update({
        "visible": False, "x": 0, "y": 0,
        "agent": None, "intent": None, "monitor": None,
    })
    app = Flask(__name__)

    class State:
        pass

    routes_ghost.register_routes(app, State(), require_auth)
    return app.test_client()


def _capture_sse(monkeypatch):
    events = []
    monkeypatch.setattr(routes_ghost, "sse_broadcast",
                        lambda ev, data: events.append((ev, data)))
    return events


def test_initial_state_is_hidden(monkeypatch):
    client = _client(monkeypatch)
    state = client.get("/ghost/state").get_json()
    assert state["visible"] is False
    assert state["agent"] is None
    assert state["intent"] is None


def test_move_updates_state_and_broadcasts(monkeypatch):
    client = _client(monkeypatch)
    events = _capture_sse(monkeypatch)

    r = client.post("/ghost/move", json={"x": 640, "y": 360, "agent": "muse"})
    assert r.status_code == 200
    body = r.get_json()
    assert body == {
        "visible": True, "x": 640, "y": 360, "agent": "muse",
        "intent": None, "monitor": None,
    }

    kinds = [e[0] for e in events]
    assert "ghost_show" in kinds
    assert "ghost_move" in kinds
    move = next(d for k, d in events if k == "ghost_move")
    assert move["agent"] == "muse" and move["x"] == 640 and move["y"] == 360


def test_second_move_does_not_re_emit_ghost_show(monkeypatch):
    client = _client(monkeypatch)
    client.post("/ghost/move", json={"x": 1, "y": 2, "agent": "hermes"})

    events = _capture_sse(monkeypatch)
    r = client.post("/ghost/move", json={"x": 3, "y": 4, "agent": "hermes"})
    assert r.status_code == 200
    kinds = [e[0] for e in events]
    assert kinds == ["ghost_move"]


def test_move_requires_coords(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/ghost/move", json={"agent": "muse"})
    assert r.status_code == 400
    body = r.get_json()
    assert body["ok"] is False
    assert body["code"] == "BAD_COORDS"
    assert body["http"] == 400


def test_intent_sets_tag_and_broadcasts(monkeypatch):
    client = _client(monkeypatch)
    events = _capture_sse(monkeypatch)

    r = client.post("/ghost/intent", json={
        "x": 100, "y": 200, "agent": "claude",
        "action": "click", "label": "the Save button",
    })
    assert r.status_code == 200
    body = r.get_json()
    assert body["visible"] is True
    assert body["agent"] == "claude"
    assert body["intent"] == {"action": "click", "label": "the Save button"}

    intent_events = [d for k, d in events if k == "ghost_intent"]
    assert len(intent_events) == 1
    e = intent_events[0]
    assert e["agent"] == "claude"
    assert e["action"] == "click"
    assert e["label"] == "the Save button"
    assert e["x"] == 100 and e["y"] == 200


def test_intent_requires_action_or_label(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/ghost/intent", json={"x": 1, "y": 2, "agent": "muse"})
    assert r.status_code == 400
    body = r.get_json()
    assert body["code"] == "BAD_INTENT"
    assert body["ok"] is False


def test_move_clears_pending_intent(monkeypatch):
    client = _client(monkeypatch)
    client.post("/ghost/intent", json={"x": 10, "y": 20, "action": "click",
                                       "label": "x", "agent": "muse"})
    r = client.post("/ghost/move", json={"x": 99, "y": 88, "agent": "muse"})
    assert r.status_code == 200
    assert r.get_json()["intent"] is None


def test_clear_hides_and_broadcasts_hide(monkeypatch):
    client = _client(monkeypatch)
    client.post("/ghost/move", json={"x": 5, "y": 5, "agent": "hermes"})

    events = _capture_sse(monkeypatch)
    r = client.post("/ghost/clear")
    assert r.status_code == 200
    body = r.get_json()
    assert body["visible"] is False
    assert body["intent"] is None

    kinds = [e[0] for e in events]
    assert kinds == ["ghost_hide"]
    assert events[0][1]["agent"] == "hermes"


def test_clear_when_already_hidden_does_not_broadcast(monkeypatch):
    client = _client(monkeypatch)
    events = _capture_sse(monkeypatch)
    r = client.post("/ghost/clear")
    assert r.status_code == 200
    assert events == []


def test_agent_from_x_agent_header(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/ghost/move", json={"x": 1, "y": 2},
                    headers={"X-Agent": "hermes"})
    assert r.status_code == 200
    assert r.get_json()["agent"] == "hermes"


def test_routes_enforce_auth(monkeypatch):
    client = _client(monkeypatch, require_auth=_auth)
    assert client.get("/ghost/state").status_code == 401
    assert client.post("/ghost/move", json={"x": 1, "y": 2}).status_code == 401
    assert client.post("/ghost/clear").status_code == 401


def test_agent_color_mapping():
    # muse->rainbow slot, hermes->green, claude->blue, human->amber
    assert routes_ghost._agent_color_rgb("muse") == routes_ghost.GHOST_RGB["rainbow"]
    assert routes_ghost._agent_color_rgb("hermes") == routes_ghost.GHOST_RGB["green"]
    assert routes_ghost._agent_color_rgb("claude") == routes_ghost.GHOST_RGB["blue"]
    assert routes_ghost._agent_color_rgb("human") == routes_ghost.GHOST_RGB["amber"]
    assert routes_ghost._agent_color_rgb(None) == routes_ghost.GHOST_RGB["rainbow"]


def test_sse_broadcast_uses_shared(monkeypatch):
    # Confirms the module-level sse_broadcast is the one from shared.* (so it
    # routes through the single SSE bus rather than a parallel one).
    assert routes_ghost.sse_broadcast is shared.sse_broadcast
