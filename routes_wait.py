"""Unified server-side wait-for-condition endpoint.

POST /wait — block (server-side) until a condition is met or timeout, instead
of the client polling in its own loop.

Conditions (body.condition, or inferred from fields):
  - "window"  : a top-level window matches title/process substring (or the
                foreground window matches). NEW — no prior endpoint covered this.
  - "text"    : an OCR text substring appears on screen. Reuses
                routes_ocr.ocr_find_text (same engine as /screen/wait-text).
  - "element" : a UIA element matching `name` (+ optional `control_type`)
                appears. Reuses routes_uia._find_hybrid_element.

Common fields: timeout_ms (default 10000, clamp 1000..120000),
interval_ms (default 250, clamp 50..5000). On match the response carries the
matched window/text/element and elapsed_ms; on timeout matched:false.
"""
import time
import ctypes

from flask import jsonify

from shared import _json_body


def _list_visible_windows():
    """Compact enumeration of visible, non-minimized, titled top-level windows."""
    if not hasattr(ctypes, "windll"):
        return []
    user32 = ctypes.windll.user32
    out = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL,
                                     ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)

    def _cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buff = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buff, length + 1)
        title = buff.value
        if not title.strip():
            return True
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rect = ctypes.wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        if rect.right - rect.left <= 0 or rect.bottom - rect.top <= 0:
            return True
        out.append({
            "hwnd": int(hwnd),
            "pid": int(pid.value),
            "title": title[:200],
            "rect": {"left": rect.left, "top": rect.top,
                     "right": rect.right, "bottom": rect.bottom},
        })
        return True

    # Without argtypes, ctypes coerces every arg to 32-bit c_int — the 64-bit
    # WNDENUMPROC callback pointer gets truncated, and Windows calls a garbage
    # address (0xc0000005 access violation). Bind the full signature.
    user32.EnumWindows.argtypes = [WNDENUMPROC, ctypes.wintypes.LPARAM]
    user32.EnumWindows.restype = ctypes.wintypes.BOOL
    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return out


def _process_name(pid):
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:
        return ""


def _window_matches(d):
    """Return the matched window dict, or None if the window condition is unmet."""
    title = (d.get("title") or "").strip().lower()
    process = (d.get("process") or "").strip().lower()
    if not title and not process:
        return None
    if bool(d.get("foreground")):
        from routes_mouse import _fg_window_info
        fg = _fg_window_info() or {}
        if title and title not in (fg.get("title") or "").lower():
            return None
        if process and process not in (fg.get("proc") or "").lower():
            return None
        return fg or None
    for w in _list_visible_windows():
        if title and title not in w["title"].lower():
            continue
        if process:
            pname = _process_name(w["pid"]).lower()
            if process not in pname and process not in w["title"].lower():
                continue
        return w
    return None


def register_routes(app, state, require_auth):

    @app.route("/wait", methods=["POST"])
    @require_auth
    def route_wait():
        d = _json_body() or {}
        if not isinstance(d, dict):
            return jsonify({"ok": False, "error": "body must be an object",
                            "code": "BAD_REQUEST", "http": 400}), 400

        condition = (d.get("condition") or d.get("wait") or "").strip().lower()
        if not condition:
            if d.get("title") or d.get("process") or d.get("foreground"):
                condition = "window"
            elif d.get("text"):
                condition = "text"
            elif d.get("name") or d.get("control_type"):
                condition = "element"
        if condition not in ("window", "text", "element"):
            return jsonify({"ok": False, "error":
                            "condition must be one of window|text|element",
                            "code": "BAD_WAIT_CONDITION", "http": 400}), 400

        # Validate condition-specific required fields up front (fail fast, not at timeout).
        if condition == "window" and not (d.get("title") or d.get("process")):
            return jsonify({"ok": False, "error": "title or process is required for window wait",
                            "code": "BAD_REQUEST", "http": 400}), 400
        if condition == "text" and not (d.get("text") or "").strip():
            return jsonify({"ok": False, "error": "text is required for text wait",
                            "code": "BAD_REQUEST", "http": 400}), 400
        if condition == "element" and not (d.get("name") or d.get("text") or "").strip():
            return jsonify({"ok": False, "error": "name is required for element wait",
                            "code": "BAD_REQUEST", "http": 400}), 400

        try:
            timeout_ms = int(d.get("timeout_ms", 10000))
        except (TypeError, ValueError):
            timeout_ms = 10000
        timeout_ms = max(1000, min(120000, timeout_ms))
        try:
            interval_ms = int(d.get("interval_ms", 250))
        except (TypeError, ValueError):
            interval_ms = 250
        interval_ms = max(50, min(5000, interval_ms))

        start = time.monotonic()
        deadline = start + timeout_ms / 1000.0

        while True:
            if condition == "window":
                matched = _window_matches(d)
                if matched:
                    return jsonify({"ok": True, "matched": True,
                                    "elapsed_ms": int((time.monotonic() - start) * 1000),
                                    "condition": "window", "window": matched})
            elif condition == "text":
                from routes_ocr import ocr_find_text, _screen_img
                img = _screen_img(force=True)
                if img is None:
                    return jsonify({"ok": False, "error": "screen capture failed",
                                    "code": "CAPTURE_FAILED", "http": 500}), 500
                result = ocr_find_text((d.get("text") or "").strip(), pil_img=img, fresh=False)
                if result and isinstance(result[0], dict) and "error" in result[0]:
                    return jsonify({"ok": False, "error": result[0]["error"],
                                    "code": "OCR_FAILED", "http": 500}), 500
                if result:
                    return jsonify({"ok": True, "matched": True,
                                    "elapsed_ms": int((time.monotonic() - start) * 1000),
                                    "condition": "text", "text": (d.get("text") or "").strip(),
                                    "matches": result})
            elif condition == "element":
                from routes_uia import _find_hybrid_element, _get_uia_engine
                name = (d.get("name") or d.get("text") or "").strip()
                ue = _get_uia_engine()
                el = _find_hybrid_element(ue, name, (d.get("control_type") or "").strip(),
                                          fallback_to_ocr=False)
                if el and el.get("found"):
                    return jsonify({"ok": True, "matched": True,
                                    "elapsed_ms": int((time.monotonic() - start) * 1000),
                                    "condition": "element", "element": el})

            if time.monotonic() >= deadline:
                break
            time.sleep(interval_ms / 1000.0)

        return jsonify({"ok": True, "matched": False,
                        "elapsed_ms": int((time.monotonic() - start) * 1000),
                        "condition": condition, "timeout_ms": timeout_ms})
