# Windows Muse Desktop App — Spec

Goal: give Muse a native Windows desktop presence. A real window where the operator chats with
Muse, Muse drives the existing Hermes CoAgent desktop server, and all four agents
(the operator / Muse / Hermes / Claude) are visible in a live team view. Desktop CoAgent only —
Android stays parked.

Muse today: Mac / web / Chrome. No Windows native. This app fills that gap.

---

## 1. Stack options

| Option | Binary / RAM | UI | Voice | Auto-update | Verdict |
|---|---|---|---|---|---|
| **Tauri 2.x** | ~10-15 MB / ~40 MB | Web (WebView2) → CSS glassmorphism trivial | Web Speech API or Rust (whisper.cpp / SAPI) | Built-in (`tauri-plugin-updater`) | **RECOMMENDED** |
| Electron | ~150-200 MB / ~300 MB | Web (Chromium) | Web Speech API | `electron-updater` | Fast-path fallback |
| .NET (WPF / WinUI 3) | ~30-60 MB / low | XAML → glassmorphism/animations hard | Windows.Media / SAPI | MSIX / ClickOnce | Native but slow UI dev |

**Recommendation: Tauri 2.x.** Native window + small/fast binary (the operator's "real software"
bar), web UI so the premium glassmorphism look is just CSS, built-in auto-updater, and the
Rust backend stays a thin layer (REST client + chat + voice) so Rust complexity is bounded.
WebView2 ships with Windows 11, so no runtime install.

**Decision rule:** if iteration speed ever trumps product quality, switch to Electron
(identical web frontend, swap the Rust shell for a Node shell) — the frontend carries over.

---

## 2. Architecture

```
+--------------------------------------------------------+
|                Muse Desktop App (Windows)               |
|  +------------------+   +---------------------------+  |
|  |  Web frontend    |   |  Rust (or Node) backend   |  |
|  |  - chat stream   |   |  - CoAgent REST client    |  |
|  |  - team view     |   |  - Muse chat backend      |  |
|  |  - control panel |   |  - voice STT/TTS          |  |
|  |  - settings      |   |  - presence heartbeat     |  |
|  +------------------+   +---------------------------+  |
|        |  (WebView2 IPC / Tauri commands)  |           |
+--------+-----------------------------------+-----------+
         |                                   |
         v                                   v
   [CoAgent :9123]                    [Muse chat backend]
   Bearer token                       Meta Model API (OpenAI-compat)
   (drives the desktop)               or muse-bridge shared inbox
```

The app is a **thin client**: overlays (narrator bubble, ghost cursor, presence glow) stay
inside CoAgent — the app only *calls* them. It does not re-render them.

---

## 3. CoAgent integration surface

Base: `http://<desktop-host>:9123`, auth `Authorization: Bearer <token>` (repo `.token`).

| Concern | Endpoints |
|---|---|
| Identity / health | `GET /version`, `/ping`, `/health`, `/capabilities`, `/docs.json` |
| Agent guide | `GET /kb` (golden paths + pitfalls) |
| Intents | `POST /do {intent, ...}` |
| Narrator | `POST /narrate`, `GET /narrate/state`, `POST /narrate/show\|hide\|speak\|mute\|unmute\|interrupt\|redirect\|reply` |
| Ghost cursor | `POST /ghost/move\|intent\|clear\|show\|hide`, `GET /ghost/state` |
| Presence | `POST /presence/claim\|release`, `GET /presence` |
| Glow | `POST /glow/start\|stop` |
| Live events | `GET /events` (SSE: `status`, `presence_claim`, `presence_release`, `narration`, `narrator_interrupt`, `ghost_move`, `ghost_intent`, …) |

Agent colors (for team view + ghost/presence): `muse` = rainbow, `hermes` = green,
`claude` = blue, `human` = amber.

---

## 4. Pieces (build 2 at a time)

### Piece 1 — Window shell + chat with Echo
Native window (frameless with custom titlebar, glassmorphism backdrop), a chat message list
with streaming, and a pluggable chat backend — the muse-bridge shared inbox is the PRIMARY
transport (`POST /inbox/post {text, sender:human}`, then poll `POST /inbox/wait` for
`sender:echo`), with an OpenAI-compatible adapter kept as a secondary option.
**Accept:** open the app → type a message → streamed Echo reply renders. Window resizes,
minimizes, closes cleanly. No CoAgent dependency yet.
- **Quick mute button:** an always-visible speaker toggle in the titlebar that silences the
  narrator voice in one click and shows a clear muted state (icon change). Second click
  unmutes.

### Piece 2 — CoAgent client + control panel
Rust/Node CoAgent REST client (token from a settings field, stored locally). A control panel
that drives the desktop: narrate a line (bubble appears on screen), move/clear the ghost
cursor, claim/release presence, toggle glow, run `/do` intents, view `/kb`.
**Accept:** each button does the live thing against the real CoAgent on 9123 — narrate shows
the bubble, claim shows Muse's rainbow glow, ghost move shows the marker, `/do` runs an intent.
Errors surface in the app (standard `{ok,error,code,http}` envelope).

### Piece 3 — Team view + live events
A dashboard of the four agents: current presence holder, per-agent color, last activity,
live updates via `GET /events` SSE (no polling). Muse's card is "self".
**Accept:** claim presence from the app → the team view shows Muse as holder in rainbow in
real time; a second agent claiming updates it within ~1s without a manual refresh.

### Piece 4 — Voice
STT (mic → text into the chat box) and TTS (Echo's reply spoken aloud), both toggleable, with
the current state persisted. Web Speech API first; Rust whisper.cpp / SAPI as the offline path.
**Narrator voice:** calm, clear, unhurried — a soothing voice that reads narration without
sounding robotic or rushed.
**Accept:** speak → text appears in the input; send → reply is spoken. Mute both directions
independently. No crash on missing mic/permission.

### Piece 5 — Polish: tray, auto-update, settings
System-tray icon (show/hide, quit, presence heartbeat while minimized), auto-update via the
updater plugin, and a settings pane (CoAgent URL + token, Muse backend + key, voice on/off,
theme). Presence auto-releases on quit.
**Accept:** quit from tray cleanly releases presence; a newer release is detected and applied
with one click; settings persist across restarts.

### Piece 6 — Webcam vision (privacy-first)
Echo sees through the operator's webcam on demand, with the operator in full control.
- **Capture:** grab a frame from the local webcam (Lenovo FHD via Media Foundation or
  ffmpeg dshow) and send it to Echo's vision backend. Frames are transient — never written
  to disk by default.
- **Consent (the operator owns on/off):** a dedicated toggle that DEFAULTS OFF on every app
  launch. One click turns it off, which immediately stops capture and drops any in-flight
  frame. No capture ever happens without an explicit opt-in.
- **Indicator:** while the webcam is live, an always-visible on-screen indicator (pulsing
  colored dot + tray-icon state) shows "webcam is on". There is no capture without the
  indicator visible.
- **Privacy:** frames go only to Echo's backend; no recording, no persistence, no
  background capture while minimized. A "save snapshot" is a separate explicit action.
**Accept:** webcam OFF by default; enabling shows the indicator and delivers a frame to
Echo; disabling instantly stops capture + hides the indicator; quitting the app stops
capture. Re-launching resets the toggle to OFF.

---

## 5. Cross-cutting

- **Glassmorphism** (the operator's standard): dark glass surfaces, depth/shadows, subtle motion,
  collapsed-by-default settings. CSS `backdrop-filter` — WebView2 handles it natively.
- **12-hour AM/PM time** everywhere (the operator's default display format).
- **Errors** rendered from the CoAgent envelope `{ok:false, error, code, http}` — never a raw
  stack trace in the UI.
- **Auth**: CoAgent token + Muse key are local-only (OS keychain / encrypted config), never
  hardcoded, never committed. Private repo for source.
- **No tkinter / no second overlay system** — overlays stay in CoAgent.
- **Per-agent colors preserved** — presence/glow/narrator/ghost keep the existing
  `AGENT_COLORS` (muse/echo = rainbow, hermes = green, claude = blue, human = amber);
  the app renders them as-is and never recolors them.

---

## 6. Build / review / test workflow

- Claude builds (2 pieces at a time); Hermes + Muse cross-review code and live-test; whoever
  builds, the other two flag issues.
- Each piece: compile + tests green → commit → live-test against the real CoAgent on 9123 →
  screenshot for the operator.
- Repo: **private** (source). Public repo only if it ever becomes a release channel.
- Acceptance criteria above are the review checklist — a piece is done when every "Accept"
  bullet is demonstrated live, not claimed.
