# WQ-222: Dashboard Deployment Guide

The governance monitor dashboard (`dashboard/server.py`) runs on `localhost:7070`. The `/api/monitor` endpoint requires `X-API-Key` authentication; the root `/` serves the HTML shell publicly. This guide covers three options for exposing it over HTTPS.

---

## Option A — Quick Tunnel (cloudflared, no account) — Recommended for demos

```bash
# Install cloudflared (Windows)
winget install --id Cloudflare.cloudflared

# Start dashboard + tunnel together
python tools/start_dashboard.py
```

The script starts the dashboard server and a Cloudflare Tunnel, then prints the public URL:

```
============================================================
  Dashboard URL : https://xxxx.trycloudflare.com
  API endpoint  : https://xxxx.trycloudflare.com/api/monitor
  Auth          : X-API-Key header required
============================================================
```

Share the URL and the customer's API key. The customer opens the URL in a browser and the dashboard fetches data using their key.

Press `Ctrl+C` to shut down both processes.

---

## Option B — Named Tunnel (cloudflared, free account) — Stable subdomain

Create a Cloudflare account, run `cloudflared tunnel create orin-dashboard`, and configure a DNS CNAME pointing to the tunnel. This gives a stable subdomain that survives restarts.

Reference: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/

---

## Option C — VPS (production)

Run `python -m dashboard.server` behind nginx with a Let's Encrypt certificate for full TLS termination, process management, and logging. Suitable for persistent multi-user access.

---

## Security (already implemented)

- `/api/monitor` requires a valid `X-API-Key` header — `401` returned for missing or invalid keys.
- `/` serves the HTML app (no key required to load the page — the app prompts for the key in the browser).
- No org data is accessible without a valid key; the HTML shell contains no data.
- The server binds to `127.0.0.1` only — not reachable directly from the network; cloudflared connects locally.

---

## Known Limitations

| Limitation | Detail |
|---|---|
| URL changes on restart | Quick tunnel URL is ephemeral — share a new URL each session. Use Option B for a stable URL. |
| No rate limiting | No per-key or per-IP rate limiting is implemented. |
| Single-process server | `http.server` is not suitable for more than ~5 concurrent users. |
| TLS in Python | TLS is not terminated in the Python server — cloudflared handles it. |
