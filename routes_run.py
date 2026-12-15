"""Command runner with an allowlist + approval tiers.

``POST /run {command, timeout, cwd}`` runs a shell command and returns its
output. Commands whose first token is in the allowlist (default safe set,
overridable via ``run_allowlist.json``) run directly; anything else requires
``approve: true``. Output is captured and returned (bounded), and every run
emits a ``command_finished`` event on the SSE bus.
"""
import os
import subprocess

from flask import Blueprint, jsonify

from shared import COAGENT_DIR, _json_body, sse_broadcast

run_bp = Blueprint("run", __name__)

_RUN_CFG_FILE = os.path.join(str(COAGENT_DIR), "run_allowlist.json")

_DEFAULT_ALLOWLIST = [
    "dir", "echo", "type", "ipconfig", "whoami", "hostname", "ping", "tracert",
    "nslookup", "systeminfo", "tasklist", "ver", "date", "time", "where", "cd",
    "set", "netstat", "route", "getmac", "wmic", "chcp",
]


def _load_allowlist():
    try:
        import json as _json
        if os.path.exists(_RUN_CFG_FILE):
            with open(_RUN_CFG_FILE, "r", encoding="utf-8") as f:
                data = _json.load(f)
            if isinstance(data, dict) and isinstance(data.get("allowlist"), list):
                return [str(x).lower() for x in data["allowlist"]]
    except Exception:
        pass
    return list(_DEFAULT_ALLOWLIST)


def register_routes(app, state, require_auth):
    @app.route("/run", methods=["POST"])
    @require_auth
    def route_run():
        d = _json_body()
        if not isinstance(d, dict):
            return jsonify({"ok": False, "error": "body must be a JSON object", "code": "BAD_BODY"}), 400
        command = str(d.get("command", "") or "").strip()
        if not command:
            return jsonify({"ok": False, "error": "command is required", "code": "MISSING_COMMAND"}), 400
        first = command.split()[0].lower() if command.split() else ""
        allowlist = _load_allowlist()
        if first not in allowlist and not d.get("approve"):
            return jsonify({"ok": False, "error": "command '%s' not in allowlist" % first,
                            "code": "APPROVAL_REQUIRED", "command": command,
                            "allowlist": allowlist,
                            "hint": "add to run_allowlist.json or pass approve:true"}), 403
        try:
            timeout = max(1, min(int(d.get("timeout", 30) or 30), 300))
        except (TypeError, ValueError):
            timeout = 30
        cwd = str(d.get("cwd") or COAGENT_DIR)
        try:
            proc = subprocess.run(command, shell=True, cwd=cwd, timeout=timeout,
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace")
            sse_broadcast("command_finished", {"command": command, "exit_code": proc.returncode})
            return jsonify({"status": "ok", "command": command, "exit_code": proc.returncode,
                            "stdout": proc.stdout[-50000:], "stderr": proc.stderr[-10000:]})
        except subprocess.TimeoutExpired:
            sse_broadcast("command_finished", {"command": command, "exit_code": None, "timed_out": True})
            return jsonify({"ok": False, "error": "command timed out after %ss" % timeout,
                            "code": "TIMEOUT", "command": command}), 504
        except Exception as e:
            return jsonify({"ok": False, "error": str(e), "code": "RUN_FAILED"}), 500

    @app.route("/run/allowlist", methods=["GET"])
    @require_auth
    def route_run_allowlist():
        return jsonify({"allowlist": _load_allowlist(),
                        "note": "override via run_allowlist.json"})
