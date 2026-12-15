"""Tests for the narrator module: /narrate API + history + bubble state."""
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import routes_narrator


def _app(monkeypatch=None):
    # Stub the ctypes overlay so tests stay platform-independent.
    if monkeypatch is not None:
        def _fake_show(agent, what, why):
            with routes_narrator._BUBBLE_LOCK:
                routes_narrator._BUBBLE_STATE["agent"] = agent or "unknown"
                routes_narrator._BUBBLE_STATE["text"] = what or ""
                routes_narrator._BUBBLE_STATE["why"] = why or ""
                routes_narrator._BUBBLE_STATE["visible"] = True
                return dict(routes_narrator._BUBBLE_STATE)

        def _fake_hide():
            with routes_narrator._BUBBLE_LOCK:
                routes_narrator._BUBBLE_STATE["visible"] = False
                return dict(routes_narrator._BUBBLE_STATE)

        monkeypatch.setattr(routes_narrator, "_bubble_show", _fake_show)
        monkeypatch.setattr(routes_narrator, "_bubble_hide", _fake_hide)

    # Reset in-memory state so one test can't leak into the next.
    routes_narrator._HISTORY.clear()
    with routes_narrator._BUBBLE_LOCK:
        routes_narrator._BUBBLE_STATE.update(
            visible=False, text="", agent="unknown", why="", last_shown=0.0
        )
    with routes_narrator._CONTROL_LOCK:
        routes_narrator._MUTED = False
        routes_narrator._INTERRUPT.update(pending=False, reason="", ts=0.0)
        routes_narrator._REDIRECT.update(instruction="", ts=0.0)
        routes_narrator._REPLY.update(text="", ts=0.0)

    app = Flask(__name__)
    routes_narrator.register_routes(app, type("S", (), {})(), require_auth=lambda f: f)
    return app


def test_narrate_posts_entry_and_history(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate", json={"agent": "muse", "what": "opening Notepad",
                                 "why": "user asked"})
    d = r.get_json()
    assert d["ok"] is True
    entry = d["entry"]
    assert entry["agent"] == "muse"
    assert entry["what"] == "opening Notepad"
    assert entry["why"] == "user asked"
    assert isinstance(entry["ts"], float)

    hist = c.get("/narrate/history").get_json()
    assert hist["ok"] is True
    assert hist["count"] == 1
    assert hist["entries"][-1]["what"] == "opening Notepad"


def test_narrate_current_tracks_latest(monkeypatch):
    c = _app(monkeypatch).test_client()
    # Empty state returns an empty entry.
    cur0 = c.get("/narrate/current").get_json()
    assert cur0["ok"] is True
    assert cur0["entry"] == {}

    c.post("/narrate", json={"agent": "hermes", "what": "first", "why": ""})
    c.post("/narrate", json={"agent": "claude", "what": "second", "why": "newer"})
    cur = c.get("/narrate/current").get_json()
    assert cur["entry"]["what"] == "second"
    assert cur["entry"]["agent"] == "claude"


def test_narrate_defaults_agent_from_header(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate", json={"what": "no agent in body"},
               headers={"X-Agent": "Hermes"})
    assert r.get_json()["entry"]["agent"] == "hermes"


def test_narrate_requires_what(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate", json={"agent": "muse", "what": ""})
    assert r.status_code == 400
    body = r.get_json()
    assert body["ok"] is False
    assert body["code"] == "MISSING_PARAM"


def test_narrate_history_limit(monkeypatch):
    c = _app(monkeypatch).test_client()
    for i in range(5):
        c.post("/narrate", json={"agent": "muse", "what": f"step-{i}"})
    r = c.get("/narrate/history?limit=3").get_json()
    assert r["count"] == 3
    assert [e["what"] for e in r["entries"]] == ["step-2", "step-3", "step-4"]


def test_narrate_history_deque_bounded(monkeypatch):
    # The deque's maxlen bounds history regardless of request count.
    c = _app(monkeypatch).test_client()
    for i in range(routes_narrator._HISTORY_MAX + 20):
        c.post("/narrate", json={"agent": "muse", "what": f"n-{i}"})
    r = c.get("/narrate/history?limit=500").get_json()
    assert r["count"] == routes_narrator._HISTORY_MAX


def test_bubble_show_hide_state(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/show", json={"agent": "claude", "what": "reading file",
                                      "why": "diagnose bug"}).get_json()
    assert r["ok"] is True
    assert r["bubble"]["visible"] is True
    assert r["bubble"]["agent"] == "claude"
    assert r["bubble"]["text"] == "reading file"

    g = c.get("/narrate/bubble").get_json()
    assert g["visible"] is True
    assert g["agent"] == "claude"
    assert g["text"] == "reading file"

    h = c.post("/narrate/hide").get_json()
    assert h["ok"] is True
    assert h["bubble"]["visible"] is False

    g2 = c.get("/narrate/bubble").get_json()
    assert g2["visible"] is False


def test_bubble_show_requires_what(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/show", json={"agent": "muse"})
    assert r.status_code == 400
    body = r.get_json()
    assert body["ok"] is False
    assert body["code"] == "MISSING_PARAM"


def test_narrate_broadcasts_sse(monkeypatch):
    seen = []
    monkeypatch.setattr(routes_narrator, "sse_broadcast",
                        lambda ev, data: seen.append((ev, data)))
    c = _app(monkeypatch).test_client()
    c.post("/narrate", json={"agent": "muse", "what": "ping"})
    assert ("narration", seen[0][1]) == ("narration", seen[0][1])  # tuple shape
    assert seen[0][0] == "narration"
    assert seen[0][1]["what"] == "ping"
    assert seen[0][1]["agent"] == "muse"


# ---------------------------------------------------------------------------
# Piece 3 — voice TTS (mocked)
# ---------------------------------------------------------------------------

def test_speak_calls_tts_and_returns_queued(monkeypatch):
    spoken = []

    def _fake_speak(text, voice=None):
        spoken.append((text, voice))
        return {"ok": True, "spoken": True, "engine": "mock"}

    monkeypatch.setattr(routes_narrator, "_speak", _fake_speak)
    # Run the "async" speak inline so the fake is invoked before the assertion.
    monkeypatch.setattr(routes_narrator, "_speak_async",
                        lambda text, voice=None: _fake_speak(text, voice))

    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/speak", json={"text": "hello world", "voice": "alice"})
    body = r.get_json()
    assert r.status_code == 200
    assert body["ok"] is True
    assert body["queued"] is True
    assert body["muted"] is False
    assert spoken == [("hello world", "alice")]


def test_speak_requires_text(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/speak", json={"text": ""})
    assert r.status_code == 400
    body = r.get_json()
    assert body["ok"] is False
    assert body["code"] == "MISSING_PARAM"


def test_speak_silent_fallback_when_tts_missing(monkeypatch):
    """_speak itself never raises when no TTS backend is configured."""
    # Simulate "no engines available" via the routes_voice helper.
    import routes_voice
    monkeypatch.setattr(routes_voice, "_speak_engines_available", lambda: False)
    result = routes_narrator._speak("fallback test")
    assert result["ok"] is True
    assert result["spoken"] is False
    assert result.get("silent") is True


def test_speak_silent_fallback_when_tts_raises(monkeypatch):
    import routes_voice
    monkeypatch.setattr(routes_voice, "_speak_engines_available", lambda: True)
    def _boom(text, rate=None):
        raise RuntimeError("engine blew up")
    monkeypatch.setattr(routes_voice, "_speak_text", _boom)
    result = routes_narrator._speak("boom")
    assert result["ok"] is True
    assert result["spoken"] is False
    assert result.get("silent") is True


def test_mute_and_unmute_toggle_state(monkeypatch):
    c = _app(monkeypatch).test_client()
    # Default: unmuted.
    st0 = c.get("/narrate/state").get_json()
    assert st0["muted"] is False

    m = c.post("/narrate/mute").get_json()
    assert m["ok"] is True
    assert m["muted"] is True
    assert c.get("/narrate/state").get_json()["muted"] is True

    u = c.post("/narrate/unmute").get_json()
    assert u["ok"] is True
    assert u["muted"] is False
    assert c.get("/narrate/state").get_json()["muted"] is False


def test_speak_while_muted_does_not_call_tts(monkeypatch):
    called = []
    import routes_voice
    monkeypatch.setattr(routes_voice, "_speak_engines_available", lambda: True)
    monkeypatch.setattr(routes_voice, "_speak_text",
                        lambda text, rate=None: called.append(text) or {"ok": True, "engine": "mock"})
    c = _app(monkeypatch).test_client()
    c.post("/narrate/mute")
    # _speak is called from the async runner — invoke it directly so we can
    # assert the mute gate without depending on thread timing.
    result = routes_narrator._speak("shh")
    assert result["ok"] is True
    assert result["muted"] is True
    assert result["spoken"] is False
    assert called == []


# ---------------------------------------------------------------------------
# Piece 4 — interrupt / redirect
# ---------------------------------------------------------------------------

def test_interrupt_sets_flag_and_broadcasts(monkeypatch):
    seen = []
    monkeypatch.setattr(routes_narrator, "sse_broadcast",
                        lambda ev, data: seen.append((ev, data)))
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/interrupt", json={"reason": "human stepped in"})
    body = r.get_json()
    assert body["ok"] is True
    assert body["interrupt_pending"] is True
    assert body["reason"] == "human stepped in"

    # Visible to the driving agent via /narrate/state.
    st = c.get("/narrate/state").get_json()
    assert st["interrupt_pending"] is True
    assert st["interrupt_reason"] == "human stepped in"

    # SSE event fired.
    events = [e for e in seen if e[0] == "narrator_interrupt"]
    assert events, f"expected narrator_interrupt in {seen!r}"
    assert events[-1][1]["reason"] == "human stepped in"


def test_interrupt_propagates_to_emergency_stop(monkeypatch):
    class S: pass
    state = S()
    state.emergency_stop = False

    # Fresh app wired to our own state.
    routes_narrator._HISTORY.clear()
    with routes_narrator._CONTROL_LOCK:
        routes_narrator._MUTED = False
        routes_narrator._INTERRUPT.update(pending=False, reason="", ts=0.0)
        routes_narrator._REDIRECT.update(instruction="", ts=0.0)
        routes_narrator._REPLY.update(text="", ts=0.0)
    app = Flask(__name__)
    routes_narrator.register_routes(app, state, require_auth=lambda f: f)
    c = app.test_client()

    c.post("/narrate/interrupt", json={"reason": "stop"})
    assert state.emergency_stop is True


def test_redirect_requires_instruction_and_broadcasts(monkeypatch):
    seen = []
    monkeypatch.setattr(routes_narrator, "sse_broadcast",
                        lambda ev, data: seen.append((ev, data)))
    c = _app(monkeypatch).test_client()
    bad = c.post("/narrate/redirect", json={"instruction": ""})
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "MISSING_PARAM"

    r = c.post("/narrate/redirect", json={"instruction": "open the browser instead"})
    assert r.get_json()["ok"] is True
    assert r.get_json()["redirect"] == "open the browser instead"

    st = c.get("/narrate/state").get_json()
    assert st["redirect"] == "open the browser instead"

    events = [e for e in seen if e[0] == "narrator_redirect"]
    assert events and events[-1][1]["instruction"] == "open the browser instead"


def test_state_shape_includes_current_entry(monkeypatch):
    c = _app(monkeypatch).test_client()
    c.post("/narrate", json={"agent": "muse", "what": "latest line", "why": "test"})
    st = c.get("/narrate/state").get_json()
    assert st["ok"] is True
    assert st["current"]["what"] == "latest line"
    assert st["current"]["agent"] == "muse"
    # Default state before any interrupt/reply/redirect call.
    assert st["interrupt_pending"] is False
    assert st["redirect"] is None
    assert st["reply"] is None
    assert st["muted"] is False


# ---------------------------------------------------------------------------
# Piece 5 — reply
# ---------------------------------------------------------------------------

def test_reply_stores_and_broadcasts(monkeypatch):
    seen = []
    monkeypatch.setattr(routes_narrator, "sse_broadcast",
                        lambda ev, data: seen.append((ev, data)))
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/reply", json={"text": "yes, do that"})
    body = r.get_json()
    assert body["ok"] is True
    assert body["reply"] == "yes, do that"

    st = c.get("/narrate/state").get_json()
    assert st["reply"] == "yes, do that"

    events = [e for e in seen if e[0] == "narrator_reply"]
    assert events and events[-1][1]["text"] == "yes, do that"


def test_reply_requires_text(monkeypatch):
    c = _app(monkeypatch).test_client()
    r = c.post("/narrate/reply", json={"text": ""})
    assert r.status_code == 400
    assert r.get_json()["code"] == "MISSING_PARAM"
