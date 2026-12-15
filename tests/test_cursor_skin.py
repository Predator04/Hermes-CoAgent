"""Tests for the agent cursor-skin module (routes_cursor_skin.py).

Exercises activate/deactivate state transitions and the ShowCursor balance
counter (double-activate / double-release must NOT leave the real cursor
permanently hidden). Mocks the Win32 ShowCursor call and the native overlay
thread so no real window is created and no desktop session is required.
"""
import functools
import sys
from pathlib import Path

from flask import Flask, jsonify, request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_cursor_skin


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


def _reset():
    """Return the module to a known, inert state between tests."""
    with routes_cursor_skin._SKIN_LOCK:
        routes_cursor_skin._SKIN_STATE.update({
            "enabled": False, "agent": None, "color": None,
        })
        routes_cursor_skin._HIDDEN_COUNT[0] = 0


def _mock_showcursor(monkeypatch):
    """Replace _hide_real_cursor / _show_real_cursor with pure in-memory
    stand-ins that still enforce the balance semantics.

    This lets tests inspect the counter without needing a real user32.
    """
    def fake_hide():
        with routes_cursor_skin._SKIN_LOCK:
            if routes_cursor_skin._HIDDEN_COUNT[0] > 0:
                return
            routes_cursor_skin._HIDDEN_COUNT[0] = 1

    def fake_show():
        with routes_cursor_skin._SKIN_LOCK:
            if routes_cursor_skin._HIDDEN_COUNT[0] <= 0:
                return
            routes_cursor_skin._HIDDEN_COUNT[0] = 0

    monkeypatch.setattr(routes_cursor_skin, "_hide_real_cursor", fake_hide)
    monkeypatch.setattr(routes_cursor_skin, "_show_real_cursor", fake_show)


def _client(monkeypatch, require_auth=_allow):
    _reset()
    _mock_showcursor(monkeypatch)
    # Keep the native overlay thread out of tests.
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    app = Flask(__name__)

    class State:
        pass

    routes_cursor_skin.register_routes(app, State(), require_auth)
    return app.test_client()


# ---------------------------------------------------------------------------
# State-level activate / deactivate
# ---------------------------------------------------------------------------

def test_activate_sets_enabled_and_color(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    s = routes_cursor_skin.activate("claude")
    assert s["enabled"] is True
    assert s["agent"] == "claude"
    # claude -> blue per routes_presence.AGENT_COLORS
    assert s["color"] == "blue"


def test_activate_muse_resolves_rainbow(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    s = routes_cursor_skin.activate("muse")
    assert s["color"] == "rainbow"


def test_activate_unknown_agent_falls_back_to_rainbow(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    s = routes_cursor_skin.activate("nobody-here")
    # routes_presence.AGENT_COLORS default for unknown agents is "rainbow"
    assert s["color"] == "rainbow"


def test_deactivate_clears_state(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    routes_cursor_skin.activate("hermes")
    s = routes_cursor_skin.deactivate()
    assert s["enabled"] is False
    assert s["agent"] is None
    assert s["color"] is None


# ---------------------------------------------------------------------------
# ShowCursor balance -- the critical invariant
# ---------------------------------------------------------------------------

def test_activate_hides_cursor_once(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 0
    routes_cursor_skin.activate("claude")
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 1


def test_double_activate_does_not_stack_hides(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    routes_cursor_skin.activate("claude")
    routes_cursor_skin.activate("claude")
    routes_cursor_skin.activate("muse")
    # One outstanding hide no matter how many activates fired.
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 1


def test_deactivate_restores_cursor(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    routes_cursor_skin.activate("claude")
    routes_cursor_skin.deactivate()
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 0


def test_double_deactivate_is_idempotent(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    routes_cursor_skin.activate("claude")
    routes_cursor_skin.deactivate()
    routes_cursor_skin.deactivate()
    routes_cursor_skin.deactivate()
    # Counter must NOT go negative -- the operator's cursor would be permanently
    # over-shown otherwise, and the next activate's -1 wouldn't hide it.
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 0


def test_deactivate_without_activate_is_noop(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    routes_cursor_skin.deactivate()
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 0


def test_activate_deactivate_cycle_rebalances(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    for _ in range(5):
        routes_cursor_skin.activate("muse")
        assert routes_cursor_skin._HIDDEN_COUNT[0] == 1
        routes_cursor_skin.deactivate()
        assert routes_cursor_skin._HIDDEN_COUNT[0] == 0


# ---------------------------------------------------------------------------
# HTTP surface
# ---------------------------------------------------------------------------

def test_post_enable_true_activates(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/cursor/skin", json={"enabled": True, "agent": "hermes"})
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["enabled"] is True
    assert body["agent"] == "hermes"
    assert body["color"] == "green"
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 1


def test_post_enable_false_deactivates(monkeypatch):
    client = _client(monkeypatch)
    client.post("/cursor/skin", json={"enabled": True, "agent": "hermes"})
    r = client.post("/cursor/skin", json={"enabled": False})
    assert r.status_code == 200
    body = r.get_json()
    assert body["enabled"] is False
    assert body["agent"] is None
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 0


def test_post_missing_enabled_is_400(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/cursor/skin", json={"agent": "muse"})
    assert r.status_code == 400
    body = r.get_json()
    assert body["ok"] is False
    assert body["code"] == "MISSING_ENABLED"


def test_post_agent_from_x_agent_header(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/cursor/skin", json={"enabled": True},
                    headers={"X-Agent": "claude"})
    assert r.status_code == 200
    assert r.get_json()["agent"] == "claude"


def test_get_reports_status(monkeypatch):
    client = _client(monkeypatch)
    client.post("/cursor/skin", json={"enabled": True, "agent": "muse"})
    r = client.get("/cursor/skin")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["enabled"] is True
    assert body["agent"] == "muse"
    assert body["color"] == "rainbow"
    assert body["hidden_count"] == 1


def test_routes_enforce_auth(monkeypatch):
    client = _client(monkeypatch, require_auth=_auth)
    assert client.get("/cursor/skin").status_code == 401
    assert client.post("/cursor/skin", json={"enabled": True}).status_code == 401


# ---------------------------------------------------------------------------
# Presence integration -- claim activates, release always deactivates
# ---------------------------------------------------------------------------

def test_presence_claim_activates_cursor_skin(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    import routes_presence as rp
    with rp._LOCK:
        rp._PRESENCE["holder"] = None
        rp._PRESENCE["claim"] = None
        rp._PRESENCE["agents"] = {}
    rp.claim("hermes", "editing", ttl=60)
    s = routes_cursor_skin.status()
    assert s["enabled"] is True
    assert s["agent"] == "hermes"
    assert s["color"] == "green"
    # Cleanup for subsequent tests.
    rp.release("hermes")


def test_presence_release_restores_cursor(monkeypatch):
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    import routes_presence as rp
    with rp._LOCK:
        rp._PRESENCE["holder"] = None
        rp._PRESENCE["claim"] = None
        rp._PRESENCE["agents"] = {}
    rp.claim("muse", "driving", ttl=60)
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 1
    rp.release("muse")
    s = routes_cursor_skin.status()
    assert s["enabled"] is False
    assert s["agent"] is None
    # the operator's cursor must be restored -- the balance is zero.
    assert routes_cursor_skin._HIDDEN_COUNT[0] == 0
