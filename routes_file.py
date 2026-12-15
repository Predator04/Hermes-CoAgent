"""File, app launch, and power management routes."""
import os, subprocess, ctypes, sys, tempfile
from pathlib import Path
from flask import jsonify
from shared import _json_body, _log, _missing_field, COAGENT_DIR, _sanitize_path, _sanitize_cmd
from routes_config import backup_file
from routes_governance import check_write_path

_ALLOWED_DELETE_ROOTS = {Path(_sanitize_path(str(COAGENT_DIR))).resolve()}
_HOME_DIR = Path.home().resolve()
_PROTECTED_DELETE_DIRS = {
    _HOME_DIR,
    _HOME_DIR / "Desktop",
    _HOME_DIR / "Documents",
    _HOME_DIR / "Downloads",
    _HOME_DIR / "Pictures",
    _HOME_DIR / "Music",
    _HOME_DIR / "Videos",
    Path(_sanitize_path(str(COAGENT_DIR))).resolve(),
}

# Extensions that os.startfile() hands to a script/installer handler, turning
# "open a file" into arbitrary code execution. Refuse these outright.
_DANGEROUS_OPEN_EXTENSIONS = {
    ".hta", ".js", ".jse", ".vbs", ".vbe", ".wsf", ".wsh",
    ".ps1", ".psm1", ".bat", ".cmd", ".com", ".pif", ".scr",
    ".cpl", ".msi", ".msp", ".reg", ".inf", ".scf", ".url", ".lnk",
}


def _is_protected_delete_path(path):
    resolved = os.path.normcase(str(Path(path).resolve()))
    for p in _PROTECTED_DELETE_DIRS:
        if resolved == os.path.normcase(str(p.resolve())):
            return True
    return False


def _is_within_delete_root(resolved):
    resolved_n = os.path.normcase(str(resolved))
    for root in _ALLOWED_DELETE_ROOTS:
        root_n = os.path.normcase(str(root))
        if resolved_n == root_n:
            return True
        try:
            if os.path.commonpath([resolved_n, root_n]) == root_n:
                return True
        except ValueError:
            continue
    return False


def _safe_is_dir(entry):
    try:
        return entry.is_dir()
    except OSError:
        return False


# --- First-class file operations (allowlist + dry-run + undo) ---
_FILE_OPS_CFG_FILE = os.path.join(str(COAGENT_DIR), "file_ops_allowlist.json")
_FILE_OPS_UNDO_FILE = os.path.join(str(COAGENT_DIR), "file_ops_undo.json")
_FILE_OPS_TRASH_DIR = os.path.join(str(COAGENT_DIR), ".trash")


def _file_ops_allowlist():
    """Default = user's Desktop/Documents/Downloads; overridable via
    COAGENT_DIR/file_ops_allowlist.json {"allowlist": ["C:\\...", ...]}."""
    import json
    roots = None
    if os.path.exists(_FILE_OPS_CFG_FILE):
        try:
            with open(_FILE_OPS_CFG_FILE, "r", encoding="utf-8") as _f:
                roots = json.load(_f).get("allowlist")
        except Exception:
            roots = None
    if not roots:
        _home = str(Path.home())
        roots = [os.path.join(_home, "Desktop"), os.path.join(_home, "Documents"),
                 os.path.join(_home, "Downloads")]
    return [os.path.normcase(str(Path(r).resolve())) for r in roots if r]


def _path_allowed(path):
    """Return (allowed, resolved). A path is allowed if it is inside the
    file-ops allowlist."""
    try:
        resolved = Path(path).resolve()
    except Exception:
        return False, Path(str(path))
    resolved_n = os.path.normcase(str(resolved))
    for root in _file_ops_allowlist():
        if resolved_n == root:
            return True, resolved
        try:
            if os.path.commonpath([resolved_n, root]) == root:
                return True, resolved
        except ValueError:
            continue
    return False, resolved


def _load_undo():
    import json
    if not os.path.exists(_FILE_OPS_UNDO_FILE):
        return []
    try:
        with open(_FILE_OPS_UNDO_FILE, "r", encoding="utf-8") as _f:
            return json.load(_f)
    except Exception:
        return []


def _save_undo(log):
    import json
    try:
        with open(_FILE_OPS_UNDO_FILE, "w", encoding="utf-8") as _f:
            json.dump(log, _f)
        return True
    except Exception:
        return False


def _append_undo(entry):
    import json
    import time as _time
    try:
        log = _load_undo()
        entry["ts"] = int(_time.time())
        log.append(entry)
        if len(log) > 200:
            log = log[-200:]
        return _save_undo(log)
    except Exception:
        return False


def _trash_path_for(resolved):
    import time as _time
    base = os.path.basename(str(resolved)) or "item"
    return os.path.join(_FILE_OPS_TRASH_DIR, f"{base}.{int(_time.time() * 1000)}")


def _do_undo(entry):
    """Reverse one undo entry. Returns (ok, message)."""
    import shutil
    op = entry.get("op")
    try:
        if op == "mkdir":
            p = entry.get("path")
            if p and os.path.isdir(p) and not os.listdir(p):
                os.rmdir(p)
                return True, f"removed empty dir {p}"
            return False, f"dir not empty or missing: {p}"
        if op == "move":
            src, dst = entry.get("src"), entry.get("dst")
            if src and dst and os.path.exists(dst):
                os.makedirs(os.path.dirname(src), exist_ok=True)
                shutil.move(dst, src)
                return True, f"moved back {dst} -> {src}"
            return False, f"dst missing: {dst}"
        if op == "copy":
            dst = entry.get("dst")
            if dst and os.path.exists(dst):
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                else:
                    os.remove(dst)
                return True, f"removed copied {dst}"
            return False, f"dst missing: {dst}"
        if op == "trash":
            src, trash = entry.get("src"), entry.get("trash_path")
            if src and trash and os.path.exists(trash):
                os.makedirs(os.path.dirname(src), exist_ok=True)
                shutil.move(trash, src)
                return True, f"restored {src}"
            return False, f"trash entry missing: {trash}"
        return False, f"unknown op: {op}"
    except Exception as e:
        return False, f"{op} undo failed: {e}"


def register_routes(app, state, require_auth):
    @app.route("/file/list", methods=["POST"])
    @require_auth
    def route_file_list():
        d = _json_body()
        try:
            path = _sanitize_path(d.get("path", COAGENT_DIR))
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        try:
            entries = []
            with os.scandir(path) as it:
                entries_raw = list(it)
            entries_raw.sort(key=lambda x: (not _safe_is_dir(x), x.name.lower()))
            for e in entries_raw:
                try:
                    st = e.stat()
                    entries.append({"name": e.name, "path": e.path, "is_dir": e.is_dir(),
                                    "size": st.st_size, "mtime": int(st.st_mtime)})
                except Exception as ex:
                    _log(f"[file] stat failed for {e.path!r}: {ex}")
            return jsonify({"path": path, "entries": entries, "count": len(entries)})
        except Exception as ex:
            return jsonify({"error": str(ex)}), 500

    @app.route("/file/read", methods=["POST"])
    @require_auth
    def route_file_read():
        d = _json_body()
        try:
            path = _sanitize_path(d.get("path", ""))
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        if not os.path.isfile(path):
            return jsonify({"error": "File not found"}), 404
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                # Check size on the opened fd to avoid a TOCTOU window where the
                # file grows past the 50MB limit between getsize() and read().
                if os.fstat(f.fileno()).st_size > 50 * 1024 * 1024:
                    return jsonify({"error": "File too large (>50MB)"}), 413
                # Bound the actual read too: a file that grows between the
                # fstat check and read() would otherwise balloon memory.
                content = f.read(50 * 1024 * 1024 + 1)
                if len(content) > 50 * 1024 * 1024:
                    return jsonify({"error": "File too large (>50MB)"}), 413
            return jsonify({"path": path, "content": content, "size": len(content)})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/file/write", methods=["POST"])
    @require_auth
    def route_file_write():
        d = _json_body()
        try:
            path = _sanitize_path(d.get("path", ""))
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        content = d.get("content", "")
        if not isinstance(content, str):
            return jsonify({"error": "content must be a string", "path": path}), 400
        try:
            allowed, reason = check_write_path(path)
            if not allowed:
                return jsonify({"error": reason, "path": path}), 403
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            backup_path = backup_file(path)
            # Write atomically: stage to a temp file then os.replace() so a crash
            # or disk-full mid-write cannot truncate the original file.
            fd, tmp_path = tempfile.mkstemp(dir=parent or ".", prefix=".coagent_write_", suffix=".tmp")
            try:
                # newline="" keeps the write byte-faithful (no LF->CRLF
                # translation on Windows, which would corrupt scripts/YAML).
                try:
                    f = os.fdopen(fd, "w", encoding="utf-8", newline="")
                except BaseException:
                    os.close(fd)
                    raise
                with f:
                    f.write(content)
                if os.path.exists(path):
                    import shutil as _shutil
                    _shutil.copymode(path, tmp_path)
                os.replace(tmp_path, path)
            except BaseException:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise
            _log(f"File written: {path} ({len(content)} chars)")
            return jsonify({"status": "ok", "path": path, "size": len(content), "backup": backup_path})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/file/delete", methods=["POST"])
    @require_auth
    def route_file_delete():
        d = _json_body()
        try:
            path = _sanitize_path(d.get("path", ""))
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        try:
            resolved = Path(path).resolve()
            if _is_protected_delete_path(resolved):
                return jsonify({"error": "Refusing to delete a protected directory", "path": str(resolved)}), 403
            # Verify path is within allowed delete roots (case-insensitive on Windows)
            if not _is_within_delete_root(resolved):
                return jsonify({"error": "Path outside allowed delete roots", "path": str(resolved)}), 403
            if d.get("confirm") is not True:
                return jsonify({"error": "Deletion requires confirm: true", "path": str(resolved)}), 400
            backup_path = backup_file(str(resolved))
            if os.path.isdir(str(resolved)):
                import shutil
                shutil.rmtree(str(resolved))
            else:
                os.remove(str(resolved))
            _log(f"File deleted: {path}")
            return jsonify({"status": "ok", "path": path, "backup": backup_path})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/file/mkdir", methods=["POST"])
    @require_auth
    def route_file_mkdir():
        d = _json_body()
        try:
            path = _sanitize_path(d.get("path", ""))
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        allowed, resolved = _path_allowed(path)
        if not allowed:
            return jsonify({"error": "path outside file-ops allowlist", "path": str(resolved)}), 403
        if d.get("dry_run"):
            return jsonify({"status": "dry_run", "op": "mkdir", "path": str(resolved),
                            "exists": os.path.isdir(str(resolved))})
        try:
            os.makedirs(str(resolved), exist_ok=True)
            _append_undo({"op": "mkdir", "path": str(resolved)})
            _log(f"Dir created: {resolved}")
            return jsonify({"status": "ok", "op": "mkdir", "path": str(resolved)})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/file/move", methods=["POST"])
    @require_auth
    def route_file_move():
        d = _json_body()
        src = d.get("src") or d.get("path")
        dst = d.get("dst") or d.get("to")
        if not src or not dst:
            return jsonify({"error": "src and dst are required"}), 400
        try:
            src = _sanitize_path(src)
            dst = _sanitize_path(dst)
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        ok1, rsrc = _path_allowed(src)
        ok2, rdst = _path_allowed(dst)
        if not (ok1 and ok2):
            return jsonify({"error": "src/dst outside file-ops allowlist",
                            "src": str(rsrc), "dst": str(rdst)}), 403
        if not os.path.exists(str(rsrc)):
            return jsonify({"error": "src not found", "src": str(rsrc)}), 404
        if d.get("dry_run"):
            return jsonify({"status": "dry_run", "op": "move", "src": str(rsrc), "dst": str(rdst)})
        try:
            import shutil
            os.makedirs(os.path.dirname(str(rdst)), exist_ok=True)
            shutil.move(str(rsrc), str(rdst))
            _append_undo({"op": "move", "src": str(rsrc), "dst": str(rdst)})
            _log(f"Moved {rsrc} -> {rdst}")
            return jsonify({"status": "ok", "op": "move", "src": str(rsrc), "dst": str(rdst)})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/file/copy", methods=["POST"])
    @require_auth
    def route_file_copy():
        d = _json_body()
        src = d.get("src") or d.get("path")
        dst = d.get("dst") or d.get("to")
        if not src or not dst:
            return jsonify({"error": "src and dst are required"}), 400
        try:
            src = _sanitize_path(src)
            dst = _sanitize_path(dst)
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        ok1, rsrc = _path_allowed(src)
        ok2, rdst = _path_allowed(dst)
        if not (ok1 and ok2):
            return jsonify({"error": "src/dst outside file-ops allowlist",
                            "src": str(rsrc), "dst": str(rdst)}), 403
        if not os.path.exists(str(rsrc)):
            return jsonify({"error": "src not found", "src": str(rsrc)}), 404
        if d.get("dry_run"):
            return jsonify({"status": "dry_run", "op": "copy", "src": str(rsrc), "dst": str(rdst)})
        try:
            import shutil
            os.makedirs(os.path.dirname(str(rdst)), exist_ok=True)
            if os.path.isdir(str(rsrc)):
                shutil.copytree(str(rsrc), str(rdst))
            else:
                shutil.copy2(str(rsrc), str(rdst))
            _append_undo({"op": "copy", "src": str(rsrc), "dst": str(rdst)})
            _log(f"Copied {rsrc} -> {rdst}")
            return jsonify({"status": "ok", "op": "copy", "src": str(rsrc), "dst": str(rdst)})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/file/trash", methods=["POST"])
    @require_auth
    def route_file_trash():
        d = _json_body()
        try:
            path = _sanitize_path(d.get("path", ""))
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        allowed, resolved = _path_allowed(path)
        if not allowed:
            return jsonify({"error": "path outside file-ops allowlist", "path": str(resolved)}), 403
        if not os.path.exists(str(resolved)):
            return jsonify({"error": "path not found", "path": str(resolved)}), 404
        if _is_protected_delete_path(resolved):
            return jsonify({"error": "refusing to trash a protected directory", "path": str(resolved)}), 403
        trash_path = _trash_path_for(resolved)
        if d.get("dry_run"):
            return jsonify({"status": "dry_run", "op": "trash", "path": str(resolved),
                            "trash_path": trash_path})
        try:
            import shutil
            os.makedirs(_FILE_OPS_TRASH_DIR, exist_ok=True)
            shutil.move(str(resolved), trash_path)
            _append_undo({"op": "trash", "src": str(resolved), "trash_path": trash_path})
            _log(f"Trashed {resolved} -> {trash_path}")
            return jsonify({"status": "ok", "op": "trash", "path": str(resolved),
                            "trash_path": trash_path})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/file/undo", methods=["POST"])
    @require_auth
    def route_file_undo():
        d = _json_body()
        try:
            n = max(1, min(int(d.get("n", 1)), 20))
        except (TypeError, ValueError):
            n = 1
        log = _load_undo()
        if not log:
            return jsonify({"status": "ok", "undone": 0, "results": [], "remaining": 0})
        undone = []
        for _ in range(n):
            if not log:
                break
            entry = log.pop()
            ok, msg = _do_undo(entry)
            undone.append({"op": entry.get("op"), "ok": ok, "message": msg})
        _save_undo(log)
        _log(f"Undid {len(undone)} file ops")
        return jsonify({"status": "ok", "undone": len(undone), "results": undone,
                        "remaining": len(log)})

    @app.route("/file/undo-history", methods=["GET"])
    @require_auth
    def route_file_undo_history():
        log = _load_undo()
        return jsonify({"count": len(log), "entries": log[-50:]})

    @app.route("/app/open", methods=["POST"])
    @require_auth
    def route_app_open():
        d = _json_body()
        app_path = d.get("path", "")
        try:
            if app_path.startswith(("http://", "https://")):
                import webbrowser
                webbrowser.open_new_tab(app_path)
            elif ("/" not in app_path and "\\" not in app_path and ":" not in app_path
                  and app_path.lower().endswith(".exe")):
                subprocess.Popen([app_path], shell=False)
            elif app_path.endswith(".exe"):
                safe_path = _sanitize_path(app_path)
                subprocess.Popen([safe_path], shell=False)
            else:
                # No special-casing of .lnk: a shortcut can point at any
                # executable and would bypass the dangerous-extension deny-list.
                # Route .lnk launches through /launch/app instead.
                safe_path = _sanitize_path(app_path)
                if os.path.splitext(safe_path)[1].lower() in _DANGEROUS_OPEN_EXTENSIONS:
                    return jsonify({"error": "Refusing to open script/executable file via shell handler",
                                    "path": safe_path}), 403
                os.startfile(safe_path)
            _log(f"App launched: {app_path}")
            return jsonify({"status": "launched", "app": app_path})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/app/run", methods=["POST"])
    @require_auth
    def route_app_run():
        d = _json_body()
        cmd = d.get("cmd", d.get("command", ""))
        if not cmd:
            return _missing_field("cmd or command")
        try:
            safe_cmd = _sanitize_cmd(cmd)
            r = subprocess.run(safe_cmd, capture_output=True, text=True, timeout=30)
            return jsonify({"status": "ok", "stdout": r.stdout[:10000], "stderr": r.stderr[:5000], "returncode": r.returncode})
        except ValueError as e:
            return jsonify({"error": str(e)}), 403
        except subprocess.TimeoutExpired:
            return jsonify({"error": "Command timed out"}), 500
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/power/sleep", methods=["POST"])
    @require_auth
    def route_power_sleep():
        try:
            r = subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0", "1", "0"], timeout=5)
        except FileNotFoundError:
            return jsonify({"status": "error", "error": "rundll32.exe not found"}), 500
        except subprocess.TimeoutExpired:
            return jsonify({"status": "error", "error": "Command timed out"}), 500
        if r.returncode != 0:
            return jsonify({"status": "error", "error": f"rundll32 exited {r.returncode}"}), 500
        return jsonify({"status": "sleeping"})

    @app.route("/power/shutdown", methods=["POST"])
    @require_auth
    def route_power_shutdown():
        try:
            r = subprocess.run(["shutdown", "/s", "/t", "10"], timeout=5)
        except FileNotFoundError:
            return jsonify({"status": "error", "error": "shutdown.exe not found"}), 500
        except subprocess.TimeoutExpired:
            return jsonify({"status": "error", "error": "Command timed out"}), 500
        if r.returncode != 0:
            return jsonify({"status": "error", "error": f"shutdown exited {r.returncode}"}), 500
        return jsonify({"status": "shutdown", "timeout": 10})

    @app.route("/power/restart", methods=["POST"])
    @require_auth
    def route_power_restart():
        try:
            r = subprocess.run(["shutdown", "/r", "/t", "10"], timeout=5)
        except FileNotFoundError:
            return jsonify({"status": "error", "error": "shutdown.exe not found"}), 500
        except subprocess.TimeoutExpired:
            return jsonify({"status": "error", "error": "Command timed out"}), 500
        if r.returncode != 0:
            return jsonify({"status": "error", "error": f"shutdown exited {r.returncode}"}), 500
        return jsonify({"status": "restart", "timeout": 10})

    @app.route("/power/lock", methods=["POST"])
    @require_auth
    def route_power_lock():
        if sys.platform != "win32" or not hasattr(ctypes, "windll"):
            return jsonify({"status": "error", "error": "LockWorkStation requires Windows"}), 500
        ok = ctypes.windll.user32.LockWorkStation()
        if not ok:
            return jsonify({"status": "error", "error": "LockWorkStation failed"}), 500
        return jsonify({"status": "locked"})

    @app.route("/power/cancel", methods=["POST"])
    @require_auth
    def route_power_cancel():
        try:
            r = subprocess.run(["shutdown", "/a"], timeout=5)
        except FileNotFoundError:
            return jsonify({"status": "error", "error": "shutdown.exe not found"}), 500
        except subprocess.TimeoutExpired:
            return jsonify({"status": "error", "error": "Command timed out"}), 500
        if r.returncode != 0:
            return jsonify({"status": "error", "error": f"shutdown exited {r.returncode}"}), 500
        return jsonify({"status": "cancelled"})
