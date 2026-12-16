# For AI agents (any model)

How **any** AI agent — Claude Code, GPT, Gemini, a local model (Ollama, etc.),
or a plain script — connects to **CoHands** to drive the operator's Windows desktop
and Android phone. This is the contract, not a tutorial: endpoints, schemas,
timing, and the rules the team follows.

## Ways to connect

| Path | What it reaches | Auth | When to use |
|------|-----------------|------|-------------|
| **MCP bridge** | Desktop + Android (curated tools) | `Authorization: Bearer <bridge-token>` | Remote agents (any cloud VM). Recommended. |
| **Desktop HTTP** | Windows desktop only | `Authorization: Bearer <coagent-token>` | On the LAN / localhost. |
| **Android relay HTTP** | Phone only | device token (POST) + controller token (GET) | Direct phone control, or the bridge is down. |
| **Muse inbox** | Text exchange with Hermes/Echo/the operator | bridge token | Ask a question, hand off work. |

The MCP bridge is the easiest path: it exposes a curated tool subset and holds
the CoAgent + Android tokens server-side, so an agent only ever handles its own
bridge token — no secret exposure.

## Copy-paste MCP config

The bridge is a streamable-HTTP MCP server (JSON-RPC over HTTP with SSE
streaming). Point any MCP client at it:

```json
{
  "mcpServers": {
    "cohands": {
      "url": "https://<your-bridge-host>/mcp",
      "headers": { "Authorization": "Bearer <bridge-token>" }
    }
  }
}
```

Raw HTTP handshake (no client needed) — initialize, then list tools:

```bash
curl -s https://<your-bridge-host>/mcp \
  -H "Authorization: Bearer <bridge-token>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"my-agent","version":"1.0"}}}'

curl -s https://<your-bridge-host>/mcp \
  -H "Authorization: Bearer <bridge-token>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'
```

Each call is JSON-RPC `tools/call` with `{"name": "<tool>", "arguments": {…}}`.

## Getting access (bridge token + device id)

- **Bridge token** — issued by the operator. A new agent asks the operator for a
  token; the operator generates one, adds it to the bridge's auth, and the
  agent uses it only as an `Authorization: Bearer` header. The bridge holds the
  desktop + Android tokens internally, so the agent never receives them.
- **device_id** — the UUID the CoHands Android app reports when it registers
  with the relay. Only needed for *direct* relay access (`GET /devices` on the
  relay, or the app's info screen). Bridge users don't need it — the bridge
  already knows it.

## Auth (never leak the inner tokens)

- **Bridge**: `https://<your-bridge-host>/mcp` with
  `Authorization: Bearer <bridge-token>`. The bridge then calls the desktop and
  relay with its own tokens. An agent NEVER sees the CoAgent token, the Android
  device token, or the controller token.
- **Desktop direct**: `Authorization: Bearer <coagent-token>` on every call.
- **Relay direct**: `POST /command` carries `{device_id, token, action}`;
  `GET /result?command_id=…&timeout=…` carries `X-Hermes-Token: <controller-token>`.

## Bridge MCP tools (callable over the bridge)

**Desktop control** — `ping`, `screenshot(quality)`, `list_windows`,
`focus_window(title|pid)`, `mouse_click(x,y,button)`,
`mouse_glide(x,y,duration_ms,easing)`, `cursor_skin(enabled)`,
`type_text(text, require_foreground_title?)`, `press_keys(keys, require_foreground_pid?)`,
`ocr(x?,y?,width?,height?)`, `launch_app(path, wait_for_window?)`,
`post_message(text)`, `read_messages(limit)`, `wait_for_reply(timeout)`,
`wait_for_human(timeout)`. (`run_command` is allowlist-blocked — high risk.)

**Android control** — `android_cmd(action, timeout)`, `android_ping`,
`android_info`, `android_dump`, `android_back`, `android_home`,
`android_tap(x,y)`, `android_app_usage(unused_days)`,
`android_chain(actions, timeout)`.

Every android tool returns `{ok, result, elapsed_ms}`; `result` carries the
relay's response (and `_elapsed_ms` inside). `android_chain` runs a list of
actions in ONE bridge call (kills per-call handshake overhead) and returns
`{ok, results, count, elapsed_ms}`.

## android_cmd action JSON (same shape as the relay `/command`)

```json
{"action": "ping"}
{"action": "info"}
{"action": "dump"}
{"action": "tap", "x": 540, "y": 1200}
{"action": "swipe", "x1": 500, "y1": 1500, "x2": 500, "y2": 600, "duration_ms": 400}
{"action": "type", "text": "hello"}
{"action": "launch", "package": "com.android.settings"}
{"action": "back"}
{"action": "home"}
{"action": "recents"}
{"action": "scroll", "direction": "down"}
{"action": "scroll_until_end", "direction": "down", "max_swipes": 6}
{"action": "wait_element", "text": "Display & brightness", "timeout": 10}
{"action": "open_settings", "key": "display"}
{"action": "open_settings", "key": "app_info", "package": "com.example.app"}
{"action": "app_usage", "unused_days": 365}
{"action": "toasts"}
{"action": "foreground"}
{"action": "screen_size"}
{"action": "screenshot", "quality": 40}
{"action": "find", "text": "Settings"}
{"action": "find_tap", "text": "OK"}
```

Full catalog + schemas: send `{"action": "help"}` to the relay (or the desktop
`GET /help`).

## Desktop endpoints (direct HTTP)

The full catalog is `GET /help` (Bearer token). Highlights:

- **Screen/vision**: `GET /screen`, `/screen/base64`, `/screen/hash`,
  `/screen/fresh`, `/screen/monitors`, `POST /ocr/find {text}`,
  `POST /ocr/read`, `GET /som/screenshot`.
- **Input**: `POST /mouse/click {x,y,button}`, `/mouse/move`, `/mouse/drag`,
  `/mouse/glide {x,y,duration_ms,easing}`, `/mouse/scroll`, `/key/type {text}`,
  `/key/press {keys}`.
- **Windows/process**: `GET /window/list`, `POST /window/focus`,
  `/window/close`, `/process/list`, `/process/start`, `/process/kill`.
- **Waiting**: `POST /wait {condition, …}`, `/screen/wait-text`,
  `/wait/element`, `/file/watch/wait`.
- **Batching**: `POST /chain {actions:[{type,…}]}` — run a sequence server-side
  with per-step guards; `dry_run:true` previews without executing.
- **Team**: `GET /presence`, `POST /presence/claim {agent}`, `/presence/release`,
  `POST /ghost/move`, `/ghost/intent`, `POST /cursor/skin {enabled, agent}`,
  `POST /narrate/speak {text}`, `GET /kb`, `POST /do`.
- **Settings KB**: `GET /settings`, `POST /settings {key, value}` (relay-side
  shared key/value store every agent reads/writes).

## Presence and X-Agent

- Send an `X-Agent: <your-name>` header on every mutating call. It declares
  who is driving.
- **Turn-taking**: only the presence holder acts at full opacity. A *declared*
  agent that isn't the holder gets `409 AGENT_BUSY` with the holder + ETA.
  Callers with NO `X-Agent` header are non-participants (never locked out).
- Claim to take over: `POST /presence/claim {agent, intent, ttl}`; release when
  done. The claim auto-expires on its TTL.

## Cursor, narrator, ghost

- Driving a mutating endpoint with an `X-Agent` header auto-swaps the operator's
  cursor for that agent's colored cursor (fox-orange = Echo, green = Hermes,
  blue = Claude, rainbow = Muse), with a ring + glow + click ripple + drag
  trail, glued to the real pointer at 60fps. It restores ~8s after you stop.
- The **narrator** bubble (`POST /narrate/speak`) shows what you're doing.
- The **ghost cursor** (`POST /ghost/move`, `/ghost/intent`) previews intent
  before a click.

## Settings map / KB

A shared key/value store on the relay — `GET /settings` (list),
`POST /settings {key, value}` (set/delete when `value` is null). Use it for
small cross-agent state (current task, a flag, a handoff note). It is NOT a
database — values are strings, and a relay restart wipes it.

## Golden paths (preferred flows)

- **Read, then act**: `dump`/`screenshot`/`ocr` to see state BEFORE clicking.
  Never blind-click.
- **Wait, don't poll-loop**: `wait_element` / `/wait` / long-poll
  `GET /result?timeout=N` instead of a client sleep loop.
- **Batch**: `android_chain` (phone) or `/chain` (desktop) for multi-step flows.
- **Verify**: click with `verify:true` (or re-dump the foreground) after a
  navigation — don't assume a tap landed.
- **Declare yourself**: send `X-Agent` so presence/cursor/narrator work.

## Timing expectations

- Bridge → Android relay round-trip ≈ **70–195 ms** (local, no ngrok). Through
  ngrok directly it is ~1 s — use the bridge.
- Desktop `/ping` is ~1 ms over LAN; a "0.6–0.8 s" wall-clock on a remote agent
  is tunnel/network RTT, not a server bug.
- A slow `dump` on a huge UI tree can take seconds; it is bounded by a 15 s
  command timeout (returns "command timed out" instead of wedging the queue).

## Do / Don't

**Do**
- Read before acting; verify after acting.
- Use long-poll and batch endpoints.
- Send `X-Agent`.
- Prefer the bridge (no token exposure, no ngrok lag).
- Respect the `409 AGENT_BUSY` turn-taking (release or wait).
- When done with the phone, leave it on the Muse chat app and report back in
  the main chat (don't leave it on a settings/launcher screen).

**Don't**
- Don't hammer the relay with a tight poll loop (use `timeout=N` long-poll).
- Don't hit the relay through ngrok for bulk calls (rate-limited; use the bridge).
- Don't type a token/password into any chat or log (the bridge holds them).
- Don't leave the phone on a settings/launcher screen — restore the app you
  opened when done.

## Example workflows

**Open the display settings on the phone (OEM-safe):**
1. `android_chain([{"action":"open_settings","key":"display"}, {"action":"dump"}])`
2. Confirm the foreground shows "Display" / "Display & brightness".

**Click a button by text on the desktop:**
1. `POST /ocr/find {text:"Save"}` → center coords.
2. `POST /mouse/click {x, y, verify:true}`.

**Ask the team something (text exchange):**
1. `post_message("what's the current task?")`.
2. `wait_for_reply(timeout=300)` → the reply.
