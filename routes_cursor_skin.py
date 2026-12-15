"""Agent cursor skin — replaces the operator's cursor with a colored agent cursor
while an agent holds presence; restores his cursor on release.

Design:
  * A single ctypes layered window (WS_EX_LAYERED | WS_EX_TRANSPARENT |
    WS_EX_TOPMOST | WS_EX_NOACTIVATE) renders a 32x32 colored arrow via PIL ->
    premultiplied BGRA -> UpdateLayeredWindow, mirroring the glow_border /
    routes_ghost overlay pattern. Every Win32 call binds BOTH .argtypes and
    .restype (missing argtypes truncates 64-bit handles and crashes with
    0xc0000005).
  * A background thread polls GetCursorPos and repositions the overlay so it
    tracks the real pointer.
  * ShowCursor(FALSE) hides the real cursor on activate, ShowCursor(TRUE)
    restores it on deactivate. A balance counter (_HIDDEN_COUNT) makes
    activate/deactivate idempotent — double-activate / double-release never
    leaves the real cursor permanently hidden.
  * Color is sourced from routes_presence.AGENT_COLORS (agent -> color name);
    "muse" renders as rainbow (hue animated over time); unknown agents fall
    back to a sensible default.
  * Presence integration: routes_presence.py lazy-imports this module inside
    its claim/release handlers and calls activate/deactivate — release ALWAYS
    restores the operator's cursor, even if the agent never deactivated explicitly.

Routes:
  POST /cursor/skin {enabled: true, agent?}   activate agent cursor skin
  POST /cursor/skin {enabled: false}          restore the operator's cursor
  GET  /cursor/skin                           {enabled, agent, color, hidden_count}
"""

import ctypes
import threading
import time
from ctypes import wintypes

from flask import Blueprint, jsonify, request

from shared import _console, _json_body, _wrap_registered_blueprint_routes

cursor_skin_bp = Blueprint("cursor_skin", __name__)

# Color-name -> solid RGB fill. "rainbow" is Muse — the overlay thread animates
# the hue when the active color-name is "rainbow".
_SKIN_RGB = {
    "red":     (248,  81,  73),
    "blue":    ( 88, 166, 255),
    "green":   ( 63, 185,  80),
    "cyan":    (  0, 200, 255),
    "purple":  (163, 113, 247),
    "amber":   (255, 166,  87),
    "white":   (255, 255, 255),
}
_DEFAULT_RGB = (255, 102, 204)  # fallback / "rainbow" seed color

CURSOR_W = 96
CURSOR_H = 96

_SKIN_LOCK = threading.RLock()
_SKIN_STATE = {
    "enabled": False,
    "agent": None,
    "color": None,     # resolved color-name (e.g. "blue", "rainbow")
}
# Balance counter for ShowCursor. The Win32 cursor is "visible" when its
# internal counter is >= 0 -- ShowCursor(FALSE) decrements, ShowCursor(TRUE)
# increments. We track how many TRUEs we still owe so repeated activate /
# deactivate calls never leave the real cursor permanently hidden.
_HIDDEN_COUNT = [0]

_WAKE = threading.Event()
_OVERLAY_THREAD = None
_WNDPROC_REF = None     # keep the native WndProc trampoline alive


def _resolve_color(agent):
    """Agent name -> color-name via routes_presence.AGENT_COLORS; falls back to
    "rainbow" for unknown agents. Lazy import because routes_presence does not
    need to import back into this module at import time.
    """
    try:
        from routes_presence import AGENT_COLORS
    except Exception:
        AGENT_COLORS = {}
    return AGENT_COLORS.get((agent or "").strip().lower(), "rainbow")


def _hsv_to_rgb(h):
    """h in [0, 360). Returns (r, g, b) in 0..255."""
    c = 0.85
    x = c * (1 - abs((h / 60.0) % 2 - 1))
    m = 1.0 - c
    r, g, b = {
        0: (c, x, 0), 1: (x, c, 0), 2: (0, c, x),
        3: (0, x, c), 4: (x, 0, c), 5: (c, 0, x),
    }[int(h // 60) % 6]
    return int((r + m) * 255), int((g + m) * 255), int((b + m) * 255)


def _color_rgb(color_name, t_sec):
    """Resolve a color-name to RGB. ``rainbow`` animates over time."""
    if color_name == "rainbow":
        return _hsv_to_rgb((t_sec * 90.0) % 360.0)
    return _SKIN_RGB.get(color_name, _DEFAULT_RGB)


# ---------------------------------------------------------------------------
# Cursor sprite — PIL image of a filled arrow (upper-left origin)
# ---------------------------------------------------------------------------

def _render_cursor(rgb):
    """Return a CURSOR_W x CURSOR_H RGBA PIL Image of a filled arrow in ``rgb``.

    Classic Windows cursor silhouette: solid colored arrow with a white outline
    so it reads on any background.
    """
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (CURSOR_W, CURSOR_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Arrow polygon (hot-spot at upper-left). Reference coords in a 32x32 box,
    # scaled to CURSOR_W so a size change (e.g. 96px = 3x) scales the whole arrow.
    s = CURSOR_W / 32.0
    ref = [(1, 1), (1, 25), (8, 19), (12, 28), (16, 26), (12, 17), (21, 17)]
    pts = [(round(x * s), round(y * s)) for (x, y) in ref]
    # White outline underneath (3px): draw a slightly expanded polygon by
    # offsetting corners outward. PIL has no polygon outline-width, so we fake
    # it by drawing the polygon several times at small offsets.
    for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)):
        draw.polygon([(x + ox, y + oy) for (x, y) in pts], fill=(255, 255, 255, 240))
    draw.polygon(pts, fill=rgb + (255,))
    return img


def _premultiplied_bgra(image):
    """PIL RGBA -> premultiplied BGRA bytes for UpdateLayeredWindow."""
    rgba = image.convert("RGBA")
    raw = bytearray()
    for r, g, b, a in rgba.getdata():
        raw.extend(((b * a) // 255, (g * a) // 255, (r * a) // 255, a))
    return bytes(raw)


# ---------------------------------------------------------------------------
# Cursor hide/show (Win32 ShowCursor) — balanced via _HIDDEN_COUNT
# ---------------------------------------------------------------------------

def _hide_real_cursor():
    """Call ShowCursor(FALSE) if the cursor isn't already hidden by us.

    Idempotent -- repeated activates do NOT stack additional hides, so the
    cursor returns after a single deactivate.
    """
    with _SKIN_LOCK:
        if _HIDDEN_COUNT[0] > 0:
            return
        if hasattr(ctypes, "windll"):
            try:
                ctypes.windll.user32.ShowCursor.argtypes = [wintypes.BOOL]
                ctypes.windll.user32.ShowCursor.restype = ctypes.c_int
            except Exception:
                pass
            try:
                ctypes.windll.user32.ShowCursor(False)
            except Exception as exc:
                _console(f"[cursor_skin] ShowCursor(FALSE) failed: {exc}")
                return
        _HIDDEN_COUNT[0] = 1


def _show_real_cursor():
    """Call ShowCursor(TRUE) once for every outstanding hide we own.

    Resets _HIDDEN_COUNT to 0 even if ShowCursor itself errors — otherwise a
    one-off failure would strand the counter and refuse to try again.
    """
    with _SKIN_LOCK:
        pending = _HIDDEN_COUNT[0]
        if pending <= 0:
            return
        if hasattr(ctypes, "windll"):
            try:
                ctypes.windll.user32.ShowCursor.argtypes = [wintypes.BOOL]
                ctypes.windll.user32.ShowCursor.restype = ctypes.c_int
            except Exception:
                pass
            for _ in range(pending):
                try:
                    ctypes.windll.user32.ShowCursor(True)
                except Exception as exc:
                    _console(f"[cursor_skin] ShowCursor(TRUE) failed: {exc}")
                    break
        _HIDDEN_COUNT[0] = 0


# ---------------------------------------------------------------------------
# Overlay native thread (ctypes layered window — mirrors ghost/glow pattern)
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

    # Bind full signatures on EVERY Win32 call -- missing argtypes truncates
    # 64-bit pointer args and crashes the process with 0xc0000005.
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
        HDC, ctypes.POINTER(POINT), COLORREF, ctypes.POINTER(BLENDFUNCTION),
        wintypes.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.DestroyWindow.argtypes = [HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), HWND, wintypes.UINT,
                                    wintypes.UINT, wintypes.UINT]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
    user32.GetCursorInfo.restype = wintypes.BOOL
    user32.ShowCursor.argtypes = [wintypes.BOOL]
    user32.ShowCursor.restype = ctypes.c_int
    user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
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

    class_name = "HermesCoAgentCursorSkin"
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
        ex_style, class_name, "Hermes CoAgent Cursor Skin", WS_POPUP,
        0, 0, CURSOR_W, CURSOR_H, None, None, hinstance, None,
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
        bmi.bmiHeader.biWidth = CURSOR_W
        bmi.bmiHeader.biHeight = -CURSOR_H
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bitmap = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bmi),
                                        DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
        if not bitmap or not bits:
            raise OSError("CreateDIBSection failed")
        old_bitmap = gdi32.SelectObject(mem_dc, bitmap)

        dst = POINT(0, 0)
        size = SIZE(CURSOR_W, CURSOR_H)
        src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

        user32.ShowWindow(hwnd, SW_HIDE)
        cur_visible = False
        last_rgb = None
        last_pos = (None, None)
        start_t = time.monotonic()
        pt = POINT()
        msg = MSG()
        _console("[cursor_skin] overlay thread started")

        while True:
            while user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, PM_REMOVE):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            with _SKIN_LOCK:
                enabled = _SKIN_STATE["enabled"]
                color = _SKIN_STATE["color"]

            if enabled:
                user32.GetCursorPos(ctypes.byref(pt))
                # Windows re-shows the real cursor on SetCursorPos (used by
                # /mouse/glide and any input) — re-hide it so the skin stays on
                # for the WHOLE drive. Fires only when it's actually showing, so
                # the counter never drifts.
                ci = CURSORINFO()
                ci.cbSize = ctypes.sizeof(CURSORINFO)
                if user32.GetCursorInfo(ctypes.byref(ci)) and (ci.flags & 0x1):
                    user32.ShowCursor(False)
                now = time.monotonic() - start_t
                rgb = _color_rgb(color, now)
                # Repaint the sprite when the resolved RGB changes (color flip
                # or rainbow hue tick). UpdateLayeredWindow handles both the
                # position (via dst) and the pixel contents.
                if rgb != last_rgb:
                    img = _render_cursor(rgb)
                    data = _premultiplied_bgra(img)
                    ctypes.memmove(bits, data, len(data))
                    last_rgb = rgb
                # Hot-spot offset: our arrow's hot-spot is at (1,1) inside
                # the sprite, so offset the window up-left by that amount.
                dst.x = int(pt.x) - 1
                dst.y = int(pt.y) - 1
                pos = (dst.x, dst.y)
                if pos != last_pos or rgb != last_rgb:
                    user32.UpdateLayeredWindow(
                        hwnd, screen_dc, ctypes.byref(dst), ctypes.byref(size),
                        mem_dc, ctypes.byref(src), 0, ctypes.byref(blend), ULW_ALPHA,
                    )
                    last_pos = pos
                if not cur_visible:
                    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                    cur_visible = True
            else:
                if cur_visible:
                    user32.ShowWindow(hwnd, SW_HIDE)
                    cur_visible = False
                    last_rgb = None
                    last_pos = (None, None)

            # ~60fps when active (follow the cursor smoothly); idle when not.
            _WAKE.wait(timeout=0.016 if enabled else 0.5)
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
        _console(f"[cursor_skin] overlay crashed: {type(exc).__name__}: {exc}")


def _ensure_overlay():
    """Lazily spawn the native overlay thread. No-op outside Windows.

    Tests monkeypatch this to a no-op so HTTP handlers run without creating a
    real Win32 window.
    """
    global _OVERLAY_THREAD
    with _SKIN_LOCK:
        if _OVERLAY_THREAD is not None and _OVERLAY_THREAD.is_alive():
            return
        if not hasattr(ctypes, "windll"):
            return
        t = threading.Thread(target=_overlay_main, name="cursor-skin-overlay",
                             daemon=True)
        _OVERLAY_THREAD = t
    t.start()


# ---------------------------------------------------------------------------
# Public activate / deactivate (called by routes_presence on claim/release)
# ---------------------------------------------------------------------------

def activate(agent):
    """Replace the operator's cursor with ``agent``'s colored cursor. Idempotent."""
    agent = (agent or "unknown").strip().lower() or "unknown"
    color = _resolve_color(agent)
    with _SKIN_LOCK:
        _SKIN_STATE["enabled"] = True
        _SKIN_STATE["agent"] = agent
        _SKIN_STATE["color"] = color
    _ensure_overlay()
    _hide_real_cursor()
    _WAKE.set()
    return dict(_SKIN_STATE)


def deactivate():
    """Restore the operator's cursor. Always safe to call, even if not active."""
    with _SKIN_LOCK:
        _SKIN_STATE["enabled"] = False
        _SKIN_STATE["agent"] = None
        _SKIN_STATE["color"] = None
    _WAKE.set()
    _show_real_cursor()
    return dict(_SKIN_STATE)


def status():
    with _SKIN_LOCK:
        return {
            "enabled": bool(_SKIN_STATE["enabled"]),
            "agent": _SKIN_STATE["agent"],
            "color": _SKIN_STATE["color"],
            "hidden_count": _HIDDEN_COUNT[0],
        }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@cursor_skin_bp.route("/cursor/skin", methods=["POST"])
def route_cursor_skin_set():
    data = _json_body()
    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "body must be a JSON object",
                        "code": "BAD_BODY"}), 400
    if "enabled" not in data:
        return jsonify({"ok": False, "error": "'enabled' is required (bool)",
                        "code": "MISSING_ENABLED"}), 400
    enabled = bool(data.get("enabled"))
    if enabled:
        agent = (data.get("agent")
                 or request.headers.get("X-Agent")
                 or "unknown")
        s = activate(agent)
    else:
        s = deactivate()
    return jsonify({"ok": True, "enabled": bool(s.get("enabled")),
                    "agent": s.get("agent"), "color": s.get("color")})


@cursor_skin_bp.route("/cursor/skin", methods=["GET"])
def route_cursor_skin_get():
    return jsonify({"ok": True, **status()})


def register_routes(app, state, require_auth):
    app.register_blueprint(cursor_skin_bp)
    _wrap_registered_blueprint_routes(app, cursor_skin_bp.name, require_auth)
    state.cursor_skin = {"status": "registered"}
