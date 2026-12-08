"""
Execution boundary gate — bind point 1.3.

Wraps dispatch handlers with execution proof enforcement per
context/governance/bind_time_constraint_layer.md section 1.3.

This module does NOT modify host_router.py or admissibility_gate.py.
It installs itself externally by wrapping registered handlers on the
router after construction.

Fail-closed: if execution proof does not return "confirmed", the
handler does not execute and a DenialRecord is emitted.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

from ..entry.execution_proof import run_execution_proof
from ..router.app_state import DenialRecord
from .external_action_hold import (  # noqa: F401 — re-exported for callers
    HoldResult,
    hold_external_action,
    confirm_hold,
    deny_hold,
    register_integration,
    set_emit_fn,
)

logger = logging.getLogger(__name__)


def _wrap_handler(
    handler: Callable,
    state_root: Path,
    app_state_ref: Callable,
) -> Callable:
    """Wrap a dispatch handler with execution proof enforcement.

    Args:
        handler: The original handler (conversation_handler or registry entry).
        state_root: Runtime state root for proof file generation.
        app_state_ref: Callable returning the current AppState instance.

    Returns:
        Wrapped handler that enforces execution proof before delegation.
    """

    def _enforced(payload: dict[str, Any]) -> str:
        proof = run_execution_proof(state_root)

        if proof.state == "confirmed":
            return handler(payload)

        # Fail closed — emit denial, do not execute handler.
        app_state = app_state_ref()
        denial = DenialRecord(
            bind_site="execution_boundary",
            admissibility="inadmissible",
            reason=f"execution_proof_{proof.state}: {proof.detail}",
        )
        app_state.last_denial_record = denial

        logger.warning(
            "Execution boundary blocked dispatch: %s — %s",
            proof.state,
            proof.detail,
        )
        return ""  # fail-closed sentinel

    return _enforced


def install_execution_boundary(router: Any) -> None:
    """Install execution boundary enforcement on a HostRouter instance.

    Wraps conversation_handler and all host_registry entries with
    execution proof checking. Called once after router construction.

    Does not modify host_router.py or admissibility_gate.py.
    """
    state_root = Path(router.runtime_root) / "runtime_state"
    app_state_ref = lambda: router.app_state  # noqa: E731

    if router.conversation_handler is not None:
        router.conversation_handler = _wrap_handler(
            router.conversation_handler,
            state_root,
            app_state_ref,
        )

    for provider, handler in list(router.host_registry.items()):
        router.host_registry[provider] = _wrap_handler(
            handler,
            state_root,
            app_state_ref,
        )

    logger.info("Execution boundary gate installed (bind point 1.3)")


# ---------------------------------------------------------------------------
# External integration registration — WQ-207
# ---------------------------------------------------------------------------


def register_external_integration(
    integration_id: str,
    consequence_window_seconds: float,
    rollback_fn: Callable,
) -> None:
    """Register an external integration with its rollback handler and consequence window.

    Called at bind time by the integration — not by the runtime.

    Args:
        integration_id:             Unique identifier for the integration.
        consequence_window_seconds: Max seconds an action can be held before auto-deny.
                                    Declared per-integration, not global.
        rollback_fn:                Undo callable provided by the integration.
                                    Signature: (hold: ExternalActionHold) -> None
    """
    register_integration(integration_id, consequence_window_seconds, rollback_fn)


# Re-export hold interface — callers import from this module only
__all__ = [
    "install_execution_boundary",
    "register_external_integration",
    "confirm_hold",
    "deny_hold",
    "set_emit_fn",
]
