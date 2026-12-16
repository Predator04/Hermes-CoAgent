"""System help & documentation routes."""

import json
import time
from datetime import datetime, timezone

from flask import Blueprint, Response, jsonify, request, g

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
        "error_shape": {
            "envelope": {"ok": False, "error": "<human message>", "code": "<MACHINE_CODE>", "http": "<status>"},
            "note": "Every unhandled 4xx/5xx returns this envelope (codes: BAD_REQUEST, UNAUTHORIZED, FORBIDDEN, NOT_FOUND, METHOD_NOT_ALLOWED, PAYLOAD_TOO_LARGE, TOO_MANY_REQUESTS, INTERNAL_ERROR). Guard failures (409) carry a `reason` field plus meaningful HTTP status. Success responses use ok:true or a domain status field.",
        },
        "reliability": {
            "request_id": "Every response carries X-Request-Id (echoes a client X-Request-Id when supplied); error JSON bodies also include request_id.",
            "idempotency": "POST /mouse/click, /key/type, /key/press, /chain and /process/start accept idempotency_key (body) or Idempotency-Key (header). Repeating the same key within 120s returns the stored result with replayed:true instead of re-executing.",
            "capabilities": "GET /capabilities returns a machine-readable endpoint + feature summary (auth required); ?compact=true omits the groups manifest for a lean {capabilities, capability_count, group_count} shape.",
            "rate_limit": "Non-exempt responses carry X-RateLimit-Limit / X-RateLimit-Remaining / X-RateLimit-Reset headers so clients can back off politely.",
            "echo": "GET /echo returns request id, server-side headers (auth redacted), server time, and latency for tunnel/debug triage.",
        },
        "auth": {
            "method": "Bearer token",
            "header": "Authorization: Bearer ***",
            "exempt_paths": ["/", "/health", "/ping", "/version", "/favicon.ico", "/setup", "/setup-status", "/auth/dashboard-handoff/exchange", "/mobile"],
            "note": "All other endpoints (including /help) require a Bearer token.",
        },
        "governance": {
            "title": "Input Governance (/key/type, /key/press)",
            "note": "Every guard below is opt-in and returns a structured response with no keystrokes sent. Omitting the guard fields leaves behavior unchanged.",
            "reasons": [
                {
                    "reason": "trivial_keystroke_blocked",
                    "endpoint": "/key/type",
                    "rule": "text of 5 characters or fewer is refused before any keystroke lands (stray Enter / mis-parsed token protection).",
                    "http": 200,
                    "example_response": {"status": "blocked", "reason": "trivial_keystroke_blocked"},
                    "note": "\"7*6=\" (4 chars) blocked; \"123+456=\" (8 chars) allowed.",
                },
                {
                    "reason": "foreground_title_mismatch",
                    "endpoint": "/key/type, /key/press",
                    "rule": "require_foreground_title present and the foreground title does not contain it.",
                    "http": 409,
                    "example_response": {"error": "key guard: foreground title does not match require_foreground_title", "reason": "foreground_title_mismatch", "foreground": {"hwnd": 0, "pid": 0, "title": "...", "process": "..."}, "keys_sent": 0},
                },
                {
                    "reason": "foreground_pid_mismatch",
                    "endpoint": "/key/type, /key/press",
                    "rule": "require_foreground_pid present and differs from the foreground pid.",
                    "http": 409,
                    "example_response": {"error": "key guard: foreground PID does not match require_foreground_pid", "reason": "foreground_pid_mismatch", "keys_sent": 0},
                },
                {
                    "reason": "invalid_require_foreground_pid",
                    "endpoint": "/key/type, /key/press",
                    "rule": "require_foreground_pid present but not an integer.",
                    "http": 400,
                    "example_response": {"error": "key guard: require_foreground_pid must be an integer", "reason": "invalid_require_foreground_pid"},
                },
                {
                    "reason": "fg_window_unavailable",
                    "endpoint": "/key/type, /key/press",
                    "rule": "a foreground guard is active but the foreground window cannot be resolved.",
                    "http": 409,
                    "example_response": {"error": "key guard: cannot resolve foreground window", "reason": "fg_window_unavailable", "keys_sent": 0},
                },
                {
                    "reason": "hwnd_mismatch | pid_mismatch | title_mismatch | process_mismatch",
                    "endpoint": "/key/type, /key/press",
                    "rule": "a `target` object was supplied and the foreground window does not match it.",
                    "http": 409,
                    "example_response": {"error": "input preflight: foreground window does not match target", "reason": "pid_mismatch", "foreground": {"hwnd": 0, "pid": 0, "title": "...", "process": "..."}, "target": {"pid": 1234}},
                },
                {
                    "reason": "coord_out_of_bounds",
                    "endpoint": "/key/type, /key/press",
                    "rule": "a `target` object was supplied and a coordinate falls outside its window rect.",
                    "http": 409,
                    "example_response": {"error": "input preflight: coordinates outside target window", "reason": "coord_out_of_bounds", "point": {"x": 0, "y": 0}, "rect": {"left": 0, "top": 0, "right": 0, "bottom": 0}},
                },
                {
                    "reason": "scancode_unavailable",
                    "endpoint": "/key/type (mode=scancode)",
                    "rule": "mode=scancode requested but the uia_engine module is unavailable.",
                    "http": 501,
                    "example_response": {"error": "uia_engine unavailable for scancode typing"},
                },
            ],
        },
        "features": {
            "Core Desktop Control": {
                "mouse_click": {"method": "POST", "path": "/mouse/click", "body": {"x": 100, "y": 200, "button": "left", "verify": True}, "desc": "Click at screen coordinates. Optional verify:true (or {\"text\":...} for type) adds verified + evidence {screen_changed, foreground_matches?, text_present?} after the action"},
                "mouse_move": {"method": "POST", "path": "/mouse/move", "body": {"x": 100, "y": 200}, "desc": "Move mouse to coordinates"},
                "mouse_drag": {"method": "POST", "path": "/mouse/drag", "body": {"x": 100, "y": 200, "x2": 300, "y2": 400}, "desc": "Drag from (x,y) to (x2,y2)"},
                "mouse_scroll": {"method": "POST", "path": "/mouse/scroll", "body": {"clicks": -3}, "desc": "Scroll mouse wheel"},
                "key_type": {"method": "POST", "path": "/key/type", "body": {"text": "hello world", "require_foreground_title": "Notepad", "verify": True}, "desc": "Type text (unicode/ascii/scancode). Optional guards require_foreground_title / require_foreground_pid verify the foreground window first; on mismatch 409 with no keystrokes sent. Optional verify:true adds verified + evidence {screen_changed, ...}; verify:{\"text\":\"needle\"} also OCR-checks the text landed"},
                "key_press": {"method": "POST", "path": "/key/press", "body": {"keys": ["ctrl", "c"], "require_foreground_pid": 1234, "verify": True}, "desc": "Press key combination. Optional require_foreground_title / require_foreground_pid guards (409 + keys_sent:0 on mismatch). Optional verify:true adds verified + evidence"},
                "screen": {"method": "GET", "path": "/screen", "desc": "Take screenshot (PNG bytes by default; ?quality=N for JPEG)"},
                "fresh_screenshot": {"method": "GET", "path": "/screen/fresh", "desc": "Fresh full screenshot"},
                "screen_base64": {"method": "GET", "path": "/screen/base64", "query": {"width": "downscale to max width (aspect preserved, never upscales)", "quality": "1-100 → JPEG (omitted → PNG)", "monitor": "monitor index (0 = virtual screen)", "region": "x,y,width,height crop (applied before width/quality)"}, "desc": "Screenshot as base64. Response: {ok, data, format, width, height, etag, scaled?, region?, monitor_index?}. Supports If-None-Match → 304 (etag = sha256 of frame)"},
                "screen_hash": {"method": "GET", "path": "/screen/hash", "query": {"since": "prior etag (optional)", "monitor": "monitor index"}, "desc": "Cheap screen-state fingerprint {ok, etag, changed, width, height} — no image bytes. ?since=<etag> → changed:true when the frame differs; poll this and fetch /screen/base64 only when changed"},
                "screen_monitors": {"method": "GET", "path": "/screen/monitors", "desc": "Enumerate physical monitors {ok, count, virtual, monitors:[{index,name,primary,x,y,width,height,work}]}. index 1..N matches /screen?monitor=N and /screen/hash?monitor=N (0 = full virtual desktop, see 'virtual')"},
            },
            "UIA Automation": {
                "uia_tree": {"method": "GET", "path": "/uia/tree", "desc": "Get UIA accessibility tree (flat list)"},
                "uia_window_tree": {"method": "GET", "path": "/uia/tree/window/<name>", "desc": "UIA tree for a specific window"},
                "uia_click": {"method": "POST", "path": "/uia/click", "desc": "Click UIA element by name/type"},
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
                "ocr_find": {"method": "POST", "path": "/ocr/find", "body": {"text": "Search..."}, "desc": "Find text on screen; each match carries center + bounds (word-level) + confidence"},
                "ocr_read": {"method": "POST", "path": "/ocr/read", "body": {"lang": "eng", "tie_to_uia": True, "line_mode": "tesseract|y_overlap", "region": {"x": 0, "y": 0, "width": 800, "height": 600}}, "desc": "Structured full-screen OCR: every word with bounds/center/confidence + line/block numbers + line-level aggregation. tie_to_uia:true enriches each word with the smallest UIA element whose rect contains its center. line_mode:y_overlap groups words into lines by vertical overlap instead of coarse tesseract line_num. region crops the capture first and offsets returned coords back to full-screen space. Response {ok, word_count, line_count, words, lines, text}"},
            },
            "Process & Window Management": {
                "process_list": {"method": "GET", "path": "/process/list", "query": {"name": "substring filter on process name", "limit": "max rows (1-1000)", "sort": "mem|cpu|name|pid (default mem)", "fields": "comma-separated projection e.g. name,pid,memory_mb"}, "desc": "List running processes (filter -> sort -> limit -> project)"},
                "chain": {"method": "POST", "path": "/chain", "body": {"actions": [{"type": "focus", "title": "Notepad"}, {"type": "type", "text": "hello world"}, {"type": "screenshot", "width": 800, "quality": 40}], "halt_on_error": True, "dry_run": True}, "desc": "Run a sequence of actions server-side in one call. Step types: click, move, type, hotkey, scroll, focus, screenshot. Per-step guards apply exactly as individual calls (target preflight, require_foreground_*, trivial_keystroke_blocked). dry_run:true validates all steps and returns a per-step would-do/would-block plan without executing anything. halt_on_error:true stops at first failure. Returns {status, count, requested, failed, halted, results}"},
                "process_start": {"method": "POST", "path": "/process/start", "body": {"path": "notepad.exe", "args": "", "wait_for_window": 5}, "desc": "Start a process. Optional wait_for_window (seconds, default 0) polls for the launched process's real top-level window (handles UWP/launcher stubs where window pid differs from spawned pid); returns window {hwnd,pid,title,rect} or window:null + window_reason"},
                "process_kill": {"method": "POST", "path": "/process/kill", "body": {"name": "notepad.exe"}, "desc": "Kill a process by name"},
                "window_list": {"method": "GET", "path": "/window/list", "query": {"all": "true|false (default false)", "visible": "true|false (default true)", "since": "prior etag for diff: adds changed/added/removed", "etag": "response carries etag; supports If-None-Match → 304"}, "desc": "List windows. Default: visible on-screen top-level windows (taskbar/Alt-Tab recognizable); helper classes, minimized, and zero-size windows excluded. ?all=true (or ?visible=false) returns every enumerated window. Entries carry foreground/minimized/maximized flags, z_order, and class_name. ?since=<etag> returns changed + added/removed diff instead of a blind full re-read"},
                "wait": {"method": "POST", "path": "/wait", "body": {"condition": "window|text|element", "title": "window title substring", "process": "process name substring", "foreground": "true = wait for foreground match", "text": "OCR text substring", "name": "UIA element name", "control_type": "UIA control type", "timeout_ms": 10000, "interval_ms": 250}, "desc": "Server-side wait-for-condition (one call instead of a client poll loop). condition window (title/process, or foreground), text (OCR substring), element (UIA name) — inferred from fields if omitted. Blocks up to timeout_ms (clamp 1000-120000), polls every interval_ms (50-5000). Returns {ok, matched, elapsed_ms, condition, window|text+matches|element}"},
                "session_snapshot": {"method": "GET", "path": "/session/snapshot", "desc": "Read-only snapshot of the open desktop: foreground window, top-level windows (z-order/rect/minimized/maximized/foreground flags/proc), and unique window-owning apps. No side effects — the read half of a future save/restore. Response {ok, timestamp, foreground, window_count, app_count, windows, apps}"},
                "session_restore": {"method": "POST", "path": "/session/restore", "body": {"snapshot": {"windows": "[from /session/snapshot]"}, "dry_run": True}, "desc": "Restore window layout from a snapshot keyed on (proc,title). dry_run:true (default) returns the plan only — matched/unmatched counts and per-window actions (move/resize/minimize/maximize/restore/focus/noop) without touching anything. dry_run:false executes the plan and reports execution counts"},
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
            "Agent Presence & Cursor": {
                "presence": {"method": "GET", "path": "/presence", "desc": "Current presence holder, claim, and agent colors"},
                "presence_claim": {"method": "POST", "path": "/presence/claim", "desc": "Claim presence (turn-taking) for an agent"},
                "presence_release": {"method": "POST", "path": "/presence/release", "desc": "Release presence"},
                "cursor_enable": {"method": "POST", "path": "/cursor/enable", "desc": "Enable/disable the agent cursor skin (replaces the real cursor with a colored per-agent cursor)"},
                "mouse_glide": {"method": "POST", "path": "/mouse/glide", "body": {"x": 800, "y": 600, "duration_ms": 800, "easing": "ease_in_out"}, "desc": "Smoothly animate the cursor to (x,y) with easing"},
                "ghost_move": {"method": "POST", "path": "/ghost/move", "body": {"x": 100, "y": 200}, "desc": "Move the ghost cursor marker"},
                "ghost_intent": {"method": "POST", "path": "/ghost/intent", "body": {"x": 100, "y": 200, "action": "click", "label": "Save"}, "desc": "Show a labeled intent preview at (x,y)"},
                "ghost_show": {"method": "POST", "path": "/ghost/show", "desc": "Reveal an agent's ghost cursor"},
                "ghost_hide": {"method": "POST", "path": "/ghost/hide", "desc": "Hide an agent's ghost cursor"},
            },
            "Narrator & Teammate": {
                "narrate_speak": {"method": "POST", "path": "/narrate/speak", "body": {"text": "hello"}, "desc": "Speak text through the narrator bubble"},
                "narrate_interrupt": {"method": "POST", "path": "/narrate/interrupt", "desc": "Interrupt the current narration"},
                "narrate_reply": {"method": "POST", "path": "/narrate/reply", "desc": "Narrate a reply"},
                "narrate_state": {"method": "GET", "path": "/narrate/state", "desc": "Current narrator state"},
                "teammate_do": {"method": "POST", "path": "/do", "desc": "Run a teammate action"},
                "teammate_kb": {"method": "GET", "path": "/kb", "desc": "Agent knowledge base / golden paths"},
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
                "help": {"method": "GET", "path": "/help", "desc": "This help page. ?compact=true returns just [{method,path,desc}] one-liners for token-lean discovery"},
                "metrics": {"method": "GET", "path": "/metrics", "desc": "Prometheus metrics"},
                "logs": {"method": "GET", "path": "/logs", "desc": "Recent console logs"},
                "health_score": {"method": "GET", "path": "/health/score", "desc": "Single-call health summary {ok, score (0-100), uptime_seconds, version, error_rate, total_hits, total_errors, latency_ms:{p50,p90,p99}, rate_limit:{limit,refill_per_sec,active_clients}}. Score = 100 minus error-rate and latency penalties"},
                "audit_log": {"method": "GET", "path": "/audit/log", "desc": "Action audit log: bounded ring buffer of mutating requests (id, ts, method, path, status, request_id, latency_ms, sanitized params). ?since=<id> returns only entries newer than id. Sensitive keys (password/token/secret/auth) redacted"},
                "audit_log_clear": {"method": "POST", "path": "/audit/log/clear", "desc": "Clear the action audit log"},
                "file_watch_start": {"method": "POST", "path": "/file/watch", "body": {"path": "C:/folder", "recursive": True, "patterns": ["*.log"]}, "desc": "Start watching a folder for changes (polling, no deps). Returns {ok, watch_id}"},
                "file_watch_list": {"method": "GET", "path": "/file/watch", "desc": "List active watches {ok, count, watches:[{watch_id, path, recursive, patterns, seq, change_count, snapshot_size}]}"},
                "file_watch_stop": {"method": "DELETE", "path": "/file/watch/<watch_id>", "desc": "Stop a watch"},
                "file_watch_changes": {"method": "GET", "path": "/file/watch/changes", "desc": "Poll changes (added/modified/deleted) since a sequence number {ok, watch_id, since, seq, count, changes:[{seq, ts, event, rel, path, size, mtime}]}"},
                "file_watch_wait": {"method": "POST", "path": "/file/watch/wait", "body": {"watch_id": "1", "timeout_ms": 10000, "interval_ms": 250}, "desc": "Block until a change arrives (pairs with /wait semantics) {ok, matched, elapsed_ms, seq, count, changes}"},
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
                "clipboard_get": {"method": "GET", "path": "/clipboard/get", "desc": "Read clipboard. Secret-looking text (API keys, PATs, JWTs, private keys) is redacted by default; pass ?reveal=true to see raw values. Response carries redacted:true|false and a formats list when ?formats=1"},
                "clipboard_set": {"method": "POST", "path": "/clipboard/set", "body": {"text": "hello"}, "desc": "Write clipboard (text; also type=image|files|html|rtf). Plain-text writes are capped at 1,000,000 chars (413 on overflow)"},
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

    if request.args.get("compact", "").lower() in ("1", "true", "yes"):
        endpoints = []
        for _category, eps in help_data["features"].items():
            for _name, info in eps.items():
                desc = info.get("desc", "") or ""
                if len(desc) > 64:
                    desc = desc[:63].rstrip() + "…"
                endpoints.append({
                    "method": info.get("method", ""),
                    "path": info.get("path", ""),
                    "desc": desc,
                })
        return jsonify({
            "agent": "Hermes CoAgent",
            "version": VERSION,
            "compact": True,
            "count": len(endpoints),
            "endpoints": endpoints,
        })

    if fmt == "text":
        lines = [f"HERMES COAGENT {VERSION} — HELP", "=" * 50, ""]
        lines.append("AUTH: All endpoints require header: Authorization: Bearer ***")
        lines.append("ERROR SHAPE: unhandled 4xx/5xx -> {ok:false, error, code, http}; guards -> 409 {reason, ...}")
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
        gov = help_data.get("governance", {})
        if gov:
            lines.append(f"[{gov.get('title', 'Governance')}]")
            lines.append(gov.get("note", ""))
            lines.append("")
            for r in gov.get("reasons", []):
                lines.append(f"  {r['reason']}  ({r['endpoint']}, HTTP {r['http']})")
                lines.append(f"      Rule: {r['rule']}")
                lines.append(f"      Example response: {json.dumps(r.get('example_response', {}))}")
                if r.get("note"):
                    lines.append(f"      {r['note']}")
                lines.append("")
        return Response("\n".join(lines), mimetype="text/plain; charset=utf-8")

    return jsonify(help_data)


_ECHO_START = time.time()


@help_bp.route("/echo", methods=["GET", "POST"])
def route_echo():
    """Echo request metadata for tunnel/debug triage (auth required).

    Returns the request id, the server's view of the request headers (auth
    redacted), server time, and server-side processing latency so an agent can
    correlate logs and measure round-trip vs server-side cost.
    """
    t0 = time.time()
    headers = {}
    for k, v in request.headers.items():
        kl = k.lower()
        if kl in ("authorization", "x-hermes-token", "x-api-key", "cookie"):
            headers[k] = "Bearer [REDACTED]" if kl == "authorization" and v.startswith("Bearer ") else "[REDACTED]"
        else:
            headers[k] = v
    return jsonify({
        "ok": True,
        "agent": "Hermes CoAgent",
        "version": VERSION,
        "request_id": getattr(g, "request_id", None),
        "echo_request_id": request.headers.get("X-Request-Id"),
        "method": request.method,
        "path": request.path,
        "remote_addr": request.remote_addr,
        "server_time_utc": datetime.now(timezone.utc).isoformat(),
        "server_time_epoch": round(time.time(), 3),
        "uptime_seconds": int(time.time() - _ECHO_START),
        "latency_ms": round((time.time() - t0) * 1000, 3),
        "headers": headers,
        "query": dict(request.args),
    })


def register_routes(app, state, require_auth):
    app.register_blueprint(help_bp)
    state.help = {"version": VERSION}
