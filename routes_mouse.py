"""Mouse, keyboard, input, and action-chain routes."""
import threading
import time
import ctypes
import ctypes.wintypes
import hashlib
import json
import math
import random
from flask import jsonify, request, Response
from shared import _json_body, _log, _missing_field, _result_response, sse_broadcast
from shared import idempotency_key, idempotency_replay, idempotency_store


# ── /mouse/glide: pure easing + interpolation helpers ────────────────────
# Kept module-level (not nested inside register_routes) so tests can call
# them without spinning up a Flask app or touching the real cursor.
GLIDE_EASINGS = ("linear", "ease_in", "ease_out", "ease_in_out")


def _ease(t, kind):
    """Clamp t to [0,1] then apply one of the four supported easings.

    linear    → t
    ease_in   → t*t           (slow start, fast end)
    ease_out  → 1-(1-t)^2     (fast start, slow end)
    ease_in_out → smoothstep  (slow-fast-slow)
    """
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    if kind == "linear":
        return float(t)
    if kind == "ease_in":
        return float(t * t)
    if kind == "ease_out":
        inv = 1.0 - t
        return float(1.0 - inv * inv)
    # ease_in_out (default): cubic smoothstep 3t^2 - 2t^3
    return float(t * t * (3.0 - 2.0 * t))


def _glide_interpolate(x0, y0, x1, y1, t, kind="ease_in_out"):
    """Return (x, y) at normalized progress ``t`` under easing ``kind``.

    Pure: no I/O, no cursor call. Exposed for tests + any future caller that
    wants the same curve without driving the mouse.
    """
    e = _ease(float(t), kind)
    return (x0 + (x1 - x0) * e, y0 + (y1 - y0) * e)

try:
    import pyautogui
    pyautogui.FAILSAFE = False
except ImportError:
    pyautogui = None
    import types as _t
    _s = _t.ModuleType('pyautogui')
    for a in ('position','moveTo','click','doubleClick','rightClick','typewrite','hotkey','scroll','drag'):
        setattr(_s, a, lambda *a,**kw: None)
    _s.FAILSAFE = False
    pyautogui = _s

PULSE_DEFAULT_COLOR = 0x00FF00
PULSE_ACTION_COLORS = {"click": 0xFF4400, "doubleclick": 0xFF4400, "rightclick": 0xFF4400,
                       "type": 0x4488FF, "hotkey": 0xFF00FF, "scroll": 0xFFFF00, "drag": 0xFFAA00}

# Window-state snapshots for /window/list `?since=` diffing (LRU, capped).
_WINDOW_SNAPSHOTS = {}
_WINDOW_SNAPSHOTS_LOCK = threading.Lock()
_WINDOW_SNAPSHOTS_MAX = 20


def _window_state_hash(windows):
    """Deterministic hash of a window list (hwnd+title+rect), for etag/since."""
    key = sorted(
        (int(w.get("hwnd", 0)), str(w.get("title", "")),
         int(w.get("rect", {}).get("left", 0)), int(w.get("rect", {}).get("top", 0)))
        for w in windows
    )
    return '"' + hashlib.sha256(json.dumps(key, ensure_ascii=True).encode()).hexdigest()[:16] + '"'


def _not_modified(etag):
    """Return a 304 empty response when If-None-Match matches `etag`."""
    if etag and request.headers.get("If-None-Match") == etag:
        return Response(status=304)
    return None

def _as_bool(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
    return bool(value)

def _screen_hash():
    try:
        from routes_ocr import _capture_raw
        data = _capture_raw(force=True)
        if not data:
            return None
        return hashlib.blake2b(data, digest_size=16).hexdigest()
    except Exception as e:
        _log(f"Click retry screenshot hash failed: {type(e).__name__}: {e}")
        return None


def _verify_requested(d):
    """True when a request/action carries a truthy `verify` flag."""
    v = d.get("verify") if isinstance(d, dict) else None
    if v is None or v is False:
        return False
    if isinstance(v, dict):
        return bool(v)
    return True


def _verify_action_landed(action_type, d, before_hash):
    """Compute post-action verification. Returns (verified, evidence).

    Signals (all best-effort heuristics, not proof):
      - screen_changed: frame hash differs before/after
      - foreground_matches: when require_foreground_* was supplied, still matches
      - text_present (type only, verify.text given): OCR sees the text
    `verified` = text_present (when a text needle is requested) else screen_changed.
    """
    evidence = {}
    after_hash = _screen_hash()
    screen_changed = bool(before_hash and after_hash and before_hash != after_hash)
    evidence["screen_changed"] = screen_changed
    evidence["before_hash"] = before_hash
    evidence["after_hash"] = after_hash

    if d.get("require_foreground_title") or d.get("require_foreground_pid"):
        fg = _fg_window_info()
        fg_ok = None
        if fg:
            fg_ok = True
            if d.get("require_foreground_title") and str(d["require_foreground_title"]).lower() not in fg["title"].lower():
                fg_ok = False
            if d.get("require_foreground_pid"):
                try:
                    fg_ok = fg_ok and (int(d["require_foreground_pid"]) == fg["pid"])
                except (TypeError, ValueError):
                    fg_ok = False
            evidence["foreground_matches"] = fg_ok
            evidence["foreground"] = {"title": fg["title"][:200], "pid": fg["pid"]}

    text_needle = None
    v = d.get("verify")
    if isinstance(v, dict):
        text_needle = v.get("text")
    if text_needle and action_type == "type":
        try:
            from routes_uia import _ocr_screen_text
            screen_text = _ocr_screen_text() or ""
        except Exception:
            screen_text = ""
        text_present = bool(screen_text and str(text_needle).lower() in screen_text.lower())
        evidence["text_present"] = text_present
        evidence["text_needle"] = str(text_needle)
        return text_present, evidence
    return screen_changed, evidence


def _merge_verify(result, action_type, d, before_hash):
    """Attach `verified` + `evidence` to an action's response, otherwise unchanged."""
    payload, status_code = _result_payload(result)
    if not isinstance(payload, dict):
        payload = {"result": payload}
    verified, evidence = _verify_action_landed(action_type, d, before_hash)
    payload["verified"] = verified
    payload["evidence"] = evidence
    if status_code != 200:
        return jsonify(payload), status_code
    return jsonify(payload)

def _response_failed(result):
    if isinstance(result, tuple):
        try:
            return int(result[1]) >= 400
        except Exception:
            return False
    status_code = getattr(result, "status_code", 200)
    try:
        return int(status_code) >= 400
    except Exception:
        return False

def _result_payload(result):
    response = result
    status_code = getattr(result, "status_code", 200)
    if isinstance(result, tuple):
        response = result[0]
        if len(result) > 1:
            status_code = result[1]
    try:
        status_code = int(status_code)
    except Exception:
        status_code = 200
    if hasattr(response, "get_json"):
        payload = response.get_json(silent=True)
    elif hasattr(response, "json"):
        payload = response.json() if callable(response.json) else response.json
    else:
        payload = response
    if isinstance(payload, (dict, list, str, int, float, bool)) or payload is None:
        return payload, status_code
    return str(payload), status_code


def _idempotency_hit(d):
    """(payload, status) if this request is an idempotent replay, else None."""
    return idempotency_replay(d)


def _idempotency_save(d, result):
    """Store the action result under its idempotency key, then return result unchanged."""
    key = idempotency_key(d)
    if key:
        payload, status = _result_payload(result)
        idempotency_store(key, payload, status)
    return result


def _step_failed(payload, status_code):
    """A chain/act step counts as failed on a hard HTTP error OR a soft failure.

    Soft failures: ok:false, or status in blocked/failed/focus_failed/error —
    this is what `halt_on_error` keys off so a blocked keystroke stops the chain
    just like a 500 would.
    """
    if status_code >= 400:
        return True
    if isinstance(payload, dict):
        if payload.get("ok") is False:
            return True
        if payload.get("status") in ("blocked", "failed", "focus_failed", "error"):
            return True
    return False

def _record_action(action_type, data, result=None):
    try:
        import coagent_features as cf
        recorder = getattr(cf, "record_action", None)
        if recorder:
            recorder(action_type, data, result)
    except ModuleNotFoundError as e:
        if e.name != "coagent_features":
            _log(f"Session recording failed for {action_type}: {type(e).__name__}: {e}")
    except Exception as e:
        _log(f"Session recording failed for {action_type}: {type(e).__name__}: {e}")

def _set_cursor_pos(x, y):
    if hasattr(ctypes, "windll"):
        ctypes.windll.user32.SetCursorPos(int(x), int(y))
        return
    pyautogui.moveTo(int(x), int(y))

# ── Input preflight guard (opt-in target verification) ───────────────────
# The #1 silent failure in unattended desktop automation is input landing in
# the wrong window: a focus change, stray popup, or stale coordinate turns a
# "click OK" into typing into the wrong app. This guard, when a caller supplies
# a `target` object, verifies the foreground window matches (by hwnd / pid /
# title / process) and that any supplied coordinates fall inside that window's
# screen rect BEFORE any input is injected. Without `target` it is a no-op.

def _process_name(pid):
    """Resolve a PID to its executable basename (lowercase) via Win32."""
    try:
        if not hasattr(ctypes, "windll"):
            return ""
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return ""
        try:
            import os
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.wintypes.DWORD(1024)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
            return ""
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        return ""


def _fg_window_info():
    """Return {hwnd, title, pid, proc, rect} for the foreground window, or None."""
    try:
        if not hasattr(ctypes, "windll"):
            return None
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return None
        title = ""
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buff = ctypes.create_unicode_buffer(length + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rect = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return {
            "hwnd": int(hwnd),
            "title": title,
            "pid": int(pid.value),
            "proc": _process_name(pid.value),
            "rect": {"left": rect.left, "top": rect.top, "right": rect.right, "bottom": rect.bottom},
        }
    except Exception:
        return None


def _preflight_guard(body):
    """Verify foreground window + coordinate bounds before input lands.

    Returns (ok: bool, error_response_or_None). Opt-in: only active when the
    request body carries a non-empty `target` object, so existing callers are
    unaffected. On mismatch returns a structured 409 so the agent can react
    instead of mis-clicking/typing into the wrong window.
    """
    if not isinstance(body, dict):
        return True, None
    target = body.get("target")
    if not isinstance(target, dict) or not target:
        return True, None

    fg = _fg_window_info()
    if fg is None:
        return False, (jsonify({
            "error": "input preflight: cannot resolve foreground window",
            "reason": "fg_window_unavailable",
            "target": target,
        }), 409)

    failed = None
    try:
        if target.get("hwnd") is not None:
            want = int(target["hwnd"])
            if want != fg["hwnd"]:
                failed = {"reason": "hwnd_mismatch", "expected": want, "actual": fg["hwnd"]}
        if failed is None and target.get("pid") is not None:
            want = int(target["pid"])
            if want != fg["pid"]:
                failed = {"reason": "pid_mismatch", "expected": want, "actual": fg["pid"]}
    except (TypeError, ValueError):
        return False, (jsonify({"error": "input preflight: hwnd/pid must be integers"}), 400)
    if failed is None and target.get("title"):
        want = str(target["title"]).lower()
        if want not in fg["title"].lower():
            failed = {"reason": "title_mismatch", "expected": target["title"], "actual": fg["title"]}
    if failed is None and target.get("process"):
        want = str(target["process"]).lower()
        if want not in fg["proc"] and want not in fg["title"].lower():
            failed = {"reason": "process_mismatch", "expected": target["process"], "actual": fg["proc"]}

    if failed is not None:
        return False, (jsonify({
            "error": "input preflight: foreground window does not match target",
            "reason": failed["reason"],
            "expected": failed.get("expected"),
            "foreground": {
                "hwnd": fg["hwnd"], "pid": fg["pid"],
                "title": fg["title"][:200], "process": fg["proc"],
            },
            "target": target,
        }), 409)

    # Coordinate bounds check — collect every (x, y) pair the action may use.
    points = []
    if body.get("x") is not None and body.get("y") is not None:
        points.append((body.get("x"), body.get("y")))
    for key in ("x1", "x2"):
        if body.get(key) is not None and body.get(key.replace("x", "y")) is not None:
            points.append((body.get(key), body.get(key.replace("x", "y"))))
    for key in ("from", "to"):
        sub = body.get(key)
        if isinstance(sub, dict) and sub.get("x") is not None and sub.get("y") is not None:
            points.append((sub.get("x"), sub.get("y")))

    r = fg["rect"]
    for sx, sy in points:
        try:
            px, py = int(sx), int(sy)
        except (TypeError, ValueError):
            return False, (jsonify({"error": "input preflight: coordinates must be integers"}), 400)
        if not (r["left"] <= px <= r["right"] and r["top"] <= py <= r["bottom"]):
            return False, (jsonify({
                "error": "input preflight: coordinates outside target window",
                "reason": "coord_out_of_bounds",
                "point": {"x": px, "y": py},
                "rect": r,
            }), 409)

    return True, None


def _activate_window_foreground(hwnd):
    """Bring a window to the foreground, retrying with progressively stronger
    activation. Returns True only if the window is confirmed foreground at the
    end.

    Sequence: restore-if-minimized → ShowWindow(SW_SHOW) → SetForegroundWindow +
    BringWindowToTop (with brief waits) → AttachThreadInput (to defeat Windows'
    foreground-lock, which silently ignores SetForegroundWindow when another
    thread owns the foreground) → final GetForegroundWindow check.
    """
    if not hasattr(ctypes, "windll"):
        return False
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    SW_RESTORE = 9
    SW_SHOW = 5

    try:
        # A minimized window cannot take foreground — restore it first.
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(0.1)
        user32.ShowWindow(hwnd, SW_SHOW)

        for _ in range(4):
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            time.sleep(0.08)
            if user32.GetForegroundWindow() == hwnd:
                return True

            # Foreground lock: attach the calling thread to both the current
            # foreground thread and the target thread so SetForegroundWindow is
            # permitted to transfer focus, then retry.
            fg = user32.GetForegroundWindow()
            if not fg:
                time.sleep(0.05)
                continue
            cur_tid = kernel32.GetCurrentThreadId()
            fg_tid = user32.GetWindowThreadProcessId(fg, None)
            target_tid = user32.GetWindowThreadProcessId(hwnd, None)
            attached = []
            for other in (fg_tid, target_tid):
                if other and other != cur_tid:
                    try:
                        user32.AttachThreadInput(cur_tid, other, True)
                        attached.append(other)
                    except Exception:
                        pass
            try:
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
            finally:
                for other in attached:
                    try:
                        user32.AttachThreadInput(cur_tid, other, False)
                    except Exception:
                        pass
            time.sleep(0.08)
            if user32.GetForegroundWindow() == hwnd:
                return True

        return user32.GetForegroundWindow() == hwnd
    except Exception as e:
        _log(f"Foreground activation failed: {type(e).__name__}: {e}")
        return False


def _foreground_guard(body):
    """Optional guard: verify the foreground window before keyboard injection.

    Active only when `require_foreground_title` and/or `require_foreground_pid`
    is present on the request body (both may be given; both must match). On
    mismatch returns (False, 409 response) and no keystrokes are sent. When
    neither field is present this is a no-op, preserving existing behavior.
    """
    if not isinstance(body, dict):
        return True, None
    want_title = body.get("require_foreground_title")
    want_pid = body.get("require_foreground_pid")
    if want_title is None and want_pid is None:
        return True, None

    fg = _fg_window_info()
    if fg is None:
        return False, (jsonify({
            "error": "key guard: cannot resolve foreground window",
            "reason": "fg_window_unavailable",
            "required": {"title": want_title, "pid": want_pid},
            "keys_sent": 0,
        }), 409)

    if want_title is not None and str(want_title).lower() not in fg["title"].lower():
        return False, (jsonify({
            "error": "key guard: foreground title does not match require_foreground_title",
            "reason": "foreground_title_mismatch",
            "required_title": str(want_title),
            "foreground": {
                "hwnd": fg["hwnd"], "pid": fg["pid"],
                "title": fg["title"][:200], "process": fg["proc"],
            },
            "keys_sent": 0,
        }), 409)

    if want_pid is not None:
        try:
            want_pid_int = int(want_pid)
        except (TypeError, ValueError):
            return False, (jsonify({
                "error": "key guard: require_foreground_pid must be an integer",
                "reason": "invalid_require_foreground_pid",
                "required_pid": want_pid,
                "keys_sent": 0,
            }), 400)
        if want_pid_int != fg["pid"]:
            return False, (jsonify({
                "error": "key guard: foreground PID does not match require_foreground_pid",
                "reason": "foreground_pid_mismatch",
                "required_pid": want_pid_int,
                "foreground": {
                    "hwnd": fg["hwnd"], "pid": fg["pid"],
                    "title": fg["title"][:200], "process": fg["proc"],
                },
                "keys_sent": 0,
            }), 409)

    return True, None


def _mouse_click_with_retry(x, y, button="left", background=True, state=None):
    offsets = [(0, 0), (10, 10), (-10, -10), (20, 20), (-20, -20), (0, 15), (0, -15)]
    attempts = []
    baseline_hash = _screen_hash()
    for index, (dx, dy) in enumerate(offsets):
        cx, cy = x + dx, y + dy
        result = _mouse_action("click", cx, cy, button, background, state)
        if _response_failed(result):
            return result
        time.sleep(0.3)
        after_hash = _screen_hash()
        changed = bool(baseline_hash and after_hash and baseline_hash != after_hash)
        attempts.append({
            "position": [cx, cy],
            "changed": changed,
            "screenshot_compared": bool(baseline_hash and after_hash),
        })
        if changed or not (baseline_hash and after_hash):
            return jsonify({
                "status": "ok",
                "clicked": True,
                "action": "click",
                "retries": index,
                "final_position": [cx, cy],
                "attempts": attempts,
            })
        baseline_hash = after_hash
    final = attempts[-1]["position"] if attempts else [x, y]
    return jsonify({
        "status": "ok",
        "clicked": True,
        "action": "click",
        "retries": max(0, len(attempts) - 1),
        "final_position": final,
        "attempts": attempts,
        "warning": "Screen appeared unchanged after all retry positions",
    })

_GLOBAL_INPUT_LOCK = threading.RLock()

def _background_sendinput(action, x, y, button="left"):
    """Send input without stealing focus using SendInput."""
    if action == "move":
        return _set_cursor_pos(x, y)
    if not hasattr(ctypes, 'windll'):
        return pyautogui.click(x, y, button=button)
    try:
        MOUSEEVENTF_LEFTDOWN = 0x0002; MOUSEEVENTF_LEFTUP = 0x0004
        MOUSEEVENTF_RIGHTDOWN = 0x0008; MOUSEEVENTF_RIGHTUP = 0x0010
        MOUSEEVENTF_ABSOLUTE = 0x8000
        MOUSEEVENTF_MOVE = 0x0001
        btn_down = MOUSEEVENTF_LEFTDOWN if button == "left" else MOUSEEVENTF_RIGHTDOWN
        btn_up = MOUSEEVENTF_LEFTUP if button == "left" else MOUSEEVENTF_RIGHTUP
        # Normalize coordinates for absolute positioning across the full virtual desktop
        # (GetSystemMetrics(0/1) only covers the primary monitor).
        MOUSEEVENTF_VIRTUALDESK = 0x4000
        SM_XVIRTUALSCREEN = 76
        SM_YVIRTUALSCREEN = 77
        SM_CXVIRTUALSCREEN = 78
        SM_CYVIRTUALSCREEN = 79
        screen_x = ctypes.windll.user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        screen_y = ctypes.windll.user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        screen_w = ctypes.windll.user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        screen_h = ctypes.windll.user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
        nx = int(((x - screen_x) * 65535) / screen_w) if screen_w else 0
        ny = int(((y - screen_y) * 65535) / screen_h) if screen_h else 0
        # Move cursor to absolute position first
        ctypes.windll.user32.mouse_event(MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK | MOUSEEVENTF_MOVE, nx, ny, 0, 0)
        time.sleep(0.01)
        if action == "doubleclick":
            ctypes.windll.user32.mouse_event(btn_down, 0, 0, 0, 0)
            ctypes.windll.user32.mouse_event(btn_up, 0, 0, 0, 0)
        ctypes.windll.user32.mouse_event(btn_down, 0, 0, 0, 0)
        ctypes.windll.user32.mouse_event(btn_up, 0, 0, 0, 0)
    except Exception:
        # Fallback: respect the requested action instead of collapsing everything
        # to a single click (doubleclick/rightclick must not silently degrade).
        if action == "doubleclick":
            pyautogui.doubleClick(x, y, button=button)
        elif action == "rightclick":
            pyautogui.rightClick(x, y)
        else:
            pyautogui.click(x, y, button=button)

def _mouse_action(action, x, y, button="left", background=True, state=None):
    if state and state.emergency_stop:
        return jsonify({
            "ok": False,
            "error": "Emergency stop is engaged",
            "detail": "The emergency stop flag was set, all mouse input is blocked",
            "suggestion": "POST /stop to release the emergency stop, then retry",
            "code": "EMERGENCY_STOP",
        }), 503
    lock = state.input_lock if (state and hasattr(state, 'input_lock')) else _GLOBAL_INPUT_LOCK
    with lock:
        # Re-check emergency stop after acquiring lock
        if state and state.emergency_stop:
            return jsonify({
                "ok": False,
                "error": "Emergency stop is engaged",
                "detail": "The emergency stop flag was set after acquiring the input lock",
                "suggestion": "POST /stop to release the emergency stop, then retry",
                "code": "EMERGENCY_STOP",
            }), 503
        now = time.time()
        gap = now - (state.last_action_time if state else 0)
        if gap < (state.min_action_gap if state else 0.05):
            time.sleep((state.min_action_gap if state else 0.05) - gap)
        _set_cursor_pos(x, y)
        if action == "move":
            if state: state.last_action_time = time.time()
            payload = {"status": "ok", "action": action, "x": x, "y": y}
            _log(f"Mouse {action} ({x},{y}) button={button} bg={background}")
            _record_action(action, {"x": x, "y": y, "button": button, "background": background}, payload)
            return jsonify(payload)
        time.sleep(0.02)
        if background:
            _background_sendinput(action, x, y, button)
        else:
            # Normalize action names: routes use lowercase, pyautogui uses camelCase
            _action_map = {"click": "click", "doubleclick": "doubleClick", "rightclick": "rightClick"}
            _pa_action = _action_map.get(action, "click")
            getattr(pyautogui, _pa_action)(x, y, button=button)
        if state: state.last_action_time = time.time()
    _log(f"Mouse {action} ({x},{y}) button={button} bg={background}")
    payload = {"status": "ok", "action": action, "x": x, "y": y}
    _record_action(action, {"x": x, "y": y, "button": button, "background": background}, payload)
    return jsonify(payload)

def _focus_chain_step(action):
    """Focus a window by pid/title/name for use inside /chain (and /act) steps.

    Returns the same {status, foreground_matches, hwnd, pid, title} shape as
    POST /window/focus, so a chain step can branch on the result.
    """
    pid = action.get("pid")
    title = action.get("title")
    name = action.get("name")
    if not any([pid, title, name]):
        return {"status": "error", "error": "focus step needs pid, title, or name"}, 400
    try:
        windows = []
        def _cb(hwnd, _lparam):
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                t = buff.value
                if t.strip():
                    p = ctypes.c_ulong()
                    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
                    windows.append((hwnd, t, p.value))
            return True
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
        # Without argtypes, ctypes coerces every arg to 32-bit c_int — the
        # 64-bit WNDENUMPROC callback pointer gets truncated, and Windows
        # calls a garbage address (0xc0000005 access violation). Bind the
        # full signature. (Guarded: test shims swap windll for a plain
        # object whose EnumWindows is a bound method and cannot bind.)
        try:
            ctypes.windll.user32.EnumWindows.argtypes = [
                WNDENUMPROC, ctypes.wintypes.LPARAM,
            ]
            ctypes.windll.user32.EnumWindows.restype = ctypes.wintypes.BOOL
        except AttributeError:
            pass
        ctypes.windll.user32.EnumWindows(WNDENUMPROC(_cb), 0)
        matches = []
        for hwnd, t, p in windows:
            if pid and p == int(pid):
                matches.append((hwnd, t, p))
            elif title and title.lower() in t.lower():
                matches.append((hwnd, t, p))
            elif name:
                proc_name = ""
                try:
                    import psutil
                    proc_name = psutil.Process(p).name().lower()
                except Exception:
                    pass
                if name.lower() in t.lower() or name.lower() in proc_name:
                    matches.append((hwnd, t, p))
        if not matches:
            return {"status": "focus_failed", "error": "no window matched",
                    "foreground_matches": False, "total_matches": 0}, 404
        hwnd, t, p = matches[0]
        ok = _activate_window_foreground(hwnd)
        fg = _fg_window_info()
        confirmed = bool(ok and fg and fg.get("hwnd") == hwnd)
        result = {
            "status": "ok" if confirmed else "focus_failed",
            "action": "window_focus",
            "hwnd": hwnd, "pid": p, "title": t[:200],
            "foreground_matches": confirmed,
            "total_matches": len(matches),
        }
        if not confirmed:
            result["foreground"] = {
                "hwnd": fg.get("hwnd") if fg else None,
                "pid": fg.get("pid") if fg else None,
                "title": (fg.get("title", "")[:200] if fg else ""),
            }
        return result
    except Exception as e:
        return {"status": "error", "error": str(e)}, 500


def _screenshot_chain_step(action):
    """Capture a (optionally region/width/quality) screenshot as a chain step."""
    from routes_ocr import _screen_payload, _parse_region
    region = action.get("region")
    if isinstance(region, str):
        try:
            region = _parse_region(region)
        except ValueError as e:
            return {"ok": False, "error": str(e), "code": "BAD_REGION"}, 400
    monitor = action.get("monitor", 0)
    try:
        monitor = int(monitor)
    except (TypeError, ValueError):
        monitor = 0
    payload = _screen_payload(monitor_index=monitor,
                              width=action.get("width"),
                              quality=action.get("quality"),
                              region=region)
    if payload.get("ok"):
        return payload
    return {**payload, "code": "CAPTURE_FAILED"}, 500


def _execute_action_wrapper(action, state=None):
    """Execute a stored action dict (shared by /chain and /act).

    Guards apply per-step exactly as they do on the individual endpoints:
    `target` preflight, `require_foreground_*` foreground guard, and the
    trivial-keystroke block for `type` — so batching never bypasses governance.
    """
    _ok, _err = _preflight_guard(action)
    if not _ok:
        return _err
    _ok, _err = _foreground_guard(action)
    if not _ok:
        return _err
    before_hash = _screen_hash() if _verify_requested(action) else None
    typ = action.get("type", "")
    if typ == "click":
        result = _mouse_action("click", action.get("x", 0), action.get("y", 0),
                               action.get("button", "left"), action.get("background", True), state)
        return _merge_verify(result, "click", action, before_hash) if before_hash is not None else result
    elif typ == "move":
        return _mouse_action("move", action.get("x", 0), action.get("y", 0),
                             "left", True, state)
    elif typ == "type":
        text = action.get("text", "")
        if len(text) <= 5:
            return jsonify({"status": "blocked", "reason": "trivial_keystroke_blocked"})
        result = _key_action("type", text, state)
        return _merge_verify(result, "type", action, before_hash) if before_hash is not None else result
    elif typ == "hotkey":
        result = _key_action("hotkey", action.get("keys", []), state)
        return _merge_verify(result, "hotkey", action, before_hash) if before_hash is not None else result
    elif typ == "scroll":
        return _scroll_action(action.get("clicks", -3), state)
    elif typ == "focus":
        return _focus_chain_step(action)
    elif typ == "screenshot":
        return _screenshot_chain_step(action)
    return jsonify({"error": f"Unknown action type: {typ}"}), 400


def _describe_action(a, typ):
    if typ == "click":
        return {"action": "click", "x": a.get("x"), "y": a.get("y"),
                "button": a.get("button", "left")}
    if typ == "move":
        return {"action": "move", "x": a.get("x"), "y": a.get("y")}
    if typ == "type":
        return {"action": "type", "text_length": len(str(a.get("text", "") or "")),
                "text_preview": str(a.get("text", "") or "")[:40]}
    if typ == "hotkey":
        return {"action": "hotkey", "keys": a.get("keys", [])}
    if typ == "scroll":
        return {"action": "scroll", "clicks": a.get("clicks", -3)}
    if typ == "focus":
        return {"action": "focus", "target": a.get("target") or a.get("title")
                or a.get("pid") or a.get("name")}
    if typ == "screenshot":
        return {"action": "screenshot"}
    return {"action": typ}


def _dry_run_chain(actions):
    """Validate a chain's steps without executing: run the same preflight and
    foreground guards plus the trivial-keystroke block, and report per-step
    would-do / would-block with a reason."""
    results = []
    for i, a in enumerate(actions):
        if not isinstance(a, dict):
            results.append({"step": i + 1, "ok": False,
                            "error": "each step must be an object", "code": "BAD_STEP"})
            continue
        typ = str(a.get("type", "") or "").lower()
        plan = {"step": i + 1, "type": typ, "params": a}
        _ok, _err = _preflight_guard(a)
        if not _ok:
            plan["blocked"] = True
            plan["guard"] = "preflight"
            plan["reason"] = (_err[0].get_json().get("reason", "preflight_blocked")
                              if isinstance(_err, tuple) else "preflight_blocked")
        else:
            _ok, _err = _foreground_guard(a)
            if not _ok:
                plan["blocked"] = True
                plan["guard"] = "foreground"
                plan["reason"] = (_err[0].get_json().get("reason", "foreground_blocked")
                                  if isinstance(_err, tuple) else "foreground_blocked")
            elif typ == "type" and len(str(a.get("text", "") or "")) <= 5:
                plan["blocked"] = True
                plan["guard"] = "trivial_keystroke"
                plan["reason"] = "trivial_keystroke_blocked"
            elif typ not in ("click", "move", "type", "hotkey", "scroll", "focus", "screenshot"):
                plan["blocked"] = True
                plan["guard"] = "unknown"
                plan["reason"] = f"unknown_action_type:{typ}"
            else:
                plan["blocked"] = False
                plan["would_do"] = _describe_action(a, typ)
        results.append(plan)
    blocked = sum(1 for r in results if r.get("blocked"))
    return {"status": "ok", "dry_run": True, "count": len(results),
            "blocked": blocked, "executable": sum(1 for r in results if r.get("would_do")),
            "results": results}

def _type_unicode(text, interval=0.0):
    """Type arbitrary Unicode text via SendInput KEYEVENTF_UNICODE.

    pyautogui.typewrite is ASCII-only and keyboard-layout dependent; this
    injects each character as a raw UTF-16 code unit so CJK, Cyrillic, Arabic,
    accented Latin, and emoji (surrogate pairs) land correctly regardless of
    the active keyboard layout or IME state. Degrades to pyautogui on non-
    Windows hosts so the Linux syntax-check CI stays green.
    """
    text = str(text)
    if not text:
        return {"success": True, "sent": 0, "units": 0}
    if not hasattr(ctypes, "windll"):
        if pyautogui is not None:
            pyautogui.typewrite(text, interval=interval or 0.01)
        return {"success": True, "sent": len(text), "units": len(text), "fallback": "pyautogui"}

    try:
        wintypes = ctypes.wintypes

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD),
                        ("wScan", wintypes.WORD),
                        ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_void_p)]

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG),
                        ("dy", wintypes.LONG),
                        ("mouseData", wintypes.DWORD),
                        ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_void_p)]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [("uMsg", wintypes.DWORD),
                        ("wParamL", wintypes.WORD),
                        ("wParamH", wintypes.WORD)]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

        INPUT_KEYBOARD = 1
        KEYEVENTF_UNICODE = 0x0004
        KEYEVENTF_KEYUP = 0x0002

        # Expand astral code points (emoji etc.) into UTF-16 surrogate pairs so
        # every value fits the 16-bit wScan field.
        units = []
        for ch in text:
            cp = ord(ch)
            if cp <= 0xFFFF:
                units.append(cp)
            else:
                cp -= 0x10000
                units.append(0xD800 + (cp >> 10))
                units.append(0xDC00 + (cp & 0x3FF))

        def _mk(unit, flags):
            inp = INPUT(type=INPUT_KEYBOARD)
            inp.u.ki = KEYBDINPUT(0, unit, flags, 0, 0)
            return inp

        inputs = []
        for unit in units:
            inputs.append(_mk(unit, KEYEVENTF_UNICODE))
            inputs.append(_mk(unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))

        count = len(inputs)
        sent = 0
        if count:
            ArrayType = INPUT * count
            arr = ArrayType(*inputs)
            sent = ctypes.windll.user32.SendInput(count, arr, ctypes.sizeof(INPUT))
        if interval:
            time.sleep(interval * count)
        return {"success": True, "sent": sent, "units": len(units)}
    except Exception as exc:
        _log(f"[key] unicode SendInput failed ({exc}); falling back to pyautogui")
        if pyautogui is not None:
            pyautogui.typewrite(text, interval=0.01)
            return {"success": True, "sent": len(text), "units": len(text), "fallback": "pyautogui"}
        return {"success": False, "error": str(exc)}

def _key_action(action, data, state=None):
    if state and state.emergency_stop:
        return jsonify({
            "ok": False,
            "error": "Emergency stop is engaged",
            "detail": "The emergency stop flag was set, all keyboard input is blocked",
            "suggestion": "POST /stop to release the emergency stop, then retry",
            "code": "EMERGENCY_STOP",
        }), 503
    lock = state.input_lock if (state and hasattr(state, 'input_lock')) else _GLOBAL_INPUT_LOCK
    with lock:
        if state and state.emergency_stop:
            return jsonify({
                "ok": False,
                "error": "Emergency stop is engaged",
                "detail": "Emergency stop set after acquiring the input lock",
                "suggestion": "POST /stop to release the emergency stop, then retry",
                "code": "EMERGENCY_STOP",
            }), 503
        try:
            if action == "type":
                text = str(data)
                res = _type_unicode(text)
                if not res.get("success"):
                    raise RuntimeError(res.get("error") or "unicode typing failed")
            elif action == "hotkey":
                if isinstance(data, list):
                    pyautogui.hotkey(*data)
                else:
                    pyautogui.write(str(data))
            _log(f"Key {action}: {data}")
            payload = {"status": "ok", "action": action}
            record_data = {"text": str(data)} if action == "type" else {"keys": data if isinstance(data, list) else str(data)}
            _record_action(action, record_data, payload)
            return jsonify(payload)
        except Exception as e:
            return jsonify({
                "ok": False,
                "error": f"Keyboard action {action!r} failed",
                "detail": f"{type(e).__name__}: {e}",
                "suggestion": "Ensure pyautogui is installed and an active desktop session exists",
                "code": "KEY_ACTION_FAILED",
            }), 500

def _scroll_action(clicks, state=None):
    if state and state.emergency_stop:
        return jsonify({
            "ok": False,
            "error": "Emergency stop is engaged",
            "detail": "The emergency stop flag was set, all scroll input is blocked",
            "suggestion": "POST /stop to release the emergency stop, then retry",
            "code": "EMERGENCY_STOP",
        }), 503
    try:
        amount = int(clicks)
        pyautogui.scroll(amount)
        payload = {"status": "ok", "clicks": amount}
        _record_action("scroll", {"clicks": amount}, payload)
        return jsonify(payload)
    except Exception as e:
        return jsonify({
            "ok": False,
            "error": "Scroll action failed",
            "detail": f"{type(e).__name__}: {e}",
            "suggestion": "Ensure pyautogui is installed and a window is focused",
            "code": "SCROLL_FAILED",
        }), 500

def register_routes(app, state, require_auth):
    @app.route("/mouse/move", methods=["POST"])
    @require_auth
    def route_mouse_move():
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        return _mouse_action("move", int(d.get("x", 0)), int(d.get("y", 0)),
                             "left", d.get("background", True), state)

    @app.route("/mouse/click", methods=["POST"])
    @require_auth
    def route_mouse_click():
        d = _json_body()
        hit = _idempotency_hit(d)
        if hit:
            return jsonify(hit[0]), hit[1]
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        x = int(d.get("x", 0))
        y = int(d.get("y", 0))
        # Guard: block (0,0) clicks — likely a rogue automation call
        if x == 0 and y == 0:
            _log(f"[GUARD] Blocked click at (0,0) from caller")
            return jsonify({"status": "blocked", "reason": "click_at_origin_blocked", "x": 0, "y": 0})
        retry = _as_bool(d.get("retry"), True)
        before_hash = _screen_hash() if _verify_requested(d) else None
        if retry:
            result = _mouse_click_with_retry(x, y,
                                             d.get("button", "left"), d.get("background", True), state)
        else:
            result = _mouse_action("click", x, y,
                                   d.get("button", "left"), d.get("background", True), state)
        if before_hash is not None:
            return _idempotency_save(d, _merge_verify(result, "click", d, before_hash))
        return _idempotency_save(d, result)

    @app.route("/mouse/click/focus", methods=["POST"])
    @require_auth
    def route_mouse_click_focus():
        """Click with focus transfer. Uses pyautogui.click() which naturally transfers window focus
        to the clicked window, enabling subsequent keyboard input to go there.
        NOTE: MOUSEEVENTF_ABSOLUTE via ctypes requires normalized 0-65535 coordinates, not raw pixels.
        pyautogui handles this correctly internally, so we use it directly."""
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        x = int(d.get("x", 0))
        y = int(d.get("y", 0))
        button = d.get("button", "left")
        if state and state.emergency_stop:
            return jsonify({"error": "Emergency stop engaged"}), 503
        try:
            pyautogui.click(x, y, button=button)
        except Exception as e:
            _log(f"Focus-click pyautogui failed: {e}")
            return jsonify({"error": str(e)}), 500
        if state:
            state.last_action_time = time.time()
        _log(f"Mouse focus-click ({x},{y}) button={button}")
        return jsonify({"status": "ok", "action": "focus_click", "x": x, "y": y, "button": button})

    @app.route("/window/list", methods=["GET"])
    @require_auth
    def route_window_list():
        """List windows. Default: visible, on-screen, real top-level windows
        (taskbar/Alt-Tab recognizable) — helper/invisible classes, minimized,
        titleless, and zero-size windows are excluded. `?all=true` (or
        `?visible=false`) includes every enumerated window. Each entry adds
        foreground/minimized/maximized flags, z-order, and class_name."""
        all_windows = request.args.get("all", "false").lower() in ("1", "true", "yes")
        if request.args.get("visible", "true").lower() in ("0", "false", "no"):
            all_windows = True

        HELPER_CLASSES = (
            "gdi+", "desktopwindowxamlsource", "popuphost",
            "windows.ui.core.corewindow", "windowsinputexperiencewindow",
            "ime", "msctfimeui",
            "progman", "workerw",  # desktop shell ("Program Manager") + shell worker
        )
        HELPER_TITLES = (
            "io.getgrass.desktop-siw",  # Grass desktop helper/shell window
        )
        try:
            user32 = ctypes.windll.user32
            fg_hwnd = user32.GetForegroundWindow()
            windows = []
            def _enum_cb(hwnd, _lparam):
                length = user32.GetWindowTextLengthW(hwnd)
                title = ""
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buff, length + 1)
                    title = buff.value
                pid = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                rect = ctypes.wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                visible = bool(user32.IsWindowVisible(hwnd))
                minimized = bool(user32.IsIconic(hwnd))
                cls_buff = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls_buff, 256)
                cls_name = cls_buff.value.lower()
                w = rect.right - rect.left
                h = rect.bottom - rect.top
                if not all_windows:
                    if not visible or minimized:
                        return True
                    if not title.strip():
                        return True
                    if w <= 0 or h <= 0:
                        return True
                    if any(hc in cls_name for hc in HELPER_CLASSES):
                        return True
                    if any(ht in title.lower() for ht in HELPER_TITLES):
                        return True
                windows.append({
                    "hwnd": hwnd,
                    "pid": pid.value,
                    "title": title[:200],
                    "visible": visible,
                    "rect": {"left": rect.left, "top": rect.top, "right": rect.right, "bottom": rect.bottom},
                    "foreground": bool(hwnd == fg_hwnd),
                    "minimized": minimized,
                    "maximized": bool(user32.IsZoomed(hwnd)),
                    "class_name": cls_buff.value[:120],
                })
                return True
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
            cb = WNDENUMPROC(_enum_cb)
            # Without argtypes, ctypes coerces every arg to 32-bit c_int — the
            # 64-bit WNDENUMPROC callback pointer gets truncated, and Windows
            # calls a garbage address (0xc0000005 access violation). Bind the
            # full signature. (Guarded: test shims swap windll for a plain
            # object whose EnumWindows is a bound method and cannot bind.)
            try:
                user32.EnumWindows.argtypes = [
                    WNDENUMPROC, ctypes.wintypes.LPARAM,
                ]
                user32.EnumWindows.restype = ctypes.wintypes.BOOL
            except AttributeError:
                pass
            user32.EnumWindows(cb, 0)
            # EnumWindows enumerates top-most → bottom-most; index == z-order.
            for i, wnd in enumerate(windows):
                wnd["z_order"] = i

            state_hash = _window_state_hash(windows)
            since = request.args.get("since")
            added = []
            removed = []
            changed = None
            diff_note = None
            with _WINDOW_SNAPSHOTS_LOCK:
                if since:
                    snap = _WINDOW_SNAPSHOTS.get(since)
                    if snap is not None:
                        cur = {w["hwnd"]: w for w in windows}
                        old = {w["hwnd"]: w for w in snap}
                        added = [cur[h] for h in cur if h not in old]
                        removed = [old[h] for h in old if h not in cur]
                        changed = bool(added or removed)
                    else:
                        changed = True
                        diff_note = "since token unknown or expired; full list returned"
                _WINDOW_SNAPSHOTS[state_hash] = windows
                if len(_WINDOW_SNAPSHOTS) > _WINDOW_SNAPSHOTS_MAX:
                    _WINDOW_SNAPSHOTS.pop(next(iter(_WINDOW_SNAPSHOTS)), None)

            payload = {"status": "ok", "count": len(windows),
                       "all": all_windows, "windows": windows, "etag": state_hash}
            if since is not None:
                payload["changed"] = changed
                payload["added"] = added
                payload["removed"] = removed
                if diff_note:
                    payload["diff_note"] = diff_note
            nm = _not_modified(state_hash)
            if nm is not None:
                return nm
            resp = jsonify(payload)
            resp.headers["ETag"] = state_hash
            return resp
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/window/focus", methods=["POST"])
    @require_auth
    def route_window_focus():
        """Bring a window to the foreground by PID or title substring match.
        POST body: {"pid": 1234} or {"title": "Shopify"} or {"name": "msedge"}"""
        d = _json_body()
        target_pid = d.get("pid")
        if target_pid is not None:
            try:
                target_pid = int(target_pid)
            except (TypeError, ValueError):
                return jsonify({"error": "pid must be an integer"}), 400
        target_title = d.get("title")
        target_name = d.get("name")
        if not any([target_pid, target_title, target_name]):
            return jsonify({"error": "Provide pid, title, or name"}), 400
        try:
            windows = []
            def _enum_cb(hwnd, _lparam):
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                    title = buff.value
                    if title.strip():
                        pid = ctypes.c_ulong()
                        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                        windows.append((hwnd, title, pid.value))
                return True
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
            cb = WNDENUMPROC(_enum_cb)
            # Without argtypes, ctypes coerces every arg to 32-bit c_int — the
            # 64-bit WNDENUMPROC callback pointer gets truncated, and Windows
            # calls a garbage address (0xc0000005 access violation). Bind the
            # full signature. (Guarded: test shims swap windll for a plain
            # object whose EnumWindows is a bound method and cannot bind.)
            try:
                ctypes.windll.user32.EnumWindows.argtypes = [
                    WNDENUMPROC, ctypes.wintypes.LPARAM,
                ]
                ctypes.windll.user32.EnumWindows.restype = ctypes.wintypes.BOOL
            except AttributeError:
                pass
            ctypes.windll.user32.EnumWindows(cb, 0)

            matches = []
            for hwnd, title, pid in windows:
                if target_pid and pid == target_pid:
                    matches.append((hwnd, title, pid))
                elif target_title and target_title.lower() in title.lower():
                    matches.append((hwnd, title, pid))
                elif target_name:
                    proc_name = ""
                    try:
                        import psutil
                        proc_name = psutil.Process(pid).name().lower()
                    except Exception:
                        pass
                    if target_name.lower() in title.lower() or target_name.lower() in proc_name:
                        matches.append((hwnd, title, pid))

            if not matches:
                return jsonify({"error": f"No window found matching criteria", "windows_found": len(windows)}), 404

            hwnd, title, pid = matches[0]

            # Suppress known overlay/blocker windows that can prevent focus transfer
            overlay_keywords = ["Windows Input Experience", "NVIDIA GeForce Overlay"]
            for ohwnd, otitle, opid in windows:
                for kw in overlay_keywords:
                    if kw.lower() in otitle.lower():
                        ctypes.windll.user32.ShowWindow(ohwnd, 0)  # SW_HIDE
                        _log(f"Hidden overlay: '{otitle[:60]}' HWND={ohwnd}")
                        break

            # Restore-if-minimized, ShowWindow, SetForegroundWindow, BringWindowToTop,
            # and (on failure) AttachThreadInput to defeat the foreground lock.
            activation_ok = _activate_window_foreground(hwnd)

            fg_hwnd = ctypes.windll.user32.GetForegroundWindow()
            fg_info = _fg_window_info()
            confirmed = bool(activation_ok and fg_hwnd == hwnd)

            if confirmed:
                _log(f"Window focus: '{title}' PID={pid} HWND={hwnd} success=True")
                return jsonify({
                    "status": "ok",
                    "action": "window_focus",
                    "hwnd": hwnd,
                    "pid": pid,
                    "title": title[:200],
                    "foreground_matches": True,
                    "total_matches": len(matches)
                })

            # Honest failure: report the actual foreground window so the caller
            # can react instead of silently typing into the wrong application.
            _log(f"Window focus FAILED: '{title}' PID={pid} HWND={hwnd} "
                 f"actual_fg_hwnd={fg_hwnd} fg={fg_info}")
            return jsonify({
                "status": "focus_failed",
                "action": "window_focus",
                "hwnd": hwnd,
                "pid": pid,
                "title": title[:200],
                "foreground_matches": False,
                "total_matches": len(matches),
                "foreground": {
                    "hwnd": fg_info["hwnd"] if fg_info else None,
                    "pid": fg_info["pid"] if fg_info else None,
                    "title": (fg_info["title"][:200] if fg_info else ""),
                }
            })
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/mouse/click/smart", methods=["POST"])
    @require_auth
    def route_mouse_click_smart():
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        x = int(d.get("x", 0))
        y = int(d.get("y", 0))
        if x == 0 and y == 0:
            return jsonify({"status": "blocked", "reason": "click_at_origin_blocked"})
        return _mouse_click_with_retry(x, y,
                                       d.get("button", "left"), d.get("background", True), state)

    @app.route("/mouse/dblclick", methods=["POST"])
    @require_auth
    def route_mouse_dblclick():
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        return _mouse_action("doubleclick", int(d.get("x", 0)), int(d.get("y", 0)),
                             d.get("button", "left"), d.get("background", True), state)

    @app.route("/mouse/rclick", methods=["POST"])
    @require_auth
    def route_mouse_rclick():
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        return _mouse_action("rightclick", int(d.get("x", 0)), int(d.get("y", 0)),
                             "right", d.get("background", True), state)

    @app.route("/mouse/drag", methods=["POST"])
    @require_auth
    def route_mouse_drag():
        """Smooth drag with human-like path interpolation.

        Accepts either:
          {"from": {"x": N, "y": N}, "to": {"x": N, "y": N}, ...}
        or legacy flat format:
          {"x1": N, "y1": N, "x2": N, "y2": N, ...}

        Optional: button ("left"|"right"), steps (default 20),
                  duration_ms (default 500), background (bool).
        """
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        btn = d.get("button", "left")
        steps = max(5, min(200, int(d.get("steps", 20))))
        duration_ms = max(50, min(10000, int(d.get("duration_ms", 500))))

        if "from" in d and "to" in d:
            src = d["from"]
            dst = d["to"]
            x1, y1 = int(src.get("x", 0)), int(src.get("y", 0))
            x2, y2 = int(dst.get("x", 0)), int(dst.get("y", 0))
        else:
            x1, y1 = int(d.get("x1", 0)), int(d.get("y1", 0))
            x2, y2 = int(d.get("x2", 0)), int(d.get("y2", 0))

        if state and state.emergency_stop:
            return jsonify({"ok": False, "error": "Emergency stop engaged",
                            "code": "EMERGENCY_STOP"}), 503

        lock = state.input_lock if (state and hasattr(state, "input_lock")) else _GLOBAL_INPUT_LOCK
        with lock:
            if state and state.emergency_stop:
                return jsonify({"ok": False, "error": "Emergency stop engaged",
                                "code": "EMERGENCY_STOP"}), 503
            try:
                step_delay = (duration_ms / 1000.0) / max(1, steps)
                dx = x2 - x1
                dy = y2 - y1
                dist = math.hypot(dx, dy)
                max_jitter = dist * 0.025  # 2.5% of drag distance as max jitter

                if hasattr(ctypes, "windll"):
                    MOUSEEVENTF_LEFTDOWN = 0x0002
                    MOUSEEVENTF_LEFTUP = 0x0004
                    MOUSEEVENTF_RIGHTDOWN = 0x0008
                    MOUSEEVENTF_RIGHTUP = 0x0010
                    btn_down = MOUSEEVENTF_LEFTDOWN if btn == "left" else MOUSEEVENTF_RIGHTDOWN
                    btn_up = MOUSEEVENTF_LEFTUP if btn == "left" else MOUSEEVENTF_RIGHTUP

                    pressed = False
                    try:
                        ctypes.windll.user32.SetCursorPos(x1, y1)
                        time.sleep(0.05)
                        ctypes.windll.user32.mouse_event(btn_down, 0, 0, 0, 0)
                        pressed = True
                        time.sleep(0.02)

                        for i in range(1, steps + 1):
                            t = i / steps
                            # Cubic ease-in-out for natural acceleration/deceleration
                            t_e = t * t * (3.0 - 2.0 * t)
                            cx = x1 + dx * t_e
                            cy = y1 + dy * t_e
                            # Perpendicular jitter that tapers at endpoints
                            if dist > 1 and max_jitter > 0:
                                taper = min(t, 1.0 - t) * 4.0
                                jitter = random.gauss(0, max_jitter * taper * 0.4)
                                perp_x = -dy / dist
                                perp_y = dx / dist
                                cx += perp_x * jitter
                                cy += perp_y * jitter
                            ctypes.windll.user32.SetCursorPos(int(cx), int(cy))
                            time.sleep(step_delay)

                        ctypes.windll.user32.SetCursorPos(x2, y2)
                        time.sleep(0.02)
                    finally:
                        # Always release the button, even if interpolation raised
                        if pressed:
                            ctypes.windll.user32.mouse_event(btn_up, 0, 0, 0, 0)
                else:
                    pyautogui.moveTo(x1, y1)
                    pyautogui.drag(x2 - x1, y2 - y1, button=btn,
                                   duration=duration_ms / 1000.0)

                if state:
                    state.last_action_time = time.time()
            except Exception as exc:
                return jsonify({"ok": False, "error": str(exc)}), 500

        _log(f"Drag ({x1},{y1})->({x2},{y2}) btn={btn} steps={steps} dur={duration_ms}ms")
        payload = {"status": "ok", "action": "drag",
                   "from": {"x": x1, "y": y1}, "to": {"x": x2, "y": y2},
                   "button": btn, "steps": steps, "duration_ms": duration_ms}
        _record_action("drag", {"x1": x1, "y1": y1, "x2": x2, "y2": y2,
                                "button": btn, "steps": steps,
                                "duration_ms": duration_ms}, payload)
        return jsonify(payload)

    @app.route("/mouse/glide", methods=["POST"])
    @require_auth
    def route_mouse_glide():
        """Smoothly animate the cursor from its current position to (x, y).

        Body: {x, y, duration_ms?, easing?}
          duration_ms default 800 (clamped 50..10000)
          easing default "ease_in_out"; also linear | ease_in | ease_out

        ~60fps (16.7ms/step). Broadcasts ghost_move SSE events throttled to
        ~15Hz. Checks the emergency-stop flag each step and aborts early.
        """
        d = _json_body()
        if not isinstance(d, dict):
            return jsonify({"ok": False, "error": "body must be a JSON object",
                            "code": "BAD_BODY"}), 400
        if "x" not in d or "y" not in d:
            return jsonify({"ok": False, "error": "x and y are required",
                            "code": "BAD_COORDS"}), 400
        try:
            x = int(d["x"])
            y = int(d["y"])
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "x and y must be integers",
                            "code": "BAD_COORDS"}), 400
        try:
            duration_ms = int(d.get("duration_ms", 800))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "duration_ms must be an integer",
                            "code": "BAD_DURATION"}), 400
        if duration_ms < 0:
            return jsonify({"ok": False, "error": "duration_ms must be >= 0",
                            "code": "BAD_DURATION"}), 400
        duration_ms = max(0, min(10000, duration_ms))
        easing = str(d.get("easing", "ease_in_out")).lower().strip()
        if easing not in GLIDE_EASINGS:
            return jsonify({"ok": False, "error": f"easing must be one of {list(GLIDE_EASINGS)}",
                            "code": "BAD_EASING"}), 400

        if state and state.emergency_stop:
            return jsonify({"ok": False, "error": "Emergency stop engaged",
                            "code": "EMERGENCY_STOP"}), 503

        # Read the starting cursor position via the same Win32 call /cursor/pos
        # uses; fall back to pyautogui on non-Windows hosts.
        try:
            if hasattr(ctypes, "windll"):
                pt = ctypes.wintypes.POINT()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                x0, y0 = int(pt.x), int(pt.y)
            else:
                px, py = pyautogui.position()
                x0, y0 = int(px), int(py)
        except Exception:
            x0, y0 = 0, 0

        # Step at ~60fps. For zero-duration requests just snap to the target.
        step_ms = 16.7
        steps = max(1, int(round(duration_ms / step_ms))) if duration_ms > 0 else 1
        step_delay = (duration_ms / 1000.0) / steps if duration_ms > 0 else 0.0

        last_broadcast = 0.0
        BROADCAST_INTERVAL = 1.0 / 15.0  # ~15 Hz throttle for SSE ghost_move

        interrupted = False
        lock = state.input_lock if (state and hasattr(state, "input_lock")) else _GLOBAL_INPUT_LOCK
        with lock:
            if state and state.emergency_stop:
                return jsonify({"ok": False, "error": "Emergency stop engaged",
                                "code": "EMERGENCY_STOP"}), 503
            for i in range(1, steps + 1):
                if state and state.emergency_stop:
                    interrupted = True
                    break
                t = i / steps
                cx, cy = _glide_interpolate(x0, y0, x, y, t, easing)
                ix, iy = int(round(cx)), int(round(cy))
                _set_cursor_pos(ix, iy)
                now = time.monotonic()
                if (now - last_broadcast) >= BROADCAST_INTERVAL or i == steps:
                    last_broadcast = now
                    try:
                        sse_broadcast("ghost_move", {"x": ix, "y": iy,
                                                     "source": "mouse_glide"})
                    except Exception:
                        pass
                if i < steps and step_delay > 0:
                    time.sleep(step_delay)
            if state:
                state.last_action_time = time.time()

        _log(f"Glide ({x0},{y0})->({x},{y}) dur={duration_ms}ms easing={easing} "
             f"steps={steps} interrupted={interrupted}")
        payload = {
            "ok": True,
            "status": "ok" if not interrupted else "interrupted",
            "action": "glide",
            "from": {"x": x0, "y": y0},
            "to": {"x": x, "y": y},
            "duration_ms": duration_ms,
            "easing": easing,
            "steps": steps,
            "interrupted": interrupted,
        }
        _record_action("glide", {"x": x, "y": y, "duration_ms": duration_ms,
                                 "easing": easing}, payload)
        return jsonify(payload)

    @app.route("/mouse/scroll", methods=["POST"])
    @require_auth
    def route_mouse_scroll():
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        return _scroll_action(d.get("clicks", -3), state)

    @app.route("/key/type", methods=["POST"])
    @require_auth
    def route_key_type():
        d = _json_body()
        hit = _idempotency_hit(d)
        if hit:
            return jsonify(hit[0]), hit[1]
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        _ok, _err = _foreground_guard(d)
        if not _ok:
            return _err
        text = d.get("text", "")
        mode = str(d.get("mode", "unicode")).lower()
        before_hash = _screen_hash() if _verify_requested(d) else None
        if len(text) <= 5:
            _log(f"[GUARD] Blocked short/trivial keystroke: '{text}'")
            return jsonify({"status": "blocked", "reason": "trivial_keystroke_blocked"})
        if mode == "scancode":
            try:
                from uia_engine import send_keys_scancode
            except ImportError:
                return jsonify({"error": "uia_engine unavailable for scancode typing"}), 501
            try:
                hold_ms = int(d.get("hold_ms", 10))
            except (TypeError, ValueError):
                hold_ms = 10
            result = send_keys_scancode(text, hold_ms=hold_ms)
            if not result.get("success"):
                return jsonify(result), 500
            _log(f"Key type (scancode): {len(text)} chars")
            _record_action("type", {"text": text, "mode": "scancode"}, result)
            return jsonify({"status": "ok", "action": "type", "mode": "scancode", **result})
        if mode == "ascii":
            # Legacy layout-dependent typing via pyautogui (ASCII only).
            try:
                pyautogui.typewrite(text, interval=0.01)
            except Exception as exc:
                return jsonify({"status": "error", "error": f"ascii type failed: {exc}"}), 500
            _log(f"Key type (ascii): {len(text)} chars")
            _record_action("type", {"text": text, "mode": "ascii"}, {"success": True})
            return jsonify({"status": "ok", "action": "type", "mode": "ascii", "chars": len(text)})
        # Default: unicode (SendInput KEYEVENTF_UNICODE) -- layout-independent,
        # handles CJK/emoji/accented text without an active IME.
        result = _key_action("type", text, state)
        if before_hash is not None:
            return _idempotency_save(d, _merge_verify(result, "type", d, before_hash))
        return _idempotency_save(d, result)

    @app.route("/key/method", methods=["GET"])
    @require_auth
    def route_key_method():
        """Report supported keyboard injection modes."""
        return jsonify({
            "status": "ok",
            "default": "unicode",
            "supported": ["unicode", "ascii", "scancode"],
            "usage": "POST /key/type modes: unicode (default, SendInput KEYEVENTF_UNICODE, "
                     "layout-independent -- CJK/emoji/accented OK), ascii (legacy pyautogui "
                     "typewrite), scancode (hardware scan-code injection for RDP/games/elevated).",
        })

    @app.route("/key/press", methods=["POST"])
    @require_auth
    def route_key_press():
        d = _json_body()
        hit = _idempotency_hit(d)
        if hit:
            return jsonify(hit[0]), hit[1]
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        _ok, _err = _foreground_guard(d)
        if not _ok:
            return _err
        before_hash = _screen_hash() if _verify_requested(d) else None
        result = _key_action("hotkey", d.get("keys", []), state)
        if before_hash is not None:
            return _idempotency_save(d, _merge_verify(result, "hotkey", d, before_hash))
        return _idempotency_save(d, result)

    @app.route("/chain", methods=["POST"])
    @require_auth
    def route_chain():
        d = _json_body()
        hit = _idempotency_hit(d)
        if hit:
            return jsonify(hit[0]), hit[1]
        if not isinstance(d, dict) or "actions" not in d:
            hint = " (did you mean 'steps'?)" if isinstance(d, dict) and "steps" in d else ""
            return jsonify({"error": "missing 'actions' (list of step objects)" + hint,
                            "code": "MISSING_ACTIONS", "http": 400}), 400
        actions = d.get("actions", [])
        halt_on_error = bool(d.get("halt_on_error", False))
        if not isinstance(actions, list):
            return jsonify({"error": "actions must be a list", "code": "BAD_ACTIONS"}), 400
        if d.get("dry_run"):
            return jsonify(_dry_run_chain(actions))
        results = []
        failed = 0
        for a in actions:
            if not isinstance(a, dict):
                results.append({"ok": False, "error": "each step must be an object",
                                "code": "BAD_STEP"})
                failed += 1
                if halt_on_error:
                    break
                continue
            r = _execute_action_wrapper(a, state)
            payload, status_code = _result_payload(r)
            step_failed = _step_failed(payload, status_code)
            if status_code >= 400 and isinstance(payload, dict):
                payload = {**payload, "status_code": status_code}
            results.append(payload)
            if step_failed:
                failed += 1
                if halt_on_error:
                    break
        return _idempotency_save(d, jsonify({
            "status": "ok",
            "count": len(results),
            "requested": len(actions),
            "failed": failed,
            "halted": bool(halt_on_error and failed > 0 and len(results) < len(actions)),
            "results": results,
        }))

    @app.route("/act", methods=["POST"])
    @require_auth
    def route_act():
        d = _json_body()
        action = d.get("action", {})
        if not action:
            return _missing_field("action")
        result = _execute_action_wrapper(action, state)
        return _result_response(result)

    @app.route("/cursor/pos", methods=["GET"])
    @require_auth
    def route_cursor():
        try:
            from ctypes import wintypes
            pt = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            return jsonify({"x": int(pt.x), "y": int(pt.y)})
        except Exception:
            try:
                x, y = pyautogui.position()
                return jsonify({"x": int(x), "y": int(y)})
            except Exception:
                return jsonify({"x": 0, "y": 0})

    @app.route("/copilot/mode", methods=["GET"])
    @require_auth
    def route_copilot_mode():
        try:
            from cua_bridge import cua_available
            cua_ok = cua_available()
        except Exception:
            cua_ok = False
        return jsonify({"mode": "background", "sendinput": True, "cua_available": cua_ok})

    @app.route("/input/send", methods=["POST"])
    @require_auth
    def route_input_send():
        d = _json_body()
        _ok, _err = _preflight_guard(d)
        if not _ok:
            return _err
        keys = d.get("keys", "")
        action = "hotkey" if isinstance(keys, list) else "type"
        return _key_action(action, keys, state)

    @app.route("/input/preflight", methods=["GET"])
    @require_auth
    def route_input_preflight():
        """Describe the opt-in input preflight guard."""
        return jsonify({
            "status": "ok",
            "feature": "input_preflight_guard",
            "opt_in": True,
            "usage": "include a 'target' object in /mouse/* or /key/* requests to verify "
                     "foreground window (hwnd/pid/title/process) and coordinate bounds "
                     "before injection; on mismatch returns 409.",
            "target_fields": ["hwnd", "pid", "title", "process"],
        })

    @app.route("/emergency/stop", methods=["POST"])
    @require_auth
    def route_emergency_stop():
        state.emergency_stop = True
        _log("[EMERGENCY] STOP")
        return jsonify({"status": "emergency_stop", "emergency": True})

    @app.route("/emergency/resume", methods=["POST"])
    @require_auth
    def route_emergency_resume():
        state.emergency_stop = False
        _log("[EMERGENCY] RESUME")
        return jsonify({"status": "resumed", "emergency": False})

    @app.route("/emergency/status", methods=["GET"])
    @require_auth
    def route_emergency_status():
        return jsonify({"emergency": state.emergency_stop})
