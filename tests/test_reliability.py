"""Tests for idempotency keys + /capabilities (reliability bundle)."""
import sys
from pathlib import Path

from flask import Flask, jsonify

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_mouse
import routes_help
from shared import idempotency_store  # noqa: F401  (ensures shared importable)


def _app():
    app = Flask(__name__)
    routes_mouse.register_routes(app, None, require_auth=lambda f: f)
    return app


def test_click_idempotent_replay(monkeypatch):
    calls = {"n": 0}

    def fake_click(x, y, button, background, state):
        calls["n"] += 1
        return jsonify({"status": "ok", "clicked": True, "n": calls["n"]})

    monkeypatch.setattr(routes_mouse, "_mouse_click_with_retry", fake_click)
    c = _app().test_client()
    body = {"x": 100, "y": 100, "idempotency_key": "reliability-k1"}
    d1 = c.post("/mouse/click", json=body).get_json()
    d2 = c.post("/mouse/click", json=body).get_json()
    assert d1["status"] == "ok"
    assert "replayed" not in d1
    assert d2["replayed"] is True
    assert d2["n"] == 1            # stored result, not re-executed
    assert calls["n"] == 1         # underlying click ran exactly once


def test_click_no_key_unchanged(monkeypatch):
    monkeypatch.setattr(routes_mouse, "_mouse_click_with_retry",
                        lambda x, y, b, bg, s: jsonify({"status": "ok"}))
    c = _app().test_client()
    d = c.post("/mouse/click", json={"x": 100, "y": 100}).get_json()
    assert "replayed" not in d
    assert d["status"] == "ok"


def test_capabilities_endpoint():
    import routes_discover
    app = Flask(__name__)
    routes_discover.register_routes(app, None, require_auth=lambda f: f)

    @app.route("/__test_route", methods=["GET"])
    def _t():
        return "ok"

    d = app.test_client().get("/capabilities").get_json()
    assert d["ok"] is True
    assert d["agent"] == "Hermes CoAgent"
    for cap in ("idempotency_keys", "request_ids", "verification_flags",
                "standard_error_envelope", "state_diffing_etag",
                "rate_limit_headers", "wait_for_condition", "structured_ocr",
                "audit_log", "file_watch", "health_score", "session_snapshot_restore",
                "clipboard_redaction", "macro_replay_verify", "screen_monitors",
                "glow_overlay", "file_ops", "agent_guide", "intent_do", "presence",
                "narrator", "ghost_cursor", "cursor_skin", "command_runner"):
        assert cap in d["capabilities"]
    assert isinstance(d["groups"], list)


def test_capabilities_compact():
    import routes_discover
    app = Flask(__name__)
    routes_discover.register_routes(app, None, require_auth=lambda f: f)

    @app.route("/__test_route", methods=["GET"])
    def _t():
        return "ok"

    d = app.test_client().get("/capabilities?compact=true").get_json()
    assert d["ok"] is True
    assert "capabilities" in d
    assert "capability_count" in d
    assert "group_count" in d
    assert "groups" not in d  # lean shape omits the big manifest
