"""Tests for the teammate module: /kb guide + /do intent dispatcher."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_teammate


def test_guide_has_core_sections():
    g = routes_teammate._GUIDE
    assert g["version"]
    assert isinstance(g["golden_paths"], list) and g["golden_paths"]
    assert isinstance(g["latency_rules"], list) and g["latency_rules"]
    assert isinstance(g["pitfalls"], list) and g["pitfalls"]
    assert g["auth"]["header"] == "Authorization"


def test_guide_paths_are_known_endpoints():
    for entry in routes_teammate._GUIDE["golden_paths"]:
        p = entry["path"]
        assert p.startswith("/"), p
        assert " " not in p.split("?")[0], p


def test_intent_map_has_snappy_essentials():
    for intent in ("create_folder", "mkdir", "write_file", "read_file", "list_dir",
                   "move_file", "copy_file", "trash_file", "undo", "click",
                   "type_text", "press_keys", "launch_app"):
        assert intent in routes_teammate._INTENT_MAP, intent


def test_intent_map_shape():
    for intent, entry in routes_teammate._INTENT_MAP.items():
        target, params, flags = entry
        assert target.startswith("/"), (intent, target)
        assert isinstance(params, list)
        assert isinstance(flags, list)
