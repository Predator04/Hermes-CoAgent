"""File watch / change events (polling-based, no external deps).

Start a watch on a folder, then poll for changes (added/modified/deleted) with a
monotonic sequence number so clients can do incremental reads. Also offers a
blocking wait-for-change (pairs with the /wait semantics — one call instead of
a client poll loop).

A single background daemon thread scans every active watch on a fixed interval
(default 2s) and diffs against the previous snapshot. Bounded: max watches and
a per-watch ring buffer.

Endpoints:
  POST   /file/watch                 {path, recursive?, patterns?, interval_ms?}
  GET    /file/watch                 list watches
  DELETE /file/watch/<watch_id>      stop a watch
  GET    /file/watch/changes?watch=<id>&since=<seq>   poll changes
  POST   /file/watch/wait            {watch_id, since?, timeout_ms?, interval_ms?}
"""
import fnmatch
import os
import threading
import time
from collections import deque

from flask import jsonify, request

from shared import _json_body, _log

_POLL_INTERVAL = 2.0
_MAX_CHANGES = 500
_MAX_WATCHES = 32
_DEFAULT_WAIT_TIMEOUT_MS = 10000
_DEFAULT_WAIT_INTERVAL_MS = 250

_lock = threading.Lock()
_watches = {}   # watch_id -> {"path", "recursive", "patterns", "snapshot", "changes", "seq"}
_counter = [0]
_poller_started = [False]


def _matches_patterns(rel, patterns):
    if not patterns:
        return True
    return any(fnmatch.fnmatch(rel, p) for p in patterns)


def _snapshot(root, recursive, patterns):
    """Return {rel_path: (mtime_ns, size)} for files under root."""
    snap = {}
    try:
        if recursive:
            for dirpath, _dirnames, filenames in os.walk(root):
                for fn in filenames:
                    rel = os.path.relpath(os.path.join(dirpath, fn), root)
                    if not _matches_patterns(rel, patterns):
                        continue
                    try:
                        st = os.stat(os.path.join(dirpath, fn))
                        snap[rel] = (st.st_mtime_ns, st.st_size)
                    except OSError:
                        continue
        else:
            for fn in os.listdir(root):
                full = os.path.join(root, fn)
                if not os.path.isfile(full):
                    continue
                if not _matches_patterns(fn, patterns):
                    continue
                try:
                    st = os.stat(full)
                    snap[fn] = (st.st_mtime_ns, st.st_size)
                except OSError:
                    continue
    except OSError:
        pass
    return snap


def _diff_snapshots(old, new):
    """Compare two {rel: (mtime_ns, size)} snapshots -> [(event, rel, meta|None)]."""
    events = []
    for rel in new:
        if rel not in old:
            events.append(("added", rel, new[rel]))
        elif old[rel] != new[rel]:
            events.append(("modified", rel, new[rel]))
    for rel in old:
        if rel not in new:
            events.append(("deleted", rel, None))
    return events


def _poller():
    while True:
        time.sleep(_POLL_INTERVAL)
        with _lock:
            items = list(_watches.items())
        for wid, w in items:
            try:
                new = _snapshot(w["path"], w["recursive"], w["patterns"])
                old = w.get("snapshot") or {}
                events = _diff_snapshots(old, new)
                w["snapshot"] = new
                if events:
                    with _lock:
                        for ev, rel, meta in events:
                            w["seq"] = w.get("seq", 0) + 1
                            rec = {
                                "seq": w["seq"],
                                "ts": time.time(),
                                "event": ev,
                                "rel": rel,
                                "path": os.path.join(w["path"], rel),
                            }
                            if meta is not None:
                                rec["mtime"] = meta[0]
                                rec["size"] = meta[1]
                            w["changes"].append(rec)
            except Exception as e:
                _log(f"[filewatch] poll error for {wid}: {e}")


def _ensure_poller():
    if not _poller_started[0]:
        _poller_started[0] = True
        threading.Thread(target=_poller, name="filewatch-poller", daemon=True).start()


def register_routes(app, state, require_auth):

    @app.route("/file/watch", methods=["POST"])
    @require_auth
    def route_file_watch_start():
        body = _json_body() or {}
        path = (body.get("path") or "").strip()
        if not path:
            return jsonify({"ok": False, "error": "path required", "code": "MISSING_PATH", "http": 400}), 400
        if not os.path.isdir(path):
            return jsonify({"ok": False, "error": f"not a directory: {path}", "code": "NOT_A_DIRECTORY", "http": 400}), 400
        recursive = bool(body.get("recursive", True))
        patterns = body.get("patterns")
        if isinstance(patterns, str):
            patterns = [patterns]
        patterns = [str(p) for p in patterns] if isinstance(patterns, (list, tuple)) else None
        with _lock:
            if len(_watches) >= _MAX_WATCHES:
                return jsonify({"ok": False, "error": f"max {_MAX_WATCHES} watches", "code": "TOO_MANY_WATCHES", "http": 429}), 429
            _counter[0] += 1
            wid = str(_counter[0])
            _watches[wid] = {
                "path": path,
                "recursive": recursive,
                "patterns": patterns,
                "snapshot": _snapshot(path, recursive, patterns),
                "changes": deque(maxlen=_MAX_CHANGES),
                "seq": 0,
            }
        _ensure_poller()
        return jsonify({"ok": True, "watch_id": wid, "path": path,
                        "recursive": recursive, "patterns": patterns})

    @app.route("/file/watch", methods=["GET"])
    @require_auth
    def route_file_watch_list():
        with _lock:
            watches = [
                {"watch_id": wid, "path": w["path"], "recursive": w["recursive"],
                 "patterns": w["patterns"], "seq": w["seq"],
                 "change_count": len(w["changes"]),
                 "snapshot_size": len(w.get("snapshot") or {})}
                for wid, w in _watches.items()
            ]
        return jsonify({"ok": True, "count": len(watches), "watches": watches})

    @app.route("/file/watch/<watch_id>", methods=["DELETE"])
    @require_auth
    def route_file_watch_stop(watch_id):
        with _lock:
            w = _watches.pop(watch_id, None)
        if w is None:
            return jsonify({"ok": False, "error": "watch not found", "code": "WATCH_NOT_FOUND", "http": 404}), 404
        return jsonify({"ok": True, "stopped": watch_id})

    @app.route("/file/watch/changes", methods=["GET"])
    @require_auth
    def route_file_watch_changes():
        watch_id = request.args.get("watch") or request.args.get("watch_id")
        since = request.args.get("since", type=int)
        with _lock:
            w = _watches.get(watch_id) if watch_id else None
            if w is None:
                return jsonify({"ok": False, "error": "watch not found", "code": "WATCH_NOT_FOUND", "http": 404}), 404
            changes = list(w["changes"])
            seq = w["seq"]
        if since is not None:
            changes = [c for c in changes if c["seq"] > since]
        return jsonify({"ok": True, "watch_id": watch_id, "since": since,
                        "seq": seq, "count": len(changes), "changes": changes})

    @app.route("/file/watch/wait", methods=["POST"])
    @require_auth
    def route_file_watch_wait():
        body = _json_body() or {}
        watch_id = str(body.get("watch_id") or body.get("watch") or "")
        try:
            timeout_ms = int(body.get("timeout_ms", _DEFAULT_WAIT_TIMEOUT_MS))
            interval_ms = int(body.get("interval_ms", _DEFAULT_WAIT_INTERVAL_MS))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "timeout_ms/interval_ms must be integers", "code": "BAD_WAIT_PARAMS", "http": 400}), 400
        timeout_ms = max(0, min(timeout_ms, 120000))
        interval_ms = max(50, min(interval_ms, 5000))
        with _lock:
            w = _watches.get(watch_id)
            if w is None:
                return jsonify({"ok": False, "error": "watch not found", "code": "WATCH_NOT_FOUND", "http": 404}), 404
            since = body.get("since")
            if since is None:
                since = w["seq"]
        start = time.time()
        matched = False
        changes = []
        deadline = start + timeout_ms / 1000.0
        while time.time() < deadline:
            with _lock:
                w = _watches.get(watch_id)
                if w is None:
                    break
                changes = [c for c in w["changes"] if c["seq"] > since]
                seq = w["seq"]
            if changes:
                matched = True
                since = changes[-1]["seq"]
                break
            time.sleep(interval_ms / 1000.0)
        return jsonify({
            "ok": True, "matched": matched, "watch_id": watch_id,
            "elapsed_ms": round((time.time() - start) * 1000, 1),
            "seq": since, "count": len(changes), "changes": changes,
        })
