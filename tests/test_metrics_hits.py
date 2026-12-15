"""Tests for the persistent per-path hit counter (dead-endpoint audit data)."""
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import shared
import routes_metrics


def test_record_and_get_persistent_hits():
    before = shared.get_persistent_hits()
    shared.record_endpoint_hit("/test/counter/path")
    after = shared.get_persistent_hits()
    assert after.get("/test/counter/path", 0) >= before.get("/test/counter/path", 0) + 1


def test_metrics_hits_route():
    from types import SimpleNamespace
    app = Flask(__name__)
    routes_metrics.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    d = app.test_client().get("/metrics/hits").get_json()
    assert d["ok"] is True
    assert "hits" in d and "total_hits" in d and "path_count" in d
    assert isinstance(d["hits"], dict)
