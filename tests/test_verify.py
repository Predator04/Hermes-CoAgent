"""Tests for the optional `verify` flag on click/type/hotkey actions (piece 2)."""
import sys
from pathlib import Path

from flask import Flask, jsonify

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_mouse
import routes_uia


def _client(monkeypatch):
    app = Flask(__name__)
    routes_mouse.register_routes(app, None, require_auth=lambda f: f)
    return app.test_client()


def _fake_hash_counter(monkeypatch):
    counter = {"n": 0}

    def fake_screen_hash():
        counter["n"] += 1
        return f"hash{counter['n']}"

    monkeypatch.setattr(routes_mouse, "_screen_hash", fake_screen_hash)
    return counter


def test_key_type_verify_screen_changed(monkeypatch):
    _fake_hash_counter(monkeypatch)
    monkeypatch.setattr(routes_mouse, "_key_action",
                        lambda a, d, s: jsonify({"status": "ok", "action": "type", "chars": len(d)}))
    c = _client(monkeypatch)
    r = c.post("/key/type", json={"text": "hello world", "verify": True})
    data = r.get_json()
    assert data["status"] == "ok"
    assert data["verified"] is True
    assert data["evidence"]["screen_changed"] is True
    assert data["evidence"]["before_hash"] == "hash1"
    assert data["evidence"]["after_hash"] == "hash2"


def test_key_type_no_verify_unchanged_shape(monkeypatch):
    monkeypatch.setattr(routes_mouse, "_key_action",
                        lambda a, d, s: jsonify({"status": "ok", "action": "type", "chars": len(d)}))
    c = _client(monkeypatch)
    r = c.post("/key/type", json={"text": "hello world"})
    data = r.get_json()
    assert "verified" not in data
    assert "evidence" not in data


def test_key_press_verify(monkeypatch):
    _fake_hash_counter(monkeypatch)
    monkeypatch.setattr(routes_mouse, "_key_action",
                        lambda a, d, s: jsonify({"status": "ok", "action": "hotkey"}))
    c = _client(monkeypatch)
    r = c.post("/key/press", json={"keys": ["ctrl", "c"], "verify": True})
    data = r.get_json()
    assert data["verified"] is True
    assert "screen_changed" in data["evidence"]


def test_chain_type_step_verify(monkeypatch):
    _fake_hash_counter(monkeypatch)
    monkeypatch.setattr(routes_mouse, "_key_action",
                        lambda a, d, s: jsonify({"status": "ok", "action": "type", "chars": len(d)}))
    c = _client(monkeypatch)
    r = c.post("/chain", json={"actions": [{"type": "type", "text": "hello world", "verify": True}]})
    step = r.get_json()["results"][0]
    assert step["verified"] is True
    assert step["evidence"]["screen_changed"] is True


def test_key_type_verify_text_present(monkeypatch):
    _fake_hash_counter(monkeypatch)
    monkeypatch.setattr(routes_mouse, "_key_action",
                        lambda a, d, s: jsonify({"status": "ok", "action": "type", "chars": len(d)}))
    monkeypatch.setattr(routes_uia, "_ocr_screen_text", lambda: "the quick brown fox")
    c = _client(monkeypatch)
    r = c.post("/key/type", json={"text": "quick brown fox", "verify": {"text": "brown"}})
    data = r.get_json()
    assert data["verified"] is True
    assert data["evidence"]["text_present"] is True

    monkeypatch.setattr(routes_uia, "_ocr_screen_text", lambda: "unrelated content")
    r2 = c.post("/key/type", json={"text": "quick brown fox", "verify": {"text": "brown"}})
    assert r2.get_json()["verified"] is False
    assert r2.get_json()["evidence"]["text_present"] is False
