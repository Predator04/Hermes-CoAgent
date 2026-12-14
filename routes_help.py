"""System help & documentation routes."""

import json

from flask import Blueprint, Response, jsonify, request

from shared import VERSION

help_bp = Blueprint("help", __name__)


@help_bp.route("/help", methods=["GET"])
def route_help():
    """Return comprehensive help/documentation for all features."""
    fmt = request.args.get("format", "json")

    help_data = {
        "agent": "Hermes CoAgent",
        "version": VERSION,
        "description": "Desktop automation agent — control Windows via REST API",
        "auth": {
            "method": "Bearer token",
            "header": "Authorization: Bearer ***",
            "exempt_paths": ["/", "/health", "/ping", "/help", "/version", "/static/"],
        },
        "features": {
            "Core Desktop Control": {
                "mouse_click": {"method": "POST", "path": "/mouse/click", "body": {"x": 100, "y": 200, "button": "left"}, "desc": "Click at screen coordinates"},
                "mouse_move": {"method": "POST", "path": "/mouse/move", "body": {"x": 100, "y": 200}, "desc": "Move mouse to coordinates"},
                "mouse_drag": {"method": "POST", "path": "/mouse/drag", "body": {"x": 100, "y": 200, "x2": 300, "y2": 400}, "desc": "Drag from (x,y) to (x2,y2)"},
                "mouse_scroll": {"method": "POST", "path": "/mouse/scroll", "body": {"clicks": -3}, "desc": "Scroll mouse wheel"},
                "key_type": {"method": "POST", "path": "/key/type", "body": {"text": "hello world", "require_foreground_title": "Notepad"}, "desc": "Type text (unicode/ascii/scancode). Optional guards require_foreground_title / require_foreground_pid verify the foreground window first; on mismatch 409 with no keystrokes sent"},
                "key_press": {"method": "POST", "path": "/key/press", "body": {"keys": ["ctrl", "c"], "require_foreground_pid": 1234}, "desc": "Press key combination. Optional require_foreground_title / require_foreground_pid guards (409 + keys_sent:0 on mismatch)"},
                "screen": {"method": "GET", "path": "/screen", "desc": "Take screenshot (PNG bytes by default; ?quality=N for JPEG)"},
                "fresh_screenshot": {"method": "GET", "path": "/screen/fresh", "desc": "Fresh full screenshot"},
                "screen_base64": {"method": "GET", "path": "/screen/base64", "query": {"width": "downscale to max width (aspect preserved, never upscales)", "quality": "1-100 → JPEG (omitted → PNG)", "monitor": "monitor index (0 = virtual screen)", "region": "x,y,width,height crop (applied before width/quality)"}, "desc": "Screenshot as base64. Response: {ok, data, format, width, height, scaled?, region?, monitor_index?}"},
            },
            "UIA Automation": {
                "uia_tree": {"method": "GET", "path": "/uia/tree", "desc": "Get UIA accessibility tree (flat list)"},
                "uia_window_tree": {"method": "GET", "path": "/uia/tree/window/<name>", "desc": "UIA tree for a specific window"},
                "uia_click": {"method": "POST", "path": "/uia/click", "desc": "Click UIA element by name/type"},
                "uia_click_by_name": {"method": "POST", "path": "/uia/click_by_name", "body": {"name": "OK", "control_type": "Button"}, "desc": "Click UIA element by name/automation_id"},
                "uia_type": {"method": "POST", "path": "/uia/type", "body": {"text": "hello"}, "desc": "Type into UIA element"},
                "uia_find": {"method": "POST", "path": "/uia/find", "body": {"name": "Notepad", "control_type": "Window"}, "desc": "Find UIA element. Prefers top-level window over title-bar child (control_type=Window); returns element_info.score (lower is better: -1 exact+type, 0 exact, 1 substring, 2 contained, 3-5 fuzzy, +4 type mismatch) and element_info.confidence (0.0-1.0); a title-bar fallback match carries a top-level note"},
                "uia_find_hybrid": {"method": "POST", "path": "/uia/find-hybrid", "desc": "Find element (UIA → OCR fallback)"},
            },
            "SOM (Scene Object Model)": {
                "som": {"method": "GET", "path": "/som/screenshot", "desc": "Get SOM (interactive screenshot with element boxes)"},
                "som_bridge": {"method": "GET", "path": "/som/bridge", "desc": "Bridge UIA element to clickable SOM"},
                "som_per_window": {"method": "GET", "path": "/som/per-window", "desc": "Per-window SOM snapshots"},
                "som_point": {"method": "POST", "path": "/som/point", "body": {"x": 100, "y": 200}, "desc": "Get UIA element at screen coordinates"},
            },
            "OCR": {
                "ocr_screen": {"method": "POST", "path": "/uia/ocr", "desc": "OCR entire screen (text)"},
                "ocr_find": {"method": "POST", "path": "/ocr/find", "body": {"text": "Search..."}, "desc": "Find text on screen"},
                "ocr_click": {"method": "POST", "path": "/ocr/click", "body": {"text": "OK", "occurrence": 0}, "desc": "Find text and click it"},
            },
            "Process & Window Management": {
                "process_list": {"method": "GET", "path": "/process/list", "desc": "List running processes"},
                "process_start": {"method": "POST", "path": "/process/start", "body": {"path": "notepad.exe", "args": "", "wait_for_window": 5}, "desc": "Start a process. Optional wait_for_window (seconds, default 0) polls for the launched process's real top-level window (handles UWP/launcher stubs where window pid differs from spawned pid); returns window {hwnd,pid,title,rect} or window:null + window_reason"},
                "process_kill": {"method": "POST", "path": "/process/kill", "body": {"name": "notepad.exe"}, "desc": "Kill a process by name"},
                "window_list": {"method": "GET", "path": "/window/list", "query": {"all": "true|false (default false)", "visible": "true|false (default true)"}, "desc": "List windows. Default: visible on-screen top-level windows (taskbar/Alt-Tab recognizable); helper classes, minimized, and zero-size windows excluded. ?all=true (or ?visible=false) returns every enumerated window. Entries carry foreground/minimized/maximized flags, z_order, and class_name"},
                "window_focus": {"method": "POST", "path": "/window/focus", "body": {"title": "Notepad"}, "desc": "Focus/activate a window (pid, title, or name). Restores minimized, retries SetForegroundWindow + AttachThreadInput, and returns status ok only when foreground is confirmed; otherwise status focus_failed with foreground_matches false and the actual foreground window"},
                "window_close": {"method": "POST", "path": "/window/close", "body": {"title": "Untitled - Notepad"}, "desc": "Close a window gracefully (WM_CLOSE)"},
                "window_minimize": {"method": "POST", "path": "/window/minimize", "body": {"title": "Notepad"}, "desc": "Minimize a window"},
                "window_maximize": {"method": "POST", "path": "/window/maximize", "body": {"title": "Notepad"}, "desc": "Maximize a window"},
                "window_restore": {"method": "POST", "path": "/window/restore", "body": {"title": "Notepad"}, "desc": "Restore a minimized/maximized window"},
                "windows_activate": {"method": "POST", "path": "/windows/activate", "body": {"title": "Notepad"}, "desc": "Focus a window by title (media module alias)"},
            },
            "AI Copilot": {
                "copilot_goal": {"method": "POST", "path": "/copilot/goal", "body": {"goal": "open notepad and type hello", "max_steps": 10}, "desc": "Execute multi-step automation goal via AI"},
                "copilot_status": {"method": "GET", "path": "/copilot/goal/<goal_id>", "desc": "Check copilot goal execution status"},
                "copilot_stop": {"method": "POST", "path": "/copilot/stop/<goal_id>", "desc": "Stop a running copilot goal"},
            },
            "Scheduled Recipes": {
                "recipes_create": {"method": "POST", "path": "/recipes/create", "body": {"name": "daily-backup", "steps": [{"action": "click", "params": {"target": "button"}}], "schedule": "every 5 minutes"}, "desc": "Create automation recipe with schedule"},
                "recipes_list": {"method": "GET", "path": "/recipes/list", "desc": "List all recipes"},
                "recipes_get": {"method": "GET", "path": "/recipes/<recipe_id>", "desc": "Get recipe details"},
                "recipes_run": {"method": "POST", "path": "/recipes/<recipe_id>/run", "desc": "Run a recipe immediately"},
                "recipes_toggle": {"method": "POST", "path": "/recipes/<recipe_id>/toggle", "desc": "Enable/disable a recipe"},
                "recipes_delete": {"method": "POST", "path": "/recipes/<recipe_id>/delete", "desc": "Delete a recipe"},
            },
            "Browser Automation (Playwright)": {
                "browser_open": {"method": "POST", "path": "/browser/open", "body": {"url": "https://example.com", "headless": False}, "desc": "Open browser window"},
                "browser_status": {"method": "GET", "path": "/browser/status", "desc": "Get browser status"},
                "browser_list": {"method": "GET", "path": "/browser/list", "desc": "List all open browsers"},
                "browser_navigate": {"method": "POST", "path": "/browser/navigate/<id>", "body": {"url": "https://google.com"}, "desc": "Navigate to URL"},
                "browser_click": {"method": "POST", "path": "/browser/click/<id>", "body": {"selector": "h1"}, "desc": "Click a CSS selector"},
                "browser_type": {"method": "POST", "path": "/browser/type/<id>", "body": {"selector": "#search", "text": "hello"}, "desc": "Type text into element"},
                "browser_extract": {"method": "POST", "path": "/browser/extract/<id>", "body": {"selector": "h1"}, "desc": "Extract text from page"},
                "browser_screenshot": {"method": "GET", "path": "/browser/screenshot/<id>", "desc": "Take browser screenshot (returns PNG)"},
                "browser_evaluate": {"method": "POST", "path": "/browser/evaluate/<id>", "body": {"script": "document.title"}, "desc": "Execute JavaScript in browser"},
                "browser_close": {"method": "POST", "path": "/browser/close/<id>", "desc": "Close browser window"},
            },
            "Self-Healing": {
                "healer_status": {"method": "GET", "path": "/healer/status", "desc": "Get healer status (memory, health, route probing)"},
                "healer_config": {"method": "GET", "path": "/healer/config", "desc": "Current healer configuration"},
                "healer_check": {"method": "POST", "path": "/healer/check", "desc": "Run a healer check on demand"},
            },
            "Mobile Remote": {
                "mobile_dashboard": {"method": "GET", "path": "/mobile", "desc": "Mobile-friendly remote desktop dashboard (HTML)"},
                "mobile_view": {"method": "GET", "path": "/mobile/view", "desc": "Mobile viewport stream endpoint"},
            },
            "Dashboard": {
                "dashboard": {"method": "GET", "path": "/dashboard", "desc": "Full web dashboard with live controls"},
            },
            "WebSocket & Streaming": {
                "stream": {"method": "GET", "path": "/screen/stream", "desc": "WebSocket/HTTP screen stream (JPEG frames)"},
                "stream_mjpeg": {"method": "GET", "path": "/screen/stream/mjpeg", "desc": "MJPEG multipart screen stream"},
            },
            "System": {
                "ping": {"method": "GET", "path": "/ping", "desc": "Health ping"},
                "version": {"method": "GET", "path": "/version", "desc": "Version and feature list"},
                "help": {"method": "GET", "path": "/help?format=json|text", "desc": "This help page"},
                "metrics": {"method": "GET", "path": "/metrics", "desc": "Prometheus metrics"},
                "logs": {"method": "GET", "path": "/logs", "desc": "Recent console logs"},
            },
            "Telemetry": {
                "telemetry_best_strategy": {"method": "GET", "path": "/telemetry/best-strategy", "desc": "Best find strategy for app + element type"},
            },
            "Recordings": {
                "recordings_start": {"method": "POST", "path": "/recordings/start", "desc": "Start screen+mic recording"},
                "recordings_index": {"method": "POST", "path": "/recordings/index/<id>", "desc": "Build transcript + keyframe + OCR index"},
                "recordings_issue_draft": {"method": "POST", "path": "/recordings/issue-draft", "desc": "Draft (or file) a GitHub issue from a recording"},
            },
            "Power & Clipboard": {
                "power_sleep": {"method": "POST", "path": "/power/sleep", "desc": "Put system to sleep"},
                "power_shutdown": {"method": "POST", "path": "/power/shutdown", "desc": "Shut down system"},
                "clipboard_get": {"method": "GET", "path": "/clipboard/get", "desc": "Read clipboard"},
                "clipboard_set": {"method": "POST", "path": "/clipboard/set", "body": {"text": "hello"}, "desc": "Write clipboard"},
            },
            "AI Agent Gateway": {
                "agent_exec": {"method": "POST", "path": "/agent/exec", "desc": "Run installed AI agent CLI"},
                "agent_exec_to_telegram": {"method": "POST", "path": "/agent/exec-to-telegram", "desc": "Run agent, deliver to Telegram"},
            },
            "Stealth Browser": {
                "stealth_navigate": {"method": "POST", "path": "/stealth/navigate", "desc": "Undetectable browser navigation"},
                "stealth_health": {"method": "GET", "path": "/stealth/health", "desc": "Browser detectability self-test"},
            },
            "MCP Client": {
                "mcp_config": {"method": "GET", "path": "/mcp/config", "desc": "Generate MCP client configs"},
                "mcp_client_register": {"method": "POST", "path": "/mcp/client/register", "desc": "Register an external MCP server (stdio/HTTP)"},
                "mcp_client_servers": {"method": "GET", "path": "/mcp/client/servers", "desc": "List registered MCP servers"},
                "mcp_client_tools": {"method": "GET", "path": "/mcp/client/tools", "desc": "List all tools across MCP servers"},
                "mcp_client_call": {"method": "POST", "path": "/mcp/client/call", "desc": "Call a tool on a registered MCP server"},
            },
            "Skills": {
                "skills_list": {"method": "GET", "path": "/skills/list", "desc": "List loaded agent skills"},
                "skills_get": {"method": "GET", "path": "/skills/<name>", "desc": "Get a skill's body + bundled files"},
                "skills_reload": {"method": "POST", "path": "/skills/reload", "desc": "Rescan the skills directory"},
            },
            "Governance": {
                "governance_policy": {"method": "GET", "path": "/governance/policy", "desc": "Read the governance policy (allowlist/denylist/budgets)"},
                "governance_status": {"method": "GET", "path": "/governance/status", "desc": "Governance + budget usage status"},
                "governance_audit": {"method": "GET", "path": "/governance/audit", "desc": "Blocked-action audit log"},
                "governance_redact": {"method": "POST", "path": "/governance/redact", "desc": "Redact secrets/PII from text"},
            },
            "Browser Companion": {
                "companion_command": {"method": "POST", "path": "/browser/companion/command", "desc": "Send a command to the companion extension"},
                "companion_poll": {"method": "GET", "path": "/browser/companion/poll", "desc": "Extension long-poll for pending commands"},
                "companion_result": {"method": "POST", "path": "/browser/companion/result", "desc": "Extension posts a command result"},
            },
            "Deploy": {
                "deploy_oneclick": {"method": "POST", "path": "/deploy/oneclick", "desc": "One-click deploy pipeline"},
                "deploy_tunnel": {"method": "POST", "path": "/deploy/tunnel", "desc": "Start tunnel"},
            },
            "Recipes & Reminders": {
                "recipes_run": {"method": "POST", "path": "/recipes/run", "desc": "Execute automation recipe"},
                "reminders_list": {"method": "GET", "path": "/reminders/list", "desc": "List scheduled reminders"},
            },
        }
    }

    if fmt == "text":
        lines = [f"HERMES COAGENT {VERSION} — HELP", "=" * 50, ""]
        lines.append("AUTH: All endpoints require header: Authorization: Bearer ***")
        lines.append("")
        for category, endpoints in help_data["features"].items():
            lines.append(f"[{category}]")
            for name, info in endpoints.items():
                parts = [f"  {info['method']:6s} {info['path']}"]
                if "body" in info:
                    parts.append(f"          Body: {json.dumps(info['body'])}")
                parts.append(f"          {info['desc']}")
                lines.append("\n".join(parts))
            lines.append("")
        return Response("\n".join(lines), mimetype="text/plain; charset=utf-8")

    return jsonify(help_data)


def register_routes(app, state, require_auth):
    app.register_blueprint(help_bp)
    state.help = {"version": VERSION}
