"""Tests for the command runner."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_run


def test_run_allowlist_has_safe_defaults():
    allow = routes_run._load_allowlist()
    for cmd in ("dir", "echo", "ipconfig", "whoami"):
        assert cmd in allow, cmd


def test_run_allowlist_blocks_unknown_first_token():
    allow = routes_run._load_allowlist()
    assert "powershell" not in allow
    assert "reg" not in allow
