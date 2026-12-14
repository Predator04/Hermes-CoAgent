"""Tests for pair B: /chain dry-run + dynamic OpenAPI export."""
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_mouse
import routes_docs


def test_dry_run_chain():
    actions = [
        {"type": "click", "x": 10, "y": 20},
        {"type": "type", "text": "hi"},          # trivial keystroke block
        {"type": "explode"},                      # unknown action
        "not-a-dict",
    ]
    r = routes_mouse._dry_run_chain(actions)
    assert r["dry_run"] is True
    assert r["count"] == 4
    assert r["blocked"] == 2
    assert r["executable"] == 1
    r0, r1, r2, r3 = r["results"]
    assert r0["blocked"] is False and r0["would_do"]["action"] == "click"
    assert r1["blocked"] is True and r1["reason"] == "trivial_keystroke_blocked"
    assert r2["blocked"] is True and r2["reason"] == "unknown_action_type:explode"
    assert r3["code"] == "BAD_STEP"


def test_dynamic_paths_adds_undocumented():
    app = Flask(__name__)

    @app.route("/my/new/endpoint", methods=["GET", "POST"])
    def _e():
        return "ok"

    out = routes_docs._dynamic_paths(app.url_map)
    assert "/my/new/endpoint" in out
    assert "get" in out["/my/new/endpoint"]
    assert "post" in out["/my/new/endpoint"]


def test_docs_json_is_dynamic():
    app = Flask(__name__)
    routes_docs.register_routes(app, None, require_auth=lambda f: f)

    @app.route("/zzz_test_endpoint", methods=["GET"])
    def _e():
        return "ok"

    d = app.test_client().get("/docs.json").get_json()
    assert d["openapi"] == "3.0.3"
    assert "/zzz_test_endpoint" in d["paths"]
