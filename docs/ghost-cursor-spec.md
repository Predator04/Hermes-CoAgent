# Ghost Cursor Co-Pilot — Build Spec (for Claude)

## Goal
An agent's cursor is visible alongside the operator's real cursor — colored and
labeled per agent, showing intent/hover before it acts, and never fighting
the operator's mouse. Two cursors are visible; only ONE has real control at a time,
enforced by presence.

## Non-goals
- NOT a second real OS cursor. The ghost cursor is a visual overlay that shows
  where the agent is pointing / about to click; real input still goes through
  the existing mouse/key routes and is gated by presence.
- NOT for the operator to "grab" the ghost; it is read-only indicator + intent preview.

## Pieces (4)

### 1. Ghost cursor overlay
- One transparent, topmost, click-through window (reuse the
  `WS_EX_TRANSPARENT | LAYERED | NOACTIVATE | TOPMOST` pattern from
  `glow_border.py`). It renders a small per-agent-colored cursor marker
  (dot + crosshair + agent label) at a screen position, on the monitor the
  agent last acted on (multi-monitor aware).
- Agent color/label from `routes_presence.AGENT_COLORS` (muse=rainbow,
  hermes=green, claude=blue, human=amber).

### 2. Position + intent API
- `POST /ghost/move {x, y, monitor?}` — move the ghost cursor marker (screen coords).
- `POST /ghost/intent {x, y, action, label}` — show a labeled intent preview at
  (x, y), e.g. `{action: "click", label: "click the Save button"}`. Renders a
  small tag next to the ghost cursor ("Muse: click Save"). Clears on the next
  move or after N seconds.
- `POST /ghost/clear` — hide the marker and any intent tag.
- `GET /ghost/state` — {visible, x, y, agent, intent}.

### 3. Presence + turn-taking integration
- Only the current presence-holder's ghost is "active" (full color + intent
  label). Non-holders' ghosts (if shown) render dimmed / semi-transparent.
  the operator is always primary — his real cursor is never obscured.
- `POST /ghost/show {agent}` / `POST /ghost/hide {agent}` to reveal/hide a
  specific agent's ghost; tied to the presence claim/release lifecycle
  (auto-show on claim, auto-dim on release).

### 4. Events
- Broadcast on the existing SSE bus via `shared.sse_broadcast`:
  `ghost_move` {agent, x, y}, `ghost_intent` {agent, x, y, action, label},
  `ghost_show`/`ghost_hide` {agent}. So every agent can render the others'
  ghost cursors and see intent before anyone acts.

## Integration rules
- New module `routes_ghost.py`, registered like the others (`reg_ghost` in
  `hermes_coagent.py`) + `features["ghost_cursor"] = True` + a `ghost_cursor`
  capability flag in `routes_discover.py` + a test.
- Reuse `shared.sse_broadcast`, `routes_presence.AGENT_COLORS`, and the glow
  overlay window pattern. Do NOT build a second overlay windowing system or a
  parallel event bus.
- Click-through guaranteed: the ghost overlay must never steal focus or block
  input (same `WS_EX_TRANSPARENT | WS_EX_NOACTIVATE` flags as the glow).
- Errors use the standard envelope (`ok:false, error, code, http`); all routes
  behind `@require_auth`.

## Acceptance (what Hermes will review/live-test)
- `POST /ghost/move` + `GET /ghost/state` reflect the position; the marker is
  visible and click-through (the operator can still click through it).
- `POST /ghost/intent` shows the labeled preview and emits `ghost_intent` on SSE.
- Presence: claim muse -> muse's ghost active; release -> dimmed.
- 222-test suite stays green; no regression to `/events`/`/presence`/glow.
