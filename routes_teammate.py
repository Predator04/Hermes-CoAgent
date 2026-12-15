"""Teammate features: machine-readable agent guide (/kb) + intent dispatcher (/do).

These exist so a fresh agent becomes proficient in ONE call instead of crawling
1,574 routes. The guide is the distilled golden paths + latency rules + pitfalls;
/do maps a natural-language-ish intent to the safe underlying endpoint.
"""
import json
import urllib.error
import urllib.request

from flask import Blueprint, jsonify, request

from shared import VERSION, _self_port, _json_body

teammate_bp = Blueprint("teammate", __name__)

# --- Agent guide (golden paths / latency rules / pitfalls) ---
_GUIDE = {
    "version": VERSION,
    "title": "Hermes CoAgent Agent Guide",
    "note": "Distilled proficiency — use these instead of crawling the full route map.",
    "auth": {"header": "Authorization", "value": "Bearer <token from .token>"},
    "golden_paths": [
        {"intent": "create_folder", "method": "POST", "path": "/file/mkdir",
         "body": {"path": "C:\\Users\\<user>\\Desktop\\Folder", "dry_run": True},
         "note": "dry_run:true previews; drop it to create. Undo via /file/undo."},
        {"intent": "write_file", "method": "POST", "path": "/file/write",
         "body": {"path": "C:\\...", "content": "..."}, "note": "Atomic write; auto-backup."},
        {"intent": "read_file", "method": "POST", "path": "/file/read", "body": {"path": "C:\\..."}},
        {"intent": "list_dir", "method": "POST", "path": "/file/list", "body": {"path": "C:\\..."}},
        {"intent": "move_file", "method": "POST", "path": "/file/move", "body": {"src": "...", "dst": "..."}},
        {"intent": "copy_file", "method": "POST", "path": "/file/copy", "body": {"src": "...", "dst": "..."}},
        {"intent": "trash_file", "method": "POST", "path": "/file/trash", "body": {"path": "..."},
         "note": "Soft-delete to .trash; undo restores it."},
        {"intent": "undo", "method": "POST", "path": "/file/undo", "body": {"n": 1}},
        {"intent": "click", "method": "POST", "path": "/mouse/click", "body": {"x": 100, "y": 200}},
        {"intent": "type_text", "method": "POST", "path": "/key/type", "body": {"text": "hello"}},
        {"intent": "press_keys", "method": "POST", "path": "/key/press", "body": {"keys": ["ctrl", "c"]}},
        {"intent": "screenshot", "method": "GET", "path": "/screen/base64?width=1280&quality=80",
         "body": None, "note": "ALWAYS pass width/quality — the default is full-resolution (huge)."},
        {"intent": "launch_app", "method": "POST", "path": "/app/open", "body": {"path": "notepad"}},
        {"intent": "health", "method": "GET", "path": "/health/score", "body": None},
        {"intent": "capabilities", "method": "GET", "path": "/capabilities", "body": None},
        {"intent": "chain", "method": "POST", "path": "/chain",
         "body": {"actions": [{"type": "click", "x": 1, "y": 2}]},
         "note": "Batch N steps into ONE round-trip."},
        {"intent": "wait_for", "method": "POST", "path": "/wait", "body": {"condition": "..."},
         "note": "Block until a condition; never poll in a loop."},
        {"intent": "intent", "method": "POST", "path": "/do",
         "body": {"intent": "create_folder", "path": "C:\\..."},
         "note": "Say WHAT; CoAgent knows HOW."},
        {"intent": "run_command", "method": "POST", "path": "/run",
         "body": {"command": "echo hi", "timeout": 15},
         "note": "Safe allowlist; non-allowlisted needs approve:true."},
        {"intent": "claim_input", "method": "POST", "path": "/presence/claim",
         "body": {"agent": "muse", "intent": "editing", "ttl": 60},
         "note": "Soft-lock input so two agents don't fight over the mouse."},
        {"intent": "who_is_active", "method": "GET", "path": "/presence", "body": None,
         "note": "Holder + claim + per-agent last action."},
        {"intent": "subscribe_events", "method": "GET", "path": "/events", "body": None,
         "note": "Server-Sent Events (text/event-stream), not JSON — react instead of poll."},
        {"intent": "narrate", "method": "POST", "path": "/narrate",
         "body": {"what": "I am opening the file", "why": "to edit line 3"},
         "note": "Push a narration entry + on-screen bubble; SSE 'narration'."},
        {"intent": "narrator_state", "method": "GET", "path": "/narrate/state", "body": None,
         "note": "interrupt_pending / redirect / reply / muted."},
        {"intent": "narrator_interrupt", "method": "POST", "path": "/narrate/interrupt",
         "body": {"reason": "wrong file"}, "note": "Cooperative cancel + flips emergency_stop."},
        {"intent": "ghost_move", "method": "POST", "path": "/ghost/move",
         "body": {"x": 400, "y": 300}, "note": "Show your colored cursor marker (dimmed unless you hold the presence claim)."},
        {"intent": "ghost_intent", "method": "POST", "path": "/ghost/intent",
         "body": {"x": 500, "y": 350, "action": "click", "label": "Save"},
         "note": "Labeled preview of what you're about to click."},
        {"intent": "ghost_state", "method": "GET", "path": "/ghost/state", "body": None,
         "note": "holder + active + x/y + intent."},
    ],
    "latency_rules": [
        "Server is ~1ms over LAN; 0.6-0.8s you observe is tunnel/network RTT, not server time.",
        "Batch multiple steps into POST /chain (one round-trip) instead of N sequential calls.",
        "Use POST /wait to block on a condition — never poll in a client loop.",
        "Reuse a keep-alive HTTP connection; a fresh TLS handshake per call dominates latency.",
        "Screenshots: pass width + quality every time.",
    ],
    "pitfalls": [
        "Every endpoint needs Authorization: Bearer <token>.",
        "Pass WINDOWS paths (C:\\...), never WSL /tmp paths.",
        "POST /process/kill requires {\"confirm\": true}.",
        "Mouse click at (0,0) and trivial keystrokes are blocked by guards.",
        "verify:true adds a screenshot round-trip — keep it opt-in.",
        "Check /capabilities first; an absent feature flag means the endpoint may not exist.",
        "Prefer /do for common intents instead of hand-building each request.",
        "GET /events is a Server-Sent Events stream (never-ending, text/event-stream), not JSON — don't expect a finite JSON body.",
        "Input calls return 409 AGENT_BUSY when another agent holds the presence claim; claim first, or read /presence.",
        "Narrator + ghost both emit SSE events (narration, narrator_interrupt/redirect/reply, ghost_move/intent/show/hide) — subscribe /events once and react instead of polling.",
        "The ghost cursor renders dimmed unless YOU hold the presence claim — POST /presence/claim first so your marker is full-color.",
    ],
    "discovery": "GET /capabilities for the live feature-flag list; GET /docs.json for OpenAPI.",
}

# --- Intent map for /do: intent -> (target path, param keys, passthrough flags) ---
_INTENT_MAP = {
    "create_folder": ("/file/mkdir", ["path"], ["dry_run"]),
    "mkdir": ("/file/mkdir", ["path"], ["dry_run"]),
    "write_file": ("/file/write", ["path", "content"], []),
    "read_file": ("/file/read", ["path"], []),
    "list_dir": ("/file/list", ["path"], []),
    "move_file": ("/file/move", ["src", "dst"], ["dry_run"]),
    "move": ("/file/move", ["src", "dst"], ["dry_run"]),
    "copy_file": ("/file/copy", ["src", "dst"], ["dry_run"]),
    "copy": ("/file/copy", ["src", "dst"], ["dry_run"]),
    "trash_file": ("/file/trash", ["path"], ["dry_run"]),
    "trash": ("/file/trash", ["path"], ["dry_run"]),
    "undo": ("/file/undo", ["n"], []),
    "click": ("/mouse/click", ["x", "y", "button", "background"], []),
    "type_text": ("/key/type", ["text"], []),
    "type": ("/key/type", ["text"], []),
    "press_keys": ("/key/press", ["keys"], []),
    "press": ("/key/press", ["keys"], []),
    "launch_app": ("/app/open", ["path"], []),
    "launch": ("/app/open", ["path"], []),
}


def _do_dispatch(target, payload, auth_header):
    """Forward to the real endpoint over loopback so ALL governance (auth,
    guards, rate limit, glow) applies exactly as a direct call would."""
    port = _self_port()
    url = "http://127.0.0.1:%s%s" % (port, target)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": auth_header or ""},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read(), resp.status
    except urllib.error.HTTPError as e:
        return e.read(), e.code
    except Exception as e:
        return json.dumps({"ok": False, "error": "loopback dispatch failed: %s" % e}).encode("utf-8"), 500


def register_routes(app, state, require_auth):
    @app.route("/agent/guide", methods=["GET"])
    @app.route("/kb", methods=["GET"])
    @require_auth
    def route_agent_guide():
        return jsonify(_GUIDE)

    @app.route("/do/intents", methods=["GET"])
    @require_auth
    def route_do_intents():
        return jsonify({"intents": sorted(_INTENT_MAP.keys()),
                        "note": "POST /do {intent, ...params} to execute."})

    @app.route("/do", methods=["POST"])
    @require_auth
    def route_do():
        d = _json_body()
        if not isinstance(d, dict):
            return jsonify({"ok": False, "error": "body must be a JSON object", "code": "BAD_BODY"}), 400
        intent = (d.get("intent") or "").lower().strip()
        entry = _INTENT_MAP.get(intent)
        if not entry:
            return jsonify({"ok": False, "error": "unknown intent '%s'" % intent,
                            "code": "UNKNOWN_INTENT",
                            "known_intents": sorted(_INTENT_MAP.keys())}), 400
        target, params, flags = entry
        payload = {k: d[k] for k in params if k in d}
        for f in flags:
            if d.get(f) is not None:
                payload[f] = d[f]
        missing = [k for k in params if k not in d]
        if missing and not d.get("dry_run"):
            return jsonify({"ok": False, "error": "missing params: %s" % missing,
                            "code": "MISSING_INTENT_PARAMS", "intent": intent,
                            "hint": "provide %s (or dry_run:true)" % missing}), 400
        body, status = _do_dispatch(target, payload, request.headers.get("Authorization"))
        resp = app.response_class(body, status=status, mimetype="application/json")
        resp.headers["X-Dispatched-To"] = target
        return resp
