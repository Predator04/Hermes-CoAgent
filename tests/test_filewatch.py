"""Tests for the file-watch module (polling snapshots + route wiring)."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_filewatch


def test_matches_patterns():
    assert routes_filewatch._matches_patterns("a.txt", ["*.txt"]) is True
    assert routes_filewatch._matches_patterns("a.log", ["*.txt"]) is False
    assert routes_filewatch._matches_patterns("a.txt", None) is True
    assert routes_filewatch._matches_patterns("sub/a.txt", ["*.txt"]) is True


def test_snapshot_recursive(tmp_path):
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.log").write_text("world")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.txt").write_text("nested")
    snap = routes_filewatch._snapshot(str(tmp_path), recursive=True, patterns=None)
    nested = os.path.join("sub", "c.txt")
    assert set(snap.keys()) == {"a.txt", "b.log", nested}


def test_snapshot_patterns(tmp_path):
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.log").write_text("world")
    snap = routes_filewatch._snapshot(str(tmp_path), recursive=True, patterns=["*.txt"])
    assert len(snap) == 1
    assert list(snap.keys())[0].endswith("a.txt")


def test_diff_snapshots():
    old = {"a": (100, 10), "b": (200, 20)}
    new = {"a": (100, 10), "b": (200, 21), "c": (300, 30)}  # b modified, c added
    events = routes_filewatch._diff_snapshots(old, new)
    by_rel = {rel: ev for ev, rel, _ in events}
    assert set(by_rel) == {"b", "c"}
    assert by_rel["b"] == "modified"
    assert by_rel["c"] == "added"
    # deletion
    events = routes_filewatch._diff_snapshots({"a": (1, 1), "b": (2, 2)}, {"a": (1, 1)})
    assert events == [("deleted", "b", None)]


def test_watch_routes(tmp_path):
    (tmp_path / "x.txt").write_text("data")
    app = Flask(__name__)
    routes_filewatch.register_routes(app, SimpleNamespace(), require_auth=lambda f: f)
    # start
    d = app.test_client().post("/file/watch", json={"path": str(tmp_path)}).get_json()
    assert d["ok"] is True
    wid = d["watch_id"]
    # list
    d = app.test_client().get("/file/watch").get_json()
    assert d["count"] == 1
    assert d["watches"][0]["watch_id"] == wid
    # changes (none yet, since is 0)
    d = app.test_client().get(f"/file/watch/changes?watch={wid}&since=0").get_json()
    assert d["count"] == 0
    # stop
    d = app.test_client().delete(f"/file/watch/{wid}").get_json()
    assert d["stopped"] == wid
    d = app.test_client().get("/file/watch").get_json()
    assert d["count"] == 0
