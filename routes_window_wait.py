"""Blocking window-wait endpoint.

Endpoints:
  POST /window/wait  -- block until a top-level window appears or disappears

Lets an agent wait for a window event on the server side instead of polling
GET /windows over HTTP. Uses the hardened Win32 bindings in win32_bindings
(never ctypes.windll.user32 directly) to enumerate top-level windows every
200 ms until the match condition is satisfied or the timeout elapses.

Windows-only, standard library + Flask only. psutil is imported lazily and
is optional at runtime (identical pattern to routes_windows._get_process_name).
"""

import ctypes
import time
from ctypes import wintypes

from flask import jsonify

import win32_bindings
from shared import _json_body


def _enum_windows():
    """Return [(hwnd, title, class_name, pid), ...] for all top-level windows."""
    user32 = win32_bindings.user32()
    out = []

    def cb(hwnd, _lp):
        try:
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(max(length + 1, 64))
            user32.GetWindowTextW(hwnd, buf, len(buf))
            title = buf.value or ""
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            out.append((int(hwnd), title, cls.value or "", int(pid.value)))
        except Exception:
            pass
        return True

    ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    # Without argtypes, ctypes coerces every arg to 32-bit c_int — the 64-bit
    # ENUMPROC callback pointer gets truncated, and Windows calls a garbage
    # address (0xc0000005 access violation). Bind the full signature.
    user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.EnumWindows(ENUMPROC(cb), 0)
    return out


def _process_name(pid):
    try:
        import psutil
        return psutil.Process(int(pid)).name() or ""
    except Exception:
        return ""


def _matches(entry, title_sub, hwnd, pid, proc_name):
    """True if this (hwnd,title,cls,pid) row satisfies the caller's filter."""
    ehwnd, etitle, ecls, epid = entry
    if hwnd is not None and ehwnd != hwnd:
        return False
    if pid is not None and epid != pid:
        return False
    if title_sub is not None:
        needle = title_sub.lower()
        hay = (etitle or "").lower()
        cls = (ecls or "").lower()
        pname = (proc_name or "").lower()
        if needle not in hay and needle not in cls and needle not in pname:
            return False
    return True


def register_routes(app, state, require_auth):

    @app.route("/window/wait", methods=["POST"])
    @require_auth
    def route_window_wait():
        try:
            body = _json_body() or {}
            title = body.get("title")
            hwnd = body.get("hwnd")
            pid = body.get("pid")
            expect = (body.get("expect") or "appear").strip().lower()
            timeout_ms = body.get("timeout_ms", 10000)

            # Validate inputs.
            title_sub = title.strip() if isinstance(title, str) and title.strip() else None
            hwnd = int(hwnd) if isinstance(hwnd, (int, float)) and not isinstance(hwnd, bool) else None
            pid = int(pid) if isinstance(pid, (int, float)) and not isinstance(pid, bool) else None
            if title_sub is None and hwnd is None and pid is None:
                return jsonify({"ok": False, "error": "provide title, hwnd, or pid"}), 400
            if expect not in ("appear", "close"):
                return jsonify({"ok": False, "error": "expect must be 'appear' or 'close'"}), 400
            try:
                timeout_ms = int(timeout_ms)
            except Exception:
                timeout_ms = 10000
            timeout_ms = max(100, min(60000, timeout_ms))

            start = time.monotonic()
            deadline = start + (timeout_ms / 1000.0)
            user32 = win32_bindings.user32()

            while True:
                # Fast path: close-watch by hwnd can use IsWindow.
                if expect == "close" and hwnd is not None and title_sub is None and pid is None:
                    if not user32.IsWindow(hwnd):
                        elapsed = int((time.monotonic() - start) * 1000)
                        return jsonify({"ok": True, "matched": True, "elapsed_ms": elapsed})
                else:
                    # Enumerate and look for a match.
                    hit = None
                    for entry in _enum_windows():
                        pname = _process_name(entry[3]) if title_sub is not None else ""
                        if _matches(entry, title_sub, hwnd, pid, pname):
                            hit = (entry, pname)
                            break

                    if expect == "appear" and hit is not None:
                        (ehwnd, etitle, ecls, epid), pname = hit
                        elapsed = int((time.monotonic() - start) * 1000)
                        return jsonify({
                            "ok": True,
                            "matched": True,
                            "hwnd": ehwnd,
                            "title": etitle,
                            "class_name": ecls,
                            "pid": epid,
                            "process_name": pname or _process_name(epid),
                            "elapsed_ms": elapsed,
                        })
                    if expect == "close" and hit is None:
                        elapsed = int((time.monotonic() - start) * 1000)
                        return jsonify({"ok": True, "matched": True, "elapsed_ms": elapsed})

                now = time.monotonic()
                if now >= deadline:
                    elapsed = int((now - start) * 1000)
                    return jsonify({
                        "ok": True,
                        "matched": False,
                        "elapsed_ms": elapsed,
                        "timeout_ms": timeout_ms,
                    })
                # Sleep 200 ms, but never past the deadline.
                time.sleep(min(0.2, max(0.0, deadline - now)))
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.route("/window/wait-foreground", methods=["POST"])
    @require_auth
    def route_window_wait_foreground():
        try:
            body = _json_body() or {}
            title = body.get("title")
            hwnd = body.get("hwnd")
            pid = body.get("pid")
            timeout_ms = body.get("timeout_ms", 10000)

            title_sub = title.strip() if isinstance(title, str) and title.strip() else None
            hwnd = int(hwnd) if isinstance(hwnd, (int, float)) and not isinstance(hwnd, bool) else None
            pid = int(pid) if isinstance(pid, (int, float)) and not isinstance(pid, bool) else None
            if title_sub is None and hwnd is None and pid is None:
                return jsonify({"ok": False, "error": "provide title, hwnd, or pid"}), 400
            try:
                timeout_ms = int(timeout_ms)
            except Exception:
                timeout_ms = 10000
            timeout_ms = max(100, min(60000, timeout_ms))

            start = time.monotonic()
            deadline = start + (timeout_ms / 1000.0)
            user32 = win32_bindings.user32()

            while True:
                fg = user32.GetForegroundWindow()
                fg_hwnd = int(fg) if fg else 0
                if fg_hwnd:
                    try:
                        length = user32.GetWindowTextLengthW(fg_hwnd)
                        buf = ctypes.create_unicode_buffer(max(length + 1, 64))
                        user32.GetWindowTextW(fg_hwnd, buf, len(buf))
                        etitle = buf.value or ""
                        cls = ctypes.create_unicode_buffer(256)
                        user32.GetClassNameW(fg_hwnd, cls, 256)
                        ecls = cls.value or ""
                        dpid = wintypes.DWORD()
                        user32.GetWindowThreadProcessId(fg_hwnd, ctypes.byref(dpid))
                        epid = int(dpid.value)
                        entry = (fg_hwnd, etitle, ecls, epid)
                        pname = _process_name(epid) if title_sub is not None else ""
                        if _matches(entry, title_sub, hwnd, pid, pname):
                            elapsed = int((time.monotonic() - start) * 1000)
                            return jsonify({
                                "ok": True,
                                "matched": True,
                                "hwnd": fg_hwnd,
                                "title": etitle,
                                "class_name": ecls,
                                "pid": epid,
                                "process_name": pname or _process_name(epid),
                                "elapsed_ms": elapsed,
                            })
                    except Exception:
                        pass

                now = time.monotonic()
                if now >= deadline:
                    elapsed = int((now - start) * 1000)
                    return jsonify({
                        "ok": True,
                        "matched": False,
                        "elapsed_ms": elapsed,
                        "timeout_ms": timeout_ms,
                    })
                time.sleep(min(0.2, max(0.0, deadline - now)))
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500
