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


def test_activate_echo_resolves_fox(monkeypatch):
    # Cursor V2: echo moved from "rainbow" to its own warm "fox" orange.
    _reset()
    _mock_showcursor(monkeypatch)
    monkeypatch.setattr(routes_cursor_skin, "_ensure_overlay", lambda: None)
    s = routes_cursor_skin.activate("echo")
    assert s["color"] == "fox"
    # And the resolved RGB must be the orange value, not the magenta fallback.
    assert routes_cursor_skin._color_rgb("fox", 0.0) == (255, 140, 26)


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


# ---------------------------------------------------------------------------
# Cursor V2 pure helpers — sprite geometry, ripple + trail state transitions
# ---------------------------------------------------------------------------

def test_sprite_canvas_is_128px():
    img = routes_cursor_skin._render_cursor((255, 140, 26))
    assert img.size == (routes_cursor_skin.CURSOR_W, routes_cursor_skin.CURSOR_H)
    assert img.size == (128, 128)


def test_sprite_paints_color_ring_pixels():
    # The color ring is centered at the hot-spot with radius 18 — checking one
    # pixel on the ring confirms the ring was painted in the agent RGB.
    rgb = (255, 140, 26)  # fox
    img = routes_cursor_skin._render_cursor(rgb)
    pad = routes_cursor_skin.HOTSPOT_PAD
    r, g, b, a = img.getpixel((pad + 18, pad))
    # Alpha must be solid on the ring stroke; RGB should strongly reflect fox
    # orange (not the white outline, not pure black shadow).
    assert a > 200
    assert r >= 200 and 100 <= g <= 180 and b <= 90


def test_update_ripples_adds_on_down_transition():
    out = routes_cursor_skin._update_ripples([], button_down=True,
                                              prev_button_down=False,
                                              cx=100, cy=200, now=1.0)
    assert len(out) == 1
    assert out[0] == (100, 200, 1.0)


def test_update_ripples_no_add_when_held_down():
    # A ripple fires only on the DOWN-transition, not on each tick a button is held.
    ripples = routes_cursor_skin._update_ripples([], True, False, 10, 20, 0.0)
    out = routes_cursor_skin._update_ripples(ripples, button_down=True,
                                              prev_button_down=True,
                                              cx=30, cy=40, now=0.05)
    assert out == ripples


def test_update_ripples_no_add_when_button_up():
    out = routes_cursor_skin._update_ripples([], button_down=False,
                                              prev_button_down=False,
                                              cx=1, cy=2, now=1.0)
    assert out == []


def test_update_ripples_expires_old():
    duration = routes_cursor_skin.RIPPLE_DURATION_SEC
    ripples = [(100, 200, 0.0)]
    # now > t0 + duration -> expired.
    out = routes_cursor_skin._update_ripples(ripples, False, False,
                                              0, 0, duration + 0.01)
    assert out == []


def test_update_ripples_caps_concurrent():
    cap = routes_cursor_skin.RIPPLE_MAX_CONCURRENT
    # Add cap + 2 ripples back-to-back by simulating cap+2 down-transitions.
    ripples = []
    for i in range(cap + 2):
        ripples = routes_cursor_skin._update_ripples(ripples, True, False,
                                                     i, i, i * 0.01)
    assert len(ripples) == cap
    # Oldest should be dropped — the FIRST surviving ripple is #2, not #0.
    assert ripples[0][0] >= 2


def test_update_trail_appends_while_down():
    trail = routes_cursor_skin._update_trail([], True, True, 5, 6, 0.0)
    assert trail == [(5, 6, 0.0)]
    trail = routes_cursor_skin._update_trail(trail, True, True, 7, 8, 0.01)
    assert trail[-1] == (7, 8, 0.01)
    assert len(trail) == 2


def test_update_trail_clears_on_up_transition():
    trail = [(1, 2, 0.0), (3, 4, 0.01)]
    out = routes_cursor_skin._update_trail(trail, button_down=False,
                                            prev_button_down=True,
                                            cx=5, cy=6, now=0.02)
    assert out == []


def test_update_trail_empty_when_button_not_down():
    out = routes_cursor_skin._update_trail([(1, 1, 0.0)], False, False,
                                            cx=10, cy=10, now=0.1)
    assert out == []


def test_update_trail_caps_length():
    cap = routes_cursor_skin.TRAIL_MAX_POINTS
    trail = []
    for i in range(cap + 5):
        trail = routes_cursor_skin._update_trail(trail, True, True,
                                                  i, i, i * 0.001)
    assert len(trail) == cap
    # Oldest dropped — first entry is not point #0.
    assert trail[0][0] >= 5


def test_update_trail_expires_old_while_held():
    fade = routes_cursor_skin.TRAIL_FADE_SEC
    trail = [(1, 2, 0.0)]  # very old point
    out = routes_cursor_skin._update_trail(trail, True, True, 9, 9,
                                            now=fade + 0.05)
    # Old point expired, new point added.
    assert out == [(9, 9, fade + 0.05)]


def test_compose_frame_returns_canvas_size():
    img = routes_cursor_skin._compose_frame(
        (255, 140, 26), cursor_x=500, cursor_y=500,
        ripples=[], trail=[], now=0.0,
    )
    assert img.size == (routes_cursor_skin.CURSOR_W, routes_cursor_skin.CURSOR_H)


def test_compose_frame_renders_ripple_pixels():
    # A fresh ripple at the cursor position should paint visible pixels inside
    # the sprite canvas.
    cursor = (640, 360)
    now = 0.05  # mid-way through the 0.3s ripple lifetime
    img = routes_cursor_skin._compose_frame(
        (255, 140, 26), cursor_x=cursor[0], cursor_y=cursor[1],
        ripples=[(cursor[0] + 12, cursor[1] + 12, 0.0)],
        trail=[], now=now,
    )
    # Sum of alpha on the ripple's expected image-space coordinate should be
    # > 0 (ripple drew something visible).
    pad = routes_cursor_skin.HOTSPOT_PAD
    ripple_img_x = (cursor[0] + 12) - (cursor[0] - pad)
    ripple_img_y = (cursor[1] + 12) - (cursor[1] - pad)
    # Scan a small box around the expected ripple position for any opaque pixel.
    found = False
    for dx in range(-24, 25):
        for dy in range(-24, 25):
            x = ripple_img_x + dx
            y = ripple_img_y + dy
            if 0 <= x < routes_cursor_skin.CURSOR_W and 0 <= y < routes_cursor_skin.CURSOR_H:
                _, _, _, a = img.getpixel((x, y))
                if a > 0:
                    found = True
                    break
        if found:
            break
    assert found, "ripple should have painted at least one opaque pixel"
