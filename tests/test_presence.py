"""Tests for multi-agent presence + input turn-taking."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_presence as rp


@pytest.fixture(autouse=True)
def _stub_cursor_skin(monkeypatch):
    """Keep claim/release from calling real Win32 ShowCursor during tests.

    The presence stack auto-activates the agent cursor skin on claim and
    restores the operator's cursor on release; the integration hits real user32
    calls that would hide the developer's cursor mid-test. These tests only
    care about the presence state machine, so the hooks are stubbed out.
    """
    monkeypatch.setattr(rp, "_cursor_skin_activate", lambda agent: None)
    monkeypatch.setattr(rp, "_cursor_skin_deactivate", lambda: None)


def _reset():
    with rp._LOCK:
        rp._PRESENCE["holder"] = None
        rp._PRESENCE["claim"] = None
        rp._PRESENCE["agents"] = {}


def test_claim_then_active():
    _reset()
    c = rp.claim("muse", "editing report", ttl=60)
    assert c["agent"] == "muse" and c["intent"] == "editing report"
    active = rp.get_active_claim()
    assert active and active["agent"] == "muse"


def test_release_clears():
    _reset()
    rp.claim("muse", "editing", 60)
    assert rp.release("muse")["released"] is True
    assert rp.get_active_claim() is None


def test_release_wrong_agent_refused():
    _reset()
    rp.claim("muse", "editing", 60)
    result = rp.release("claude")
    assert result["released"] is False and result["holder"] == "muse"


def test_claim_expires_on_idle():
    _reset()
    rp.claim("muse", "editing", ttl=5)
    with rp._LOCK:
        rp._PRESENCE["claim"]["last_activity"] = rp._now() - 100
    assert rp.get_active_claim() is None


def test_agent_colors_distinct():
    assert rp.agent_color("muse") == "rainbow"
    assert rp.agent_color("hermes") == "green"
    assert rp.agent_color("claude") == "blue"
    assert rp.agent_color("human") == "amber"
    assert rp.agent_color("totally_unknown") == "rainbow"


def test_note_activity_updates_agent():
    _reset()
    rp.note_activity("claude", "/mouse/click")
    with rp._LOCK:
        assert rp._PRESENCE["agents"]["claude"]["last_action"] == "/mouse/click"
