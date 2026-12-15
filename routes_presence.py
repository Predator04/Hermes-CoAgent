"""Multi-agent presence + input turn-taking.

Agents identify with an ``X-Agent: muse|hermes|claude`` header. One agent may
hold a soft input lock (claim) so two agents don't fight over the mouse;
input-driving calls from a non-holder return 409 AGENT_BUSY, read-only calls are
always allowed, and the operator (or a force flag) always overrides.
"""
import threading
import time

from flask import Blueprint, jsonify, request

from shared import _json_body, sse_broadcast

presence_bp = Blueprint("presence", __name__)

# Distinct glow color per agent (Muse keeps rainbow).
AGENT_COLORS = {
    "muse": "rainbow",
    "hermes": "green",
    "claude": "blue",
    "human": "amber",
    "unknown": "rainbow",
}

_LOCK = threading.RLock()
_PRESENCE = {
    "holder": None,
    "claim": None,   # {"agent", "intent", "ttl", "claimed_at", "last_activity"}
    "agents": {},    # agent -> {"last_action", "last_action_ts"}
}


def _now():
    return time.time()


def get_active_claim():
    """Return the current claim dict (auto-expiring on idle) or None."""
    with _LOCK:
        claim = _PRESENCE.get("claim")
        if not claim:
            return None
        ttl = float(claim.get("ttl", 60))
        last = float(claim.get("last_activity", claim.get("claimed_at", _now())))
        if _now() - last > ttl:
            _PRESENCE["claim"] = None
            _PRESENCE["holder"] = None
            return None
        return dict(claim)


def claim(agent, intent="", ttl=60):
    """Soft-lock input for ``agent``. Returns the claim dict."""
    with _LOCK:
        agent = (agent or "unknown").lower()
        ttl = max(5, min(int(ttl or 60), 3600))
        now = _now()
        _PRESENCE["holder"] = agent
        _PRESENCE["claim"] = {"agent": agent, "intent": str(intent)[:200], "ttl": ttl,
                              "claimed_at": now, "last_activity": now}
        _PRESENCE["agents"].setdefault(agent, {"last_action": None, "last_action_ts": None})
        c = dict(_PRESENCE["claim"])
    sse_broadcast("presence_claim", {"agent": agent, "intent": str(intent)[:200], "ttl": ttl})
    return c


def release(agent=None):
    """Release the input lock (optionally only if ``agent`` is the holder)."""
    with _LOCK:
        if agent and _PRESENCE.get("holder") != (agent or "").lower():
            return {"released": False, "holder": _PRESENCE.get("holder")}
        _PRESENCE["holder"] = None
        _PRESENCE["claim"] = None
        result = {"released": True}
    sse_broadcast("presence_release", {"agent": (agent or "").lower()})
    return result


def note_activity(agent, path):
    """Record an agent's last action and refresh its claim's idle timer."""
    with _LOCK:
        agent = (agent or "unknown").lower()
        entry = _PRESENCE["agents"].setdefault(agent, {"last_action": None, "last_action_ts": None})
        entry["last_action"] = path
        entry["last_action_ts"] = _now()
        claim = _PRESENCE.get("claim")
        if claim and claim.get("agent") == agent:
            claim["last_activity"] = _now()


def agent_color(agent):
    return AGENT_COLORS.get((agent or "").lower(), "rainbow")


def register_routes(app, state, require_auth):
    @app.route("/presence", methods=["GET"])
    @require_auth
    def route_presence():
        with _LOCK:
            agents = {k: dict(v) for k, v in _PRESENCE["agents"].items()}
            claim = dict(_PRESENCE["claim"]) if _PRESENCE.get("claim") else None
        return jsonify({"holder": _PRESENCE.get("holder"), "claim": claim,
                        "agents": agents, "colors": AGENT_COLORS})

    @app.route("/presence/claim", methods=["POST"])
    @require_auth
    def route_presence_claim():
        d = _json_body()
        agent = d.get("agent") or request.headers.get("X-Agent") or "unknown"
        intent = d.get("intent", "")
        c = claim(agent, intent, d.get("ttl", 60))
        return jsonify({"status": "claimed", "holder": agent.lower(), "claim": c,
                        "color": agent_color(agent)})

    @app.route("/presence/release", methods=["POST"])
    @require_auth
    def route_presence_release():
        d = _json_body()
        agent = d.get("agent") or request.headers.get("X-Agent")
        return jsonify(release(agent))

    @app.route("/presence/agents", methods=["GET"])
    @require_auth
    def route_presence_agents():
        return jsonify({"agents": sorted(AGENT_COLORS.keys()), "colors": AGENT_COLORS})
