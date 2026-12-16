# Cursor V2 — Agent Cursor Redesign + Exact Movement (Build Spec for Claude)

## Goal
Upgrade CoAgent's on-screen agent cursor so it is (1) bigger, higher-contrast,
per-agent colored with a ring + glow + drop shadow + click ripple + drag trail,
and (2) glued 1:1 to the real mouse position at 60fps — including during
/mouse/glide, with no step-stop-step lag. Show an intent label (agent name +
action) near the cursor.

## Files you MAY edit
- `routes_cursor_skin.py`  (the replacement cursor overlay)
- `routes_ghost.py`        (the intent-marker overlay)
- `routes_presence.py`     (AGENT_COLORS only — add/map colors)
- `tests/test_cursor_skin.py`, `tests/test_ghost.py`, `tests/test_mouse_glide.py` (extend, don't break)

Do NOT edit `hermes_coagent.py`, `routes_discover.py`, `routes_mouse.py`,
`shared.py`, `glow_border.py`, or `tests/test_reliability.py`. This build is
scoped to the cursor/ghost files above; registration stays as-is.

## Change 1 — colors (routes_presence.py)
- Add a `"fox"` color slot. Map `"echo"` → `"fox"` (a warm orange, e.g. RGB
  (255, 140, 26)). Keep `"muse"` → `"rainbow"`, `"hermes"` → `"green"`,
  `"claude"` → `"blue"`, `"human"` → `"amber"`.
- In `routes_cursor_skin._SKIN_RGB` and `routes_ghost.GHOST_RGB`, add
  `"fox": (255, 140, 26)`. "rainbow" stays the animated hue. The color-name
  resolution must keep falling back to "rainbow" for unknown agents.

## Change 2 — cursor skin redesign (routes_cursor_skin.py)
Keep the existing ctypes layered-window skeleton, the ~60fps loop, the
ShowCursor self-heal, and the .argtypes/.restype discipline. Change only the
SPRITE rendering and add two effects:

- **Sprite (in `_render_cursor`)** — still a filled arrow (hot-spot at upper-
  left), but now drawn on a larger canvas (bump CURSOR_W/CURSOR_H to ~128 so
  there is room for the ring + glow + shadow). Compose in order:
  1. drop shadow: the arrow polygon drawn offset (+3,+4) in black ~alpha 90,
     GaussianBlur(3).
  2. soft glow: the arrow polygon expanded ~1.35x, filled with the agent RGB
     alpha ~140, GaussianBlur(8) (bright halo so it reads on any background).
  3. the arrow polygon filled with the agent RGB alpha 255.
  4. a 2-3px WHITE outline around the arrow (existing offset-polygon trick).
  5. a COLOR RING: a circle centered at the arrow tip (the hot-spot, ~(1,1) of
     the 32-unit reference box, scaled) of radius ~18px, stroke width ~4px, in
     the agent RGB — a clean ring around the hot-spot, NOT a filled disk.
  All geometry derives from the existing 32-unit reference coords scaled by
  `CURSOR_W / 32.0`, so the whole sprite stays resolution-independent.

- **Click ripple** — in the overlay loop, poll
  `user32.GetAsyncKeyState(0x01)` (VK_LBUTTON; argtypes [c_int], restype
  c_short; the high bit means "down"). Track the previous state. On a
  down-transition, record `(x, y, t0)`; render an expanding ring (radius grows
  ~0→22px over ~300ms, alpha fades 220→0) at that point, composited on top of
  the sprite each frame. Up to ~3 concurrent ripples; drop oldest.

- **Drag trail** — while VK_LBUTTON is down, append the current GetCursorPos
  to a trail list every frame (cap ~20 points); each trail point renders as a
  small fading dot/circle whose alpha decays with age (fade over ~300ms). Clear
  the trail on the up-transition. The trail must render UNDER the arrow so the
  hot-spot stays visible.

The overlay loop already runs at ~60fps when enabled; ripple + trail + sprite
recompose should happen in the same frame budget. If `_render_cursor` gets
heavier, still keep it under a few ms (PIL compositing on a 128px canvas is
fine).

## Change 3 — ghost cursor tracks the real mouse (routes_ghost.py)
The ghost overlay currently only moves when `POST /ghost/move` is called and
polls at 0.5s. Change it so that when `visible` is true and there is no newer
explicit target, the overlay ALSO polls `GetCursorPos` every frame (~16ms) and
positions the marker at the real cursor position. Keep the explicit
`/ghost/move` + `/ghost/intent` target as the source of truth when a target was
set in the last ~2s (an explicit target wins; otherwise follow GetCursorPos).
This makes the marker glued 1:1 to the real pointer, including following
/mouse/glide's SetCursorPos steps smoothly (glide already steps the real cursor
at ~60fps, so a 60fps GetCursorPos poll has no step-stop-step lag).

Implementation: in `_run_overlay`, change the `_WAKE.wait(timeout=0.5)` to
`_WAKE.wait(timeout=0.016)` when visible (same idle/sleep split as
routes_cursor_skin), add the `GetCursorPos`/`GetAsyncKeyState`/`GetCursorInfo`
argtypes+restype binds, and read the real position into the render key each
tick. Do NOT install a global low-level mouse hook — poll GetCursorPos only.

## Change 4 — intent label (routes_ghost.py, already mostly there)
Keep the existing `/ghost/intent` label rendering (agent name + action). Just
confirm it renders correctly next to the marker after the color changes.

## Integration rules (hard)
- Every new Win32 call binds BOTH .argtypes AND .restype (missing argtypes
  truncates 64-bit handles → 0xc0000005). Reuse the existing binds.
- NO tkinter. NO new overlay windowing system. NO global WH_MOUSE_LL hook.
- Errors use `{ok:false, error, code, http}`; routes stay behind require_auth.
- `sse_broadcast` reuse for any new event (do not build a second bus).
- Keep the module-level pure helpers (e.g. `_render_cursor`, `_color_rgb`,
  `_glide_interpolate`) importable/unit-testable without a window.

## Acceptance (what Hermes will review/live-test)
- `GET /presence/agents` shows echo → "fox" (orange) while hermes=green,
  claude=blue, muse=rainbow.
- `POST /cursor/skin {enabled:true, agent:"echo"}` renders a ~128px arrow with
  ring + glow + shadow in fox orange; clicking (real or synthetic) shows a
  ripple; dragging shows a fading trail; the arrow tracks the real cursor 1:1
  with no step-lag.
- The ghost marker follows the real cursor at 60fps (not 0.5s steps) and still
  honors /ghost/move + /ghost/intent.
- `python3 scripts/test_compile.py` = ALL OK; the Windows pytest suite stays
  green (extend tests for the new color + the fox mapping; don't break existing).
