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
    assert result["words"][0]["block"] == 0  # no block_num in fake data -> default 0
    assert "uia" not in result["words"][0]   # tie_to_uia not requested
    assert result["text"] == "Hello world second"


def test_uia_element_at_point_smallest_area():
    nodes = [
        ({"x": 0, "y": 0, "width": 100, "height": 100}, {"name": "big", "control_type": "Window"}),
        ({"x": 40, "y": 40, "width": 20, "height": 20}, {"name": "small", "control_type": "Button"}),
    ]
    r = routes_ocr._uia_element_at_point(50, 50, nodes)
    assert r["name"] == "small"
    assert r["control_type"] == "Button"


def test_uia_element_at_point_no_match():
    nodes = [({"x": 0, "y": 0, "width": 10, "height": 10}, {"name": "a"})]
    assert routes_ocr._uia_element_at_point(50, 50, nodes) is None


def test_ocr_read_tie_to_uia(monkeypatch):
    fake = types.ModuleType("pytesseract")

    class _Output:
        DICT = "dict"

    fake.Output = _Output
    fake.image_to_data = lambda img, **kw: {
        "text": ["hello"], "left": [10], "top": [10], "width": [50], "height": [20],
        "conf": ["90"], "line_num": [1], "block_num": [1],
    }
    monkeypatch.setitem(sys.modules, "pytesseract", fake)
    monkeypatch.setattr(routes_ocr, "_screen_img", lambda force=False: object())
    monkeypatch.setattr(routes_ocr, "_uia_nodes_with_rects", lambda: [
        ({"x": 0, "y": 0, "width": 100, "height": 100}, {"name": "window", "control_type": "Window"}),
        ({"x": 20, "y": 20, "width": 30, "height": 30}, {"name": "btn", "control_type": "Button"}),
    ])
    result = routes_ocr.ocr_read_text(tie_to_uia=True)
    w = result["words"][0]
    assert w["block"] == 1
    assert w["uia"]["name"] == "btn"


def test_lines_from_y_overlap():
    words = [
        {"text": "Hello", "bounds": {"x": 0, "y": 10, "width": 50, "height": 20}},
        {"text": "world", "bounds": {"x": 60, "y": 12, "width": 50, "height": 20}},
        {"text": "second", "bounds": {"x": 0, "y": 40, "width": 50, "height": 20}},
        {"text": "line", "bounds": {"x": 60, "y": 40, "width": 50, "height": 20}},
    ]
    lines = routes_ocr._lines_from_y_overlap(words)
    assert len(lines) == 2
    assert lines[0]["text"] == "Hello world"
    assert lines[1]["text"] == "second line"


def test_ocr_read_region_offset(monkeypatch):
    from PIL import Image
    fake = types.ModuleType("pytesseract")

    class _Output:
        DICT = "dict"

    fake.Output = _Output
    fake.image_to_data = lambda img, **kw: {
        "text": ["hello"], "left": [10], "top": [10], "width": [50], "height": [20],
        "conf": ["90"], "line_num": [1], "block_num": [1],
    }
    monkeypatch.setitem(sys.modules, "pytesseract", fake)
    img = Image.new("RGB", (500, 500), "white")
    result = routes_ocr.ocr_read_text(pil_img=img,
                                      region={"x": 100, "y": 50, "width": 200, "height": 100})
    w = result["words"][0]
    # word at (10,10) in cropped space -> (110,60) in full-screen space
    assert w["bounds"]["x"] == 110
    assert w["bounds"]["y"] == 60
    assert w["center"]["x"] == 135
    assert w["center"]["y"] == 70


def test_ocr_read_route(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(routes_ocr, "ocr_read_text",
                        lambda fresh=False, lang=None, tie_to_uia=False, line_mode="tesseract", region=None:
                        {"words": [], "lines": [], "text": ""})
    app = Flask(__name__)
    routes_ocr.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    d = app.test_client().post("/ocr/read", json={}).get_json()
    assert d["ok"] is True
    assert d["word_count"] == 0
    assert d["line_count"] == 0
