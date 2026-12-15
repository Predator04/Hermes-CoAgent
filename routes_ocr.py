"""OCR, screenshot, crop, and screen-describe routes."""
import base64
import json
import logging
import re
import os
import tempfile
import subprocess
import time
import threading
import hashlib
import urllib.error, urllib.request
from io import BytesIO
from flask import Response, jsonify, request
from shared import _json_body, _log, _missing_field, get_host_ip, SERVER_PORT, TRAY_PORT
from shared_fallbacks import FallbackChain


def _redact(text):
    """Redact secrets from OCR text using the governance redactor (if present)."""
    try:
        from routes_governance import get_governor
        return get_governor().redact(text)
    except Exception:
        return text


# BCP-47 language tag, e.g. "en", "en-US", "es-ES", "zh-Hans-CN".
# Strictly validated because `lang` is interpolated into a PowerShell script in
# the Windows OCR fallback path and must never contain script metacharacters.
_BCP47_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")


def _sanitize_lang(lang):
    """Return `lang` if it is a valid BCP-47 tag, otherwise None."""
    if isinstance(lang, str) and _BCP47_RE.match(lang):
        return lang
    return None

_LOGGER = logging.getLogger(__name__)


def _debug_backend_failure(backend, exc):
    _LOGGER.debug("%s failed: %s: %s", backend, type(exc).__name__, exc, exc_info=True)

# MSS for fast screenshots (DXGI)
_MSS_AVAILABLE = False
_MSS_LOCK = threading.Lock()
try:
    import mss
    _MSS_AVAILABLE = True
except ImportError:
    pass

# DXCam — fully lazy import (crashes from Session 0)
_DXCAM_MODULE = None
HAS_DXCAM = False

_DXCAM_LOCK = threading.Lock()
_DXCAM_CAMERAS = {}

# Screenshot cache
SCREENSHOT_CACHE_TTL = 2.0
_last_screenshot_time = 0.0
_last_screenshot_raw = b""
_last_screenshot_hash = None
_screenshot_lock = threading.Lock()
_LAST_CAPTURE_METHOD = {}
# v7.3: Pixel hash — skip capture if screen unchanged
_PIXEL_HASH_CACHE = {}
_PIXEL_HASH_LOCK = threading.Lock()
_SCREENSHOT_CACHE = {}

# Relay circuit breaker — skip relay for 30s after a URLError/timeout to avoid
# paying the full socket timeout on every request when the tray app is not running.
_RELAY_LAST_FAILURE = 0.0
_RELAY_COOLDOWN = 30.0
_RELAY_LOCK = threading.Lock()

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

def _coerce_monitor_index(monitor_index=0):
    try:
        return max(0, int(monitor_index))
    except (TypeError, ValueError):
        return 0

def get_monitor_list():
    """Return monitor metadata, using MSS when available."""
    if _MSS_AVAILABLE:
        try:
            with _MSS_LOCK:
                with mss.mss() as sct:
                    monitors = []
                    for idx, mon in enumerate(sct.monitors):
                        monitors.append({
                            "id": idx,
                            "name": "All monitors" if idx == 0 else f"Monitor {idx}",
                            "width": int(mon.get("width", 0)),
                            "height": int(mon.get("height", 0)),
                            "left": int(mon.get("left", 0)),
                            "top": int(mon.get("top", 0)),
                            "is_primary": idx == 1,
                        })
                    if monitors:
                        return monitors
        except Exception as e:
            _debug_backend_failure("MSS monitor enumeration", e)
            _log(f"MSS monitor enumeration failed: {type(e).__name__}: {e}")
    try:
        import pyautogui
        w, h = pyautogui.size()
        return [{"id": 0, "name": "Primary monitor", "width": int(w), "height": int(h),
                 "left": 0, "top": 0, "is_primary": True}]
    except (ImportError, OSError, RuntimeError) as e:
        _debug_backend_failure("pyautogui monitor fallback", e)
        return [{"id": 0, "name": "Primary monitor", "width": 1920, "height": 1080,
                 "left": 0, "top": 0, "is_primary": True}]

def _monitor_bounds(monitor_index=0):
    monitor_index = _coerce_monitor_index(monitor_index)
    monitors = get_monitor_list()
    for mon in monitors:
        if mon.get("id") == monitor_index:
            return mon
    return monitors[0] if monitors else {"id": 0, "name": "Primary monitor", "width": 1920,
                                         "height": 1080, "left": 0, "top": 0,
                                         "is_primary": True}

def _request_monitor(default=0):
    return _coerce_monitor_index(request.args.get("monitor", default))

def _grab_screen_mss(force=False, monitor_index=0):
    """Capture a monitor via MSS and return PNG bytes."""
    global _last_screenshot_time, _PIXEL_HASH_CACHE
    if not _MSS_AVAILABLE or not HAS_PIL:
        return b""
    monitor_index = _coerce_monitor_index(monitor_index)
    try:
        with _MSS_LOCK:
            with mss.mss() as sct:
                if monitor_index >= len(sct.monitors):
                    monitor_index = 0
                mon = sct.monitors[monitor_index]
                sct_img = sct.grab(mon)
                raw = sct_img.rgb
                size = sct_img.size

        # v7.3: Quick pixel hash to detect screen changes before PNG encode.
        step = 100
        sample = bytearray()
        for i in range(0, len(raw) // 3, step):
            base = 3 * i
            sample.extend(raw[base:base + 3])
        hash_val = hashlib.blake2b(bytes(sample), digest_size=8).digest()
        with _PIXEL_HASH_LOCK:
            cached = _SCREENSHOT_CACHE.get(monitor_index, {})
            cached_raw = cached.get("raw", b"")
            if not force and hash_val == _PIXEL_HASH_CACHE.get(monitor_index) and cached_raw:
                _last_screenshot_time = time.time()
                return cached_raw
            _PIXEL_HASH_CACHE[monitor_index] = hash_val

        pil_img = Image.frombytes("RGB", size, raw)
        buf = BytesIO()
        pil_img.save(buf, format="PNG")
        png_bytes = buf.getvalue()
        # Cache the encoded PNG so next identical-frame request skips encode
        with _PIXEL_HASH_LOCK:
            _SCREENSHOT_CACHE[monitor_index] = {"raw": png_bytes, "time": time.time()}
        return png_bytes
    except Exception as e:
        _debug_backend_failure("MSS capture", e)
        _log(f"MSS capture failed: {type(e).__name__}: {e}")
        return b""

def _screenshot_dxcam(force=False, monitor_index=0):
    """Capture via DXCam and return JPEG bytes, or None on failure.
    Handles monitor_index=0 (all monitors/virtual screen) by falling through
    to MSS/PIL which handle virtual screen capture correctly."""
    global HAS_DXCAM, _DXCAM_MODULE
    with _DXCAM_LOCK:
        if not HAS_DXCAM and _DXCAM_MODULE is None:
            try:
                import dxcam as m
                _DXCAM_MODULE = m
                HAS_DXCAM = True
            except Exception as e:
                _debug_backend_failure("DXCam import", e)
                _DXCAM_MODULE = "__failed__"
            dxcam_module = _DXCAM_MODULE
    if _DXCAM_MODULE in (None, "__failed__") or not HAS_PIL:
        return None
    monitor_index = _coerce_monitor_index(monitor_index)
    # monitor_index=0 means "all monitors" (virtual screen) — DXCAM can only capture
    # individual monitors, not the virtual screen. Fall through so MSS/PIL can handle it.
    if monitor_index == 0:
        return None
    output_idx = max(0, monitor_index - 1)
    try:
        with _DXCAM_LOCK:
            camera = _DXCAM_CAMERAS.get(output_idx)
            if camera is None:
                camera = _DXCAM_MODULE.create(output_idx=output_idx, output_color="RGB")
                _DXCAM_CAMERAS[output_idx] = camera
        if camera is None:
            return None
        # grab() outside the lock so a stalled DXGI frame doesn't block other monitors.
        frame = camera.grab()
        if frame is None:
            return None
        img = Image.fromarray(frame)
        buf = BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        return buf.getvalue()
    except Exception as e:
        _debug_backend_failure("DXCam capture", e)
        _log(f"DXCam capture failed: {type(e).__name__}: {e}")
        # Evict stale camera so next call creates a fresh one and releases the DXGI handle.
        with _DXCAM_LOCK:
            stale = _DXCAM_CAMERAS.pop(output_idx, None)
        if stale is not None:
            try:
                stale.release()
            except Exception:
                pass
        return None

def _screenshot_mss(force=False, monitor_index=0):
    data = _grab_screen_mss(force=force, monitor_index=monitor_index)
    return data or None

def _screenshot_pil(force=False, monitor_index=0):
    if not HAS_PIL:
        return None
    try:
        from PIL import ImageGrab
        monitor_index = _coerce_monitor_index(monitor_index)
        if monitor_index:
            bounds = _monitor_bounds(monitor_index)
            left = bounds.get("left", 0)
            top = bounds.get("top", 0)
            bbox = (left, top, left + bounds.get("width", 0), top + bounds.get("height", 0))
            pil_img = ImageGrab.grab(bbox=bbox)
        else:
            try:
                pil_img = ImageGrab.grab(all_screens=True)
            except TypeError:
                pil_img = ImageGrab.grab()
        buf = BytesIO()
        pil_img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception as e:
        _debug_backend_failure("PIL capture", e)
        _log(f"PIL capture failed: {type(e).__name__}: {e}")
        return None

def _screenshot_win32(force=False, monitor_index=0):
    if not HAS_PIL:
        return None
    hwnd = hwnd_dc = src_dc = mem_dc = bitmap = None
    try:
        import win32con
        import win32gui
        import win32ui

        bounds = _monitor_bounds(monitor_index)
        left = int(bounds.get("left", 0))
        top = int(bounds.get("top", 0))
        width = int(bounds.get("width", 0)) or 1920
        height = int(bounds.get("height", 0)) or 1080
        hwnd = win32gui.GetDesktopWindow()
        hwnd_dc = win32gui.GetWindowDC(hwnd)
        src_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        mem_dc = src_dc.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(src_dc, width, height)
        mem_dc.SelectObject(bitmap)
        mem_dc.BitBlt((0, 0), (width, height), src_dc, (left, top), win32con.SRCCOPY)
        bmp_info = bitmap.GetInfo()
        bmp_bits = bitmap.GetBitmapBits(True)
        img = Image.frombuffer(
            "RGB",
            (bmp_info["bmWidth"], bmp_info["bmHeight"]),
            bmp_bits,
            "raw",
            "BGRX",
            0,
            1,
        )
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception as e:
        _debug_backend_failure("Win32 capture", e)
        _log(f"Win32 capture failed: {type(e).__name__}: {e}")
        return None
    finally:
        try:
            if bitmap is not None:
                win32gui.DeleteObject(bitmap.GetHandle())
        except Exception as e:
            _debug_backend_failure("Win32 bitmap cleanup", e)
        try:
            if mem_dc is not None:
                mem_dc.DeleteDC()
        except Exception as e:
            _debug_backend_failure("Win32 memory DC cleanup", e)
        try:
            if src_dc is not None:
                src_dc.DeleteDC()
        except Exception as e:
            _debug_backend_failure("Win32 source DC cleanup", e)
        try:
            if hwnd and hwnd_dc:
                win32gui.ReleaseDC(hwnd, hwnd_dc)
        except Exception as e:
            _debug_backend_failure("Win32 window DC cleanup", e)

def _screenshot_relay(force=False, monitor_index=0):
    global _RELAY_LAST_FAILURE
    with _RELAY_LOCK:
        if not force and time.time() - _RELAY_LAST_FAILURE < _RELAY_COOLDOWN:
            return None
    data, _latency_ms, relay_error = _fetch_tray_relay_screen(timeout=2.0)
    if data:
        with _RELAY_LOCK:
            _RELAY_LAST_FAILURE = 0.0
        return data
    if relay_error:
        with _RELAY_LOCK:
            _RELAY_LAST_FAILURE = time.time()
        _debug_backend_failure("PowerShell relay capture", RuntimeError(relay_error))
        _log(f"PowerShell relay capture failed: {relay_error}")
    return None

def _ensure_png_bytes(data):
    if not data:
        return b""
    if data.startswith(b"\x89PNG"):
        return data
    if not HAS_PIL:
        # Without PIL we can't coerce non-PNG bytes to PNG; return empty so
        # callers don't label JPEG/BMP data as "png".
        return b""
    try:
        img = Image.open(BytesIO(data))
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception as e:
        _debug_backend_failure("PNG coercion", e)
        return b""

def _capture_raw(force=False, monitor_index=0):
    """Capture full screen as PNG bytes through the configured fallback chain.
    Chain: DXCam → MSS → Win32(GetWindowDC) → relay.
    PIL ImageGrab (all_screens) is only tried when HERMES_COAGENT_ALLOW_FLASH_CAPTURE=1."""
    global _last_screenshot_time, _last_screenshot_raw, _PIXEL_HASH_CACHE
    monitor_index = _coerce_monitor_index(monitor_index)
    now = time.time()
    cached = _SCREENSHOT_CACHE.get(monitor_index, {})
    if not force and cached.get("raw") and (now - cached.get("time", 0)) < SCREENSHOT_CACHE_TTL:
        return cached["raw"]
    with _screenshot_lock:
        cached = _SCREENSHOT_CACHE.get(monitor_index, {})
        if not force and cached.get("raw") and (now - cached.get("time", 0)) < SCREENSHOT_CACHE_TTL:
            return cached["raw"]
        screenshot_chain = FallbackChain("screenshot")
        screenshot_chain.add_method("dxcam", _screenshot_dxcam, force, monitor_index)
        screenshot_chain.add_method("mss", _screenshot_mss, force, monitor_index)
        # Win32 GetWindowDC path — different DC acquisition than MSS's GetDC(NULL),
        # may succeed when DXGI and the standard GDI screen DC both fail.
        screenshot_chain.add_method("win32", _screenshot_win32, force, monitor_index)
        # PIL ImageGrab with all_screens=True can cause window repaints on some apps
        # — only use if explicitly enabled.
        if os.environ.get("HERMES_COAGENT_ALLOW_FLASH_CAPTURE", "").lower() in ("1", "true", "yes"):
            screenshot_chain.add_method("pil", _screenshot_pil, force, monitor_index)
        # PowerShell relay is the last resort fallback
        screenshot_chain.add_method("powershell_relay", _screenshot_relay, force, monitor_index)
        try:
            img_bytes = _ensure_png_bytes(screenshot_chain.execute())
            _LAST_CAPTURE_METHOD[monitor_index] = screenshot_chain.last_success
        except Exception as e:
            _debug_backend_failure("screenshot fallback chain", e)
            _log(f"Screenshot fallback chain failed: {type(e).__name__}: {e}")
            img_bytes = b""
        if img_bytes:
            _last_screenshot_time = now
            _last_screenshot_raw = img_bytes
            _SCREENSHOT_CACHE[monitor_index] = {
                "time": now,
                "raw": img_bytes,
                "method": _LAST_CAPTURE_METHOD.get(monitor_index),
            }
        return img_bytes

def _capture_jpeg(force=False, quality=85, monitor_index=0):
    """Capture full screen as JPEG bytes."""
    data = _capture_raw(force=force, monitor_index=monitor_index)
    if not data or not HAS_PIL:
        return b""
    try:
        img = Image.open(BytesIO(data))
        buf = BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=quality)
        return buf.getvalue()
    except Exception as e:
        _debug_backend_failure("JPEG capture", e)
        _log(f"JPEG capture failed: {type(e).__name__}: {e}")
        return b""

def _fetch_tray_relay_screen(timeout=2.0):
    """Return (jpeg_bytes, latency_ms, error) from the Session 1 tray relay."""
    start = time.perf_counter()
    errors = []
    for path in ("/screen", "/screen?format=jpeg"):
        remaining = max(0.1, timeout - (time.perf_counter() - start))
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{TRAY_PORT}{path}",
                headers=_tray_relay_headers(),
            )
            with urllib.request.urlopen(req, timeout=remaining) as resp:
                data = resp.read()
                latency_ms = round((time.perf_counter() - start) * 1000, 1)
                status = getattr(resp, "status", 200)
                content_type = resp.headers.get("Content-Type", "")
                if status == 200 and data and ("jpeg" in content_type.lower() or data.startswith(b"\xff\xd8")):
                    return data, latency_ms, None
                errors.append(f"{path}: status={status} content_type={content_type}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            errors.append(f"{path}: {type(e).__name__}: {e}")
    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    return b"", latency_ms, "; ".join(errors) or "relay unavailable"


def _tray_relay_headers():
    headers = {"Accept": "image/jpeg"}
    token = ""
    try:
        import auth as _auth_mod
        if getattr(_auth_mod, "AUTH_ENABLED", False):
            token = getattr(_auth_mod, "AUTH_TOKEN", "") or ""
    except (ImportError, AttributeError) as e:
        _debug_backend_failure("auth token lookup", e)
        token = ""
    token = token or os.environ.get("COAGENT_TOKEN", "") or os.environ.get("HERMES_COAGENT_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers

def _probe_tray_relay(timeout=2.0):
    """Check tray relay health without fetching a full screenshot."""
    start = time.perf_counter()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{TRAY_PORT}/health",
            headers=_tray_relay_headers(),
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(4096)
            latency_ms = round((time.perf_counter() - start) * 1000, 1)
            payload = json.loads(body.decode("utf-8", errors="replace") or "{}")
            ok = getattr(resp, "status", 200) == 200 and payload.get("status") == "ok"
            return {"available": ok, "latency_ms": latency_ms, "status": payload.get("status"), "error": None}
    except Exception as e:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return {"available": False, "latency_ms": latency_ms, "status": None,
                "error": f"{type(e).__name__}: {e}"}

def _grab_screen_bytes(force=False):
    """Alias for _capture_raw."""
    return _capture_raw(force)

def _screen_img(force=False):
    """Return PIL Image from screenshot."""
    data = _capture_raw(force)
    if data and HAS_PIL:
        return Image.open(BytesIO(data))
    return None

def _check_winrt_version():
    """Return the installed winrt-runtime version for OCR diagnostics."""
    try:
        from importlib import metadata
    except ImportError as e:
        _debug_backend_failure("winrt metadata import", e)
        return None
    try:
        return metadata.version("winrt-runtime")
    except metadata.PackageNotFoundError as e:
        _debug_backend_failure("winrt metadata lookup", e)
        return None

def _windows_ocr(pil_image, lang=None):
    """Use Windows.Media.Ocr to recognize text. WinRT direct path.

    `lang` is an optional BCP-47 tag (e.g. "es-ES", "zh-CN"); when provided it
    is preferred over the user profile languages so non-English UI text can be
    read. Falls back through: requested lang -> user profile languages -> en-US.
    """
    lang = _sanitize_lang(lang)
    try:
        buf = BytesIO()
        pil_image.save(buf, format="PNG")
        buf.seek(0)
        import winrt.windows.graphics.imaging as imaging
        import winrt.windows.media.ocr as ocr
        import winrt.windows.storage.streams as streams
        ras = streams.InMemoryRandomAccessStream()
        ras.write_async(buf.read()).get()
        ras.seek(0)
        decoder = imaging.BitmapDecoder.create_async(ras).get()
        bitmap = decoder.get_software_bitmap_async().get()
        ocr_engine = None
        if lang:
            try:
                import winrt.windows.globalization as globalization
                ocr_engine = ocr.OcrEngine.try_create_from_language(globalization.Language(lang))
            except Exception:
                ocr_engine = None
        if ocr_engine is None:
            ocr_engine = ocr.OcrEngine.try_create_from_user_profile_languages()
        if ocr_engine is None:
            import winrt.windows.globalization as globalization
            lang_obj = globalization.Language("en-US")
            ocr_engine = ocr.OcrEngine.try_create_from_language(lang_obj)
        if ocr_engine is None:
            return {"success": False, "error": "No OCR engine"}
        result = ocr_engine.recognize_async(bitmap).get()
        words = []
        lines = []
        for line in result.lines:
            line_words = []
            for word in line.words:
                bbox = word.bounding_rect
                words.append({"text": word.text, "confidence": 100,
                              "bbox": [int(bbox.x), int(bbox.y), int(bbox.width), int(bbox.height)]})
                line_words.append(word.text)
            lines.append(getattr(line, "text", "") or " ".join(line_words))
        return {"success": True, "words": words, "text": "\n".join(lines),
                "line_count": len(result.lines), "word_count": len(words)}
    except (ImportError, AttributeError, TypeError) as e:
        _log(f"WinRT OCR direct path unavailable; falling back to PowerShell: {type(e).__name__}: {e}")
        try:
            return _windows_ocr_powershell(pil_image, lang=lang)
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            _debug_backend_failure("Windows OCR PowerShell fallback", e)
            return {"success": False, "error": "Windows OCR unavailable", "winrt_runtime": _check_winrt_version()}
    except Exception as e:
        return {"success": False, "error": str(e)}

def _windows_ocr_powershell(pil_image, lang=None):
    """Fallback: Windows OCR via PowerShell (temp file approach)."""
    lang = _sanitize_lang(lang)
    tmp_img_path = None
    tmp_ps1_path = None
    try:
        tmp_img = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp_img_path = tmp_img.name
        pil_image.save(tmp_img, format="PNG")
        tmp_img.close()
        tmp_ps1 = tempfile.NamedTemporaryFile(suffix=".ps1", mode="w", delete=False)
        tmp_ps1_path = tmp_ps1.name
        if lang:
            engine_ps = f"""$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new("{lang}"))
if (-not $engine) {{
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}}
if (-not $engine) {{
    $lang = [Windows.Globalization.Language]::new("en-US")
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}}
"""
        else:
            engine_ps = """$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) {{
    $lang = [Windows.Globalization.Language]::new("en-US")
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}}
"""
        tmp_ps1.write(f"""$imgPath = "{tmp_img_path}"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$bytes = [System.IO.File]::ReadAllBytes($imgPath)
$stream = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
$stream.WriteAsync($bytes) | Out-Null
$stream.Seek(0)
$decoder = [Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream).GetAwaiter().GetResult()
$bitmap = $decoder.GetSoftwareBitmapAsync().GetAwaiter().GetResult()
{engine_ps}$result = $engine.RecognizeAsync($bitmap).GetAwaiter().GetResult()
$output = @{{lines=@()}}
foreach ($line in $result.Lines) {{
    $words = @()
    foreach ($w in $line.Words) {{
        $words += @{{text=$w.Text; x=$w.BoundingRect.X; y=$w.BoundingRect.Y; w=$w.BoundingRect.Width; h=$w.BoundingRect.Height}}
    }}
    $output.lines += @{{text=$line.Text; words=$words}}
}}
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($output | ConvertTo-Json -Depth 10)))
Remove-Item "$imgPath" -Force -ErrorAction SilentlyContinue
""")
        tmp_ps1.close()
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", tmp_ps1_path],
                           capture_output=True, text=True, timeout=30,
                           creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0)
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(base64.b64decode(r.stdout.strip()).decode())
            words = []
            lines = []
            for line in data.get("lines", []):
                for w in line.get("words", []):
                    words.append({"text": w["text"], "confidence": 100,
                                  "bbox": [w["x"], w["y"], w["w"], w["h"]]})
                lines.append(line.get("text") or " ".join(w["text"] for w in line.get("words", [])))
            return {"success": True, "words": words, "text": "\n".join(lines),
                    "line_count": len(data.get("lines", [])), "word_count": len(words)}
        return {"success": False, "error": r.stderr[:200] if r.stderr else "unknown"}
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "PowerShell timeout"}
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        for path in (tmp_ps1_path, tmp_img_path):
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass

def ocr_find_text(text, pil_img=None, fresh=False, lang=None):
    """Find text on screen, return matches with positions.

    `lang` is an optional Tesseract language string (e.g. "eng", "spa",
    "chi_sim", or "eng+spa") passed straight to pytesseract for non-English UI.
    """
    if pil_img is None:
        pil_img = _screen_img(force=fresh)
    if pil_img is None:
        return []
    try:
        import pytesseract
        ocr_kwargs = {"output_type": pytesseract.Output.DICT}
        if lang:
            ocr_kwargs["lang"] = lang
        ocr_data = pytesseract.image_to_data(pil_img, **ocr_kwargs)
        matches = []
        needle = text.lower()
        for i in range(len(ocr_data["text"])):
            if needle in ocr_data["text"][i].lower():
                x, y, w, h = (ocr_data["left"][i], ocr_data["top"][i],
                              ocr_data["width"][i], ocr_data["height"][i])
                if w > 5 and h > 5:
                    matches.append({"text": ocr_data["text"][i], "confidence": ocr_data["conf"][i],
                                    "center": {"x": x + w // 2, "y": y + h // 2},
                                    "bounds": {"x": x, "y": y, "width": w, "height": h}})
        return matches
    except ImportError:
        return [{"error": "pytesseract not installed"}]
    except Exception as e:
        return [{"error": str(e)}]


def _uia_nodes_with_rects():
    """Collect (rect, node) for every UIA element with a valid bounding rect."""
    try:
        from routes_uia import _get_uia_engine, _walk_uia_nodes, _rect_payload
        ue = _get_uia_engine()
        snap = ue.uia_snapshot(timeout=5)
        if not snap.get("success"):
            return []
        out = []
        for node in _walk_uia_nodes(snap.get("tree", {})):
            rect = _rect_payload(node.get("rect"))
            if rect:
                out.append((rect, node))
        return out
    except Exception:
        return []


def _uia_element_at_point(x, y, nodes):
    """Smallest-area UIA element whose rect contains (x, y), else None."""
    best = None
    best_area = None
    for rect, node in nodes:
        if rect["x"] <= x <= rect["x"] + rect["width"] and rect["y"] <= y <= rect["y"] + rect["height"]:
            area = rect["width"] * rect["height"]
            if best_area is None or area < best_area:
                best_area = area
                best = {
                    "name": node.get("name", "") or "",
                    "control_type": node.get("control_type", "") or "",
                    "automation_id": node.get("automation_id", "") or "",
                    "class_name": node.get("class_name", "") or "",
                    "bounds": rect,
                }
    return best


def _lines_from_y_overlap(words):
    """Group OCR words into lines by vertical overlap (ignores tesseract line_num,
    which is coarse on busy multi-window desktops)."""
    ordered = sorted(words, key=lambda w: (w["bounds"]["y"], w["bounds"]["x"]))
    groups = []  # {y1, y2, words}
    for w in ordered:
        b = w["bounds"]
        y1, y2 = b["y"], b["y"] + b["height"]
        placed = False
        for g in groups:
            overlap = min(g["y2"], y2) - max(g["y1"], y1)
            if overlap > 0:
                g["words"].append(w)
                g["y1"] = min(g["y1"], y1)
                g["y2"] = max(g["y2"], y2)
                placed = True
                break
        if not placed:
            groups.append({"y1": y1, "y2": y2, "words": [w]})
    lines_out = []
    groups.sort(key=lambda g: (g["y1"], min(w["bounds"]["x"] for w in g["words"])))
    for idx, g in enumerate(groups):
        ws = sorted(g["words"], key=lambda w: w["bounds"]["x"])
        x1 = min(w["bounds"]["x"] for w in ws)
        y1 = min(w["bounds"]["y"] for w in ws)
        x2 = max(w["bounds"]["x"] + w["bounds"]["width"] for w in ws)
        y2 = max(w["bounds"]["y"] + w["bounds"]["height"] for w in ws)
        lines_out.append({
            "line": idx,
            "text": " ".join(w["text"] for w in ws),
            "word_count": len(ws),
            "bounds": {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1},
            "center": {"x": (x1 + x2) // 2, "y": (y1 + y2) // 2},
        })
    return lines_out


def ocr_read_text(pil_img=None, fresh=False, lang=None, tie_to_uia=False, line_mode="tesseract", region=None):
    """Structured full-screen OCR: every word with its bounding box, plus
    line-level aggregation (words grouped by tesseract line_num, or by vertical
    y-overlap when line_mode="y_overlap").

    Returns {"words": [{text, confidence, center, bounds, line, block}],
             "lines": [{line, text, word_count, bounds, center}],
             "text": "<space-joined words>"}
    or adds an "error" key on failure. When tie_to_uia=True, each word also
    carries a "uia" field = the smallest UIA element whose rect contains the
    word center (name/control_type/automation_id/class_name/bounds), or null.
    region={x,y,width,height} crops the capture first and offsets all returned
    coordinates back to full-screen space (so tie_to_uia stays correct).
    """
    if pil_img is None:
        pil_img = _screen_img(force=fresh)
    if pil_img is None:
        return {"words": [], "lines": [], "text": ""}
    ox, oy = 0, 0
    if region:
        try:
            rx = int(region.get("x", 0)); ry = int(region.get("y", 0))
            rw = int(region.get("width", 0)); rh = int(region.get("height", 0))
            if rw > 0 and rh > 0:
                pil_img = pil_img.crop((rx, ry, rx + rw, ry + rh))
                ox, oy = rx, ry
        except (TypeError, ValueError):
            return {"words": [], "lines": [], "text": "", "error": "invalid region"}
    try:
        import pytesseract
        ocr_kwargs = {"output_type": pytesseract.Output.DICT}
        if lang:
            ocr_kwargs["lang"] = lang
        data = pytesseract.image_to_data(pil_img, **ocr_kwargs)
    except ImportError:
        return {"words": [], "lines": [], "text": "", "error": "pytesseract not installed"}
    except Exception as e:
        return {"words": [], "lines": [], "text": "", "error": str(e)}

    uia_nodes = _uia_nodes_with_rects() if tie_to_uia else None
    words = []
    line_map = {}
    text_parts = []
    n = len(data.get("text", []))
    line_nums = data.get("line_num") or [0] * n
    block_nums = data.get("block_num") or [0] * n
    for i in range(n):
        txt = (data["text"][i] or "").strip()
        if not txt:
            continue
        x, y = data["left"][i], data["top"][i]
        w, h = data["width"][i], data["height"][i]
        if w <= 5 or h <= 5:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        line_no = int(line_nums[i]) if line_nums[i] is not None else 0
        block_no = int(block_nums[i]) if block_nums[i] is not None else 0
        word = {
            "text": txt,
            "confidence": conf,
            "center": {"x": x + w // 2 + ox, "y": y + h // 2 + oy},
            "bounds": {"x": x + ox, "y": y + oy, "width": w, "height": h},
            "line": line_no,
            "block": block_no,
        }
        if uia_nodes:
            word["uia"] = _uia_element_at_point(word["center"]["x"], word["center"]["y"], uia_nodes)
        words.append(word)
        ln = line_map.get(line_no)
        if ln is None:
            ln = {"line": line_no, "words": [], "x1": x, "y1": y, "x2": x + w, "y2": y + h}
            line_map[line_no] = ln
        ln["words"].append(txt)
        ln["x1"] = min(ln["x1"], x)
        ln["y1"] = min(ln["y1"], y)
        ln["x2"] = max(ln["x2"], x + w)
        ln["y2"] = max(ln["y2"], y + h)
        text_parts.append(txt)

    if line_mode == "y_overlap":
        lines_out = _lines_from_y_overlap(words)
    else:
        lines_out = []
        for line_no in sorted(line_map, key=lambda l: (line_map[l]["y1"], line_map[l]["x1"])):
            ln = line_map[line_no]
            lines_out.append({
                "line": ln["line"],
                "text": " ".join(ln["words"]),
                "word_count": len(ln["words"]),
                "bounds": {"x": ln["x1"], "y": ln["y1"],
                           "width": ln["x2"] - ln["x1"], "height": ln["y2"] - ln["y1"]},
                "center": {"x": (ln["x1"] + ln["x2"]) // 2, "y": (ln["y1"] + ln["y2"]) // 2},
            })
    return {"words": words, "lines": lines_out, "text": " ".join(text_parts)}


def _fullpage_auth_headers():
    headers = {"Content-Type": "application/json"}
    try:
        import auth as _auth
        if getattr(_auth, "AUTH_ENABLED", False) and getattr(_auth, "AUTH_TOKEN", None):
            headers["Authorization"] = f"Bearer {_auth.AUTH_TOKEN}"
    except Exception:
        pass
    token = os.environ.get("COAGENT_TOKEN") or os.environ.get("HERMES_COAGENT_TOKEN")
    if token and "Authorization" not in headers:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _fullpage_scroll(clicks, timeout=5.0):
    """Trigger a mouse scroll via the local server. Returns True on 2xx."""
    url = f"http://127.0.0.1:{SERVER_PORT}/mouse/scroll"
    body = json.dumps({"clicks": int(clicks)}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=_fullpage_auth_headers(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            resp.read(256)
            return 200 <= status < 300
    except Exception as e:
        _log(f"fullpage scroll failed: {type(e).__name__}: {e}")
        return False


def _fullpage_frame_signature(pil_img, size=64):
    """Downscale to grayscale NxN and return raw bytes for cheap diffing."""
    if pil_img is None or not HAS_PIL:
        return b""
    try:
        small = pil_img.convert("L").resize((size, size))
        return small.tobytes()
    except Exception as e:
        _log(f"fullpage signature failed: {type(e).__name__}: {e}")
        return b""


def _fullpage_signatures_similar(sig_a, sig_b, threshold=3.0):
    """Mean absolute difference between two equal-length byte signatures."""
    if not sig_a or not sig_b or len(sig_a) != len(sig_b):
        return False
    total = 0
    for a, b in zip(sig_a, sig_b):
        total += abs(a - b)
    mean_diff = total / float(len(sig_a))
    return mean_diff < threshold


def _fullpage_stitch(frames, overlap=120):
    """Stitch a list of PIL images vertically, trimming overlap between frames.
    Returns (stitched_image, width, height) or (None, 0, 0) on failure."""
    if not HAS_PIL or not frames:
        return None, 0, 0
    try:
        widths = [im.width for im in frames]
        heights = [im.height for im in frames]
        width = min(widths)
        trim = max(0, int(overlap))
        total_height = heights[0]
        for h in heights[1:]:
            total_height += max(1, h - trim)
        stitched = Image.new("RGB", (width, total_height), (0, 0, 0))
        y_offset = 0
        for idx, im in enumerate(frames):
            src = im.convert("RGB")
            if src.width != width:
                src = src.crop((0, 0, width, src.height))
            if idx == 0:
                stitched.paste(src, (0, y_offset))
                y_offset += src.height
            else:
                cropped = src.crop((0, trim, width, src.height)) if trim > 0 else src
                stitched.paste(cropped, (0, y_offset))
                y_offset += cropped.height
        return stitched, width, y_offset
    except Exception as e:
        _log(f"fullpage stitch failed: {type(e).__name__}: {e}")
        return None, 0, 0


def _fullpage_ocr_text(pil_img):
    """Return best-effort OCR text for a PIL image, or empty string on failure."""
    if pil_img is None:
        return ""
    try:
        res = _windows_ocr(pil_img)
        if isinstance(res, dict) and res.get("success"):
            return (res.get("text") or "").strip()
    except Exception as e:
        _log(f"fullpage windows OCR failed: {type(e).__name__}: {e}")
    try:
        import pytesseract
        return (pytesseract.image_to_string(pil_img) or "").strip()
    except Exception as e:
        _log(f"fullpage tesseract fallback failed: {type(e).__name__}: {e}")
        return ""


def _parse_region(value):
    """Parse a `region` query value into (x, y, width, height) or None.

    Accepts either a comma-separated string ("x,y,width,height") or an
    already-split sequence of four values. Raises ValueError on malformed input
    so callers can return a clean 400.
    """
    if value is None or value == "":
        return None
    parts = list(value) if isinstance(value, (list, tuple)) else str(value).split(",")
    if len(parts) != 4:
        raise ValueError("region must be x,y,width,height")
    try:
        x, y, w, h = [int(str(p).strip()) for p in parts]
    except (ValueError, TypeError):
        raise ValueError("region values must be integers")
    if w <= 0 or h <= 0:
        raise ValueError("region width/height must be positive")
    return x, y, w, h


def _png_dimensions(data):
    """Return (width, height) from PNG bytes, or (None, None)."""
    try:
        if isinstance(data, (bytes, bytearray)) and data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
            import struct
            return struct.unpack(">II", bytes(data[16:24]))
    except Exception:
        pass
    return None, None


def _image_etag(data):
    """Return a short HTTP ETag (quoted sha256 prefix) for image bytes."""
    try:
        return '"' + hashlib.sha256(bytes(data)).hexdigest()[:16] + '"'
    except Exception:
        return None


def _not_modified(etag):
    """Return a 304 empty response when If-None-Match matches `etag`."""
    if etag and request.headers.get("If-None-Match") == etag:
        return Response(status=304)
    return None


def _screen_payload(force=False, monitor_index=0, width=None, quality=None, region=None):
    """Capture the screen and return a base64 payload dict.

    Reuses `_capture_raw` (the same DXCam→MSS→Win32→relay fallback chain as
    `/screen`) so there is no parallel capture path. Optional transforms:
      - `region` (x, y, width, height) crops before scaling/encoding
      - `width` downscales preserving aspect ratio (never upscales)
      - `quality` (1-100) re-encodes as JPEG; omitted → PNG
    Returns {"ok": True, "data", "format", "width", "height", ...} or
    {"ok": False, "error"}.
    """
    data = _capture_raw(force=force, monitor_index=monitor_index)
    if not data:
        return {"ok": False, "error": "Screen capture failed"}

    # No transforms requested → return the raw PNG untouched (same bytes as the
    # legacy endpoint), only adding cheap width/height metadata from the IHDR.
    if width is None and quality is None and region is None:
        payload = {"ok": True, "data": base64.b64encode(data).decode(), "format": "png"}
        pw, ph = _png_dimensions(data)
        if pw:
            payload["width"] = pw
            payload["height"] = ph
        payload["etag"] = _image_etag(data)
        return payload

    if not HAS_PIL:
        payload = {"ok": True, "data": base64.b64encode(data).decode(), "format": "png"}
        if width is not None or quality is not None or region is not None:
            payload["warning"] = "PIL unavailable; width/quality/region ignored"
        return payload

    img = Image.open(BytesIO(data))
    try:
        if region is not None:
            rx, ry, rw, rh = region
            iw, ih = img.size
            rx, ry = min(max(0, rx), iw), min(max(0, ry), ih)
            rw, rh = min(rw, iw - rx), min(rh, ih - ry)
            if rw <= 0 or rh <= 0:
                return {"ok": False, "error": "region has zero area after clamping"}
            img = img.crop((rx, ry, rx + rw, ry + rh))
        scaled = False
        if width is not None:
            target = int(width)
            if target < img.width:
                new_h = max(1, int(round(img.height * (target / img.width))))
                try:
                    resample = Image.Resampling.LANCZOS
                except AttributeError:
                    resample = Image.LANCZOS
                img = img.resize((target, new_h), resample)
                scaled = True
        buf = BytesIO()
        if quality is not None:
            q = max(1, min(100, int(quality)))
            img.convert("RGB").save(buf, format="JPEG", quality=q)
            fmt = "jpeg"
        else:
            img.save(buf, format="PNG")
            fmt = "png"
        payload = {
            "ok": True,
            "data": base64.b64encode(buf.getvalue()).decode(),
            "format": fmt,
            "width": img.width,
            "height": img.height,
            "etag": _image_etag(buf.getvalue()),
        }
        if width is not None:
            payload["requested_width"] = int(width)
            payload["scaled"] = scaled
        if region is not None:
            payload["region"] = list(region)
        return payload
    except Exception as e:
        _debug_backend_failure("screen payload transform", e)
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def _list_monitors():
    """Enumerate physical monitors: [{index, name, primary, x, y, width, height, work}].
    index is 1-based to match the /screen monitor convention (0 = virtual desktop)."""
    try:
        import ctypes
        from ctypes import wintypes
        if not hasattr(ctypes, "windll"):
            return []
    except Exception:
        return []
    user32 = ctypes.windll.user32
    MONITORINFOF_PRIMARY = 0x1

    class _MONITORINFOEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
            ("szDevice", wintypes.WCHAR * 32),
        ]

    monitors = []
    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
        ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def _cb(hmon, _hdc, _rect, _lparam):
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(_MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r, wr = info.rcMonitor, info.rcWork
            monitors.append({
                "name": info.szDevice,
                "primary": bool(info.dwFlags & MONITORINFOF_PRIMARY),
                "x": r.left, "y": r.top,
                "width": r.right - r.left, "height": r.bottom - r.top,
                "work": {"x": wr.left, "y": wr.top,
                         "width": wr.right - wr.left, "height": wr.bottom - wr.top},
            })
        return True

    try:
        # Without argtypes, ctypes coerces every arg to 32-bit c_int — the
        # 64-bit MONITORENUMPROC callback pointer gets truncated, and Windows
        # calls a garbage address (0xc0000005 access violation). Bind the
        # full signature.
        user32.EnumDisplayMonitors.argtypes = [
            wintypes.HDC, ctypes.POINTER(wintypes.RECT),
            MONITORENUMPROC, wintypes.LPARAM,
        ]
        user32.EnumDisplayMonitors.restype = wintypes.BOOL
        user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(_cb), 0)
    except Exception:
        return []
    monitors.sort(key=lambda m: (not m["primary"], m["x"], m["y"]))
    for i, m in enumerate(monitors):
        m["index"] = i + 1
    return monitors


def register_routes(app, state, require_auth):
    @app.route("/screen", methods=["GET"])
    @require_auth
    def route_screen():
        monitor_requested = "monitor" in request.args
        monitor_index = _request_monitor(0)
        data = _capture_jpeg(force=True, monitor_index=monitor_index)
        if data:
            etag = _image_etag(data)
            nm = _not_modified(etag)
            if nm is not None:
                return nm
            method = (_LAST_CAPTURE_METHOD.get(monitor_index) or "unknown").replace("_", "-")
            return Response(data, mimetype="image/jpeg", headers={
                "X-Capture-Method": method,
                "X-Monitor-Index": str(monitor_index) if monitor_requested else "0",
                "ETag": etag or "",
            })
        return jsonify({
            "ok": False,
            "error": "Screen capture failed",
            "detail": f"All capture backends failed for monitor_index={monitor_index}",
            "suggestion": "Run GET /screen/probe to diagnose backends, or GET /screen/diag for session info",
            "code": "CAPTURE_FAILED",
            "monitor_index": monitor_index,
        }), 500

    @app.route("/screen/hash", methods=["GET"])
    @require_auth
    def route_screen_hash():
        """Cheap screen-state fingerprint: returns an etag (sha256 of the frame)
        and a `changed` flag without transferring any image bytes. `?since=<etag>`
        compares against a prior etag. For poll loops: watch /screen/hash, fetch
        /screen/base64 only when `changed` is true."""
        monitor_index = _request_monitor(0)
        data = _capture_raw(force=True, monitor_index=monitor_index)
        if not data:
            return jsonify({"ok": False, "error": "Screen capture failed",
                            "code": "CAPTURE_FAILED"}), 500
        etag = _image_etag(data)
        since = request.args.get("since")
        payload = {"ok": True, "etag": etag,
                   "changed": True if since is None else since != etag}
        pw, ph = _png_dimensions(data)
        if pw:
            payload["width"], payload["height"] = pw, ph
        if "monitor" in request.args:
            payload["monitor_index"] = monitor_index
        return jsonify(payload)

    @app.route("/screen/monitors", methods=["GET"])
    @require_auth
    def route_screen_monitors():
        mons = _list_monitors()
        virtual = None
        if mons:
            x1 = min(m["x"] for m in mons)
            y1 = min(m["y"] for m in mons)
            x2 = max(m["x"] + m["width"] for m in mons)
            y2 = max(m["y"] + m["height"] for m in mons)
            virtual = {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1}
        return jsonify({
            "ok": True, "count": len(mons), "virtual": virtual, "monitors": mons,
            "note": "monitor 0 = full virtual desktop (see 'virtual'); indexes 1..N match /screen?monitor=N and /screen/hash?monitor=N",
        })

    @app.route("/screen/probe", methods=["GET"])
    @require_auth
    def route_screen_probe():
        relay_health = _probe_tray_relay(timeout=2.0)
        relay_data, relay_latency_ms, relay_error = _fetch_tray_relay_screen(timeout=2.0)
        relay = {
            "available": bool(relay_data),
            "health": relay_health,
            "latency_ms": relay_latency_ms,
            "bytes": len(relay_data) if relay_data else 0,
            "error": relay_error,
        }
        start = time.perf_counter()
        local = {"available": False, "latency_ms": None, "bytes": 0, "error": None}
        try:
            data = _capture_jpeg(force=True)
            local["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
            local["bytes"] = len(data) if data else 0
            local["available"] = bool(data)
            local["method"] = _LAST_CAPTURE_METHOD.get(0)
            if not data:
                local["error"] = "local capture returned no bytes"
        except Exception as e:
            local["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
            local["error"] = f"{type(e).__name__}: {e}"
        if relay["available"]:
            method = "tray-relay"
        elif local["available"]:
            method = "local"
        else:
            method = "unavailable"
        return jsonify({
            "tray_relay": relay,
            "local_capture": local,
            "method": method,
            "screen_endpoint": "/screen returns image/jpeg bytes directly",
        })

    @app.route("/screen/jpeg", methods=["GET"])
    @require_auth
    def route_screen_jpeg():
        monitor_index = _request_monitor(0)
        data = _capture_jpeg(monitor_index=monitor_index)
        if data:
            payload = {"ok": True, "data": base64.b64encode(data).decode(), "format": "jpeg"}
            if "monitor" in request.args:
                payload["monitor_index"] = monitor_index
            return jsonify(payload)
        return jsonify({
            "ok": False,
            "error": "Screen capture failed",
            "detail": f"JPEG capture returned no bytes for monitor_index={monitor_index}",
            "suggestion": "Try GET /screen/probe to diagnose capture backends",
            "code": "CAPTURE_FAILED",
        }), 500

    @app.route("/screen/base64", methods=["GET"])
    @require_auth
    def route_screen_b64():
        monitor_index = _request_monitor(0)

        width = request.args.get("width")
        if width is not None:
            try:
                width = int(width)
            except (ValueError, TypeError):
                return jsonify({"ok": False, "error": "width must be an integer",
                                "code": "BAD_WIDTH"}), 400
            if width <= 0:
                return jsonify({"ok": False, "error": "width must be positive",
                                "code": "BAD_WIDTH"}), 400

        quality = request.args.get("quality")
        if quality is not None:
            try:
                quality = int(quality)
            except (ValueError, TypeError):
                return jsonify({"ok": False, "error": "quality must be an integer 1-100",
                                "code": "BAD_QUALITY"}), 400
            if not 1 <= quality <= 100:
                return jsonify({"ok": False, "error": "quality must be 1-100",
                                "code": "BAD_QUALITY"}), 400

        region = None
        if "region" in request.args:
            try:
                region = _parse_region(request.args.get("region"))
            except ValueError as e:
                return jsonify({"ok": False, "error": str(e), "code": "BAD_REGION"}), 400

        payload = _screen_payload(monitor_index=monitor_index, width=width,
                                  quality=quality, region=region)
        if payload.get("ok"):
            if "monitor" in request.args:
                payload["monitor_index"] = monitor_index
            etag = payload.get("etag")
            nm = _not_modified(etag)
            if nm is not None:
                return nm
            resp = jsonify(payload)
            if etag:
                resp.headers["ETag"] = etag
            return resp
        return jsonify({**payload, "code": "CAPTURE_FAILED",
                        "suggestion": "Try GET /screen/probe to diagnose capture backends"}), 500

    @app.route("/screen/fresh", methods=["GET"])
    @require_auth
    def route_screen_fresh():
        monitor_index = _request_monitor(0)
        data = _capture_jpeg(force=True, monitor_index=monitor_index)
        if data:
            payload = {"ok": True, "data": base64.b64encode(data).decode(), "format": "jpeg", "fresh": True}
            if "monitor" in request.args:
                payload["monitor_index"] = monitor_index
            return jsonify(payload)
        return jsonify({
            "ok": False,
            "error": "Fresh screen capture failed",
            "detail": f"Force-capture returned no bytes for monitor_index={monitor_index}",
            "suggestion": "Try GET /screen/probe — all capture backends may be unavailable",
            "code": "CAPTURE_FAILED",
        }), 500

    @app.route("/screen/diag", methods=["GET"])
    @require_auth
    def route_screen_diag():
        sid = 1
        try:
            import os as _os
            r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", f"(Get-Process -Id {_os.getpid()}).SessionId"],
                               capture_output=True, text=True, timeout=5)
            sid = int(r.stdout.strip()) if r.stdout.strip() else 0
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            _debug_backend_failure("OCR diagnostics session lookup", e)
        monitors = get_monitor_list()
        return jsonify({"dxcam": HAS_DXCAM, "mss": _MSS_AVAILABLE, "pil": HAS_PIL, "session": sid,
                        "host": get_host_ip(), "winrt_runtime": _check_winrt_version(),
                        "monitors": monitors, "monitor_count": len(monitors),
                        "last_capture_method": dict(_LAST_CAPTURE_METHOD)})

    @app.route("/ocr/find", methods=["POST"])
    @require_auth
    def route_ocr_find():
        d = _json_body()
        text = d.get("text", "")
        if not text:
            return _missing_field("text")
        fresh = bool(d.get("fresh", False))
        lang = d.get("lang") or None
        matches = ocr_find_text(text, fresh=fresh, lang=lang)
        return jsonify({"query": text, "count": len(matches), "matches": matches,
                        "lang": lang})

    @app.route("/ocr/read", methods=["POST"])
    @require_auth
    def route_ocr_read():
        d = _json_body()
        fresh = bool(d.get("fresh", False))
        lang = d.get("lang") or None
        tie_to_uia = bool(d.get("tie_to_uia", False))
        region = d.get("region") if isinstance(d.get("region"), dict) else None
        line_mode = str(d.get("line_mode") or "tesseract").strip().lower()
        if line_mode not in ("tesseract", "y_overlap"):
            line_mode = "tesseract"
        result = ocr_read_text(fresh=fresh, lang=lang, tie_to_uia=tie_to_uia,
                               line_mode=line_mode, region=region)
        result["ok"] = "error" not in result
        result["word_count"] = len(result.get("words", []))
        result["line_count"] = len(result.get("lines", []))
        result["lang"] = lang
        result["tie_to_uia"] = tie_to_uia
        result["line_mode"] = line_mode
        result["region"] = region
        return jsonify(result)

    @app.route("/visual/find", methods=["POST"])
    @require_auth
    def route_visual_find():
        d = _json_body()
        text = d.get("text", "")
        if not text:
            return _missing_field("text")
        fresh = bool(d.get("fresh", False))
        lang = d.get("lang") or None
        matches = ocr_find_text(text, fresh=fresh, lang=lang)
        return jsonify({"query": text, "count": len(matches), "matches": matches,
                        "lang": lang})

    @app.route("/crop", methods=["POST"])
    @require_auth
    def route_crop():
        d = _json_body()
        img = _screen_img(force=bool(d.get("fresh", False)))
        if img is None:
            return jsonify({
                "ok": False,
                "error": "Screen capture failed",
                "detail": "Could not obtain a PIL image from any capture backend",
                "suggestion": "Check GET /screen/probe and ensure PIL/Pillow is installed",
                "code": "CAPTURE_FAILED",
            }), 500
        region = d.get("region")
        if region:
            if not (isinstance(region, (list, tuple)) and len(region) == 4):
                return jsonify({"error": "region must be [x, y, width, height]"}), 400
            try:
                rx, ry, rw, rh = [max(0, int(v)) for v in region]
            except (ValueError, TypeError):
                return jsonify({"error": "region values must be integers"}), 400
            # Clamp to image bounds
            iw, ih = img.size
            rx, ry = min(rx, iw), min(ry, ih)
            rw, rh = min(rw, iw - rx), min(rh, ih - ry)
            if rw <= 0 or rh <= 0:
                return jsonify({"error": "region has zero area after clamping"}), 400
            img = img.crop((rx, ry, rx + rw, ry + rh))
        try:
            import pytesseract
            import pyperclip
        except ImportError as exc:
            return jsonify({
                "ok": False,
                "error": "OCR unavailable",
                "detail": f"{type(exc).__name__}: {exc}",
                "suggestion": "Install pytesseract and the Tesseract OCR engine (pip install pytesseract)",
                "code": "OCR_UNAVAILABLE",
            }), 503
        try:
            text = pytesseract.image_to_string(img, lang=d.get("lang") or None)
        except Exception as exc:
            return jsonify({
                "ok": False,
                "error": "OCR failed",
                "detail": f"{type(exc).__name__}: {exc}",
                "code": "OCR_FAILED",
            }), 500
        try:
            pyperclip.copy(text.strip())
        except Exception:
            pass  # clipboard copy is best-effort
        return jsonify({"status": "ok", "text": text.strip(), "chars": len(text.strip())})

    @app.route("/screen/region", methods=["POST"])
    @require_auth
    def route_screen_region():
        """
        Fast region screenshot — returns only the requested area as base64 PNG.
        Uses MSS direct region capture (~50ms) with full-screen crop as fallback.
        Body: {x, y, width, height} or {element: "selector", padding: 4}
        """
        d = _json_body()
        x = y = w = h = None

        element_selector = (d.get("element") or "").strip()
        if element_selector:
            try:
                from routes_uia import _get_uia_engine, _find_hybrid_element
                ue = _get_uia_engine()
                result = _find_hybrid_element(ue, element_selector, fallback_to_ocr=True)
                if result.get("found"):
                    pad = max(0, int(d.get("padding", 4)))
                    x = max(0, int(result.get("x", 0)) - pad)
                    y = max(0, int(result.get("y", 0)) - pad)
                    w = int(result.get("width", 200)) + 2 * pad
                    h = int(result.get("height", 50)) + 2 * pad
                else:
                    return jsonify({
                        "ok": False,
                        "error": f"Element {element_selector!r} not found on screen",
                        "detail": "Searched UIA tree and OCR with no match",
                        "suggestion": "Check the selector or provide explicit x/y/width/height",
                        "code": "ELEMENT_NOT_FOUND",
                    }), 404
            except Exception as exc:
                return jsonify({
                    "ok": False,
                    "error": "Element lookup failed",
                    "detail": f"{type(exc).__name__}: {exc}",
                    "suggestion": "Provide explicit x/y/width/height instead",
                    "code": "ELEMENT_LOOKUP_FAILED",
                }), 500
        else:
            try:
                x = int(d.get("x", 0))
                y = int(d.get("y", 0))
                w = int(d.get("width") or d.get("w", 0))
                h = int(d.get("height") or d.get("h", 0))
            except (TypeError, ValueError) as exc:
                return jsonify({
                    "ok": False,
                    "error": "Invalid region coordinates",
                    "detail": f"x, y, width, height must be integers: {exc}",
                    "suggestion": "Provide {\"x\": 100, \"y\": 200, \"width\": 400, \"height\": 300}",
                    "code": "INVALID_COORDINATES",
                }), 400

            if w <= 0 or h <= 0:
                return jsonify({
                    "ok": False,
                    "error": "Region has zero or negative area",
                    "detail": f"width={w}, height={h}",
                    "suggestion": "Provide positive width and height values",
                    "code": "ZERO_AREA_REGION",
                }), 400

        monitor_index = _request_monitor(0)
        t0 = time.time()
        region_data = b""

        # Fast path: MSS direct region capture
        if _MSS_AVAILABLE and HAS_PIL:
            try:
                with _MSS_LOCK:
                    with mss.mss() as sct:
                        monitors = sct.monitors
                        if monitor_index < len(monitors):
                            mon = monitors[monitor_index]
                            mon_left = int(mon.get("left", 0))
                            mon_top = int(mon.get("top", 0))
                        else:
                            mon_left = mon_top = 0
                        region = {
                            "left": mon_left + x,
                            "top": mon_top + y,
                            "width": max(1, w),
                            "height": max(1, h),
                        }
                        sct_img = sct.grab(region)
                        raw = sct_img.rgb
                        size = sct_img.size
                pil_img = Image.frombytes("RGB", size, raw)
                buf = BytesIO()
                pil_img.save(buf, format="PNG")
                region_data = buf.getvalue()
            except Exception as exc:
                _debug_backend_failure("MSS region capture", exc)

        # Fallback: full screen + PIL crop
        if not region_data:
            full_data = _capture_raw(force=True, monitor_index=monitor_index)
            if full_data and HAS_PIL:
                try:
                    img = Image.open(BytesIO(full_data))
                    iw, ih = img.size
                    rx = min(max(0, x), iw)
                    ry = min(max(0, y), ih)
                    rw = min(w, iw - rx)
                    rh = min(h, ih - ry)
                    if rw > 0 and rh > 0:
                        cropped = img.crop((rx, ry, rx + rw, ry + rh))
                        buf = BytesIO()
                        cropped.save(buf, format="PNG")
                        region_data = buf.getvalue()
                except Exception as exc:
                    _debug_backend_failure("region crop fallback", exc)

        if not region_data:
            return jsonify({
                "ok": False,
                "error": "Region capture failed",
                "detail": "MSS region capture and full-screen crop both failed",
                "suggestion": "Check GET /screen/probe for backend availability",
                "code": "CAPTURE_FAILED",
            }), 500

        elapsed_ms = round((time.time() - t0) * 1000, 1)
        return jsonify({
            "ok": True,
            "data": base64.b64encode(region_data).decode(),
            "format": "png",
            "region": {"x": x, "y": y, "width": w, "height": h},
            "monitor": monitor_index,
            "elapsed_ms": elapsed_ms,
        })

    @app.route("/screen/fullpage", methods=["POST"])
    @require_auth
    def route_screen_fullpage():
        """Scroll-stitch a full-page capture across multiple frames.
        Body (all optional):
          monitor_index (int, default 0)
          scroll_clicks (int, default -5; negative = scroll down)
          max_frames    (int, default 20)
          overlap       (int, default 120; pixels trimmed between frames)
          region        {"x","y","w","h"} optional viewport crop
          settle_ms     (int, default 250) delay after scroll before capture
          similarity_threshold (float, default 3.0) mean-diff stop threshold
          max_image_bytes (int, default 4194304) omit base64 image when larger
        """
        d = _json_body() or {}
        try:
            monitor_index = _coerce_monitor_index(d.get("monitor_index", 0))
            scroll_clicks = int(d.get("scroll_clicks", -5))
            max_frames = max(1, min(60, int(d.get("max_frames", 20))))
            overlap = max(0, int(d.get("overlap", 120)))
            settle_ms = max(0, int(d.get("settle_ms", 250)))
            similarity_threshold = float(d.get("similarity_threshold", 3.0))
            max_image_bytes = int(d.get("max_image_bytes", 4 * 1024 * 1024))
        except (TypeError, ValueError) as exc:
            return jsonify({
                "ok": False,
                "error": "Invalid parameter type",
                "detail": f"{type(exc).__name__}: {exc}",
                "code": "INVALID_PARAM",
            }), 400

        region = d.get("region")
        region_box = None
        if region is not None:
            if not isinstance(region, dict):
                return jsonify({
                    "ok": False,
                    "error": "region must be an object",
                    "detail": "expected {\"x\", \"y\", \"w\", \"h\"}",
                    "code": "INVALID_REGION",
                }), 400
            try:
                rx = max(0, int(region.get("x", 0)))
                ry = max(0, int(region.get("y", 0)))
                rw = int(region.get("w", region.get("width", 0)))
                rh = int(region.get("h", region.get("height", 0)))
            except (TypeError, ValueError) as exc:
                return jsonify({
                    "ok": False,
                    "error": "Invalid region coordinates",
                    "detail": f"{type(exc).__name__}: {exc}",
                    "code": "INVALID_REGION",
                }), 400
            if rw <= 0 or rh <= 0:
                return jsonify({
                    "ok": False,
                    "error": "Region has zero or negative area",
                    "detail": f"w={rw}, h={rh}",
                    "code": "ZERO_AREA_REGION",
                }), 400
            region_box = (rx, ry, rw, rh)

        frames_pil = []
        frame_texts = []
        signatures = []
        stopped_reason = "max_frames"

        def _capture_one():
            raw = _capture_raw(force=True, monitor_index=monitor_index)
            if not raw or not HAS_PIL:
                return None
            try:
                img = Image.open(BytesIO(raw)).convert("RGB")
            except Exception as exc:
                _log(f"fullpage frame decode failed: {type(exc).__name__}: {exc}")
                return None
            if region_box is not None:
                rx, ry, rw, rh = region_box
                iw, ih = img.size
                rx = min(rx, iw)
                ry = min(ry, ih)
                rw = min(rw, iw - rx)
                rh = min(rh, ih - ry)
                if rw <= 0 or rh <= 0:
                    return None
                img = img.crop((rx, ry, rx + rw, ry + rh))
            return img

        try:
            for i in range(max_frames):
                frame = _capture_one()
                if frame is None:
                    stopped_reason = "error"
                    _log(f"fullpage capture returned no image at frame {i}")
                    break
                frames_pil.append(frame)
                frame_texts.append(_fullpage_ocr_text(frame))
                sig = _fullpage_frame_signature(frame)
                signatures.append(sig)
                if len(signatures) >= 2 and _fullpage_signatures_similar(
                    signatures[-1], signatures[-2], threshold=similarity_threshold
                ):
                    stopped_reason = "no_progress"
                    break
                if i == max_frames - 1:
                    stopped_reason = "max_frames"
                    break
                if not _fullpage_scroll(scroll_clicks):
                    stopped_reason = "error"
                    _log("fullpage scroll API call failed; stopping")
                    break
                if settle_ms:
                    time.sleep(settle_ms / 1000.0)
        except Exception as exc:
            _log(f"fullpage capture loop failed: {type(exc).__name__}: {exc}")
            stopped_reason = "error"

        frame_count = len(frames_pil)
        stitched_img = None
        width = height = 0
        if HAS_PIL and frame_count >= 1:
            stitched_img, width, height = _fullpage_stitch(frames_pil, overlap=overlap)

        stitched_flag = stitched_img is not None
        image_b64 = None
        image_too_large = False
        if stitched_flag:
            try:
                buf = BytesIO()
                stitched_img.save(buf, format="PNG")
                png_bytes = buf.getvalue()
                if len(png_bytes) > max_image_bytes:
                    image_too_large = True
                else:
                    image_b64 = base64.b64encode(png_bytes).decode("ascii")
            except Exception as exc:
                _log(f"fullpage encode failed: {type(exc).__name__}: {exc}")
                stopped_reason = stopped_reason if stopped_reason != "max_frames" else "error"

        concatenated = "\n".join(t for t in frame_texts if t).strip()

        payload = {
            "ok": frame_count > 0 and stopped_reason != "error",
            "stitched": stitched_flag,
            "frames": frame_count,
            "width": int(width) if stitched_flag else 0,
            "height": int(height) if stitched_flag else 0,
            "ocr_text": _redact(concatenated),
            "frame_ocr": [_redact(t) for t in frame_texts],
            "image_base64": image_b64,
            "stopped_reason": stopped_reason,
            "monitor_index": monitor_index,
        }
        if image_too_large:
            payload["image_too_large"] = True
        return jsonify(payload)

    @app.route("/describe", methods=["GET"])
    @require_auth
    def route_describe():
        lang = request.args.get("lang") or None
        img = _screen_img(force=True)
        if img is None:
            return jsonify({"error": "Cannot capture screen"}), 500
        win_ocr = _windows_ocr(img, lang=lang)
        if win_ocr.get("success"):
            lines = [l.strip() for l in win_ocr["text"].split("\n") if l.strip()]
            desc = "\n".join(lines[:100]) if lines else "(blank)"
            full = _redact(win_ocr["text"].strip())
            return jsonify({"status": "ok", "description": _redact(desc),
                            "lines": len(lines), "full_text": full, "engine": "windows_ocr",
                            "lang": lang})
        try:
            import pytesseract
            text = pytesseract.image_to_string(img, lang=lang)
            lines = [l.strip() for l in text.split("\n") if l.strip()]
            desc = "\n".join(lines[:100]) if lines else "(blank)"
            return jsonify({"status": "ok", "description": _redact(desc),
                            "lines": len(lines), "full_text": _redact(text.strip()),
                            "lang": lang})
        except ImportError:
            return jsonify({"error": "OCR not available", "description": "OCR not available", "lines": 0}), 200
        except Exception as e:
            return jsonify({"error": str(e), "description": f"OCR failed: {e}", "lines": 0}), 200

    @app.route("/ocr/langs", methods=["GET"])
    @require_auth
    def route_ocr_langs():
        """List OCR languages available to the lang= parameter on OCR endpoints."""
        tesseract_langs = []
        winrt_langs = []
        try:
            import pytesseract
            tesseract_langs = list(pytesseract.get_languages(config="") or [])
        except Exception:
            pass
        try:
            import winrt.windows.media.ocr as ocr
            for lang in ocr.OcrEngine.available_recognizer_languages:
                winrt_langs.append(lang.language_tag)
        except Exception:
            pass
        return jsonify({"status": "ok", "tesseract": tesseract_langs,
                        "windows_ocr": winrt_langs})
