# Real-Time Event Stream (WS → SSE)

**Date:** 2026-05-01
**Status:** Implemented (6 commits on main)

## Architecture

```
Frontend (:5173) ← SSE ← Dashboard (:7070) ← WS ← Runtime (:8000)
                     same-origin        internal
                     cookie auth         ?token=
                     auto-reconnect      backoff 3→60s
```

- **Runtime** owns EventBus + WS endpoint (`/api/ws/events`). FastAPI natively supports WebSocket.
- **Dashboard** bridges WS→SSE: background thread subscribes to runtime WS, fans out to all SSE clients (`/api/events/sse`).
- **Frontend** uses `EventSource` — no WS complexity in browser. Replaces `setInterval` polling.

## Key Decisions

| Decision | Choice | Why |
|----------|--------|-----|
| Event transport | EventBus (in-memory Queue) | Simple, no Redis, single-process (workers=1) |
| WS on runtime not dashboard | FastAPI `@app.websocket()` | Native support, event source lives here |
| SSE not WS on frontend | `EventSource` | Same-origin, cookie auth, auto-reconnect, simpler |
| EventBus max queue | 1000 | ~1KB per event, ample headroom |
| WS heartbeat | 30s ping | Keeps connection alive through proxies |
| SSE reconnect | Browser built-in | EventSource auto-reconnects with backoff |

## Events

| Event | Trigger | Consumers |
|-------|---------|-----------|
| `blocked_action` | `/api/evaluate` returns block, `/api/demo/simulate-blocked-action` | Governance feed |
| `override_created` | `/api/demo/simulate-blocked-action`, `POST /api/overrides` | Approvals feed |
| `override_resolved` | `POST /api/overrides/{id}/approve\|reject` | Approvals + Governance |
| `demo_reset` | `POST /api/demo/reset` | All pages |
| `heartbeat` | Every 30s on WS | Keepalive |

## Files

- `runtime/events/event_bus.py` — EventBus class (pub/sub, bounded queue)
- `runtime/events/test_event_bus.py` — Unit tests (4/4 pass)
- `tools/mcp/server/main.py` — WS endpoint + EventBus wiring in 5 routes
- `dashboard/server.py` — SSE handler + WS client bridge thread
- `dashboard/src/hooks/useEventStream.ts` — React SSE hook
- `dashboard/src/pages/Governance.tsx` — SSE-driven updates (60s fallback)
- `dashboard/src/pages/Approvals.tsx` — SSE-driven updates (60s fallback)

## Adding New Event Types

1. Publish from trigger endpoint: `_EVENT_BUS.publish("event_name", {...})`
2. Add handler type in `useEventStream.ts` `EventStreamHandlers`
3. Wire handler in page component
