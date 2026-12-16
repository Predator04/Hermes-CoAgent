"""Ghost cursor overlay — visualizes each agent's cursor target (pieces 1-3).

A single transparent, topmost, click-through window renders a per-agent-colored
cursor marker (dot + crosshair + agent label) at a screen position, with an
optional intent tag that clears on the next move or after ``INTENT_TTL_SEC``
seconds. Multi-monitor aware: ``x``/``y`` are virtual-screen coords, so
negative values on a left-side monitor work.

Routes:
  POST /ghost/move    {x, y, agent?, monitor?}            move the marker
  POST /ghost/intent  {x, y, action, label, agent?}       show intent preview
  POST /ghost/show    {agent}                             reveal an agent's ghost
  POST /ghost/hide    {agent}                             hide an agent's ghost
  POST /ghost/clear                                       hide marker + intent
  GET  /ghost/state                                       {visible,x,y,agent,intent,
                                                           holder,active,...}

The current presence-holder's ghost renders at full opacity; any other agent's
ghost renders dimmed. If no presence claim is active, the ghost is treated as
active (preserves pieces 1-2 behavior when the presence stack is absent).

Mirrors the ``glow_border`` overlay pattern (ctypes layered window with full
``argtypes``/``restype`` on every Win32 call — missing ``argtypes`` truncates
64-bit pointers and crashes the server with 0xc0000005). ``tkinter`` is NOT
used (it is thread-unsafe and crashed the server; see the note in
``glow_border.py``).
"""

import ctypes
import threading
import time
from ctypes import wintypes

from flask import Blueprint, jsonify, request

from shared import _console, _json_body, _wrap_registered_blueprint_routes, sse_broadcast
from routes_presence import AGENT_COLORS, get_active_claim

ghost_bp = Blueprint("ghost", __name__)

# AGENT_COLORS maps agent -> color-name; here we map color-name -> RGB fill for
# the actual marker paint. "rainbow" is Muse's slot — we paint it as a solid
# magenta so the on-screen marker reads as Muse (the glow border does the
# animated rainbow already).
GHOST_RGB = {
    "rainbow": (255, 102, 204),
    "red":     (248,  81,  73),
    "blue":    ( 88, 166, 255),
    "green":   ( 63, 185,  80),
    "cyan":    (  0, 200, 255),
    "purple":  (163, 113, 247),
    "amber":   (255, 166,  87),
    "fox":     (255, 140,  26),
    "white":   (255, 255, 255),
}

WINDOW_W = 400
WINDOW_H = 110
MARKER_X = 32          # marker center within the overlay window
MARKER_Y = 55
INTENT_TTL_SEC = 5.0

# How long an explicit /ghost/move or /ghost/intent target "wins" over the
# real-cursor poll. After this window elapses, the marker falls back to
# tracking GetCursorPos at 60fps.
EXPLICIT_TARGET_TTL_SEC = 2.0

_GHOST_LOCK = threading.RLock()
_GHOST_STATE = {
    "visible": False,
    "x": 0,
    "y": 0,
    "agent": None,
    "intent": None,     # {"action": str, "label": str, "expires_at": float} | None
    "monitor": None,
    "explicit_target_ts": 0.0,  # time.time() when /ghost/move or /ghost/intent set x,y
}

_WAKE = threading.Event()
_OVERLAY_THREAD = None
_WNDPROC_REF = None     # keep the native WndProc trampoline alive for process lifetime


# ---------------------------------------------------------------------------
# State helpers
# ---------------------------------------------------------------------------

def _agent_color_rgb(agent):
    label = AGENT_COLORS.get((agent or "").lower(), "rainbow")
    return GHOST_RGB.get(label, GHOST_RGB["rainbow"])


def _presence_holder():
    """Return the presence-holder agent name, or ``None`` if there's no active
    claim (or the presence stack is unavailable). Errors are swallowed so a
    broken presence import can't knock out the ghost overlay.
    """
    try:
        claim = get_active_claim()
    except Exception:
        return None
    if not claim:
        return None
    holder = (claim.get("agent") or "").strip().lower()
    return holder or None


def _is_active(agent, holder):
    """True if the ghost owned by ``agent`` should render at full opacity.

    No active claim -> everything is active (pieces 1-2 default).
    """
    if holder is None:
        return True
    return (agent or "").strip().lower() == holder


def _ghost_state_payload_locked():
    """Build the public /ghost/state payload. Caller must hold _GHOST_LOCK.

    Also expires a stale intent tag so GET /ghost/state is self-consistent
    with the on-screen render.
    """
    intent = _GHOST_STATE.get("intent")
    if intent and intent.get("expires_at") and time.time() > intent["expires_at"]:
        _GHOST_STATE["intent"] = None
        intent = None
    agent = _GHOST_STATE.get("agent")
    holder = _presence_holder()
    return {
        "visible": bool(_GHOST_STATE["visible"]),
        "x": int(_GHOST_STATE["x"]),
        "y": int(_GHOST_STATE["y"]),
        "agent": agent,
        "intent": {"action": intent["action"], "label": intent["label"]} if intent else None,
        "monitor": _GHOST_STATE.get("monitor"),
        "holder": holder,
        "active": _is_active(agent, holder),
    }


# ---------------------------------------------------------------------------
# Overlay rendering (PIL -> premultiplied BGRA for UpdateLayeredWindow)
# ---------------------------------------------------------------------------

def _render_overlay(agent, rgb, intent, active=True):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    # Dimmed (non-holder) ghosts render semi-transparent and drop the intent
    # label, matching the "full color + intent label" (active) contract.
    scale = 1.0 if active else 0.45
    def a(x):
        return max(0, min(255, int(round(x * scale))))

    img = Image.new("RGBA", (WINDOW_W, WINDOW_H), (0, 0, 0, 0))

    # Soft glow halo behind the marker — scaled up ~1.6x and brightened so
    # the ring reads against a bright desktop.
    halo = Image.new("RGBA", (WINDOW_W, WINDOW_H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse([MARKER_X - 22, MARKER_Y - 22, MARKER_X + 22, MARKER_Y + 22],
               fill=rgb + (a(180),))
    halo = halo.filter(ImageFilter.GaussianBlur(8))
    img.alpha_composite(halo)

    draw = ImageDraw.Draw(img)
    # Crosshair arms: longer (inner 8 / outer 22) and thicker (width 4).
    draw.line([MARKER_X - 22, MARKER_Y, MARKER_X - 8, MARKER_Y], fill=rgb + (a(255),), width=4)
    draw.line([MARKER_X + 8, MARKER_Y, MARKER_X + 22, MARKER_Y], fill=rgb + (a(255),), width=4)
    draw.line([MARKER_X, MARKER_Y - 22, MARKER_X, MARKER_Y - 8], fill=rgb + (a(255),), width=4)
    draw.line([MARKER_X, MARKER_Y + 8, MARKER_X, MARKER_Y + 22], fill=rgb + (a(255),), width=4)
    # Center dot: white outer ring (radius 9) + full-opacity colored fill
    # (radius 7). The ring makes the dot pop on any background.
    draw.ellipse([MARKER_X - 9, MARKER_Y - 9, MARKER_X + 9, MARKER_Y + 9],
                 fill=(255, 255, 255, a(255)))
    draw.ellipse([MARKER_X - 7, MARKER_Y - 7, MARKER_X + 7, MARKER_Y + 7],
                 fill=rgb + (a(255),))

    try:
        font = ImageFont.truetype("segoeui.ttf", 14)
    except Exception:
        font = ImageFont.load_default()

    label_text = (agent or "agent").strip() or "agent"
    if intent and active:
        action = str(intent.get("action", "")).strip()
        hint = str(intent.get("label", "")).strip()
        parts = [p for p in (label_text, action, hint) if p]
        tag_text = ": ".join(parts) if parts else label_text
    else:
        tag_text = label_text
    tag_text = tag_text[:72]

    bbox = draw.textbbox((0, 0), tag_text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tag_x = MARKER_X + 34
    tag_y = MARKER_Y - th // 2 - 2
    pad_x, pad_y = 7, 3
    draw.rounded_rectangle(
        [tag_x - pad_x, tag_y - pad_y,
         min(WINDOW_W - 1, tag_x + tw + pad_x), tag_y + th + pad_y],
        radius=6, fill=(12, 18, 24, a(215)), outline=rgb + (a(235),), width=1,
    )
    draw.text((tag_x, tag_y - 2), tag_text, fill=(245, 250, 255, a(245)), font=font)
    return img


def _premultiplied_bgra(image):
    rgba = image.convert("RGBA")
    raw = bytearray()
    for r, g, b, a in rgba.getdata():
        raw.extend(((b * a) // 255, (g * a) // 255, (r * a) // 255, a))
    return bytes(raw)


# ---------------------------------------------------------------------------
# Overlay native thread (ctypes layered window — mirrors glow_border pattern)
# ---------------------------------------------------------------------------

def _run_overlay():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    WS_POPUP = 0x80000000
    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOPMOST = 0x00000008
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    ULW_ALPHA = 0x00000002
    AC_SRC_OVER = 0x00
    AC_SRC_ALPHA = 0x01
    BI_RGB = 0
    DIB_RGB_COLORS = 0
    WM_DESTROY = 0x0002
    PM_REMOVE = 0x0001
    SW_HIDE = 0
    SW_SHOWNOACTIVATE = 4

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", ctypes.c_byte),
            ("BlendFlags", ctypes.c_byte),
            ("SourceConstantAlpha", ctypes.c_byte),
            ("AlphaFormat", ctypes.c_byte),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class RGBQUAD(ctypes.Structure):
        _fields_ = [
            ("rgbBlue", ctypes.c_byte),
            ("rgbGreen", ctypes.c_byte),
            ("rgbRed", ctypes.c_byte),
            ("rgbReserved", ctypes.c_byte),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", RGBQUAD * 1)]

    HINSTANCE = getattr(wintypes, "HINSTANCE", wintypes.HANDLE)
    HICON = getattr(wintypes, "HICON", wintypes.HANDLE)
    HCURSOR = getattr(wintypes, "HCURSOR", wintypes.HANDLE)
    HBRUSH = getattr(wintypes, "HBRUSH", wintypes.HANDLE)
    HWND = getattr(wintypes, "HWND", wintypes.HANDLE)
    HDC = getattr(wintypes, "HDC", wintypes.HANDLE)
    HBITMAP = getattr(wintypes, "HBITMAP", wintypes.HANDLE)
    HMENU = getattr(wintypes, "HMENU", wintypes.HANDLE)
    ATOM = getattr(wintypes, "ATOM", wintypes.WORD)
    WPARAM = getattr(wintypes, "WPARAM", ctypes.c_size_t)
    LPARAM = getattr(wintypes, "LPARAM", ctypes.c_ssize_t)
    LRESULT = getattr(wintypes, "LRESULT", ctypes.c_ssize_t)
    COLORREF = getattr(wintypes, "COLORREF", wintypes.DWORD)

    class WNDCLASS(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", ctypes.c_void_p),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", HINSTANCE),
            ("hIcon", HICON),
            ("hCursor", HCURSOR),
            ("hbrBackground", HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", HWND),
            ("message", wintypes.UINT),
            ("wParam", WPARAM),
            ("lParam", LPARAM),
            ("time", wintypes.DWORD),
            ("pt", POINT),
        ]

    class CURSORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("hCursor", HCURSOR),
            ("ptScreenPos", POINT),
        ]

    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, wintypes.UINT, WPARAM, LPARAM)

    # Bind full signatures — see the glow_border note: missing argtypes truncates
    # 64-bit pointer args to 32-bit ints and the process dies with 0xc0000005.
    user32.DefWindowProcW.argtypes = [HWND, wintypes.UINT, WPARAM, LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
    user32.RegisterClassW.restype = ATOM
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        HWND, HMENU, HINSTANCE, ctypes.c_void_p,
    ]
    user32.CreateWindowExW.restype = HWND
    user32.GetDC.argtypes = [HWND]
    user32.GetDC.restype = HDC
    user32.ReleaseDC.argtypes = [HWND, HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.UpdateLayeredWindow.argtypes = [
        HWND, HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
        HDC, ctypes.POINTER(POINT), COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.DestroyWindow.argtypes = [HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
    user32.DispatchMessageW.restype = LRESULT
    # Polls so the ghost marker tracks the real cursor at 60fps. Full binds
    # required -- missing restype on GetAsyncKeyState truncates the high bit,
    # and missing argtypes on GetCursorPos / GetCursorInfo corrupts the out ptr.
    user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
    user32.GetCursorInfo.restype = wintypes.BOOL
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = HINSTANCE
    gdi32.CreateCompatibleDC.argtypes = [HDC]
    gdi32.CreateCompatibleDC.restype = HDC
    gdi32.CreateDIBSection.argtypes = [
        HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
    ]
    gdi32.CreateDIBSection.restype = HBITMAP
    gdi32.SelectObject.argtypes = [HDC, wintypes.HANDLE]
    gdi32.SelectObject.restype = wintypes.HANDLE
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    def wnd_proc(hwnd, msg, wparam, lparam):
        if msg == WM_DESTROY:
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    wnd_proc_ref = WNDPROC(wnd_proc)
    global _WNDPROC_REF
    _WNDPROC_REF = wnd_proc_ref

    class_name = "HermesCoAgentGhostCursor"
    hinstance = kernel32.GetModuleHandleW(None)
    wc = WNDCLASS()
    wc.lpfnWndProc = ctypes.cast(wnd_proc_ref, ctypes.c_void_p).value
    wc.hInstance = hinstance
    wc.lpszClassName = class_name
    ctypes.set_last_error(0)
    atom = user32.RegisterClassW(ctypes.byref(wc))
    reg_err = ctypes.get_last_error()
    if not atom and reg_err != 1410:  # ERROR_CLASS_ALREADY_EXISTS
        raise OSError(f"RegisterClassW failed: {reg_err}")

    ex_style = (WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST
                | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
    hwnd = user32.CreateWindowExW(
        ex_style, class_name, "Hermes CoAgent Ghost Cursor", WS_POPUP,
        0, 0, WINDOW_W, WINDOW_H, None, None, hinstance, None,
    )
    if not hwnd:
        raise OSError(f"CreateWindowExW failed: {ctypes.get_last_error()}")

    screen_dc = user32.GetDC(None)
    if not screen_dc:
        user32.DestroyWindow(hwnd)
        raise OSError("GetDC failed")
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    if not mem_dc:
        user32.ReleaseDC(None, screen_dc)
        user32.DestroyWindow(hwnd)
        raise OSError("CreateCompatibleDC failed")

    bitmap = None
    old_bitmap = None
    try:
        bits = ctypes.c_void_p()
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = WINDOW_W
        bmi.bmiHeader.biHeight = -WINDOW_H
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bitmap = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bmi),
                                        DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
        if not bitmap or not bits:
            raise OSError("CreateDIBSection failed")
        old_bitmap = gdi32.SelectObject(mem_dc, bitmap)

        dst = POINT(0, 0)
        size = SIZE(WINDOW_W, WINDOW_H)
        src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

        user32.ShowWindow(hwnd, SW_HIDE)
        cur_visible = False
        last_key = None
        last_pos = (None, None)
        msg = MSG()
        pt = POINT()
        _console("[ghost] overlay thread started")

        while True:
            while user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, PM_REMOVE):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            with _GHOST_LOCK:
                intent = _GHOST_STATE.get("intent")
                if intent and intent.get("expires_at") and time.time() > intent["expires_at"]:
                    _GHOST_STATE["intent"] = None
                    intent = None
                agent = _GHOST_STATE.get("agent")
                explicit_ts = float(_GHOST_STATE.get("explicit_target_ts", 0.0) or 0.0)
                snap = {
                    "visible": bool(_GHOST_STATE["visible"]),
                    "x": int(_GHOST_STATE["x"]),
                    "y": int(_GHOST_STATE["y"]),
                    "agent": agent,
                    "intent": intent,
                }
            # Re-read presence OUTSIDE _GHOST_LOCK — get_active_claim() takes
            # the presence lock, so nesting the two creates an avoidable
            # cross-module ordering dependency.
            snap["active"] = _is_active(snap["agent"], _presence_holder())

            if snap["visible"]:
                # Follow the REAL cursor at 60fps once an explicit /ghost/move
                # or /ghost/intent target has gone stale (>2s old). Fresh
                # explicit target wins — otherwise the marker is glued 1:1 to
                # the real pointer (including through /mouse/glide's
                # SetCursorPos ticks).
                if (time.time() - explicit_ts) >= EXPLICIT_TARGET_TTL_SEC:
                    if user32.GetCursorPos(ctypes.byref(pt)):
                        snap["x"] = int(pt.x)
                        snap["y"] = int(pt.y)
                rgb = _agent_color_rgb(snap["agent"])
                intent_key = None
                if snap["intent"] and snap["active"]:
                    intent_key = (snap["intent"].get("action"), snap["intent"].get("label"))
                key = (snap["agent"], rgb, intent_key, snap["active"])
                pos = (snap["x"], snap["y"])
                if key != last_key:
                    img = _render_overlay(snap["agent"], rgb, snap["intent"], active=snap["active"])
                    data = _premultiplied_bgra(img)
                    ctypes.memmove(bits, data, len(data))
                    last_key = key
                if key != last_key or pos != last_pos:
                    dst.x = snap["x"] - MARKER_X
                    dst.y = snap["y"] - MARKER_Y
                    if user32.UpdateLayeredWindow(
                        hwnd, screen_dc, ctypes.byref(dst), ctypes.byref(size),
                        mem_dc, ctypes.byref(src), 0, ctypes.byref(blend), ULW_ALPHA,
                    ):
                        last_pos = pos
                    else:
                        # Transient failure (e.g. DC lost) — don't tear down,
                        # just retry on the next tick.
                        last_pos = (None, None)
                if not cur_visible:
                    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                    cur_visible = True
            else:
                if cur_visible:
                    user32.ShowWindow(hwnd, SW_HIDE)
                    cur_visible = False
                    last_key = None
                    last_pos = (None, None)

            # ~60fps while visible so the marker tracks the real cursor with
            # no step-stop-step lag; longer idle sleep when hidden.
            _WAKE.wait(timeout=0.016 if snap["visible"] else 0.5)
            _WAKE.clear()
    finally:
        if old_bitmap:
            gdi32.SelectObject(mem_dc, old_bitmap)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if mem_dc:
            gdi32.DeleteDC(mem_dc)
        if screen_dc:
            user32.ReleaseDC(None, screen_dc)
        if hwnd:
            user32.DestroyWindow(hwnd)


def _overlay_main():
    try:
        _run_overlay()
    except Exception as exc:
        _console(f"[ghost] overlay crashed: {type(exc).__name__}: {exc}")


def _ensure_overlay():
    """Lazily spawn the native overlay thread. No-op outside Windows.

    Tests monkeypatch this to a no-op so HTTP handlers can run without
    creating a real Win32 window.
    """
    global _OVERLAY_THREAD
    with _GHOST_LOCK:
        if _OVERLAY_THREAD is not None and _OVERLAY_THREAD.is_alive():
            return
        if not hasattr(ctypes, "windll"):
            return
        t = threading.Thread(target=_overlay_main, name="ghost-overlay", daemon=True)
        _OVERLAY_THREAD = t
    t.start()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def _request_agent(data):
    val = data.get("agent") if isinstance(data, dict) else None
    if not val:
        val = request.headers.get("X-Agent")
    return (val or "unknown").strip().lower() or "unknown"


def _bad(error, code, status=400):
    return jsonify({"ok": False, "error": error, "code": code, "http": status}), status


@ghost_bp.route("/ghost/move", methods=["POST"])
def route_ghost_move():
    data = _json_body()
    if not isinstance(data, dict):
        return _bad("body must be a JSON object", "BAD_BODY", 400)
    try:
        x = int(data["x"])
        y = int(data["y"])
    except (KeyError, TypeError, ValueError):
        return _bad("x and y are required integers", "BAD_COORDS", 400)
    agent = _request_agent(data)
    monitor = data.get("monitor")
    with _GHOST_LOCK:
        prev_visible = _GHOST_STATE["visible"]
        _GHOST_STATE.update(x=x, y=y, agent=agent, monitor=monitor,
                            visible=True, intent=None,
                            explicit_target_ts=time.time())
        payload = _ghost_state_payload_locked()
    _ensure_overlay()
    _WAKE.set()
    if not prev_visible:
        sse_broadcast("ghost_show", {"agent": agent})
    sse_broadcast("ghost_move", {"agent": agent, "x": x, "y": y, "monitor": monitor})
    return jsonify(payload)


@ghost_bp.route("/ghost/intent", methods=["POST"])
def route_ghost_intent():
    data = _json_body()
    if not isinstance(data, dict):
        return _bad("body must be a JSON object", "BAD_BODY", 400)
    try:
        x = int(data["x"])
        y = int(data["y"])
    except (KeyError, TypeError, ValueError):
        return _bad("x and y are required integers", "BAD_COORDS", 400)
    action = str(data.get("action") or "").strip()[:48]
    label = str(data.get("label") or "").strip()[:160]
    if not action and not label:
        return _bad("action or label is required", "BAD_INTENT", 400)
    agent = _request_agent(data)
    intent = {"action": action, "label": label,
              "expires_at": time.time() + INTENT_TTL_SEC}
    with _GHOST_LOCK:
        prev_visible = _GHOST_STATE["visible"]
        _GHOST_STATE.update(x=x, y=y, agent=agent, visible=True, intent=intent,
                            explicit_target_ts=time.time())
        payload = _ghost_state_payload_locked()
    _ensure_overlay()
    _WAKE.set()
    if not prev_visible:
        sse_broadcast("ghost_show", {"agent": agent})
    sse_broadcast("ghost_intent",
                  {"agent": agent, "x": x, "y": y, "action": action, "label": label})
    return jsonify(payload)


@ghost_bp.route("/ghost/clear", methods=["POST"])
def route_ghost_clear():
    with _GHOST_LOCK:
        agent = _GHOST_STATE.get("agent")
        was_visible = _GHOST_STATE["visible"]
        _GHOST_STATE.update(visible=False, intent=None)
        payload = _ghost_state_payload_locked()
    _WAKE.set()
    if was_visible:
        sse_broadcast("ghost_hide", {"agent": agent})
    return jsonify(payload)


@ghost_bp.route("/ghost/show", methods=["POST"])
def route_ghost_show():
    data = _json_body()
    agent = _request_agent(data)
    with _GHOST_LOCK:
        prev_visible = _GHOST_STATE["visible"]
        prev_agent = (_GHOST_STATE.get("agent") or "").strip().lower() or None
        _GHOST_STATE["agent"] = agent
        _GHOST_STATE["visible"] = True
        payload = _ghost_state_payload_locked()
    _ensure_overlay()
    _WAKE.set()
    # Fire ghost_show whenever we newly reveal, or when the owning agent
    # flips — otherwise listeners that key off the event would miss the
    # handoff.
    if not prev_visible or prev_agent != agent:
        sse_broadcast("ghost_show", {"agent": agent})
    return jsonify(payload)


@ghost_bp.route("/ghost/hide", methods=["POST"])
def route_ghost_hide():
    data = _json_body()
    agent = _request_agent(data)
    with _GHOST_LOCK:
        cur_agent = (_GHOST_STATE.get("agent") or "").strip().lower() or None
        was_visible = _GHOST_STATE["visible"]
        hid = was_visible and (cur_agent is None or cur_agent == agent)
        if hid:
            _GHOST_STATE.update(visible=False, intent=None)
        payload = _ghost_state_payload_locked()
    _WAKE.set()
    if hid:
        sse_broadcast("ghost_hide", {"agent": agent})
    return jsonify(payload)


@ghost_bp.route("/ghost/state", methods=["GET"])
def route_ghost_state():
    with _GHOST_LOCK:
        return jsonify(_ghost_state_payload_locked())


def register_routes(app, state, require_auth):
    app.register_blueprint(ghost_bp)
    _wrap_registered_blueprint_routes(app, ghost_bp.name, require_auth)
    state.ghost_cursor = {"status": "registered"}
