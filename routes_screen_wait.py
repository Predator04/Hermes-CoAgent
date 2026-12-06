"""Blocking screen-text wait endpoint.

Endpoint:
  POST /screen/wait-text  -- block until a text substring appears or
  disappears on screen via OCR.

Lets an agent wait for on-screen text on the server side instead of polling
POST /ocr/find in its own loop. Reuses the existing OCR helpers in
routes_ocr (ocr_find_text, _screen_img) and mirrors the poll/timeout shape
used by routes_window_wait.
"""

import time

from flask import jsonify

from shared import _json_body
from routes_ocr import ocr_find_text, _screen_img


def _crop_region(img, region):
    """Clamp region to image bounds and crop. Returns (cropped_img, error).

    Mirrors the region-crop clamping in routes_ocr.py's /crop route.
    On success, error is None. On failure, cropped_img is None and error
    is a short string suitable for a 400 response.
    """
    if not (isinstance(region, (list, tuple)) and len(region) == 4):
        return None, "region must be [x, y, width, height]"
    try:
        rx, ry, rw, rh = [max(0, int(v)) for v in region]
    except (ValueError, TypeError):
        return None, "region values must be integers"
    iw, ih = img.size
    rx, ry = min(rx, iw), min(ry, ih)
    rw, rh = min(rw, iw - rx), min(rh, ih - ry)
    if rw <= 0 or rh <= 0:
        return None, "region has zero area after clamping"
    return img.crop((rx, ry, rx + rw, ry + rh)), None


def register_routes(app, state, require_auth):

    @app.route("/screen/wait-text", methods=["POST"])
    @require_auth
    def route_screen_wait_text():
        try:
            body = _json_body() or {}
            text = body.get("text")
            expect = (body.get("expect") or "appear").strip().lower()
            timeout_ms = body.get("timeout_ms", 30000)
            interval_ms = body.get("interval_ms", 1000)
            lang = body.get("lang") or None
            region = body.get("region")

            if not isinstance(text, str) or not text.strip():
                return jsonify({"ok": False, "error": "text is required"}), 400
            text = text.strip()

            if expect not in ("appear", "disappear"):
                return jsonify({"ok": False, "error": "expect must be 'appear' or 'disappear'"}), 400

            try:
                timeout_ms = int(timeout_ms)
            except Exception:
                timeout_ms = 30000
            timeout_ms = max(1000, min(120000, timeout_ms))

            try:
                interval_ms = int(interval_ms)
            except Exception:
                interval_ms = 1000
            interval_ms = max(200, min(5000, interval_ms))

            start = time.monotonic()
            deadline = start + (timeout_ms / 1000.0)

            while True:
                img = _screen_img(force=True)
                if img is None:
                    return jsonify({"ok": False, "error": "screen capture failed"}), 500

                if region is not None:
                    cropped, err = _crop_region(img, region)
                    if err is not None:
                        return jsonify({"ok": False, "error": err}), 400
                    img = cropped

                result = ocr_find_text(text, pil_img=img, fresh=False, lang=lang)

                if result and isinstance(result[0], dict) and "error" in result[0]:
                    return jsonify({"ok": False, "error": result[0]["error"]}), 500

                if expect == "appear" and result:
                    elapsed = int((time.monotonic() - start) * 1000)
                    return jsonify({
                        "ok": True,
                        "matched": True,
                        "elapsed_ms": elapsed,
                        "text": text,
                        "expect": "appear",
                        "matches": result,
                    })
                if expect == "disappear" and not result:
                    elapsed = int((time.monotonic() - start) * 1000)
                    return jsonify({
                        "ok": True,
                        "matched": True,
                        "elapsed_ms": elapsed,
                        "text": text,
                        "expect": "disappear",
                    })

                now = time.monotonic()
                if now >= deadline:
                    elapsed = int((now - start) * 1000)
                    return jsonify({
                        "ok": True,
                        "matched": False,
                        "elapsed_ms": elapsed,
                        "timeout_ms": timeout_ms,
                        "text": text,
                        "expect": expect,
                    })

                time.sleep(min(interval_ms / 1000.0, max(0.0, deadline - now)))
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500
