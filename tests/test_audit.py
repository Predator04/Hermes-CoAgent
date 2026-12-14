"""Tests for the action audit log (routes_audit)."""
import sys
from pathlib import Path
from types import SimpleNamespace

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_audit


def _reset():
    routes_audit._log.clear()
    routes_audit._counter[0] = 0


def test_record_and_get():
    _reset()
    routes_audit.record_action("POST", "/key/type", 200, "rid-1", 12.34,
                               {"text": "hello", "password": "secret"})
    app = Flask(__name__)
    routes_audit.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    d = app.test_client().get("/audit/log").get_json()
    assert d["ok"] is True
    assert d["count"] == 1
    e = d["entries"][0]
    assert e["method"] == "POST"
    assert e["path"] == "/key/type"
    assert e["request_id"] == "rid-1"
    assert e["status"] == 200
    assert e["params"]["text"] == "hello"
    assert e["params"]["password"] == "[REDACTED]"


def test_since_filter():
    _reset()
    routes_audit.record_action("POST", "/a", 200, None, None, None)
    routes_audit.record_action("POST", "/b", 200, None, None, None)
    routes_audit.record_action("POST", "/c", 200, None, None, None)
    app = Flask(__name__)
    routes_audit.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    assert app.test_client().get("/audit/log?since=1").get_json()["count"] == 2
    assert app.test_client().get("/audit/log?since=2").get_json()["count"] == 1
    assert app.test_client().get("/audit/log?since=3").get_json()["count"] == 0


def test_clear():
    _reset()
    routes_audit.record_action("POST", "/a", 200, None, None, None)
    app = Flask(__name__)
    routes_audit.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    assert app.test_client().post("/audit/log/clear").get_json()["cleared"] is True
    assert app.test_client().get("/audit/log").get_json()["count"] == 0
