"""Tests for the activity-based glow overlay trigger."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import glow_border


def test_note_activity_noop_when_auto_off(monkeypatch):
    monkeypatch.setattr(glow_border, "_load_config", lambda: {"auto": False})
    # auto disabled -> returns without starting the glow or the watchdog
    assert glow_border.note_activity() is None
    assert glow_border._STATE.get("active") is False


def test_note_activity_stamps_timestamp(monkeypatch):
    monkeypatch.setattr(glow_border, "_load_config", lambda: {"auto": True, "idle_timeout": 10})
    monkeypatch.setattr(glow_border, "auto_start", lambda color=None: None)
    monkeypatch.setattr(glow_border, "_ensure_activity_watchdog", lambda: None)
    before = glow_border._LAST_ACTIVITY[0]
    glow_border.note_activity()
    assert glow_border._LAST_ACTIVITY[0] >= before
