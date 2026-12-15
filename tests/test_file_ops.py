"""Tests for first-class file operations (allowlist + dry-run + undo)."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_file


def test_allowlist_defaults_are_three_roots():
    roots = routes_file._file_ops_allowlist()
    assert len(roots) >= 3
    home = str(Path.home()).lower()
    joined = "|".join(roots)
    assert "desktop" in joined and "documents" in joined and "downloads" in joined


def test_path_allowed_desktop():
    desktop = str(Path.home() / "Desktop" / "some-folder")
    allowed, resolved = routes_file._path_allowed(desktop)
    assert allowed is True
    assert str(resolved).lower().startswith(str(Path.home() / "Desktop").lower())


def test_path_allowed_system_blocked():
    allowed, resolved = routes_file._path_allowed(r"C:\Windows\System32\drivers")
    assert allowed is False


def test_do_undo_mkdir():
    tmp = Path(tempfile.mkdtemp()) / "newdir"
    os.makedirs(str(tmp))
    ok, msg = routes_file._do_undo({"op": "mkdir", "path": str(tmp)})
    assert ok is True, msg
    assert not os.path.exists(str(tmp))


def test_do_undo_move_roundtrip():
    base = Path(tempfile.mkdtemp())
    src = base / "a.txt"
    dst = base / "b.txt"
    src.write_text("hello", encoding="utf-8")
    shutil.move(str(src), str(dst))
    ok, msg = routes_file._do_undo({"op": "move", "src": str(src), "dst": str(dst)})
    assert ok is True, msg
    assert os.path.exists(str(src)) and not os.path.exists(str(dst))
    assert src.read_text(encoding="utf-8") == "hello"


def test_do_undo_copy_removes_dest():
    base = Path(tempfile.mkdtemp())
    src = base / "orig.txt"
    dst = base / "copied.txt"
    src.write_text("data", encoding="utf-8")
    shutil.copy2(str(src), str(dst))
    ok, msg = routes_file._do_undo({"op": "copy", "src": str(src), "dst": str(dst)})
    assert ok is True, msg
    assert os.path.exists(str(src)) and not os.path.exists(str(dst))
