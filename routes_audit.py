"""Action audit log — a bounded, in-memory record of mutating requests.

Every POST/PUT/DELETE/PATCH request is recorded (via hooks in hermes_coagent.py)
with a monotonic id, timestamp, method, path, response status, request id, and
latency. The request body is sanitized (sensitive keys redacted, long values
truncated) before storage. Read via GET /audit/log (optionally ?since=<id> for
incremental polling), clear via POST /audit/log/clear.

The ring buffer lives in this module's globals so it survives across requests;
it is auth-gated like every other sensitive endpoint.
"""
import threading
import time
from collections import deque

from flask import jsonify, request

_MAX_ENTRIES = 500
_SENSITIVE_KEYS = ("password", "passwd", "token", "secret", "auth", "api_key", "apikey")
_MAX_VALUE_LEN = 120
_MAX_ITEMS = 30

_lock = threading.Lock()
_log = deque(maxlen=_MAX_ENTRIES)
_counter = [0]


def _sanitize(value, key_hint=None):
    if key_hint and any(k in key_hint.lower() for k in _SENSITIVE_KEYS):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {k: _sanitize(v, k) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        out = [_sanitize(v) for v in value[:_MAX_ITEMS]]
        if len(value) > _MAX_ITEMS:
            out.append(f"...({len(value) - _MAX_ITEMS} more)")
        return out
    if isinstance(value, str):
        return value[:_MAX_VALUE_LEN] + ("..." if len(value) > _MAX_VALUE_LEN else "")
    return value


def record_action(method, path, status, request_id, latency_ms, params=None):
    with _lock:
        _counter[0] += 1
        _log.append({
            "id": _counter[0],
            "ts": time.time(),
            "method": method,
            "path": path,
            "status": status,
            "request_id": request_id or None,
            "latency_ms": round(latency_ms, 1) if latency_ms is not None else None,
            "params": _sanitize(params) if params is not None else None,
        })


def register_routes(app, state, require_auth):

    @app.route("/audit/log", methods=["GET"])
    @require_auth
    def route_audit_log():
        since = request.args.get("since", type=int)
        with _lock:
            entries = list(_log)
            last_id = _counter[0]
        if since is not None:
            entries = [e for e in entries if e["id"] > since]
        return jsonify({
            "ok": True,
            "count": len(entries),
            "since": since,
            "last_id": last_id,
            "max_entries": _MAX_ENTRIES,
            "entries": entries,
        })

    @app.route("/audit/log/clear", methods=["POST"])
    @require_auth
    def route_audit_clear():
        with _lock:
            _log.clear()
            _counter[0] = 0
        return jsonify({"ok": True, "cleared": True})
