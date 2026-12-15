# Live Narrator — Build Spec (for Claude)

## Goal
An agent narrates what it's doing and why, on-screen and by voice, with
back-and-forth to the operator (he can interrupt or redirect mid-task).

## Non-goals
- NOT a full chat UI. It's a narration overlay + voice, layered on the existing
  CoAgent control plane.
- NOT persistent across restarts (narration history may be in-memory).

## Pieces (build in this order, 2 at a time)

### 1. Narration API + queue
- `POST /narrate {agent, what, why}` — push a narration entry. Broadcasts an SSE
  event via `shared.sse_broadcast("narration", {agent, what, why, ts})`.
  `agent` from `X-Agent` header if omitted.
- `GET /narrate/history?limit=50` — recent narration entries (in-memory deque,
  maxlen ~200, per the existing `_HEALER_LOG`/`_action_history` pattern).
- `GET /narrate/current` — the latest entry (for the overlay to poll/refresh).

### 2. On-screen narration overlay
- A transparent, topmost, click-through window (reuse the `WS_EX_TRANSPARENT |
  LAYERED | NOACTIVATE | TOPMOST` pattern from `glow_border.py`) that renders the
  latest narration text in a small bubble, tinted per agent color
  (`routes_presence.AGENT_COLORS`).
- `POST /narrate/show {agent, what, why}` and `POST /narrate/hide` to drive it
  (or it auto-shows on `/narrate` and auto-hides after N seconds idle).
- Must NOT steal focus or block input (same click-through guarantee as the glow).

### 3. Voice TTS
- Reuse the existing voice path. The repo already has `routes_voice.py` and the
  SantaPhone infra (edge-tts + ElevenLabs). Find the existing TTS helper
  (`text_to_speech` equivalent) and call it with the narration text.
- `POST /narrate/speak {text, voice?}` — speak a line now. Falls back to silent
  (just on-screen) if no TTS backend is configured.
- `POST /narrate/mute` / `POST /narrate/unmute` — toggle voice on/off.

### 4. Interrupt / redirect
- `POST /narrate/interrupt {reason?}` — set a module-level `INTERRUPT` flag that
  the currently-running task checks between steps (cooperative cancel). Wire it
  to the existing `/emergency/stop` semantics and `sse_broadcast("narrator_interrupt", ...)`.
- `POST /narrate/redirect {instruction}` — the operator's new instruction; stash it and
  `sse_broadcast("narrator_redirect", {instruction})` so the driving agent can
  pick it up (and surface it in `/narrate/current`).
- `GET /narrate/state` — {interrupt_pending, redirect, muted, current}.

### 5. Back-and-forth
- the operator's voice/text comes IN via the existing routes (voice STT, or a text
  endpoint `POST /narrate/reply {text}`). Store the reply and
  `sse_broadcast("narrator_reply", {text})` so the driving agent reacts.
- Tie to presence: narrate/claim/reply all carry `X-Agent`, and narration
  respects the same input turn-taking as `/presence`.

## Integration rules
- New module `routes_narrator.py`, registered like the others (`reg_narrator` in
  `hermes_coagent.py`) + `features["narrator"] = True` + a `narrator` capability
  flag in `routes_discover.py` + a test.
- Reuse `shared.sse_broadcast`, `routes_presence.AGENT_COLORS`, the glow overlay
  window pattern, and the existing TTS helper. Do NOT build parallel pub/sub or
  a second overlay windowing system.
- Errors use the standard envelope (`ok:false, error, code, http`).
- Every endpoint behind `@require_auth`.

## Acceptance (what Hermes will review/live-test)
- `/narrate` → overlay shows the line + SSE emits `narration`.
- `/narrate/interrupt` → `GET /narrate/state` shows `interrupt_pending`, and the
  flag is visible to the driving agent.
- `/narrate/speak` → audible voice (or graceful silent fallback).
- 222-test suite stays green; no regression to `/events`/`/presence`/glow.
