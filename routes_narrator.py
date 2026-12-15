"""Live Narrator — agent-says-what-it's-doing API + on-screen bubble.

Pieces 1-5 of the narrator spec (docs/narrator-spec.md):

  Piece 1 — Narration API + queue
    POST /narrate {agent, what, why}         push entry + SSE "narration"
    GET  /narrate/history?limit=50           recent entries (deque maxlen=200)
    GET  /narrate/current                    the latest entry (or {})

  Piece 2 — On-screen bubble overlay
    POST /narrate/show {agent, what, why}    start/refresh the bubble
    POST /narrate/hide                       destroy the bubble
    GET  /narrate/bubble                     {visible, text, agent}

  Piece 3 — Voice TTS (reuses routes_voice._speak_text)
    POST /narrate/speak {text, voice?}       speak now (graceful silent fallback)
    POST /narrate/mute                       suppress voice
    POST /narrate/unmute                     restore voice

  Piece 4 — Interrupt / redirect
    POST /narrate/interrupt {reason?}        cooperative-cancel flag + SSE
    POST /narrate/redirect {instruction}     stash new instruction + SSE
    GET  /narrate/state                      {interrupt_pending, redirect, muted,
                                              current, reply, ...}

  Piece 5 — Back-and-forth
    POST /narrate/reply {text}               the operator's reply + SSE

The bubble is a transparent, click-through, topmost layered window (same
WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOPMOST pattern
as glow_border.py — tkinter is NOT used, it crashed the server). Per-agent
tint comes from routes_presence.AGENT_COLORS; SSE pub/sub reuses
shared.sse_broadcast — no parallel channels.
"""

import collections
import ctypes
import threading
import time
from ctypes import wintypes

from flask import Blueprint, jsonify, request

from shared import _json_body, _wrap_registered_blueprint_routes, sse_broadcast

narrator_bp = Blueprint("narrator", __name__)

# -----------------------------------------------------------------------------
# In-memory narration log (same shape as _HEALER_LOG / _action_history).
# -----------------------------------------------------------------------------
_HISTORY_MAX = 200
_LOCK = threading.RLock()
_HISTORY = collections.deque(maxlen=_HISTORY_MAX)  # list of entry dicts

# Auto-hide the bubble this many seconds after the last /narrate or show call.
AUTO_HIDE_SEC = 8.0

# -----------------------------------------------------------------------------
# Pieces 3-5 state: voice, interrupt, redirect, reply. Kept module-level so
# the driving agent (and SSE listeners) can poll via GET /narrate/state.
# -----------------------------------------------------------------------------
_CONTROL_LOCK = threading.RLock()
_MUTED = False
# INTERRUPT is a cooperative-cancel flag the current task checks between steps.
_INTERRUPT = {"pending": False, "reason": "", "ts": 0.0}
_REDIRECT = {"instruction": "", "ts": 0.0}
_REPLY = {"text": "", "ts": 0.0}

# register_routes stashes the shared state here so /narrate/interrupt can
# propagate to the global emergency_stop flag (same semantics as
# /emergency/stop in routes_mouse.py).
_STATE_REF = None


def _agent_from(data):
    agent = (data.get("agent") if isinstance(data, dict) else None) \
            or request.headers.get("X-Agent") or "unknown"
    return str(agent).lower().strip() or "unknown"


def _push(agent, what, why):
    entry = {
        "agent": agent,
        "what": str(what or "")[:500],
        "why": str(why or "")[:500],
        "ts": time.time(),
    }
    with _LOCK:
        _HISTORY.append(entry)
    sse_broadcast("narration", entry)
    return entry


# -----------------------------------------------------------------------------
# Bubble overlay (ctypes layered window — no tkinter).
# -----------------------------------------------------------------------------
_BUBBLE_LOCK = threading.RLock()
_BUBBLE_STATE = {"visible": False, "text": "", "agent": "unknown",
                 "why": "", "last_shown": 0.0,
                 "x": 0, "y": 0, "w": 0, "h": 0}

# Top-margin from the primary monitor's work area when anchoring the bubble.
BUBBLE_TOP_MARGIN = 24
_BUBBLE_STOP_EVENT = None
_BUBBLE_REFRESH_EVENT = None
_BUBBLE_THREAD = None
_BUBBLE_WNDPROC_REF = None

# Keyed by glow-color NAME from routes_presence.AGENT_COLORS. Rainbow has no
# single hue, so it falls back to a neutral blue bubble.
_COLOR_RGB = {
    "red": (248, 81, 73),
    "blue": (88, 166, 255),
    "green": (63, 185, 80),
    "cyan": (0, 200, 255),
    "purple": (163, 113, 247),
    "amber": (255, 166, 87),
    "white": (255, 255, 255),
    "rainbow": (88, 166, 255),
}


def _agent_tint(agent):
    try:
        from routes_presence import AGENT_COLORS
    except Exception:
        AGENT_COLORS = {}
    name = AGENT_COLORS.get((agent or "").lower(), "rainbow")
    return _COLOR_RGB.get(name, _COLOR_RGB["blue"])


def _screen_size():
    """Virtual-desktop size (same helper as glow_border._screen_size)."""
    user32 = ctypes.windll.user32
    x = user32.GetSystemMetrics(76)
    y = user32.GetSystemMetrics(77)
    w = user32.GetSystemMetrics(78)
    h = user32.GetSystemMetrics(79)
    if w <= 0 or w > 100000:
        w = user32.GetSystemMetrics(0)
    if h <= 0 or h > 100000:
        h = user32.GetSystemMetrics(1)
    return x, y, w, h


def _primary_monitor_rect():
    """Primary monitor rect as (left, top, width, height).

    On a multi-monitor virtual desktop (e.g. two 2560x1440s side by side),
    centering against the virtual rect lands the bubble on the seam. We
    anchor to the PRIMARY monitor so the bubble sits inside one screen.
    Prefer mss.monitors[1] (true primary bounds incl. nonzero origin); fall
    back to GetSystemMetrics(0/1) which is primary-only at (0, 0).
    """
    try:
        import mss
        mon = mss.mss().monitors[1]
        return (int(mon["left"]), int(mon["top"]),
                int(mon["width"]), int(mon["height"]))
    except Exception:
        try:
            user32 = ctypes.windll.user32
            return 0, 0, int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
        except Exception:
            return 0, 0, 1920, 1080


def _render_bubble(agent, what, why):
    """Render the bubble image + its (width, height). Pill-shaped per-agent
    tinted bubble with a filled tag badge and a soft outer halo. The returned
    RGBA image is fed to `_premultiplied_bgra` → `UpdateLayeredWindow`."""
    from PIL import Image, ImageDraw, ImageFont

    tint = _agent_tint(agent)

    def _font(size, bold=False):
        try:
            return ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", size)
        except Exception:
            try:
                return ImageFont.truetype("arial.ttf", size)
            except Exception:
                return ImageFont.load_default()

    f_tag = _font(13, bold=True)
    f_what = _font(20, bold=True)
    f_why = _font(15)

    pad_x = 24
    pad_y = 20
    gap_tag_what = 10
    gap_what_why = 6
    what_line_gap = 4
    why_line_gap = 2

    tag_pad_x = 10
    tag_pad_y = 4

    glow_pad = 10
    border_w = 4

    max_w = 720
    inner_max = max_w - 2 * (glow_pad + pad_x)

    def _wrap(text, font, max_px):
        if not text:
            return []
        img = Image.new("RGBA", (10, 10))
        d = ImageDraw.Draw(img)
        words = text.split()
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if d.textlength(trial, font=font) <= max_px:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    def _h(font, s):
        bb = font.getbbox(s or "Mg")
        return bb[3] - bb[1]

    tag = agent.upper()
    what_lines = _wrap(what or "", f_what, inner_max) or [""]
    why_lines = _wrap(why or "", f_why, inner_max)

    tmp = Image.new("RGBA", (10, 10))
    dm = ImageDraw.Draw(tmp)

    tag_text_h = _h(f_tag, "Mg")
    tag_w = int(dm.textlength(tag, font=f_tag)) + 2 * tag_pad_x
    tag_h = tag_text_h + 2 * tag_pad_y

    what_block_h = sum(_h(f_what, l) for l in what_lines) \
        + what_line_gap * max(0, len(what_lines) - 1)
    why_block_h = sum(_h(f_why, l) for l in why_lines) \
        + why_line_gap * max(0, len(why_lines) - 1)

    text_widths = [int(dm.textlength(l, font=f_what)) for l in what_lines]
    text_widths += [int(dm.textlength(l, font=f_why)) for l in why_lines]
    text_widths.append(tag_w)
    content_w = max(text_widths) if text_widths else 100

    inner_w = min(inner_max, content_w)
    inner_h = tag_h + gap_tag_what + what_block_h \
        + (gap_what_why + why_block_h if why_lines else 0)

    width = inner_w + 2 * (glow_pad + pad_x)
    height = inner_h + 2 * (glow_pad + pad_y)

    # Pill radius: half the smaller dimension of the bubble (minus glow pad).
    bubble_w = width - 2 * glow_pad
    bubble_h = height - 2 * glow_pad
    radius = min(bubble_w, bubble_h) // 2

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Soft outer halo: stacked filled rounded rects, outer→inner, rising
    # alpha. Boosted from the original (10/20/34/52) so the neon ring stays
    # visible on a bright desktop.
    for extra, a in ((8, 20), (6, 36), (4, 58), (2, 86)):
        d.rounded_rectangle(
            [glow_pad - extra, glow_pad - extra,
             width - 1 - glow_pad + extra, height - 1 - glow_pad + extra],
            radius=radius + extra,
            fill=tint + (a,),
        )

    # Bubble fill: dark base blended with the tint at ~15% so each agent's
    # bubble is subtly colored, not just its border. Alpha bumped from 235→250
    # so bright desktops don't bleed through the text.
    base = (13, 20, 30)
    mix = 0.15
    fill_rgb = tuple(int(round(base[i] * (1 - mix) + tint[i] * mix)) for i in range(3))
    d.rounded_rectangle(
        [glow_pad, glow_pad, width - 1 - glow_pad, height - 1 - glow_pad],
        radius=radius,
        fill=fill_rgb + (250,),
        outline=tint + (255,),
        width=border_w,
    )

    cx = glow_pad + pad_x
    cy = glow_pad + pad_y

    # Tag badge: filled pill in the tint color, contrasting text inside.
    tag_x0, tag_y0 = cx, cy
    tag_x1, tag_y1 = cx + tag_w, cy + tag_h
    d.rounded_rectangle(
        [tag_x0, tag_y0, tag_x1, tag_y1],
        radius=tag_h // 2,
        fill=tint + (255,),
    )
    lum = 0.299 * tint[0] + 0.587 * tint[1] + 0.114 * tint[2]
    tag_fg = (10, 15, 25, 255) if lum > 160 else (245, 250, 255, 255)
    bb = f_tag.getbbox(tag)
    tag_vis_h = bb[3] - bb[1]
    tx = tag_x0 + tag_pad_x - bb[0]
    ty = tag_y0 + (tag_h - tag_vis_h) // 2 - bb[1]
    d.text((tx, ty), tag, font=f_tag, fill=tag_fg)

    y = cy + tag_h + gap_tag_what
    for i, line in enumerate(what_lines):
        d.text((cx, y), line, font=f_what, fill=(255, 255, 255, 255))
        y += _h(f_what, line)
        if i < len(what_lines) - 1:
            y += what_line_gap
    if why_lines:
        y += gap_what_why
        for i, line in enumerate(why_lines):
            d.text((cx, y), line, font=f_why, fill=(200, 208, 216, 255))
            y += _h(f_why, line)
            if i < len(why_lines) - 1:
                y += why_line_gap

    return img, width, height


def _premultiplied_bgra(image):
    import numpy as np
    arr = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    out = np.empty_like(arr)
    out[..., 0] = (arr[..., 2].astype(np.uint16) * arr[..., 3] // 255).astype(np.uint8)
    out[..., 1] = (arr[..., 1].astype(np.uint16) * arr[..., 3] // 255).astype(np.uint8)
    out[..., 2] = (arr[..., 0].astype(np.uint16) * arr[..., 3] // 255).astype(np.uint8)
    out[..., 3] = arr[..., 3]
    return out.tobytes()


def _run_bubble(stop_event, refresh_event, ready_event):
    """Pump a layered-window loop until stop_event is set, repainting on refresh."""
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
    SWP_NOACTIVATE = 0x0010
    SWP_NOZORDER = 0x0004

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                    ("SourceConstantAlpha", ctypes.c_byte), ("AlphaFormat", ctypes.c_byte)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    class RGBQUAD(ctypes.Structure):
        _fields_ = [("rgbBlue", ctypes.c_byte), ("rgbGreen", ctypes.c_byte),
                    ("rgbRed", ctypes.c_byte), ("rgbReserved", ctypes.c_byte)]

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
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", HINSTANCE), ("hIcon", HICON),
                    ("hCursor", HCURSOR), ("hbrBackground", HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR)]

    class MSG(ctypes.Structure):
        _fields_ = [("hwnd", HWND), ("message", wintypes.UINT),
                    ("wParam", WPARAM), ("lParam", LPARAM),
                    ("time", wintypes.DWORD), ("pt", POINT)]

    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, wintypes.UINT, WPARAM, LPARAM)

    # ctypes safety: EVERY Win32 call needs argtypes+restype, or 64-bit
    # pointers get truncated and the server crashes (0xc0000005). Same rule
    # as glow_border.py's _run_glow.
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
    user32.DestroyWindow.argtypes = [HWND]
    user32.SetWindowPos.argtypes = [HWND, HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
    user32.DispatchMessageW.restype = LRESULT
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
    gdi32.DeleteDC.argtypes = [HDC]

    def wnd_proc(hwnd, msg, wparam, lparam):
        if msg == WM_DESTROY:
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    wnd_proc_ref = WNDPROC(wnd_proc)
    global _BUBBLE_WNDPROC_REF
    _BUBBLE_WNDPROC_REF = wnd_proc_ref

    class_name = "HermesCoAgentNarratorBubble"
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

    ex_style = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE

    # Create once at a nominal size — _paint() resizes/positions per message.
    hwnd = user32.CreateWindowExW(
        ex_style, class_name, "Hermes CoAgent Narrator", WS_POPUP,
        0, 0, 100, 40, None, None, hinstance, None,
    )
    if not hwnd:
        raise OSError(f"CreateWindowExW failed: {ctypes.get_last_error()}")

    screen_dc = user32.GetDC(None)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = None
    old_bitmap = None

    def _paint():
        nonlocal bitmap, old_bitmap
        with _BUBBLE_LOCK:
            agent = _BUBBLE_STATE["agent"]
            what = _BUBBLE_STATE["text"]
            why = _BUBBLE_STATE["why"]
        img, w, h = _render_bubble(agent, what, why)

        # Rebuild the DIB at the new size (bubble height varies with text).
        if old_bitmap:
            gdi32.SelectObject(mem_dc, old_bitmap)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        bits = ctypes.c_void_p()
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bitmap = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bmi),
                                        DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
        if not bitmap or not bits:
            raise OSError("CreateDIBSection failed")
        old_bitmap = gdi32.SelectObject(mem_dc, bitmap)

        data = _premultiplied_bgra(img)
        ctypes.memmove(bits, data, len(data))

        # Anchor to the PRIMARY monitor's top-center. Centering against the
        # virtual desktop lands the bubble on the seam between monitors on a
        # dual-screen setup.
        mx, my, mw, mh = _primary_monitor_rect()
        x = mx + (mw - w) // 2
        y = my + BUBBLE_TOP_MARGIN
        with _BUBBLE_LOCK:
            _BUBBLE_STATE["x"] = int(x)
            _BUBBLE_STATE["y"] = int(y)
            _BUBBLE_STATE["w"] = int(w)
            _BUBBLE_STATE["h"] = int(h)
        dst = POINT(x, y)
        size = SIZE(w, h)
        src = POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        if not user32.UpdateLayeredWindow(
            hwnd, screen_dc, ctypes.byref(dst), ctypes.byref(size),
            mem_dc, ctypes.byref(src), 0, ctypes.byref(blend), ULW_ALPHA,
        ):
            raise OSError("UpdateLayeredWindow failed")
        # SW_SHOWNOACTIVATE = 4; never steal focus.
        user32.ShowWindow(hwnd, 4)

    try:
        _paint()
        ready_event.set()
        msg = MSG()
        while not stop_event.is_set():
            while user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, PM_REMOVE):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            if refresh_event.wait(timeout=0.05):
                refresh_event.clear()
                try:
                    _paint()
                except OSError:
                    break
            # Auto-hide after idle.
            with _BUBBLE_LOCK:
                age = time.time() - _BUBBLE_STATE.get("last_shown", 0.0)
            if age > AUTO_HIDE_SEC:
                break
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
        with _BUBBLE_LOCK:
            _BUBBLE_STATE["visible"] = False


def _bubble_show(agent, what, why):
    """Start or refresh the bubble. Returns the current bubble state dict."""
    global _BUBBLE_STOP_EVENT, _BUBBLE_REFRESH_EVENT, _BUBBLE_THREAD
    with _BUBBLE_LOCK:
        _BUBBLE_STATE["agent"] = agent or "unknown"
        _BUBBLE_STATE["text"] = str(what or "")[:500]
        _BUBBLE_STATE["why"] = str(why or "")[:500]
        _BUBBLE_STATE["last_shown"] = time.time()
        already = bool(_BUBBLE_THREAD and _BUBBLE_THREAD.is_alive())
        if already:
            _BUBBLE_STATE["visible"] = True
            if _BUBBLE_REFRESH_EVENT:
                _BUBBLE_REFRESH_EVENT.set()
            return dict(_BUBBLE_STATE)
        stop_event = threading.Event()
        refresh_event = threading.Event()
        _BUBBLE_STOP_EVENT = stop_event
        _BUBBLE_REFRESH_EVENT = refresh_event

    if not hasattr(ctypes, "windll"):
        # Non-Windows host: no overlay available, just record logical state.
        with _BUBBLE_LOCK:
            _BUBBLE_STATE["visible"] = False
            return dict(_BUBBLE_STATE)

    ready_event = threading.Event()
    thread = threading.Thread(
        target=_run_bubble, args=(stop_event, refresh_event, ready_event),
        name="narrator-bubble", daemon=True,
    )
    with _BUBBLE_LOCK:
        _BUBBLE_THREAD = thread
        _BUBBLE_STATE["visible"] = True
    thread.start()
    ready_event.wait(timeout=1.0)
    with _BUBBLE_LOCK:
        return dict(_BUBBLE_STATE)


def _bubble_hide():
    global _BUBBLE_STOP_EVENT
    with _BUBBLE_LOCK:
        if _BUBBLE_STOP_EVENT:
            _BUBBLE_STOP_EVENT.set()
        _BUBBLE_STATE["visible"] = False
        return dict(_BUBBLE_STATE)


# -----------------------------------------------------------------------------
# Piece 3 helpers: voice TTS reusing routes_voice._speak_text with a graceful
# silent fallback. Never raises on missing TTS.
# -----------------------------------------------------------------------------
def _speak(text, voice=None):
    """Speak `text` via the existing voice TTS path. Returns:

        {"ok": True, "spoken": bool, "muted"|"silent": True?, "engine"?, ...}

    On missing or broken TTS, returns ok=True with spoken=False (silent
    fallback — the on-screen bubble still carries the message).
    """
    text = str(text or "").strip()
    if not text:
        return {"ok": False, "error": "missing 'text'",
                "code": "MISSING_PARAM", "http": 400}
    with _CONTROL_LOCK:
        if _MUTED:
            return {"ok": True, "spoken": False, "muted": True, "text": text}
    try:
        from routes_voice import _speak_engines_available, _speak_text
    except Exception as exc:
        return {"ok": True, "spoken": False, "silent": True,
                "reason": f"voice module unavailable: {type(exc).__name__}"}
    try:
        if not _speak_engines_available():
            return {"ok": True, "spoken": False, "silent": True,
                    "reason": "no TTS backend configured"}
        # `voice` is accepted for forward-compat; the current engines
        # (pyttsx3 / SAPI PowerShell) don't take a voice selector here.
        result = _speak_text(text)
        if isinstance(result, dict) and result.get("ok"):
            return {"ok": True, "spoken": True,
                    "engine": result.get("engine"), "voice": voice}
        err = (result or {}).get("error") if isinstance(result, dict) else str(result)
        return {"ok": True, "spoken": False, "silent": True,
                "reason": err or "TTS returned not-ok"}
    except Exception as exc:
        return {"ok": True, "spoken": False, "silent": True,
                "reason": f"{type(exc).__name__}: {exc}"}


def _speak_async(text, voice=None):
    """Fire-and-forget wrapper: run _speak on a daemon thread so /narrate/speak
    returns promptly (pyttsx3/SAPI can block for seconds on long lines)."""
    def _runner():
        try:
            _speak(text, voice=voice)
        except Exception:
            pass
    t = threading.Thread(target=_runner, name="narrator-speak", daemon=True)
    t.start()
    return t


# -----------------------------------------------------------------------------
# Routes
# -----------------------------------------------------------------------------

@narrator_bp.route("/narrate", methods=["POST"])
def route_narrate():
    data = _json_body()
    what = data.get("what") if isinstance(data, dict) else None
    if not what:
        return jsonify({"ok": False, "error": "missing 'what'",
                        "code": "MISSING_PARAM", "http": 400}), 400
    why = data.get("why") if isinstance(data, dict) else ""
    agent = _agent_from(data)
    entry = _push(agent, what, why)
    try:
        _bubble_show(agent, entry["what"], entry["why"])
    except Exception:
        pass
    return jsonify({"ok": True, "entry": entry})


@narrator_bp.route("/narrate/history", methods=["GET"])
def route_narrate_history():
    try:
        limit = int(request.args.get("limit", 50))
    except (TypeError, ValueError):
        limit = 50
    limit = max(1, min(limit, _HISTORY_MAX))
    with _LOCK:
        items = list(_HISTORY)[-limit:]
    return jsonify({"ok": True, "count": len(items), "entries": items})


@narrator_bp.route("/narrate/current", methods=["GET"])
def route_narrate_current():
    with _LOCK:
        entry = _HISTORY[-1] if _HISTORY else {}
    return jsonify({"ok": True, "entry": entry})


@narrator_bp.route("/narrate/show", methods=["POST"])
def route_narrate_show():
    data = _json_body()
    what = data.get("what") if isinstance(data, dict) else None
    if not what:
        return jsonify({"ok": False, "error": "missing 'what'",
                        "code": "MISSING_PARAM", "http": 400}), 400
    why = data.get("why") if isinstance(data, dict) else ""
    agent = _agent_from(data)
    try:
        state = _bubble_show(agent, what, why)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc),
                        "code": "BUBBLE_FAILED", "http": 500}), 500
    return jsonify({"ok": True, "bubble": state})


@narrator_bp.route("/narrate/hide", methods=["POST"])
def route_narrate_hide():
    state = _bubble_hide()
    return jsonify({"ok": True, "bubble": state})


@narrator_bp.route("/narrate/bubble", methods=["GET"])
def route_narrate_bubble():
    with _BUBBLE_LOCK:
        return jsonify({"ok": True,
                        "visible": _BUBBLE_STATE["visible"],
                        "text": _BUBBLE_STATE["text"],
                        "agent": _BUBBLE_STATE["agent"],
                        "x": int(_BUBBLE_STATE.get("x", 0)),
                        "y": int(_BUBBLE_STATE.get("y", 0)),
                        "w": int(_BUBBLE_STATE.get("w", 0)),
                        "h": int(_BUBBLE_STATE.get("h", 0))})


# -----------------------------------------------------------------------------
# Piece 3 — Voice TTS
# -----------------------------------------------------------------------------

@narrator_bp.route("/narrate/speak", methods=["POST"])
def route_narrate_speak():
    data = _json_body()
    text = str((data.get("text") if isinstance(data, dict) else "") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "missing 'text'",
                        "code": "MISSING_PARAM", "http": 400}), 400
    voice = data.get("voice") if isinstance(data, dict) else None
    # Run speech off the request thread; engines block for seconds.
    _speak_async(text, voice=voice)
    with _CONTROL_LOCK:
        muted = _MUTED
    return jsonify({"ok": True, "queued": True, "muted": muted,
                    "text": text, "voice": voice})


@narrator_bp.route("/narrate/mute", methods=["POST"])
def route_narrate_mute():
    global _MUTED
    with _CONTROL_LOCK:
        _MUTED = True
    sse_broadcast("narrator_mute", {"muted": True, "ts": time.time()})
    return jsonify({"ok": True, "muted": True})


@narrator_bp.route("/narrate/unmute", methods=["POST"])
def route_narrate_unmute():
    global _MUTED
    with _CONTROL_LOCK:
        _MUTED = False
    sse_broadcast("narrator_mute", {"muted": False, "ts": time.time()})
    return jsonify({"ok": True, "muted": False})


# -----------------------------------------------------------------------------
# Piece 4 — Interrupt / redirect
# -----------------------------------------------------------------------------

@narrator_bp.route("/narrate/interrupt", methods=["POST"])
def route_narrate_interrupt():
    data = _json_body()
    reason = str((data.get("reason") if isinstance(data, dict) else "") or "")[:500]
    ts = time.time()
    with _CONTROL_LOCK:
        _INTERRUPT["pending"] = True
        _INTERRUPT["reason"] = reason
        _INTERRUPT["ts"] = ts
    # Mirror /emergency/stop semantics so compound/mouse/dragdrop pre-checks
    # trip on the same flag the driving agent reads.
    if _STATE_REF is not None:
        try:
            setattr(_STATE_REF, "emergency_stop", True)
        except Exception:
            pass
    sse_broadcast("narrator_interrupt", {"reason": reason, "ts": ts})
    return jsonify({"ok": True, "interrupt_pending": True, "reason": reason,
                    "ts": ts})


@narrator_bp.route("/narrate/redirect", methods=["POST"])
def route_narrate_redirect():
    data = _json_body()
    instruction = str((data.get("instruction") if isinstance(data, dict) else "") or "").strip()
    if not instruction:
        return jsonify({"ok": False, "error": "missing 'instruction'",
                        "code": "MISSING_PARAM", "http": 400}), 400
    instruction = instruction[:2000]
    ts = time.time()
    with _CONTROL_LOCK:
        _REDIRECT["instruction"] = instruction
        _REDIRECT["ts"] = ts
    sse_broadcast("narrator_redirect", {"instruction": instruction, "ts": ts})
    return jsonify({"ok": True, "redirect": instruction, "ts": ts})


@narrator_bp.route("/narrate/state", methods=["GET"])
def route_narrate_state():
    with _LOCK:
        current = dict(_HISTORY[-1]) if _HISTORY else {}
    with _CONTROL_LOCK:
        interrupt_pending = bool(_INTERRUPT["pending"])
        interrupt_reason = _INTERRUPT["reason"]
        interrupt_ts = _INTERRUPT["ts"]
        redirect = _REDIRECT["instruction"] or None
        redirect_ts = _REDIRECT["ts"]
        muted = _MUTED
        reply = _REPLY["text"] or None
        reply_ts = _REPLY["ts"]
    with _BUBBLE_LOCK:
        bubble = {
            "visible": bool(_BUBBLE_STATE["visible"]),
            "agent": _BUBBLE_STATE["agent"],
            "text": _BUBBLE_STATE["text"],
            "x": int(_BUBBLE_STATE.get("x", 0)),
            "y": int(_BUBBLE_STATE.get("y", 0)),
            "w": int(_BUBBLE_STATE.get("w", 0)),
            "h": int(_BUBBLE_STATE.get("h", 0)),
        }
    return jsonify({
        "ok": True,
        "interrupt_pending": interrupt_pending,
        "interrupt_reason": interrupt_reason,
        "interrupt_ts": interrupt_ts,
        "redirect": redirect,
        "redirect_ts": redirect_ts,
        "muted": muted,
        "current": current,
        "reply": reply,
        "reply_ts": reply_ts,
        "bubble": bubble,
    })


# -----------------------------------------------------------------------------
# Piece 5 — Back-and-forth
# -----------------------------------------------------------------------------

@narrator_bp.route("/narrate/reply", methods=["POST"])
def route_narrate_reply():
    data = _json_body()
    text = str((data.get("text") if isinstance(data, dict) else "") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "missing 'text'",
                        "code": "MISSING_PARAM", "http": 400}), 400
    text = text[:2000]
    ts = time.time()
    with _CONTROL_LOCK:
        _REPLY["text"] = text
        _REPLY["ts"] = ts
    sse_broadcast("narrator_reply", {"text": text, "ts": ts})
    return jsonify({"ok": True, "reply": text, "ts": ts})


def register_routes(app, state, require_auth):
    global _STATE_REF
    _STATE_REF = state
    app.register_blueprint(narrator_bp)
    _wrap_registered_blueprint_routes(app, narrator_bp.name, require_auth)
    state.narrator = {"status": "registered"}
