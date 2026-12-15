from __future__ import annotations

"""
Thin Claude host ingress wrapper for InnerLight.

Purpose:
- enforce the command boundary before normal Claude conversation flow
- route slash-first input through runtime_entrypoint_wired.handle_user_turn(...)
- return command payloads directly with no conversational bleed
- complete Claude-local runtime append and native artifact handoff

Claude-specific artifact handoff rules:
- in file-capable Claude environments, support real file handoff
- in chat-only Claude environments, do not simulate delivery
- capability must be detected, not assumed
"""


import logging
import re
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

from ...entry.runtime_entrypoint_wired import (
    handle_user_turn_structured,
    router,
    TurnResult,
)
from .claude_runtime_append import append_runtime_snapshot
from .claude_artifact_handoff import finalize_client_handoff


def _extract_delivery_bundle_path(output: str) -> Path | None:
    match = re.search(r"^delivery_bundle:\s*(.+)$", output or "", flags=re.MULTILINE)
    if not match:
        return None
    try:
        path = Path(match.group(1).strip()).expanduser().resolve()
        return path if path.exists() and path.is_file() else None
    except Exception as exc:
        logger.warning("claude_host_wrapper: delivery bundle path extraction failed: %s", exc)
        return None


def _extract_delivery_mode_from_router() -> str:
    probe = dict(getattr(router, "host_environment", {}) or {})
    return str(probe.get("delivery_mode") or "none").strip().lower()


def _mark_successful_handoff(delivery_mode: str) -> None:
    """
    Mirror proven Claude-host handoff back into the runtime health surface.

    This is additive host reporting only.
    It does not alter shared builder truth.
    """
    try:
        probe = router.runtime_health_state.setdefault("host_probe_results", {})
        probe["downloadable_artifact_handoff"] = delivery_mode in {
            "host_attachment",
            "download_link",
        }
        probe["delivery_mode"] = delivery_mode
        probe["delivery_access_confirmed"] = True
        probe["supports_user_visible_paths"] = delivery_mode in {
            "visible_path",
            "host_attachment",
            "download_link",
        }
    except Exception as exc:
        logger.warning("claude_host_wrapper: mark_successful_handoff failed: %s", exc)


def _hybrid_artifact_handoff(bundle_path: Path) -> bool:
    """
    Claude-host hybrid delivery rule.

    Truth rules:
    - bundle existence alone is never success
    - capability must be detected, not assumed
    - chat-only environments do not receive simulated delivery
    - visible_path succeeds only when the path is already host-visible
      in a confirmed file-capable environment
    - host_attachment / download_link succeed only when the host callback
      actually completes user-visible handoff
    """
    try:
        if not bundle_path.exists() or not bundle_path.is_file():
            return False

        delivery_mode = _extract_delivery_mode_from_router()

        # Chat-only environments: do not simulate delivery.
        from .claude_artifact_handoff import _is_file_capable_environment
        if not _is_file_capable_environment(delivery_mode):
            return False

        if delivery_mode == "visible_path":
            _mark_successful_handoff(delivery_mode)
            return True

        return False
    except Exception as exc:
        logger.warning("claude_host_wrapper: hybrid_artifact_handoff failed: %s", exc)
        return False


def process_user_turn(
    user_input: str,
    *,
    artifact_handoff_handler: Callable[[Path], bool] | None = None,
) -> str:
    # Structured routing — no regex command detection needed.
    # The shared entrypoint returns a TurnResult with routing metadata.
    # Do not let the shared entrypoint finalize Claude-native handoff.
    result: TurnResult = handle_user_turn_structured(
        user_input,
        artifact_handoff_handler=None,
    )

    output = result.output

    if result.requires_snapshot_append:
        output = append_runtime_snapshot(output, router)

    if result.requires_artifact_handoff:
        delivery_mode = _extract_delivery_mode_from_router()

        if artifact_handoff_handler is not None:

            def wrapped_handler(bundle_path: Path) -> bool:
                handed_off = False
                try:
                    handed_off = bool(artifact_handoff_handler(bundle_path))
                except Exception as exc:
                    logger.warning("claude_host_wrapper: artifact_handoff_handler callback failed: %s", exc)
                    handed_off = False

                if handed_off:
                    _mark_successful_handoff(delivery_mode)

                return handed_off

            handler = wrapped_handler
        else:
            handler = _hybrid_artifact_handoff

        output = finalize_client_handoff(
            output,
            artifact_handoff_handler=handler,
            delivery_mode=delivery_mode,
        )

    return output
