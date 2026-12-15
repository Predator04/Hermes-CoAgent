"""Tests for the centralized legacy error-envelope normalizer."""
import json
import sys
from pathlib import Path

from flask import Response

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hermes_coagent import _normalize_error_envelope, _derive_error_code


def test_derive_error_code():
    assert _derive_error_code("Process not found", 404) == "PROCESS_NOT_FOUND"
    assert _derive_error_code("", 500) == "HTTP_500"
    assert _derive_error_code(None, 400) == "HTTP_400"
    long = _derive_error_code("a" * 100, 500)
    assert long == "A" * 48


def test_normalize_adds_envelope():
    resp = Response(json.dumps({"error": "Process not found"}), status=404,
                    mimetype="application/json")
    d = json.loads(_normalize_error_envelope(resp).get_data(as_text=True))
    assert d["ok"] is False
    assert d["error"] == "Process not found"
    assert d["code"] == "PROCESS_NOT_FOUND"
    assert d["http"] == 404


def test_normalize_message_to_error():
    resp = Response(json.dumps({"message": "boom"}), status=500,
                    mimetype="application/json")
    d = json.loads(_normalize_error_envelope(resp).get_data(as_text=True))
    assert d["error"] == "boom"
    assert d["code"] == "BOOM"
    assert d["http"] == 500


def test_normalize_leaves_standard_envelope_untouched():
    body = {"ok": False, "error": "x", "code": "CUSTOM", "http": 418}
    resp = Response(json.dumps(body), status=418, mimetype="application/json")
    d = json.loads(_normalize_error_envelope(resp).get_data(as_text=True))
    assert d == body


def test_normalize_skips_success_and_nonjson():
    ok = Response(json.dumps({"ok": True}), status=200, mimetype="application/json")
    assert json.loads(_normalize_error_envelope(ok).get_data(as_text=True)) == {"ok": True}
    html = Response("<h1>404</h1>", status=404, mimetype="text/html")
    assert _normalize_error_envelope(html).get_data(as_text=True) == "<h1>404</h1>"
