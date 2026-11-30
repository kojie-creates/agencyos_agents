# Startup

5 services required for full stack:

| #   | Service                | Port | Command                                                                |
| --- | ---------------------- | ---- | ---------------------------------------------------------------------- |
| 1   | event REST API         | 8001 | `python -m uvicorn runtime.event.rest_api:get_default_app --port 8001` |
| 2   | event Upload / Ingress | 8010 | `python tools/mcp/server/dev_runner_event_upload.py`                   |
| 3   | Runtime Ingress        | 8000 | `python -m uvicorn tools.mcp.server.main:app --workers 1 --port 8000`  |
| 4   | Dashboard              | 7070 | `python dashboard/server.py`                                           |
| 5   | Frontend (Vite)        | 5173 | `(cd dashboard && npm run dev)`                                        |

## Order

Runtime (:8000) should start before Dashboard (:7070) — dashboard connects to runtime WebSocket at startup. Out-of-order start works but SSE stays dark until runtime reachable (dashboard retries with 3→60s backoff). Conventional order: 1→2→3→4→5.

Service 4 and 5 can swap; Vite dev server has no backend dependency.

## WebSocket dependency

Dashboard (:7070) connects to Runtime WS (`ws://localhost:8000/api/ws/events`) on startup. If runtime is down, dashboard retries with backoff (3→60s). SSE events unavailable until connection established.

### Auth

Dashboard WS client authenticates via `?token=<api-key>`. Source order:

1. `INNERLIGHT_API_TOKEN` env var (deprecated — kept for dev/local; migrate to per-org key before release N+1)
2. First key from `runtime_state/monitor/orgs.json` (fallback, file is volatile/unversioned)

Without auth, WS handshake returns 401 and SSE stays dark. Set `INNERLIGHT_API_TOKEN` in `.env` for reliable startup (local dev only).

### workers=1 required

EventBus uses in-memory `queue.Queue` — multi-worker uvicorn creates separate process per worker, events published on one worker never reach subscribers on another. `--workers 1` applies to **any FastAPI process** that publishes or subscribes to EventBus events (ports 8000 and 8001). Dashboard server is stdlib `BaseHTTPRequestHandler` (single-process by design).

## Env

Copy `.env.example` → `.env`, fill secrets. Auto-loaded by `tools/secrets.py` on import.

Key vars for WS bridge and runtime proxies:

| Var                      | Default                             | Required                                             |
| ------------------------ | ----------------------------------- | ---------------------------------------------------- |
| `INNERLIGHT_API_TOKEN`   | —                                   | Deprecated — local dev only (migrate to per-org key) |
| `RUNTIME_WS_URL`         | `ws://localhost:8000/api/ws/events` | Optional, override for non-local runtime             |
| `event_RUNTIME_BASE_URL` | `http://localhost:8001`             | Optional, override for non-local event API           |

## Quick verification

```bash
# Dashboard reachable
curl http://localhost:7070/

# event REST API reachable (has prism, authority, contestation routes)
curl http://localhost:8001/openapi.json

# Runtime ingress healthy
curl http://localhost:8000/healthz

# WS endpoint alive (expects 426 Upgrade Required)
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/ws/events

# SSE endpoint reachable (expects 200)
curl -s -o /dev/null -w "%{http_code}" http://localhost:7070/api/events/sse
```

## Single-terminal (background)

```bash
python -m uvicorn runtime.event.rest_api:get_default_app --port 8001 &
python tools/mcp/server/dev_runner_event_upload.py &
python -m uvicorn tools.mcp.server.main:app --workers 1 --port 8000 &
python dashboard/server.py &
(cd dashboard && npm run dev) &
```
