"""
Claude-local artifact handoff bridge for InnerLight.

Purpose:
- complete native attachment handoff for /client in the Claude host path
- preserve shared builder truth
- upgrade /client from blocked -> executed only after real handoff succeeds

Claude-specific handoff rules:
- in file-capable Claude environments, support real file handoff
- in chat-only Claude environments, do not simulate delivery
- capability must be detected, not assumed
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable
import re

logger = logging.getLogger(__name__)


_ATTACHMENT_BLOCKED_STAGE = "blocked_stage: artifact_handoff"
_STATUS_BLOCKED = "status: blocked"
_STATUS_EXECUTED = "status: executed"

# Delivery modes that indicate a file-capable Claude environment.
_FILE_CAPABLE_DELIVERY_MODES = {
    "visible_path",
    "host_attachment",
    "download_link",
}

# Delivery modes that indicate a chat-only Claude environment.
_CHAT_ONLY_DELIVERY_MODES = {
    "none",
    "chat_only",
    "",
}


def _extract_delivery_bundle_path(output_text: str) -> str:
    match = re.search(r"^delivery_bundle:\s*(.+)$", output_text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def _has_artifact_handoff_block(output_text: str) -> bool:
    text = output_text or ""
    return _STATUS_BLOCKED in text and _ATTACHMENT_BLOCKED_STAGE in text


def _is_file_capable_environment(delivery_mode: str) -> bool:
    """
    Detect whether the Claude host environment supports real file handoff.

    Returns True only for known file-capable delivery modes.
    Returns False for chat-only environments and unknown modes.

    Capability is detected, not assumed.
    Unknown delivery modes are treated as not file-capable.
    """
    return delivery_mode.strip().lower() in _FILE_CAPABLE_DELIVERY_MODES


def _replace_status_blocked_with_executed(output_text: str) -> str:
    return output_text.replace(_STATUS_BLOCKED, _STATUS_EXECUTED, 1)


def _remove_artifact_handoff_block(output_text: str) -> str:
    lines = output_text.splitlines()
    filtered: list[str] = []

    skip_prefixes = {
        "blocked_stage: artifact_handoff",
        "detail: delivery_bundle_created_but_not_user_visible_in_host",
    }

    for line in lines:
        stripped = line.strip()
        if stripped in skip_prefixes:
            continue
        filtered.append(line)

    return "\n".join(filtered).rstrip() + "\n"


def finalize_client_handoff(
    output_text: str,
    *,
    artifact_handoff_handler: Callable[[Path], bool] | None = None,
    delivery_mode: str = "",
) -> str:
    """
    Finalize /client artifact handoff for the Claude host.

    Claude-specific behavior:
    - if the environment is chat-only, return the blocked output unchanged
      (do not simulate delivery)
    - if the environment is file-capable, attempt real handoff via handler
    - if no handler is provided in a file-capable environment, the blocked
      output is returned unchanged (handoff cannot complete without a handler)
    """
    text = output_text or ""

    if not _has_artifact_handoff_block(text):
        return text

    bundle_path_str = _extract_delivery_bundle_path(text)
    if not bundle_path_str:
        return text

    bundle_path = Path(bundle_path_str).expanduser().resolve()
    if not bundle_path.exists() or not bundle_path.is_file():
        return text

    # Chat-only environment: do not simulate delivery.
    if not _is_file_capable_environment(delivery_mode):
        return text

    # File-capable environment: real handoff requires a handler.
    if artifact_handoff_handler is None:
        return text

    handed_off = False
    try:
        handed_off = bool(artifact_handoff_handler(bundle_path))
    except Exception as exc:
        logger.warning("claude_artifact_handoff: finalize_client_handoff failed: %s", exc)
        handed_off = False

    if not handed_off:
        return text

    executed_text = _replace_status_blocked_with_executed(text)
    executed_text = _remove_artifact_handoff_block(executed_text)

    if not executed_text.endswith("\n"):
        executed_text += "\n"

    return executed_text
