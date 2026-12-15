"""Process listing, control, and resource routes."""
import csv, io, json, os, re, shlex, subprocess, threading, time
from flask import jsonify
from shared import _json_body, _sanitize_path
from shared import idempotency_key, idempotency_replay, idempotency_store
from routes_governance import get_governor

try:
    import psutil
    HAS_PSUTIL = True
    # Establish a baseline so proc.cpu_percent() returns real values on first call.
    try:
        psutil.cpu_percent(interval=None)
        for _p in psutil.process_iter():
            try:
                _p.cpu_percent(interval=None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception:
        pass
except ImportError:
    psutil = None
    HAS_PSUTIL = False


_PYTHON_EXACT = {"python", "pythonw", "python3", "python3w", "py", "pyw"}
_PYTHON_VERSIONED_RE = re.compile(r"^py(?:thon)?w?\d[\d._-]*$")


def _is_python_interpreter(name):
    """True if `name` (lowercased, .exe stripped) names a Python interpreter."""
    if name in _PYTHON_EXACT:
        return True
    return bool(_PYTHON_VERSIONED_RE.match(name))


_WINDOW_TITLES_CACHE = {"ts": 0.0, "value": {}}
_WINDOW_TITLES_TTL = 2.0
_WINDOW_TITLES_LOCK = threading.Lock()


def _window_titles_by_pid():
    now = time.monotonic()
    # Honor the TTL based on the timestamp (not the truthiness of the cached
    # value) so an empty result is cached too and EnumWindows doesn't re-run
    # on every request when no windows are visible.
    with _WINDOW_TITLES_LOCK:
        if (now - _WINDOW_TITLES_CACHE["ts"]) < _WINDOW_TITLES_TTL:
            return _WINDOW_TITLES_CACHE.get("value") or {}
    titles = {}
    try:
        import ctypes
        from ctypes import wintypes
        import win32_bindings
        user32 = win32_bindings.user32()

        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title and pid.value not in titles:
                    titles[int(pid.value)] = title
            except Exception:
                pass
            return True

        # Without argtypes, ctypes coerces every arg to 32-bit c_int — the
        # 64-bit enum_proc_type callback pointer gets truncated, and Windows
        # calls a garbage address (0xc0000005 access violation). Bind the
        # full signature.
        user32.EnumWindows.argtypes = [enum_proc_type, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.EnumWindows(enum_proc_type(callback), 0)
    except Exception:
        pass
    with _WINDOW_TITLES_LOCK:
        _WINDOW_TITLES_CACHE["value"] = titles
        _WINDOW_TITLES_CACHE["ts"] = now
    return titles


def _snapshot_top_windows():
    """Return {hwnd: {pid, title, rect}} for visible, titled top-level windows."""
    snap = {}
    try:
        import ctypes
        from ctypes import wintypes
        import win32_bindings
        user32 = win32_bindings.user32()
        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(hwnd, lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if not title:
                    return True
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                snap[int(hwnd)] = {
                    "hwnd": int(hwnd),
                    "pid": int(pid.value),
                    "title": title,
                    "rect": {"left": rect.left, "top": rect.top, "right": rect.right, "bottom": rect.bottom},
                }
            except Exception:
                pass
            return True
        # Without argtypes, ctypes coerces every arg to 32-bit c_int — the
        # 64-bit enum_proc_type callback pointer gets truncated, and Windows
        # calls a garbage address (0xc0000005 access violation). Bind the
        # full signature.
        user32.EnumWindows.argtypes = [enum_proc_type, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.EnumWindows(enum_proc_type(cb), 0)
    except Exception:
        pass
    return snap


def _pid_tree(spawned_pid):
    pids = {int(spawned_pid)}
    if HAS_PSUTIL:
        try:
            for c in psutil.Process(spawned_pid).children(recursive=True):
                pids.add(c.pid)
        except Exception:
            pass
    return pids


def _process_name(pid):
    if HAS_PSUTIL:
        try:
            return psutil.Process(pid).name().lower()
        except Exception:
            return ""
    return ""


def _launched_name(args):
    if not args:
        return ""
    base = os.path.basename(str(args[0])).lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base


def _find_window_after_launch(before, spawned_pid, launched_name, timeout):
    """Poll for a new top-level window from the launched process tree.

    Handles UWP/launcher-stub cases where the window's PID differs from the
    spawned PID: matches by process-tree membership first, then by process
    name or window title containing the launched executable name.
    """
    pid_tree = _pid_tree(spawned_pid)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        now = _snapshot_top_windows()
        new = {h: w for h, w in now.items() if h not in before}
        strong = [w for w in new.values() if w["pid"] in pid_tree]
        if strong:
            return strong[0]
        for w in new.values():
            pname = _process_name(w["pid"])
            if launched_name and (launched_name in pname or launched_name in w["title"].lower()):
                return w
        time.sleep(0.15)
    return None


def _process_list_psutil(limit=None):
    titles = _window_titles_by_pid()
    rows = []
    for proc in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            info = proc.info
            memory = info.get("memory_info")
            try:
                cpu = float(proc.cpu_percent(interval=None))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                cpu = 0.0
            rows.append({
                "name": info.get("name") or "",
                "pid": int(info.get("pid") or proc.pid),
                "cpu_percent": cpu,
                "memory_mb": round((memory.rss if memory else 0) / (1024 * 1024), 2),
                "window_title": titles.get(proc.pid, ""),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    rows.sort(key=lambda p: p.get("memory_mb", 0), reverse=True)
    return rows[:limit] if limit else rows


def _process_list_wmic(limit=None):
    try:
        r = subprocess.run(
            ["wmic", "process", "get", "ProcessId,Name,WorkingSetSize", "/format:csv"],
            capture_output=True, text=True, timeout=10
        )
        if r.returncode == 0 and r.stdout.strip():
            rows = []
            reader = csv.DictReader(io.StringIO(r.stdout.strip()))
            for row in reader:
                if not row.get("ProcessId") or not row.get("Name"):
                    continue
                try:
                    memory_mb = round(int(row.get("WorkingSetSize") or 0) / (1024 * 1024), 2)
                except ValueError:
                    memory_mb = 0.0
                try:
                    pid = int(row.get("ProcessId"))
                except (ValueError, TypeError):
                    continue
                rows.append({
                    "name": row.get("Name") or "",
                    "pid": pid,
                    "cpu_percent": None,
                    "memory_mb": memory_mb,
                    "window_title": "",
                })
            rows.sort(key=lambda p: p.get("memory_mb", 0), reverse=True)
            return rows[:limit] if limit else rows
    except Exception:
        pass
    return _process_list_powershell(limit)


def _process_list_powershell(limit=None):
    script = (
        "Get-Process | Select-Object Id,ProcessName,WorkingSet64,CPU,MainWindowTitle "
        "| ConvertTo-Json -Compress"
    )
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return []
    rows = []
    if r.returncode != 0 or not r.stdout.strip():
        return rows
    try:
        data = json.loads(r.stdout)
    except ValueError:
        return rows
    if data is None:
        return rows
    if isinstance(data, dict):
        data = [data]
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            rows.append({
                "name": (item.get("ProcessName") or "") + ".exe",
                "pid": int(item.get("Id") or 0),
                "cpu_percent": None,
                "memory_mb": round(int(item.get("WorkingSet64") or 0) / (1024 * 1024), 2),
                "window_title": item.get("MainWindowTitle") or "",
            })
        except (ValueError, TypeError):
            continue
    rows.sort(key=lambda p: p.get("memory_mb", 0), reverse=True)
    return rows[:limit] if limit else rows


def _confirm_present(data):
    confirm = data.get("confirm")
    return confirm is True or str(confirm).lower() in {"true", "yes", "confirm", "kill"}


def _parse_command(data):
    command = data.get("command")
    if command:
        if isinstance(command, list):
            args = [str(part) for part in command if str(part)]
        else:
            args = shlex.split(str(command), posix=False)
    else:
        exe = data.get("path") or data.get("exe") or data.get("name")
        if not exe:
            raise ValueError("Missing command or path")
        extra = data.get("args", [])
        if isinstance(extra, str):
            extra_args = shlex.split(extra, posix=False)
        elif isinstance(extra, list):
            extra_args = [str(part) for part in extra]
        else:
            raise ValueError("args must be a string or list")
        args = [str(exe)] + extra_args
    if not args:
        raise ValueError("Command is empty")
    return args


def _kill_with_psutil(data):
    targets = []
    current_pid = os.getpid()
    if data.get("pid") is not None:
        pid = int(data["pid"])
        if pid <= 4:
            raise ValueError("Refusing to kill a system-critical PID (<= 4)")
        targets.append(psutil.Process(pid))
    elif data.get("name"):
        wanted = str(data["name"]).lower()
        # Guard against killing Python processes by name (incl. versioned
        # interpreters like python312 / python3.12 / pyw).
        wanted_base = wanted[:-4] if wanted.endswith(".exe") else wanted
        if _is_python_interpreter(wanted_base):
            raise ValueError("Use pid when killing Python processes")
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                pname_base = pname[:-4] if pname.endswith(".exe") else pname
                if pname == wanted or pname_base == wanted_base:
                    targets.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    else:
        raise ValueError("Missing pid or name")

    killed = []
    for proc in targets:
        if proc.pid == current_pid:
            continue
        try:
            name = proc.name()
            proc.kill()
            killed.append({"pid": proc.pid, "name": name})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return killed


def _kill_fallback(data):
    if data.get("pid") is not None:
        pid = int(data["pid"])
        if pid <= 4:
            raise ValueError("Refusing to kill a system-critical PID (<= 4)")
        if pid == os.getpid():
            return []
        r = subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip() or "taskkill failed")
        return [{"pid": pid, "name": ""}]
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Missing pid or name")
    base_name = name.lower()
    if base_name.endswith(".exe"):
        base_name = base_name[:-4]
    if _is_python_interpreter(base_name):
        raise ValueError("Use pid when killing Python processes")
    if any(c in name for c in ("*", "?", "/", "\\")):
        raise ValueError("Process name contains invalid characters")
    r = subprocess.run(["taskkill", "/IM", name, "/F"],
                       capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or "taskkill failed")
    return [{"pid": None, "name": name}]


def _kill_tree_with_psutil(data):
    roots = []
    current_pid = os.getpid()
    if data.get("pid") is not None:
        pid = int(data["pid"])
        if pid <= 4:
            raise ValueError("Refusing to kill a system-critical PID (<= 4)")
        if pid == current_pid:
            raise ValueError("Refusing to kill the CoAgent server process")
        roots.append(psutil.Process(pid))
    elif data.get("name"):
        wanted = str(data["name"]).lower()
        wanted_base = wanted[:-4] if wanted.endswith(".exe") else wanted
        if _is_python_interpreter(wanted_base):
            raise ValueError("Use pid when killing Python processes")
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                pname_base = pname[:-4] if pname.endswith(".exe") else pname
                if pname == wanted or pname_base == wanted_base:
                    roots.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    else:
        raise ValueError("Missing pid or name")

    # Children-before-parents to avoid orphan re-parenting during the sweep.
    ordered = []
    seen = set()
    for root in roots:
        try:
            descendants = root.children(recursive=True)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            descendants = []
        for proc in list(descendants) + [root]:
            if proc.pid in seen:
                continue
            if proc.pid <= 4 or proc.pid == current_pid:
                continue
            seen.add(proc.pid)
            ordered.append(proc)

    killed = []
    for proc in ordered:
        try:
            name = proc.name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            name = ""
        try:
            proc.kill()
            killed.append({"pid": proc.pid, "name": name})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return killed


def _kill_tree_fallback(data):
    if data.get("pid") is not None:
        pid = int(data["pid"])
        if pid <= 4:
            raise ValueError("Refusing to kill a system-critical PID (<= 4)")
        if pid == os.getpid():
            return []
        r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip() or "taskkill failed")
        return [{"pid": pid, "name": ""}]
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Missing pid or name")
    base_name = name.lower()
    if base_name.endswith(".exe"):
        base_name = base_name[:-4]
    if _is_python_interpreter(base_name):
        raise ValueError("Use pid when killing Python processes")
    if any(c in name for c in ("*", "?", "/", "\\")):
        raise ValueError("Process name contains invalid characters")
    r = subprocess.run(["taskkill", "/IM", name, "/T", "/F"],
                       capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or "taskkill failed")
    return [{"pid": None, "name": name}]


def _set_priority_psutil(pid, priority):
    priority_key = str(priority).lower().replace(" ", "_").replace("-", "_")
    mapping = {
        "idle": "IDLE_PRIORITY_CLASS",
        "below_normal": "BELOW_NORMAL_PRIORITY_CLASS",
        "normal": "NORMAL_PRIORITY_CLASS",
        "above_normal": "ABOVE_NORMAL_PRIORITY_CLASS",
        "high": "HIGH_PRIORITY_CLASS",
        "realtime": "REALTIME_PRIORITY_CLASS",
    }
    if priority_key not in mapping:
        raise ValueError("Invalid priority")
    priority_class = getattr(psutil, mapping[priority_key], None)
    if priority_class is None:
        raise ValueError("Process priority classes are only supported on Windows")
    proc = psutil.Process(int(pid))
    proc.nice(priority_class)
    return priority_key


def _set_priority_fallback(pid, priority):
    priority_key = str(priority).lower().replace(" ", "").replace("-", "")
    mapping = {
        "idle": "Idle",
        "belownormal": "BelowNormal",
        "normal": "Normal",
        "abovenormal": "AboveNormal",
        "high": "High",
        "realtime": "RealTime",
    }
    if priority_key not in mapping:
        raise ValueError("Invalid priority")
    script = f"$p = Get-Process -Id {int(pid)}; $p.PriorityClass = '{mapping[priority_key]}'"
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                       capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or "priority update failed")
    return mapping[priority_key]


def _resources_psutil():
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(os.path.abspath(os.sep))
    return {
        "psutil": True,
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "memory": {
            "total_mb": round(mem.total / (1024 * 1024), 2),
            "available_mb": round(mem.available / (1024 * 1024), 2),
            "used_percent": mem.percent,
        },
        "disk": {
            "total_mb": round(disk.total / (1024 * 1024), 2),
            "free_mb": round(disk.free / (1024 * 1024), 2),
            "used_percent": disk.percent,
        },
        "process_count": len(psutil.pids()),
        "boot_time": int(psutil.boot_time()),
        "timestamp": int(time.time()),
    }


def _resources_fallback():
    script = (
        "$os = Get-CimInstance Win32_OperatingSystem; "
        "$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1; "
        "$disk = Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='C:'\"; "
        "[pscustomobject]@{"
        "CpuLoad=$cpu.LoadPercentage;"
        "TotalMemKb=$os.TotalVisibleMemorySize;"
        "FreeMemKb=$os.FreePhysicalMemory;"
        "DiskSize=$disk.Size;"
        "DiskFree=$disk.FreeSpace;"
        "ProcessCount=(Get-Process).Count"
        "} | ConvertTo-Json -Compress"
    )
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as e:
        return {"psutil": False, "error": str(e) or "resource query failed"}
    if r.returncode != 0 or not r.stdout.strip():
        return {"psutil": False, "error": (r.stderr or r.stdout).strip() or "resource query failed"}
    try:
        data = json.loads(r.stdout)
    except ValueError as e:
        return {"psutil": False, "error": f"resource query returned non-JSON: {e}"}
    total_mem = int(data.get("TotalMemKb") or 0) * 1024
    free_mem = int(data.get("FreeMemKb") or 0) * 1024
    disk_size = int(data.get("DiskSize") or 0)
    disk_free = int(data.get("DiskFree") or 0)
    return {
        "psutil": False,
        "cpu_percent": float(data.get("CpuLoad") or 0),
        "memory": {
            "total_mb": round(total_mem / (1024 * 1024), 2),
            "available_mb": round(free_mem / (1024 * 1024), 2),
            "used_percent": round(max(0.0, min(100.0, (1 - free_mem / total_mem) * 100)), 2) if total_mem else 0,
        },
        "disk": {
            "total_mb": round(disk_size / (1024 * 1024), 2),
            "free_mb": round(disk_free / (1024 * 1024), 2),
            "used_percent": round(max(0.0, min(100.0, (1 - disk_free / disk_size) * 100)), 2) if disk_size else 0,
        },
        "process_count": int(data.get("ProcessCount") or 0),
        "timestamp": int(time.time()),
    }


def _kill_error_response(e):
    if HAS_PSUTIL and isinstance(e, psutil.NoSuchProcess):
        return jsonify({"error": str(e)}), 404
    if HAS_PSUTIL and isinstance(e, psutil.AccessDenied):
        return jsonify({"error": str(e)}), 403
    if isinstance(e, RuntimeError):
        return jsonify({"error": str(e)}), 500
    return jsonify({"error": str(e)}), 400


def _filter_processes(processes, name=None, sort="mem", limit=None, fields=None):
    """Apply name filter -> sort -> limit -> field projection to a process list."""
    if name:
        needle = str(name).lower()
        processes = [p for p in processes if needle in str(p.get("name") or "").lower()]
    sort = (sort or "mem").lower()
    key_map = {"mem": "memory_mb", "memory": "memory_mb", "cpu": "cpu_percent",
               "name": "name", "pid": "pid"}
    sort_key = key_map.get(sort, "memory_mb")
    reverse = sort not in ("name", "pid")
    processes = sorted(processes, key=lambda p: p.get(sort_key) or 0, reverse=reverse)
    if limit is not None:
        processes = processes[:limit]
    if fields:
        keep = [f.strip() for f in str(fields).split(",") if f.strip()]
        if keep:
            processes = [{k: p.get(k) for k in keep if k in p} for p in processes]
    return processes


def register_routes(app, state, require_auth):
    @app.route("/process/list", methods=["GET"])
    @require_auth
    def route_process_list():
        try:
            from flask import request
            limit = request.args.get("limit")
            try:
                limit = min(max(int(limit), 1), 1000) if limit else None
            except (TypeError, ValueError):
                return jsonify({"error": "limit must be an integer", "code": "BAD_LIMIT"}), 400
            processes = _process_list_psutil() if HAS_PSUTIL else _process_list_wmic()
            processes = _filter_processes(
                processes,
                name=request.args.get("name"),
                sort=request.args.get("sort", "mem"),
                limit=limit,
                fields=request.args.get("fields"),
            )
            return jsonify({"processes": processes, "count": len(processes),
                            "psutil": HAS_PSUTIL, "sort": request.args.get("sort", "mem")})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/process/kill", methods=["POST"])
    @require_auth
    def route_process_kill():
        data = _json_body()
        if "confirm" not in data or not _confirm_present(data):
            return jsonify({"error": "confirm field required"}), 400
        try:
            killed = _kill_with_psutil(data) if HAS_PSUTIL else _kill_fallback(data)
            return jsonify({"status": "ok", "killed": killed, "count": len(killed)})
        except Exception as e:
            return _kill_error_response(e)

    @app.route("/process/kill-tree", methods=["POST"])
    @require_auth
    def route_process_kill_tree():
        data = _json_body()
        if "confirm" not in data or not _confirm_present(data):
            return jsonify({"error": "confirm field required"}), 400
        try:
            killed = _kill_tree_with_psutil(data) if HAS_PSUTIL else _kill_tree_fallback(data)
            return jsonify({"status": "ok", "killed": killed, "count": len(killed), "best_effort": True})
        except Exception as e:
            return _kill_error_response(e)

    @app.route("/process/start", methods=["POST"])
    @require_auth
    def route_process_start():
        data = _json_body()
        hit = idempotency_replay(data)
        if hit:
            return jsonify(hit[0]), hit[1]
        try:
            args = _parse_command(data)
            cwd = _sanitize_path(data["cwd"]) if data.get("cwd") else None
            # Optional wait_for_window: seconds to poll for the launched
            # process's real top-level window (handles UWP/launcher stubs
            # where the window PID differs from the spawned PID).
            wait_for_window = 0
            if data.get("wait_for_window") is not None:
                try:
                    wait_for_window = max(0.0, float(data["wait_for_window"]))
                except (TypeError, ValueError):
                    return jsonify({"error": "wait_for_window must be a number of seconds"}), 400
            gov = get_governor()
            app_name = args[0] if args else ""
            allowed, reason = gov.check_app(app_name)
            if not allowed:
                gov.record_block("process_start", app_name, reason)
                return jsonify({"error": reason}), 403
            allowed, reason = gov.check_budget("process_start")
            if not allowed:
                gov.record_block("process_start", app_name, reason)
                return jsonify({"error": reason}), 429
            before = _snapshot_top_windows() if wait_for_window > 0 else None
            proc = subprocess.Popen(args, cwd=cwd, shell=False)
            payload = {"status": "started", "pid": proc.pid, "command": args}
            if wait_for_window > 0:
                win = _find_window_after_launch(before, proc.pid, _launched_name(args), wait_for_window)
                if win:
                    payload["window"] = win
                else:
                    payload["window"] = None
                    payload["window_reason"] = (
                        f"No new top-level window appeared for process {proc.pid} "
                        f"within {wait_for_window}s"
                    )
            key = idempotency_key(data)
            if key:
                idempotency_store(key, payload, 200)
            return jsonify(payload)
        except Exception as e:
            return jsonify({"error": str(e)}), 400

    @app.route("/process/priority", methods=["POST"])
    @require_auth
    def route_process_priority():
        data = _json_body()
        if data.get("pid") is None:
            return jsonify({"error": "Missing pid"}), 400
        if not data.get("priority"):
            return jsonify({"error": "Missing priority"}), 400
        try:
            pid = int(data["pid"])
        except (TypeError, ValueError):
            return jsonify({"error": "pid must be an integer"}), 400
        if pid == os.getpid():
            return jsonify({"error": "Refusing to change priority of the CoAgent server process"}), 400
        try:
            priority = (_set_priority_psutil(pid, data["priority"])
                        if HAS_PSUTIL else _set_priority_fallback(pid, data["priority"]))
            return jsonify({"status": "ok", "pid": pid, "priority": priority})
        except Exception as e:
            return jsonify({"error": str(e)}), 400

    @app.route("/process/resources", methods=["GET"])
    @require_auth
    def route_process_resources():
        try:
            return jsonify(_resources_psutil() if HAS_PSUTIL else _resources_fallback())
        except Exception as e:
            return jsonify({"error": str(e), "psutil": HAS_PSUTIL}), 500
