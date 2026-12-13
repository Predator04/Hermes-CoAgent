"""Hardened Win32 ctypes bindings for window-handle (HWND) APIs.

Issue #1632: several routes called user32/kernel32 functions without setting
argtypes/restype. On x64 Windows an untyped Python int is marshalled as c_int
(32-bit), so HWND / LPARAM arguments (pointer-sized) left the upper 32 bits
undefined. HWND values currently survive only because real window handles
happen to be small, but that is undefined behaviour and can silently break
with larger handles.

This module centralises the correct signatures. Every accessor is lazy --
ctypes.windll is only touched on first use -- so importing it on a non-Windows
host (or under WSL) never raises and never touches the Win32 loader.

Correctness notes (verified against Windows CPython 3.12, LLP64 data model):
  HWND             = c_void_p   (8 bytes on x64)
  BOOL             = c_long     (4 bytes)
  DWORD / UINT     = c_ulong / c_uint (4 bytes)
  WPARAM / LPARAM  = c_ulonglong / c_longlong (8 bytes on x64)
  LPWSTR           = c_wchar_p
"""

import ctypes
from ctypes import wintypes

# BOOL CALLBACK EnumWindowsProc(HWND hwnd, LPARAM lParam)
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# Functions that all share the "HWND in, BOOL out" shape.
_BOOL_FNS = ("IsWindowVisible", "IsIconic", "IsZoomed", "IsWindow", "SetForegroundWindow")

_user32 = None
_kernel32 = None


def _configure():
    """Bind user32 + kernel32 and set argtypes/restype once (idempotent)."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int

    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int

    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int

    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL

    for name in _BOOL_FNS:
        fn = getattr(user32, name)
        fn.argtypes = [wintypes.HWND]
        fn.restype = wintypes.BOOL

    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL

    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL

    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.AttachThreadInput.restype = wintypes.BOOL

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND

    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    return user32, kernel32


def user32():
    global _user32, _kernel32
    if _user32 is None:
        _user32, _kernel32 = _configure()
    return _user32


def kernel32():
    global _user32, _kernel32
    if _kernel32 is None:
        _user32, _kernel32 = _configure()
    return _kernel32
