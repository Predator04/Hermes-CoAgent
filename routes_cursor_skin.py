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
# the hue when the active color-name is "rainbow". "fox" is Echo's warm orange.
_SKIN_RGB = {
    "red":     (248,  81,  73),
    "blue":    ( 88, 166, 255),
    "green":   ( 63, 185,  80),
    "cyan":    (  0, 200, 255),
    "purple":  (163, 113, 247),
    "amber":   (255, 166,  87),
    "fox":     (255, 140,  26),
    "white":   (255, 255, 255),
}
_DEFAULT_RGB = (255, 102, 204)  # fallback / "rainbow" seed color

# 128px canvas leaves room around the hot-spot for the ring + soft glow + drop
# shadow. HOTSPOT_PAD is where the arrow's hot-spot (ref (1,1)) sits inside
# the sprite, and is also the window-origin offset used by UpdateLayeredWindow.
# ARROW_SCALE is sized so the full arrow fits inside the canvas with margin.
CURSOR_W = 128
CURSOR_H = 128
HOTSPOT_PAD = 24
ARROW_SCALE = 3.5

# Click ripple + drag trail (pure-helper constants — reused by tests).
RIPPLE_DURATION_SEC = 0.30
RIPPLE_RADIUS_MAX_PX = 22
RIPPLE_MAX_CONCURRENT = 3

TRAIL_FADE_SEC = 0.30
TRAIL_MAX_POINTS = 20
TRAIL_DOT_RADIUS_PX = 3

VK_LBUTTON = 0x01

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
# Cursor sprite — PIL image of a filled arrow with shadow + glow + outline + ring
# ---------------------------------------------------------------------------

def _arrow_points():
    """Return the arrow polygon points in canvas pixels, anchored at HOTSPOT_PAD.

    The ref box is 32-unit; (1,1) is the hot-spot. We offset by HOTSPOT_PAD so
    the hot-spot has room for the ring/glow/shadow around it.
    """
    s = ARROW_SCALE
    ref = [(1, 1), (1, 25), (8, 19), (12, 28), (16, 26), (12, 17), (21, 17)]
    return [(HOTSPOT_PAD + round((x - 1) * s),
             HOTSPOT_PAD + round((y - 1) * s)) for (x, y) in ref]


def _scaled_about(pt, cx, cy, factor):
    """Scale a point ``pt`` by ``factor`` about center (cx, cy)."""
    return (cx + round((pt[0] - cx) * factor),
            cy + round((pt[1] - cy) * factor))


def _render_cursor(rgb):
    """Return a CURSOR_W x CURSOR_H RGBA PIL Image: shadow + glow + outline +
    filled arrow + color ring around the hot-spot.

    Resolution-independent: all geometry derives from the 32-unit reference box
    anchored at (HOTSPOT_PAD, HOTSPOT_PAD) and scaled by ARROW_SCALE.
    """
    from PIL import Image, ImageDraw, ImageFilter

    img = Image.new("RGBA", (CURSOR_W, CURSOR_H), (0, 0, 0, 0))
    pts = _arrow_points()

    # 1. Drop shadow — arrow polygon offset (+3, +4), black alpha 90, blurred.
    shadow = Image.new("RGBA", (CURSOR_W, CURSOR_H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.polygon([(x + 3, y + 4) for (x, y) in pts], fill=(0, 0, 0, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(3))
    img.alpha_composite(shadow)

    # 2. Soft glow — arrow polygon scaled ~1.35x about the hot-spot, agent RGB
    # alpha 140, GaussianBlur(8). Bright halo so the cursor reads on any
    # background.
    glow = Image.new("RGBA", (CURSOR_W, CURSOR_H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    glow_pts = [_scaled_about(p, HOTSPOT_PAD, HOTSPOT_PAD, 1.35) for p in pts]
    gd.polygon(glow_pts, fill=rgb + (140,))
    glow = glow.filter(ImageFilter.GaussianBlur(8))
    img.alpha_composite(glow)

    draw = ImageDraw.Draw(img)
    # 3. White outline underneath (2-3px via offset-polygon trick).
    for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2),
                   (-2, -2), (2, 2), (-2, 2), (2, -2)):
        draw.polygon([(x + ox, y + oy) for (x, y) in pts],
                     fill=(255, 255, 255, 240))

    # 4. Filled arrow (agent RGB, fully opaque).
    draw.polygon(pts, fill=rgb + (255,))

    # 5. Color ring around the hot-spot — radius 18, stroke width 4.
    ring_r = 18
    ring_w = 4
    draw.ellipse(
        [HOTSPOT_PAD - ring_r, HOTSPOT_PAD - ring_r,
         HOTSPOT_PAD + ring_r, HOTSPOT_PAD + ring_r],
        outline=rgb + (255,), width=ring_w,
    )
    return img


# ---------------------------------------------------------------------------
# Click ripple + drag trail — pure state updates (unit-testable w/o windows)
# ---------------------------------------------------------------------------

def _update_ripples(ripples, button_down, prev_button_down, cx, cy, now,
                    duration=RIPPLE_DURATION_SEC, max_ripples=RIPPLE_MAX_CONCURRENT):
    """Expire old ripples; on down-transition append a new (cx, cy, now) one.

    Returns a NEW list — pure, so tests can call it without any Win32 state.
    """
    out = [r for r in ripples if (now - r[2]) < duration]
    if button_down and not prev_button_down:
        out.append((cx, cy, now))
    if len(out) > max_ripples:
        out = out[-max_ripples:]
    return out


def _update_trail(trail, button_down, prev_button_down, cx, cy, now,
                  max_points=TRAIL_MAX_POINTS, fade=TRAIL_FADE_SEC):
    """Pure trail state update.

    - Up-transition (prev_down and not down): clear.
    - Not currently down: empty.
    - Currently down: expire old points, append (cx, cy, now), cap length.
    """
    if prev_button_down and not button_down:
        return []
    if not button_down:
        return []
    out = [p for p in trail if (now - p[2]) < fade]
    out.append((cx, cy, now))
    if len(out) > max_points:
        out = out[-max_points:]
    return out


def _draw_trail(img, trail, now, origin_x, origin_y, rgb,
                fade=TRAIL_FADE_SEC, radius=TRAIL_DOT_RADIUS_PX):
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    for sx, sy, t0 in trail:
        age = now - t0
        if age <= 0 or age >= fade:
            continue
        alpha = max(0, int(180 * (1.0 - age / fade)))
        ix = sx - origin_x
        iy = sy - origin_y
        if (ix + radius < 0 or iy + radius < 0 or
                ix - radius >= CURSOR_W or iy - radius >= CURSOR_H):
            continue
        draw.ellipse([ix - radius, iy - radius, ix + radius, iy + radius],
                     fill=rgb + (alpha,))


def _draw_ripples(img, ripples, now, origin_x, origin_y, rgb,
                  duration=RIPPLE_DURATION_SEC, radius_max=RIPPLE_RADIUS_MAX_PX):
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    for sx, sy, t0 in ripples:
        age = now - t0
        if age <= 0 or age >= duration:
            continue
        frac = age / duration
        radius = max(1, int(frac * radius_max))
        alpha = max(0, int(220 * (1.0 - frac)))
        ix = sx - origin_x
        iy = sy - origin_y
        if (ix + radius < 0 or iy + radius < 0 or
                ix - radius >= CURSOR_W or iy - radius >= CURSOR_H):
            continue
        draw.ellipse([ix - radius, iy - radius, ix + radius, iy + radius],
                     outline=rgb + (alpha,), width=2)


def _compose_frame(rgb, cursor_x, cursor_y, ripples, trail, now, sprite=None):
    """Compose the per-frame sprite: trail (under) -> arrow sprite -> ripples.

    ``sprite`` may be a pre-rendered _render_cursor(rgb) image to skip re-paint
    on identical RGB. Pure — no Win32 calls.
    """
    from PIL import Image

    frame = Image.new("RGBA", (CURSOR_W, CURSOR_H), (0, 0, 0, 0))
    origin_x = cursor_x - HOTSPOT_PAD
    origin_y = cursor_y - HOTSPOT_PAD
    _draw_trail(frame, trail, now, origin_x, origin_y, rgb)
    if sprite is None:
        sprite = _render_cursor(rgb)
    frame.alpha_composite(sprite)
    _draw_ripples(frame, ripples, now, origin_x, origin_y, rgb)
    return frame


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
    # Poll the left-button state for click ripple + drag trail. Full binds
    # required -- a missing restype would silently truncate the high bit we
    # key off (down == state & 0x8000).
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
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
        sprite_cache = None
        sprite_cache_rgb = None
        start_t = time.monotonic()
        pt = POINT()
        msg = MSG()
        ripples = []
        trail = []
        prev_button_down = False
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
                now_mono = time.monotonic()
                t_rel = now_mono - start_t
                rgb = _color_rgb(color, t_rel)
                cx = int(pt.x)
                cy = int(pt.y)

                # Left-button state: GetAsyncKeyState returns a SHORT; the
                # high bit (0x8000) means "currently down".
                lbtn_state = user32.GetAsyncKeyState(VK_LBUTTON)
                button_down = bool(lbtn_state & 0x8000)
                ripples = _update_ripples(ripples, button_down, prev_button_down,
                                          cx, cy, now_mono)
                trail = _update_trail(trail, button_down, prev_button_down,
                                      cx, cy, now_mono)
                prev_button_down = button_down

                # Repaint the arrow sprite when the resolved RGB changes
                # (color flip or rainbow hue tick). Trail + ripples compose
                # each frame so recomposition is always current.
                if rgb != sprite_cache_rgb:
                    sprite_cache = _render_cursor(rgb)
                    sprite_cache_rgb = rgb
                frame = _compose_frame(rgb, cx, cy, ripples, trail, now_mono,
                                       sprite=sprite_cache)
                data = _premultiplied_bgra(frame)
                ctypes.memmove(bits, data, len(data))

                # Window origin: offset the window so its HOTSPOT_PAD interior
                # point sits at the real cursor position. Ring/glow/shadow
                # all render relative to that anchor.
                dst.x = cx - HOTSPOT_PAD
                dst.y = cy - HOTSPOT_PAD
                user32.UpdateLayeredWindow(
                    hwnd, screen_dc, ctypes.byref(dst), ctypes.byref(size),
                    mem_dc, ctypes.byref(src), 0, ctypes.byref(blend), ULW_ALPHA,
                )
                if not cur_visible:
                    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                    cur_visible = True
            else:
                if cur_visible:
                    user32.ShowWindow(hwnd, SW_HIDE)
                    cur_visible = False
                    sprite_cache = None
                    sprite_cache_rgb = None
                    ripples = []
                    trail = []
                    prev_button_down = False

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


_LAST_ACTIVITY = [0.0]
_ACTIVITY_WATCHDOG = None
ACTIVITY_IDLE_TIMEOUT = 8.0  # seconds of no agent activity before the operator's cursor returns


def note_activity(agent):
    """Stamp agent activity and keep the agent cursor skin visible while the
    agent drives — mirrors glow_border.note_activity. Activates the skin for
    ``agent`` on first activity, and a watchdog restores the operator's cursor after
    the agent goes idle (no claim/release round-trip needed)."""
    with _SKIN_LOCK:
        _LAST_ACTIVITY[0] = time.time()
    activate(agent)
    _ensure_activity_watchdog()


def _ensure_activity_watchdog():
    global _ACTIVITY_WATCHDOG
    with _SKIN_LOCK:
        if _ACTIVITY_WATCHDOG is not None and _ACTIVITY_WATCHDOG.is_alive():
            return

    def _watch():
        while True:
            time.sleep(2.0)
            with _SKIN_LOCK:
                enabled = _SKIN_STATE["enabled"]
                idle = time.time() - _LAST_ACTIVITY[0]
            if not enabled:
                break
            if idle >= ACTIVITY_IDLE_TIMEOUT:
                deactivate()
                break

    _ACTIVITY_WATCHDOG = threading.Thread(target=_watch,
                                          name="cursor-skin-activity-watchdog",
                                          daemon=True)
    _ACTIVITY_WATCHDOG.start()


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
