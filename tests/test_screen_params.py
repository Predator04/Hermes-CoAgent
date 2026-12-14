"""Tests for /screen/base64 lightweight-screenshot params (width/quality/region)."""
import base64
import io
import sys
from pathlib import Path

import pytest
from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_ocr

Image = pytest.importorskip("PIL.Image")


def _png_bytes(width=400, height=300):
    """Deterministic, non-trivial PNG (gradient) so JPEG/scale are meaningful."""
    img = Image.new("RGB", (width, height))
    px = img.load()
    for x in range(width):
        for y in range(height):
            px[x, y] = ((x * 7) % 256, (y * 11) % 256, ((x + y) * 5) % 256)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _client(monkeypatch, png):
    monkeypatch.setattr(routes_ocr, "_capture_raw", lambda force=False, monitor_index=0: png)
    app = Flask(__name__)

    class State:
        pass

    routes_ocr.register_routes(app, State(), require_auth=lambda fn: fn)
    return app.test_client()


def test_base64_default_is_raw_png_with_dimensions(monkeypatch):
    png = _png_bytes(400, 300)
    client = _client(monkeypatch, png)
    data = client.get("/screen/base64").get_json()
    assert data["ok"] is True
    assert data["format"] == "png"
    assert data["width"] == 400
    assert data["height"] == 300
    # No transform requested → raw capture bytes pass through untouched.
    assert base64.b64decode(data["data"]) == png


def test_base64_width_scales_preserving_aspect(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    data = client.get("/screen/base64?width=200").get_json()
    assert data["ok"] is True
    assert data["width"] == 200
    assert data["height"] == 150
    assert data.get("scaled") is True
    assert data["requested_width"] == 200


def test_base64_width_does_not_upscale(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    data = client.get("/screen/base64?width=800").get_json()
    assert data["width"] == 400
    assert data["height"] == 300
    assert data.get("scaled") is False


def test_base64_quality_switches_to_jpeg(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    data = client.get("/screen/base64?quality=50").get_json()
    assert data["format"] == "jpeg"
    assert data["width"] == 400
    assert data["height"] == 300


def test_base64_region_crops_exactly(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    data = client.get("/screen/base64?region=50,40,100,80").get_json()
    assert data["width"] == 100
    assert data["height"] == 80
    assert data["region"] == [50, 40, 100, 80]


def test_base64_region_width_quality_combine(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    data = client.get("/screen/base64?region=0,0,400,300&width=100&quality=60").get_json()
    assert data["format"] == "jpeg"
    assert data["width"] == 100
    assert data["height"] == 75


def test_base64_bad_region_400(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    assert client.get("/screen/base64?region=1,2,3").status_code == 400
    assert client.get("/screen/base64?region=a,b,c,d").status_code == 400
    assert client.get("/screen/base64?region=0,0,0,10").status_code == 400


def test_base64_bad_width_400(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    assert client.get("/screen/base64?width=abc").status_code == 400
    assert client.get("/screen/base64?width=-5").status_code == 400


def test_base64_bad_quality_400(monkeypatch):
    client = _client(monkeypatch, _png_bytes(400, 300))
    assert client.get("/screen/base64?quality=0").status_code == 400
    assert client.get("/screen/base64?quality=101").status_code == 400
    assert client.get("/screen/base64?quality=x").status_code == 400
