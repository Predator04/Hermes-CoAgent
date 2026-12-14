"""Tests for the structured OCR /ocr/read endpoint (word + line boxes)."""
import sys
import types
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_ocr


def test_ocr_read_text_aggregation(monkeypatch):
    fake = types.ModuleType("pytesseract")

    class _Output:
        DICT = "dict"

    fake.Output = _Output

    def fake_image_to_data(img, **kwargs):
        return {
            "text": ["Hello", "", "world", "second"],
            "left": [10, 0, 60, 10],
            "top": [10, 0, 10, 40],
            "width": [50, 0, 50, 70],
            "height": [20, 0, 20, 22],
            "conf": ["95", "-1", "90", "80"],
            "line_num": [1, 0, 1, 2],
        }

    fake.image_to_data = fake_image_to_data
    monkeypatch.setitem(sys.modules, "pytesseract", fake)
    monkeypatch.setattr(routes_ocr, "_screen_img", lambda force=False: object())

    result = routes_ocr.ocr_read_text()
    assert len(result["words"]) == 3
    assert len(result["lines"]) == 2
    assert result["lines"][0]["text"] == "Hello world"
    assert result["lines"][1]["text"] == "second"
    assert result["words"][0]["bounds"] == {"x": 10, "y": 10, "width": 50, "height": 20}
    assert result["words"][0]["center"] == {"x": 35, "y": 20}
    assert result["text"] == "Hello world second"


def test_ocr_read_route(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(routes_ocr, "ocr_read_text",
                        lambda fresh=False, lang=None: {"words": [], "lines": [], "text": ""})
    app = Flask(__name__)
    routes_ocr.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    d = app.test_client().post("/ocr/read", json={}).get_json()
    assert d["ok"] is True
    assert d["word_count"] == 0
    assert d["line_count"] == 0
