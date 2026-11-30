"""Slack closure reporter — subscribes to terminal runner events.

Usage
-----
Register during runner startup::

    from tools.slack import closure_reporter
    closure_reporter.register(events)

Requires ``OBEXGATE_SLACK_WEBHOOK_URL`` env var. Without it, ``register()``
is a no-op (logs a warning). ``OBEXGATE_SLACK_CHANNEL_ID`` is optional; if
set it is included in the message body so Slack posts to that channel.
"""
from __future__ import annotations

import logging
import os
import urllib.error
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)


def register(bus: Any) -> None:
    """Subscribe to terminal runner events.

    *bus* must expose ``subscribe(event_name, handler)``.
    If ``OBEXGATE_SLACK_WEBHOOK_URL`` is missing, registration is skipped.
    """
    webhook = os.environ.get("OBEXGATE_SLACK_WEBHOOK_URL")
    if not webhook:
        logger.warning("OBEXGATE_SLACK_WEBHOOK_URL not set — Slack reporter disabled")
        return

    bus.subscribe("ticket_closed", _on_ticket_closed)
    bus.subscribe("ticket_blocked_terminal", _on_ticket_blocked_terminal)
    logger.info("Slack closure reporter registered for ticket_closed + ticket_blocked_terminal")


def _on_ticket_closed(wq_id: str, verdict: str) -> None:
    """Handle a ticket_closed event."""
    body = format_closure_message(wq_id, verdict)
    _post_to_slack(body)


def _on_ticket_blocked_terminal(wq_id: str, reason: str) -> None:
    """Handle a ticket_blocked_terminal event."""
    body = format_blocked_message(wq_id, reason)
    _post_to_slack(body)


# -- mockable seam -----------------------------------------------------------

def _post_to_slack(body: dict) -> None:
    """Post a message body to the Slack webhook.

    Exposed as a module-level function so tests can patch it.
    """
    webhook = os.environ["OBEXGATE_SLACK_WEBHOOK_URL"]
    data = json_dumps(body).encode("utf-8")
    req = urllib.request.Request(
        webhook,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req, timeout=10)
        logger.info("Slack POST responded %s", resp.status)
    except urllib.error.URLError as exc:
        logger.error("Slack POST failed: %s", exc)


# -- formatters (delegated to _formatters for cleaner split) ----------------

def format_closure_message(wq_id: str, verdict: str) -> dict:
    """Build a Slack message body for a ticket_closed event."""
    return {
        "text": f"Ticket *{wq_id}* closed. Verdict: {verdict}",
        **(_channel_block()),
    }


def format_blocked_message(wq_id: str, reason: str) -> dict:
    """Build a Slack message body for a ticket_blocked_terminal event."""
    return {
        "text": f"Ticket *{wq_id}* blocked. Reason: {reason}",
        **(_channel_block()),
    }


# -- internal helpers -------------------------------------------------------

def _channel_block() -> dict:
    """Return ``{\"channel\": ...}`` fragment if env var is set, else empty."""
    channel = os.environ.get("OBEXGATE_SLACK_CHANNEL_ID")
    if channel:
        return {"channel": channel}
    return {}


def json_dumps(obj: Any) -> str:
    """Minimal JSON dumps — kept as module-level for mocking in tests."""
    import json
    return json.dumps(obj)
