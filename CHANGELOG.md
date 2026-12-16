# Changelog

All notable changes to CoHands are documented here. Versions follow
`MAJOR.MINOR.PATCH`; every published change bumps `VERSION` (read at runtime by
all modules and surfaced at the `/version` endpoint).

## [8.56.68] - 2026-12-16

### Changed

- **CoHands branding (desktop):** renamed the user-facing product name from
  "Hermes CoAgent" to "CoHands" — the central `AGENT_NAME`, tray tooltip, the
  Win32 overlay window class names (glow, cursor skin, ghost cursor, narrator,
  HUD), the "Controlled by …" banner, dashboard/API-docs/onboarding titles, the
  MCP bridge title/instructions, and the CLI/installer descriptions. Install-dir
  paths stay "Hermes CoAgent" (functional — the folder hasn't moved yet).

## [8.56.67] - 2026-12-16

### Changed

- **Privacy scrub (public repo):** removed the operator's name (display name and
  lowercase agent id → `human`), replaced a hardcoded LAN IP with a placeholder,
  replaced the bridge domain with `<your-bridge-host>`, and de-branded the phone
  model. No tokens, keys, emails, device IDs, or WiFi credentials were ever in
  the repo or its history. Added `backups/` to `.gitignore`.

## [8.56.66] - 2026-12-16

### Fixed

- **Cursor skin now shows while an agent drives** — it was only activating on a
  presence claim, so the bridge driving as `echo` (no claim) never swapped
  the operator's cursor. The central activity hook now calls
  `routes_cursor_skin.note_activity(agent)` alongside the glow, and a new idle
  watchdog restores the operator's cursor ~8s after the agent stops driving. Skips
  `unknown` (no X-Agent) and `human`.

## [8.56.65] - 2026-12-16

### Changed

- **Cursor V2**: agent cursor skin enlarged to 128px with a color ring at the
  hot-spot, soft glow + drop shadow, click ripple (left-button down transition),
  and a fading drag trail. `echo` now maps to a solid "fox" orange (255,140,26)
  instead of rainbow. The ghost cursor now tracks the real pointer at ~60fps
  (GetCursorPos) instead of 0.5s steps, and still honors `/ghost/move` +
  `/ghost/intent` targets.
- `/help` catalog now documents the presence, cursor, ghost, narrator, glide,
  `/do`, and `/kb` endpoints (Agent Presence & Cursor + Narrator & Teammate
  groups).

## [8.56.64] - 2026-12-14

### Fixed

- Presence guard: input with NO `X-Agent` header is now allowed (never locked as
  "unknown"). Turn-taking only applies to callers that declare an agent, so legacy
  helpers/scripts that don't send the header can drive again.

## [8.56.63] - 2026-12-14

### Fixed

- Cursor skin stays on for the WHOLE drive: overlay thread re-hides the real cursor
  (via `GetCursorInfo` flags) whenever `SetCursorPos` (mouse/glide/input) re-shows it.
- Presence guard: the bridge `_call` and the app `coagent_call` now send the `X-Agent`
  header so the presence holder's own input is no longer rejected as 409 AGENT_BUSY.
  Added `echo` → rainbow to `AGENT_COLORS`.

## [8.56.62] - 2026-12-14

### Added

- `POST /mouse/glide {x,y,duration_ms,easing}` — server-side 60fps cursor motion with
  easing (linear/ease_in/ease_out/ease_in_out), SSE `ghost_move` follow (~15Hz),
  emergency-stop cancellation.
- Cursor skin (`routes_cursor_skin.py`): 96px (3x) colored agent cursor replaces the
  real cursor while an agent holds presence, restore on release. Auto-tied to
  presence claim/release; `ShowCursor` count-balanced; rainbow animation for muse/echo.

## [8.56.61] - 2026-12-14

### Changed

- Visibility fixes (per the operator): narrator bubble anchored to the PRIMARY monitor's
  top-center (was straddling the two-monitor seam on the 5120-wide virtual desktop),
  bigger/bolder white text, more-opaque fill, thicker 4px border; ghost marker ~1.6x
  bigger with a full-opacity fill + white outline ring.

## [8.56.60] - 2026-12-14

### Changed

- Narrator bubble redesign (per the operator): pill-shaped (radius = half-height),
  soft per-agent neon halo (4 stacked rings), 3px accent border, more padding
  (~24px), agent tag as a filled tint pill-badge with luminance-matched text,
  and the tint blended 15% into the bubble fill.

## [8.56.59] - 2026-12-14

### Changed

- `/kb` guide extended with narrator + ghost golden paths (narrate, narrator_state,
  narrator_interrupt, ghost_move, ghost_intent, ghost_state) plus pitfalls for the
  SSE event stream and the presence-gated ghost dimming.

## [8.56.58] - 2026-12-14

### Added

- Ghost cursor piece 3 (built by Claude per `docs/ghost-cursor-spec.md`):
  - Presence/turn-taking integration: only the presence-holder's ghost renders
    active; non-holders' ghosts render dimmed (~45% alpha). `POST /ghost/show {agent}`,
    `POST /ghost/hide {agent}` tied to claim/release; `GET /ghost/state` now reports
    `holder` + `active`. Completes the ghost-cursor spec.

## [8.56.57] - 2026-12-14

### Added

- Live narrator, pieces 3-5 (built by Claude per `docs/narrator-spec.md`):
  - Voice TTS: `POST /narrate/speak {text,voice?}` (reuses `routes_voice._speak_text`,
    silent fallback if no engine), `POST /narrate/mute`, `POST /narrate/unmute`.
  - Interrupt/redirect: `POST /narrate/interrupt` (cooperative-cancel flag + propagates
    to `emergency_stop`), `POST /narrate/redirect`, `GET /narrate/state`.
  - Back-and-forth: `POST /narrate/reply` (the operator's reply + SSE `narrator_reply`).

## [8.56.56] - 2026-12-14

### Added

- Ghost cursor co-pilot, pieces 1-2 (built by Claude per `docs/ghost-cursor-spec.md`):
  - `routes_ghost.py` — a transparent click-through overlay window rendering a
    per-agent-colored cursor marker (dot + crosshair + agent label), multi-monitor
    aware, reusing the glow overlay pattern (no tkinter).
  - `POST /ghost/move {x,y,monitor?}`, `POST /ghost/intent {x,y,action,label}`,
    `POST /ghost/clear`, `GET /ghost/state`; SSE `ghost_move`/`ghost_intent`/
    `ghost_show`/`ghost_hide`. Added `ghost_cursor` capability flag.

### Fixed

- Systemic ctypes audit: bound `.argtypes`/`.restype` on 28 more callback/handle
  call sites across 21 files (EnumWindows/EnumDisplayMonitors/SetWinEventHook/
  SetWindowsHookEx/etc.) — the same truncated-64-bit-pointer crash class as the
  glow fix, now eliminated repo-wide.

## [8.56.55] - 2026-12-14

### Added

- Live narrator, pieces 1-2 (built by Claude per `docs/narrator-spec.md`):
  - `POST /narrate {agent, what, why}` — push a narration entry + SSE-broadcast
    `narration`; agent defaults from `X-Agent`.
  - `GET /narrate/history?limit=50`, `GET /narrate/current`.
  - On-screen ctypes bubble (no tkinter): `POST /narrate/show`, `POST /narrate/hide`,
    `GET /narrate/bubble`; per-agent tint from `routes_presence.AGENT_COLORS`,
    click-through, auto-hides after 8s. Added `narrator` capability flag.

## [8.56.54] - 2026-12-14

### Fixed

- Second native crash (0xc0000005 "unknown module" access violation, taking the
  server down on glow start): `glow_border._get_monitors` called
  `EnumDisplayMonitors` with a `MONITORENUMPROC` callback but no `argtypes`, so
  ctypes truncated the 64-bit callback pointer and Windows jumped to a garbage
  address. Bound the full 4-arg signature (same class of bug as the
  session-monitor fix in 8.56.50).

## [8.56.53] - 2026-12-14

### Fixed

- Native crash (the recurring `pythonw.exe` → `tcl86t.dll` 0x80000003 that was
  taking the server down every ~10 min): the glow "Controlled by" banner ran
  `tk.Tk()` + `mainloop()` in a non-main daemon thread — tkinter is not
  thread-safe, so tcl86t.dll hit a breakpoint and killed the whole process on
  every glow start. Disabled the tkinter banner (the ctypes glow border is the
  on-screen indicator; Stop stays available via `POST /glow/stop`).

## [8.56.52] - 2026-12-14

### Added

- `/kb` guide extended with the new endpoints (run_command, claim_input,
  who_is_active, subscribe_events) plus pitfalls for SSE streaming and the 409
  AGENT_BUSY turn-taking signal.
- `docs/narrator-spec.md` — the live-narrator build spec for Claude (5 pieces,
  API shapes, integration rules, acceptance criteria).

## [8.56.51] - 2026-12-14

### Fixed

- SSE `/events` 500 under waitress: `sse_stream_response` set the hop-by-hop
  `Connection: keep-alive` header, which PEP 3333 forbids a WSGI app from
  setting — waitress raised `AssertionError`, turning the stream into a 500.
  Removed the header; the endpoint now streams under the production server.

## [8.56.50] - 2026-12-14

### Fixed

- Session-monitor native-handle bug: `CreateWindowExW` had `restype` but no
  `argtypes`, so ctypes coerced the 64-bit `hInstance` (HMODULE) to a 32-bit
  c_int and the monitor thread died at startup with "argument 11: int too long
  to convert". Bound the full 12-arg signature so handles pass as 64-bit
  pointers — session-change monitoring now initializes correctly.

## [8.56.49] - 2026-12-14

### Added

- Command runner: `POST /run {command, timeout, cwd}` with a safe default
  allowlist (dir/echo/ipconfig/whoami/...) overridable via `run_allowlist.json`;
  non-allowlisted commands require `approve:true` (403 APPROVAL_REQUIRED
  otherwise); bounded output. `GET /run/allowlist`. Added `command_runner`
  capability flag.
- Wired typed events into the EXISTING `/events` SSE stream (which already
  existed in routes_media via `shared.sse_broadcast`): presence claim/release
  and command_finished now broadcast, so agents can react instead of poll.

## [8.56.48] - 2026-12-14

### Fixed

- Restart reliability: `/healer/restart` now triggers the proven-reliable
  `CoAgentRelaunch` scheduled task (same path the tray icon and manual recovery
  use) instead of the flaky spawn-then-exit `subprocess.Popen` handoff, with the
  old direct spawn kept as a fallback. Restart marker eta raised to 15s to match
  the slower task path.

## [8.56.47] - 2026-12-14

### Added

- Multi-agent presence + input turn-taking: agents identify via an
  `X-Agent: muse|hermes|claude` header (stashed in `g.agent`, distinct glow
  color per agent). `GET /presence`, `POST /presence/claim {agent,intent,ttl}`,
  `POST /presence/release`, `GET /presence/agents`. Input-driving calls from a
  non-holder return `409 AGENT_BUSY {holder,intent,eta}`; read-only calls are
  always allowed; the operator (`X-Agent: human`) or `?force=true` overrides.
  Claims auto-expire on idle (ttl). Added `presence` capability flag.

## [8.56.46] - 2026-12-14

### Fixed

- Restart handoff race: `acquire_single_instance_lock` now retries the
  "already running" port check for ~3s (0.5s backoff) before conceding, so the
  healer's spawn-then-exit restart no longer loses the race against the old
  process's still-bound port. `_spawn_restart` also logs the new process PID.

## [8.56.45] - 2026-12-14

### Added

- Agent guide (`/agent/guide` and `/kb`): machine-readable golden paths +
  latency rules + pitfalls, versioned, so a fresh agent gets proficiency in one
  call instead of crawling the route map.
- Intent dispatcher (`/do`): maps common intents (`create_folder`, `write_file`,
  `read_file`, `list_dir`, `move_file`, `copy_file`, `trash_file`, `undo`,
  `click`, `type_text`, `press_keys`, `launch_app`) to the safe underlying
  endpoint over loopback (so all auth/guards/rate-limit apply), with `dry_run`
  passthrough and an `X-Dispatched-To` header. `GET /do/intents` lists them.
  Added `agent_guide` and `intent_do` capability flags.

## [8.56.44] - 2026-12-14

### Added

- First-class file operations (teammate feature): `/file/mkdir`, `/file/move`,
  `/file/copy`, `/file/trash` (soft-delete to `.trash`), `/file/undo`,
  `/file/undo-history`. Every mutating op enforces a path allowlist (default
  Desktop/Documents/Downloads, overridable via `file_ops_allowlist.json`),
  supports `dry_run:true`, and appends to an undo log (last 200 entries, undo
  reverses mkdir/move/copy/trash). Added `file_ops` capability flag.
- Restart resilience: `X-CoAgent-Version` header on every response; a restart
  marker (written before the healer restart, cleared on startup) makes
  `/health` and `/health/score` return `503 + Retry-After` with
  `restarting/eta_seconds/retry_after` during the handoff window instead of a
  silent drop.

## [8.56.43] - 2026-12-14

### Changed

- Narrowed the glow overlay auto-trigger from "all mutating calls" to an
  allowlist of input-driving endpoints: `/mouse/*`, `/key/*`, `/input/send`,
  `/chain`, `/act`, `/process/*`, and `/uia/click*`. Read-only/non-input calls
  (OCR, screen, window/list, clipboard, session, etc.) no longer trigger the
  glow. Idle watchdog behavior unchanged.

## [8.56.42] - 2026-12-14

### Added

- Activity-based glow overlay (Claude Cowork style): mutating control calls
  (POST/PUT/DELETE/PATCH on non-excluded paths) now auto-show the full-screen
  rainbow border via a centralized `after_request` hook that calls
  `glow_border.note_activity()`. A watchdog thread hides the border after
  `idle_timeout` (default 10s, configurable) of no activity. The glow stays
  multi-monitor and click-through; `auto:false` in `glow_config.json` disables
  the auto-trigger entirely. Added `glow_overlay` to the `/capabilities` flags.

## [8.56.41] - 2026-12-14

### Changed

- O4 batch 1: added `shared._capture_screen(region=None)` — canonical screen
  capture (mss primary → monitors[1] fallback → PIL ImageGrab fallback → RGB,
  optional crop; heavy imports deferred to call time). Migrated
  `routes_finder._fresh_screenshot` and `routes_diff._capture_image` to delegate
  to it. The remaining capture variants (cv2-output, DXCam, region/window-aware,
  None-returning `diff_capture`) are intentionally left distinct.

## [8.56.40] - 2026-12-14

### Changed

- O2: split `routes_auto.py` (16,305 lines) — the 120-tool `TOOLS` metadata
  dict (pure data, ~1,830 lines) now lives in `routes_auto_tools.py`, imported
  by `routes_auto.py` (now 14,476 lines). The per-tool action handlers and the
  `_ACTIONS` route table stay in `routes_auto.py`. No behavior change; metadata
  is now independently maintainable/regenerable.

## [8.56.39] - 2026-12-14

### Changed

- O3 dedupe batch 3: consolidated 21 more identical helper copies into shared.py —
  `_auth_blueprint` (×10), `_find_powershell` (×5), `_find_ffmpeg` (×3),
  `_clamp_int` (×3). Variant implementations (pwsh-first `_find_powershell`,
  explicit-path `_find_ffmpeg`, and field-arg `_clamp_int`) were left in place.

## [8.56.38] - 2026-12-14

### Changed

- O3 dedupe batch 2: consolidated 22 `_windows_only` helpers into one
  parameterized `shared._windows_only(detail=None, what=None)`. The 11 distinct
  subsystem messages are preserved via the `what` argument ("clipboard backend",
  "input backend", "ConPTY", "desktop icon layout", "file dialog backend",
  "UserNotificationListener", "Credential Manager", "Hyper-V", "WSL"); call sites
  pass `what=` so clients still see which subsystem is Windows-only. `detail` is
  now uniformly `str(detail)[:300]` (was inconsistently raw/truncated across
  variants). 12 generic no-arg variants collapsed to the no-`what` default.

## [8.56.37] - 2026-12-14

### Changed

- O3 dedupe batch 1: consolidated 16 behaviorally-identical `_error` helper
  definitions (spread across routes_agent, routes_browser, routes_browser_final,
  routes_bypass, routes_camofox, routes_config, routes_deploy, routes_deps,
  routes_google, routes_obsidian, routes_omniparser, routes_phone, routes_plugins,
  routes_stealth_browser, routes_toast, routes_wol) into one `shared._error`.
  Each module's local `def _error` now imports the shared helper; behavior is
  unchanged. Left routes_annotate's distinct `_error` (standard-envelope shape)
  untouched.

## [8.56.36] - 2026-12-14

### Changed

- Cleanup pass (R1-R3): deleted dead files `patch_playwright.py` and
  `scripts/_consolidate_auto.py` (zero references; superseded); removed two
  stale `/help` entries that documented non-existent endpoints (`/ocr/click`,
  `/uia/click_by_name`); fixed four `/help` `path` fields that wrongly embedded
  query strings (`/help`, `/audit/log`, `/file/watch/changes`, `/clipboard/get`).
- Added persistent per-path hit counters: `shared.record_endpoint_hit` /
  `get_persistent_hits` accumulate hit counts in `endpoint_hits.json` (30s
  debounced flush, survives restarts), and `GET /metrics/hits` exposes them so
  future dead-endpoint audits have real usage data instead of cold in-memory
  counters.

## [8.56.35] - 2026-12-14

### Added

- Centralized legacy error-envelope normalizer: an `after_request` hook now
  guarantees every JSON error response (status >= 400) carries the standard
  `{ok:false, error, code, http}` shape. Legacy handlers that return
  `jsonify({"error": ...})` directly are auto-normalized — `code` is derived
  from a slugified error message (fallback `HTTP_<status>`), `http` mirrors the
  status, a bare `message` key is renamed to `error`, and `ok:false` is
  prepended. Success bodies, non-JSON responses, and already-standard envelopes
  are left untouched. This sweeps ~600 hand-rolled error sites in one place
  instead of editing each call site.

## [8.56.34] - 2026-12-14

### Added

- `/ocr/read` accepts `region: {x, y, width, height}`: crops the capture
  before OCR and offsets all returned word/line coordinates back to full-screen
  space, so `tie_to_uia` stays correct and payload/latency drops on large
  desktops.
- `/diff/compare` now also returns `tiles` — per-changed-region base64-PNG
  crops of the current frame (matching the `regions` bounding boxes), in
  addition to the existing diff image and region list.
- `/chain` returns a 400 `MISSING_ACTIONS` (with a "did you mean 'steps'?"
  hint) when the `actions` key is absent, instead of silently running zero
  steps.

## [8.56.33] - 2026-12-14

### Added

- `/chain` accepts `dry_run: true`: validates every step (preflight guard,
  foreground guard, trivial-keystroke block, known action type) without
  executing, and returns a per-step would-do/would-block plan with a reason.
- `/docs.json` (OpenAPI 3.0 export) is now dynamic: every route in the app's
  URL map that isn't hand-documented is auto-added as a path entry, so the
  exported spec and Swagger UI no longer go stale as endpoints are added.

## [8.56.32] - 2026-12-14

### Fixed

- `/capabilities` feature-flag list is no longer stale: added the flags for
  every feature shipped in 8.56.19–8.56.31 (`rate_limit_headers`,
  `wait_for_condition`, `echo`, `structured_ocr`, `session_snapshot_restore`,
  `audit_log`, `macro_replay_verify`, `clipboard_redaction`, `file_watch`,
  `screen_monitors`, `health_score`, `capabilities_compact`).
- Standard error envelope applied to the hand-rolled errors in the new
  session-restore and file-watch routes (`code` + `http` added alongside
  `ok:false`/`error`), matching the global handlers and `/wait`.

## [8.56.31] - 2026-12-14

### Added

- `GET /health/score`: single-call health summary — uptime, version, error
  rate, aggregate latency percentiles (p50/p90/p99), rate-limit state, and an
  aggregate 0-100 score (100 minus error-rate and latency penalties). Read-only
  and unauthenticated like `/health`/`/ping`.
- `GET /capabilities?compact=true`: lean capability shape that omits the
  `groups` manifest, returning `{capabilities, capability_count, group_count}`.

## [8.56.30] - 2026-12-14

### Added

- File watch / change events (`routes_filewatch`): poll a folder for
  added/modified/deleted files with a monotonic sequence number for incremental
  reads. `POST /file/watch` (start), `GET /file/watch` (list),
  `DELETE /file/watch/<id>` (stop), `GET /file/watch/changes?watch&since`
  (poll), and `POST /file/watch/wait` (block until a change — pairs with the
  `/wait` semantics). Polling-based, no external deps; bounded (32 watches,
  500-change ring buffer per watch).
- `GET /screen/monitors`: enumerate physical monitors (name, primary flag,
  rect, work area) with a 1-based index matching `/screen?monitor=N` /
  `/screen/hash?monitor=N`, plus the combined virtual-desktop rect. Completes
  multi-monitor awareness alongside the existing per-monitor etag/hash.

## [8.56.29] - 2026-12-14

### Added

- `/macro/replay/<name>` now accepts `verify` for inline verification:
  `verify: true` replays synchronously and compares screen hashes before/after
  (returns `verified` + `evidence`), `verify: "text"` additionally OCR-checks
  for that text after replay. Without `verify`, the existing fire-and-forget
  behavior is unchanged.
- `/clipboard/get` redacts secret-looking text (OpenAI/Anthropic keys, GitHub/
  GitLab PATs, Slack tokens, AWS/Google keys, JWTs, PEM private keys) by
  default; pass `?reveal=true` to see raw values. Response carries `redacted`.
- `/clipboard/set` caps plain-text writes at 1,000,000 chars (413 on overflow).

## [8.56.28] - 2026-12-14

### Added

- `POST /session/restore`: restore window layout from a snapshot keyed on
  (proc, title). `dry_run: true` (default) returns the plan only — matched and
  unmatched windows plus per-window actions (move/resize/minimize/maximize/
  restore/focus/noop) — without touching anything. `dry_run: false` executes
  the plan (ShowWindow / SetWindowPos with SWP_NOZORDER|SWP_NOACTIVATE /
  SetForegroundWindow) and reports execution counts.
- Action audit log (`routes_audit`): a bounded in-memory ring buffer of
  mutating requests (POST/PUT/DELETE/PATCH), recorded via an after-request hook
  with id, timestamp, method, path, status, request_id, and latency. Request
  bodies are sanitized (sensitive keys redacted, values truncated). Read via
  `GET /audit/log` (or `?since=<id>` for incremental polling), clear via
  `POST /audit/log/clear`.

## [8.56.27] - 2026-12-14

### Added

- `GET /session/snapshot`: read-only snapshot of the open desktop — foreground
  window, top-level windows (z-order, rect, minimized/maximized/foreground
  flags, process name), and unique window-owning apps. No side effects; the
  read half of a future save/restore. Reuses the existing `/session/*` module.
- `/ocr/read` now accepts `line_mode: "y_overlap"` which groups words into
  lines by vertical overlap instead of tesseract's coarse `line_num`.

## [8.56.26] - 2026-12-14

### Added

- `POST /ocr/read` now: (1) exposes tesseract `block_num` on each word as
  `block`, and (2) accepts `tie_to_uia: true` which enriches every word with a
  `uia` field = the smallest UIA element whose bounding rect contains the word
  center (name, control_type, automation_id, class_name, bounds), or null when
  no element contains it. Additive and off by default.

## [8.56.25] - 2026-12-14

### Added

- `POST /ocr/read`: structured full-screen OCR. Returns every word with its
  bounding box (`bounds`), center, confidence, and line number, plus line-level
  aggregation (words grouped by tesseract `line_num`, joined text, and a merged
  line bounding box). Fills the gap where `/ocr/find` only surfaced boxes for a
  search needle. Backend = tesseract via pytesseract `image_to_data` DICT.

## [8.56.24] - 2026-12-14

### Added

- `GET /echo` (and POST): diagnostic endpoint returning the request id, the
  server's view of the request headers (Authorization/cookie/token headers
  redacted), server time (UTC + epoch), uptime, and server-side latency — for
  tunnel/debug triage and log correlation. Also added an early
  `_assign_request_id` before-request hook so routes can read `g.request_id`.

## [8.56.23] - 2026-12-14

### Added

- `POST /wait`: unified server-side wait-for-condition endpoint. `condition`
  (`window` | `text` | `element`, inferred from fields if omitted) blocks until
  a window title/process (or foreground) matches, an OCR text substring appears,
  or a UIA element appears. Reuses existing OCR/UIA helpers and adds the
  previously-missing "window" condition. Returns `{ok, matched, elapsed_ms,
  condition, ...}` with the matched window/text/element.

## [8.56.22] - 2026-12-14

### Added

- Rate-limit headers: non-exempt responses now carry `X-RateLimit-Limit`,
  `X-RateLimit-Remaining`, and `X-RateLimit-Reset` so clients can back off
  politely instead of hammering into a 429.

## [8.56.21] - 2026-12-14

### Added

- Idempotency keys: `/mouse/click`, `/key/type`, `/key/press`, `/chain` and
  `/process/start` accept an `idempotency_key` body field or `Idempotency-Key`
  header. Repeating a key within 120s returns the stored result with
  `replayed: true` instead of re-executing — safe retries over a flaky tunnel.
- Request IDs: every response carries an `X-Request-Id` header (echoing a
  client-supplied `X-Request-Id`); error JSON bodies include the id inline for
  cross-log correlation.
- `/capabilities` endpoint: the existing routes_discover endpoint now also returns
  a `capabilities` feature-flag list (idempotency_keys, request_ids,
  verification_flags, etc.) alongside the grouped endpoint manifest, so clients
  can discover support without parsing full `/help`.

## [8.56.20] - 2026-12-14

### Changed

- Standard error shapes (piece 3): the global error handlers now return a
  consistent envelope `{ok: false, error, code, http}` for every unhandled
  4xx/5xx across all endpoints (codes: `BAD_REQUEST`, `UNAUTHORIZED`,
  `FORBIDDEN`, `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `PAYLOAD_TOO_LARGE`,
  `TOO_MANY_REQUESTS`, `INTERNAL_ERROR`). The existing `error`/`detail`/`path`/
  `method` fields are preserved. Documented in `/help` (`error_shape`) and
  README.

### Fixed

- `/help` auth documentation corrected (piece 4): the `exempt_paths` list now
  matches the actual auth-exempt routes; added a note that `/help` itself
  requires a Bearer token.

## [8.56.19] - 2026-12-14

### Added

- Verification flags on actions (piece 2): `/mouse/click`, `/key/type`,
  `/key/press`, and `/chain`/`/act` steps now accept an optional `verify` flag.
  When set, the response gains `verified` (bool) + `evidence` (`screen_changed`,
  before/after frame hashes, and `foreground_matches` when a
  `require_foreground_*` guard is present). `verify: {"text": "needle"}` on
  `type` additionally OCR-checks that the typed text actually landed
  (`text_present`). Backward compatible: omitting `verify` leaves the response
  shape exactly as before.

## [8.56.18] - 2026-12-14

### Added

- State diffing / ETag (piece 1): `/screen/base64` and `/screen` now carry an
  `etag` (sha256 of the frame) and honor `If-None-Match` → 304, so an agent can
  skip re-transferring an unchanged frame. New `GET /screen/hash` returns
  `{ok, etag, changed, width, height}` with no image bytes; `?since=<etag>`
  reports `changed` so a poll loop fetches `/screen/base64` only when the frame
  actually changed.

- `/window/list` now returns an `etag` and supports `?since=<etag>` → adds
  `changed` + `added`/`removed` diff (server keeps an LRU of recent window
  snapshots keyed by etag) plus `If-None-Match` → 304, instead of blind full
  re-reads.

## [8.56.17] - 2026-12-14

### Added

- `POST /chain` extended into a real batch endpoint: runs an ordered sequence
  of steps server-side (`click`/`move`/`type`/`hotkey`/`scroll`/`focus`/
  `screenshot`) in one call, returning per-step results in order plus a summary
  (`status`, `count`, `requested`, `failed`, `halted`). `halt_on_error:true`
  stops at the first failure. Per-step guards apply exactly as on the
  individual endpoints — `target` preflight, `require_foreground_*` foreground
  guard, and the `trivial_keystroke_blocked` rule for `type` — so batching does
  not bypass governance. `screenshot` steps reuse the `/screen/base64`
  `width`/`quality`/`region`/`monitor` params.

- `GET /process/list` gains `?name=` (substring), `?sort=` (`mem`/`cpu`/`name`/
  `pid`, default `mem`), `?limit=`, and `?fields=` projection (e.g.
  `name,pid,memory_mb`) to trim the token-heavy payload. Filter → sort → limit
  → project.

- `GET /help?compact=true` returns a flat `[{method, path, desc}]` one-liner
  list for token-lean discovery; the full catalog remains the default.

### Changed

- `/help`, OpenAPI, and README document the batch endpoint, process-list
  filters, and compact help.

## [8.56.16] - 2026-12-14

### Added

- `/help` (JSON + text) gains a `governance` section documenting every blocked
  reason an agent can hit on `/key/type` and `/key/press` — including
  `trivial_keystroke_blocked` (text of 5 chars or fewer refused before
  injection), the `require_foreground_title`/`require_foreground_pid` guards,
  the `target` preflight guards, and the scancode-unavailable 501 — each with
  an example response. README gains a matching "Input Governance" section.

### Fixed

- `/window/list` default view now also filters the desktop shell windows
  (`Progman` "Program Manager", `WorkerW`) and the Grass desktop helper window
  (`io.getgrass.desktop-siw`). `?all=true` is unchanged.

- Pre-existing `test_recipes.py` failure fixed: the
  `test_recipe_verify_run_verifies_each_step_before_proceeding` fake
  `_run_one_step` now accepts the `store` kwarg, so the full suite is green.

## [8.56.15] - 2026-12-14

### Added

- `GET /screen/base64` now accepts lightweight-screenshot query params while
  reusing the existing capture chain (no parallel path): `width` (downscale to
  max width, aspect preserved, never upscales), `quality` (1-100 → JPEG;
  omitted → PNG), `monitor` (index), and `region` (`x,y,width,height` crop,
  applied before width/quality). Response gains `width`/`height` (and
  `scaled`/`requested_width`/`region` when applicable); the no-transform case
  still returns the raw cached PNG bytes untouched. Invalid params return 400
  (`BAD_WIDTH`/`BAD_QUALITY`/`BAD_REGION`).

### Changed

- `POST /uia/find` (and `/uia/find-hybrid`) now prefer the top-level window
  over a title-bar child when `control_type` is a window (the
  `ApplicationFrameTitleBarWindow`-beats-`ApplicationFrameWindow` bug). A
  title-bar fallback match is flagged with a top-level `note`. Every UIA match
  now carries `element_info.confidence` (the match-cost `score` normalized to
  0.0-1.0); `score` semantics documented in `/help` and the OpenAPI docs.

### Fixed

- `/help`, OpenAPI docs, and README corrected for `/screen/base64` (it returns
  PNG by default, not JPEG) and documented the new query params + score
  semantics.

## [8.56.14] - 2026-12-14

### Added

- `POST /process/start` now accepts an optional `wait_for_window` (seconds,
  default 0 to preserve existing behavior). When set, it polls for a new
  top-level window from the launched process tree, matching by process-tree
  membership first and then by process name / window title (handles
  UWP/launcher-stub cases where the window PID differs from the spawned PID).
  Response gains `window: {hwnd, pid, title, rect}` on success, or
  `window: null` + `window_reason` when no window appears within the wait.

## [8.56.13] - 2026-12-14

### Fixed

- `/window/list` is now agent-friendly. Default returns only visible, on-screen,
  real top-level windows (taskbar/Alt-Tab recognizable) — invisible, minimized,
  titleless, zero-size, and helper-class windows (GDI+, DesktopWindowXamlSource,
  PopupHost, CoreWindow, Windows Input Experience, IME) are excluded. `?all=true`
  (or `?visible=false`) returns every enumerated window. Entries now carry
  `foreground`, `minimized`, `maximized`, `z_order`, and `class_name` alongside
  the existing `hwnd`/`pid`/`rect`/`title`/`visible`.

- README endpoint table reconciled against the live API: `/windows/list` →
  `/window/list`, `/windows/activate` kept (real media-module route), `/clipboard`
  → `/clipboard/get` + `/clipboard/set`, `/deploy/ngrok` → `/deploy/tunnel`,
  `/goal-runner/start|status` → `/copilot/goal` + `/copilot/goal/<goal_id>`,
  `/screen/png` → `/screen`.

### Added

- `/help` catalog expanded to cover every README-documented endpoint (Telemetry,
  Recordings, Power & Clipboard, AI Agent Gateway, Stealth, MCP Client, Skills,
  Governance, Browser Companion, Deploy, Recipes & Reminders).

- New test `tests/test_readme_paths.py` asserting every README table path exists
  in `/help`; new `tests/test_window_list.py` covering the default filter,
  `?all=true`, flags, and z-order (Win32 mocked).

## [8.56.12] - 2026-12-14

### Fixed

- `/window/focus` no longer reports `{"status": "ok", "foreground_matches": false}`.
  It now verifies with `GetForegroundWindow` and retries stronger activation
  (restore-if-minimized → `SetForegroundWindow` + `BringWindowToTop` →
  `AttachThreadInput` to defeat the foreground lock) before returning `status: ok`.
  When the target is still not foreground it returns `status: focus_failed` with
  `foreground_matches: false` and the actual foreground window's title/PID, so a
  caller can react instead of silently typing into the wrong app.

### Added

- Optional `require_foreground_title` (substring, case-insensitive) and
  `require_foreground_pid` guards on `POST /key/type` and `POST /key/press`.
  When either is supplied and the foreground window doesn't match, no keystrokes
  are sent and the endpoint returns 409 (or 400 for a non-integer pid) naming the
  actual foreground window. Omitted → behavior unchanged.

## [8.52.3] - 2026-08-07

### Changed

- Lint cleanup: removed ~197 unused imports across the codebase (pyflakes
  "imported but unused" dropped from 199 to 2; the remaining two are intentional
  lazy availability checks). No behavioral change — all removals were verified to
  leave zero undefined-name warnings, a clean compile, and the full suite passing
  (81 passed, 6 skipped). Only unused imports were removed; variables and
  side-effect imports were left untouched.

## [8.52.1] - 2026-08-07

### Fixed — latent NameError crashes found by static analysis (pyflakes)

Seven undefined-name bugs on Windows-only code paths (never hit by the Linux
test suite) that would raise NameError when the route/function actually ran:

- `hermes_coagent.py` — watchdog restart used `PID_FILE` without importing it
  from `shared`.
- `routes_auto_copyq.py`, `routes_auto_windows_mcp.py` — used `request` but only
  imported `jsonify` from flask.
- `routes_system.py` — webcam capture used `datetime` and `COAGENT_DIR` without
  importing them.
- `routes_webcam.py` — `_capture_ps_media` built an f-string referencing
  `shots_dir`/`fname` before they were assigned; moved the assignments above it.
- `routes_auto_sharpdxscreencapture.py` — path-traversal check referenced an
  undefined `SCREENSHOTS_DIR`; now defined from `COAGENT_DIR`.
- `uia_engine.py` — two screenshot paths used `Image` (PIL) without importing it.

Verified with pyflakes (zero undefined-name warnings) plus the full suite
(81 passed, 6 skipped).

## [8.52.0] - 2026-08-07

### Added — 5 new capability modules (issues #5, #9, #13, #2, #8)

- **Capability discovery (#5)** — `GET /discover` and `/capabilities` return a
  machine-readable manifest of every route family, its endpoints, and whether
  the Python deps / external CLI tools it needs are present, so an orchestrator
  can plan around what's installed instead of hitting mid-task 404s.
  (`routes_discover.py`)
- **Humanized mouse movement (#9)** — `POST /mouse/humanized_move` drives the
  cursor along a randomized cubic-Bezier arc with an eased, jittered velocity
  profile instead of teleporting. Deterministic with a seed; returns the
  computed path as a dry run on headless hosts. (`routes_humanize.py`)
- **Human-in-the-loop approval gate (#13)** — an API-level, tunnel-friendly
  approval queue: `POST /approvals/request`, `GET /approvals/pending`,
  `POST /approvals/<id>/approve|reject`, `GET /approvals/<id>`, plus
  `require_approval()` to block a programmatic action until a human decides
  (fail-closed on timeout). Complements the existing win32 HUD overlay.
  (`routes_approvals.py`)
- **Natural-language macro builder (#2)** — `POST /macro/build` parses plain
  step text (`click X,Y`, `type ...`, `press ctrl+s`, `wait 250ms`,
  `scroll down 3`, ...) into a structured macro for the recorder/replay engine.
  (`routes_macro_builder.py`)
- **Semantic discover-then-act UIA (#8)** — `POST /uia/act` targets an element
  by role + name, ranks candidates by match score, and acts on the best one
  instead of using raw coordinates; returns ranked candidates as a dry run when
  no live UIA tree is available. (`routes_uia_semantic.py`)

Each module ships with unit tests (`tests/test_new_features.py`, 10 tests). Also
fixed a latent `_missing_field` misuse on the netsh empty-command path.

## [8.51.15] - 2026-08-07

### Fixed

- **`--port` now honored across all internal self-calls.** The WSGI server always
  bound the requested `--port`, but healer, finder, copilot, mobile, recipes,
  screen-vision, recovery-daemon, hybrid-agent and the tray subprocess hardcoded
  `127.0.0.1:9123`, so running on a non-default port broke self-health checks and
  the tray tunnel. `start_server` now exports `COAGENT_PORT` (and syncs
  `shared.SERVER_PORT`); `shared._self_port()` reads it with a 9123 fallback, and
  every self-caller builds its URL from it. Resolves the "Healer hardcodes port
  9123" and "--port flag ignored" issues.

## [8.51.14] - 2026-08-07

Launch-readiness pass: full compile check of all 134 Python modules, the pytest
suite (now 71 passing / 6 skipped), and a security-focused review of the server,
auth, agent routes, and the `routes_auto_*` tool wrappers.

### Fixed

- **11 POST endpoints were non-functional** across `routes_auto_gsudo`,
  `routes_auto_imagemagick`, `routes_auto_nmap`, `routes_auto_rufus`,
  `routes_auto_trippy`, and `routes_auto_ventoy`. They called
  `_json_body(request)`, but `shared._json_body()` treats its first positional
  argument as a payload to serialize — so it tried to `jsonify()` the Flask
  request proxy and raised, meaning the request body was never read and each
  endpoint's core action was unreachable (HTTP 400/500). Now called as
  `_json_body()`, which reads the request internally.
- **`netsh` read-only bypass (security).** The `/auto/netsh/command` guard only
  restricted subcommands when the context appeared in `READONLY_CONTEXTS`. The
  allowed `ras` context has no entry there, so state-changing subcommands
  (`set`/`add`/`delete`) skipped the guard. The check is now default-deny: any
  context without a read-only allowlist is rejected.
- **`_log()` called with two arguments** in `routes_auto_gsudo` (error path) and
  `routes_auto_nmap` (three scan-logging calls). `shared._log()` takes a single
  message, so these raised `TypeError` — in gsudo's case masking the original
  error. Collapsed to single-argument calls.
- **`--port` could crash startup.** `int(sys.argv[idx + 1])` raised
  `IndexError`/`ValueError` on a missing or non-numeric value. Now bounds-checked
  and range-validated (1–65535) with a clear fatal message.
- **Stale tray test.** `tests/test_tray.py` mocked `pystray.Menu` without a
  `SEPARATOR` attribute and asserted an outdated 6-item menu, so it failed
  against the current 13-item tray menu. Mock and expectations updated; added
  separator filtering.

### Added

- `tests/test_netsh_readonly.py` — regression coverage proving the `ras` context
  cannot run state-changing subcommands and that non-read-only subcommands are
  rejected for every context.
- This changelog.

### Known issues

- **Playwright sync objects are created and closed on different Waitress worker
  threads** (`browser_automation.py`). The sync API binds objects to their
  creating thread, so `/browser/undetectable/<id>/close` and shutdown can raise
  and leak the Chromium process. A correct fix marshals each session's
  create/navigate/close onto a dedicated per-session thread; deferred and tracked
  as a GitHub issue because it is a structural change that needs a Windows +
  patchright runtime to validate.

[8.51.14]: https://github.com/Predator04/Hermes-CoAgent/releases/tag/v8.51.14
