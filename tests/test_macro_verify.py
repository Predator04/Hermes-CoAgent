"""Tests for inline verify on /macro/replay."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_macro_recorder as rmr
import routes_mouse
import routes_ocr


def _make_app(monkeypatch, tmp_path, macro):
    macro_file = tmp_path / "m.json"
    macro_file.write_text(json.dumps(macro))
    monkeypatch.setattr(rmr, "_macro_path", lambda name: macro_file)
    monkeypatch.setattr(rmr, "_replay", lambda events, speed=1.0, stop_flag=None: None)
    monkeypatch.setattr(routes_mouse, "_screen_hash", lambda: "abc123")
    monkeypatch.setattr(routes_ocr, "ocr_find_text", lambda text, fresh=False, lang=None: [])
    app = Flask(__name__)
    rmr.register_routes(app, SimpleNamespace(emergency_stop=False), require_auth=lambda f: f)
    return app


def test_macro_replay_verify_bool(monkeypatch, tmp_path):
    app = _make_app(monkeypatch, tmp_path, {"events": [], "event_count": 0})
    d = app.test_client().post("/macro/replay/m", json={"verify": True}).get_json()
    assert d["ok"] is True
    assert d["verified"] is False            # both hashes 'abc123' -> unchanged
    assert d["evidence"]["screen_changed"] is False


def test_macro_replay_verify_text(monkeypatch, tmp_path):
    app = _make_app(monkeypatch, tmp_path, {"events": [], "event_count": 0})
    d = app.test_client().post("/macro/replay/m", json={"verify": "Success"}).get_json()
    assert d["ok"] is True
    assert d["verified"] is False            # ocr_find_text -> [] (no matches)
    assert d["evidence"]["text"] == "Success"
    assert d["evidence"]["text_matches"] == 0


def test_macro_replay_no_verify_fire_and_forget(monkeypatch, tmp_path):
    app = _make_app(monkeypatch, tmp_path, {"events": [], "event_count": 0})
    d = app.test_client().post("/macro/replay/m", json={}).get_json()
    assert d["ok"] is True
    assert "replaying" in d
    assert "verified" not in d
