"""Tests for the GET/POST /echo diagnostic endpoint."""
import sys
from pathlib import Path
from types import SimpleNamespace

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_help


def _app():
    app = Flask(__name__)
    routes_help.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    return app


def test_echo_basic():
    d = _app().test_client().get("/echo").get_json()
    assert d["ok"] is True
    assert d["agent"] == "Hermes CoAgent"
    assert "server_time_epoch" in d
    assert "server_time_utc" in d
    assert isinstance(d["headers"], dict)
    assert d["method"] == "GET"
    assert d["path"] == "/echo"


def test_echo_client_request_id_and_redaction():
    c = _app().test_client()
    d = c.get("/echo", headers={"X-Request-Id": "abc-123", "Authorization": "Bearer secrettoken"}).get_json()
    assert d["echo_request_id"] == "abc-123"
    assert d["headers"]["Authorization"] == "Bearer [REDACTED]"


def test_echo_post_method():
    d = _app().test_client().post("/echo").get_json()
    assert d["method"] == "POST"
