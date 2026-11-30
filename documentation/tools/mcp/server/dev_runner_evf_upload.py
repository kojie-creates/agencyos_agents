"""Dev runner for the event upload FastAPI backend (port 8010).

Injects an in-memory mock R2 client so the upload endpoint works without
real Cloudflare R2 credentials. Designed for the WQ-UNI-3026 manual
3-terminal verification step.

Usage:
    python tools/mcp/server/dev_runner_event_upload.py
"""

from __future__ import annotations

import os
import sys

# Provide default env values so the main module imports without error
# even when .env is not fully configured.
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-dev-skip")
os.environ.setdefault("OPENAI_API_KEY", "sk-dev-skip")
os.environ.setdefault("INNERLIGHT_API_TOKEN", "")
os.environ.setdefault(
    "event_UPLOAD_TRUST_SECRET",
    "dev-only-trust-secret-do-not-use-in-prod-32+chars",
)

from unittest.mock import MagicMock  # noqa: E402

import uvicorn  # noqa: E402

# Ensure project root (Orin/) is on path.
# __file__ = .../Orin/tools/mcp/server/dev_runner_event_upload.py
# 4x dirname -> .../Orin/
sys.path.insert(
    0,
    os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ),
)

from tools.mcp.server.main import app  # noqa: E402

# ── Mock the internal auth dependency for dev ───────────────────────────────
# The upload endpoint calls require_scope("submit") which resolves the
# internal API key through the per-org key store.  The internal key
# (ilk_e9fca7...) is registered in the dev orgs.json under the "system" org
# with scope ["submit"], so the auth gate will pass as long as the
# orgs.json at runtime_state/monitor/orgs.json contains it.
# ───────────────────────────────────────────────────────────────────────────

# ── Inject mock R2 client ───────────────────────────────────────────────────
# The upload endpoint calls _resolve_event_r2_client() which checks
# app.state.event_r2_client.  In production this is wired at startup with an
# SDK-backed S3 client; for dev we use a MagicMock so the endpoint path
# proceeds to the in-memory upload handler.
mock_r2 = MagicMock()
app.state.event_r2_client = mock_r2
app.state.event_r2_bucket = "event-uploads-dev"

if __name__ == "__main__":
    port = int(os.environ.get("event_UPLOAD_PORT", "8010"))
    print(f"event upload dev server starting on :{port} with mock R2 client.")
    print("  Bucket: event-uploads-dev")
    uvicorn.run(app, host="0.0.0.0", port=port)
