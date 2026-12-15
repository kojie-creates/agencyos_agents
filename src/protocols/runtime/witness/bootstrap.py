"""WQ-ARCH-10 — Witness verifier process-wiring bootstrap.

Registers a REAL independent witness verifier into the EnforcementGate's
ARCH-07 seam (``set_witness_verifier``) so that ``evaluate()`` decisions are
independently witnessed for real over the live ``ImmutableEventLog`` — the
property the ARCH-07 advisory wire was missing.

Independence (REQ-ARCH01-006 / REQ-ARCH10-003): the import direction is
witness -> gate. This module (witness side) imports ``set_witness_verifier``
from the gate to register itself, exactly like the EventBus registers its
publisher. The gate NEVER imports witness, and ``runtime.witness.verifier``
itself still imports no ``enforcement_gate``. The registered callable closes
over the live ``event_log`` and re-derives chain integrity through the gate-
independent SHA-256 recompute (``ImmutableEventLog.verify_chain`` ->
``runtime.state.chain_verifier.verify_chain``); it never re-runs the gate/author.

Advisory + fail-soft are preserved by the gate's ``_witness_decision`` wrapper
(WQ-ARCH-07): a verifier error can never break or alter the enforcement
decision.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import set_witness_verifier
from src.protocols.runtime.witness.verifier import (
    emit_witness_verdict,
    verify_chain_independently,
)


def make_event_log_witness(
    *, project_root: Optional[Path] = None
) -> Callable[[object], None]:
    """Build the witness verifier callable the gate's seam expects.

    The returned callable receives the ``ImmutableEventLog`` store that the
    decision was just logged to, re-verifies its chain independently via
    ``verify_chain_independently`` (which calls ``store.verify_chain()``), and
    emits the resulting verdict to the Witness JSONL audit log.
    """

    def _witness(store: object) -> None:
        verdict = verify_chain_independently(store)
        emit_witness_verdict(verdict, project_root=project_root)

    return _witness


def register_event_log_witness(
    *, project_root: Optional[Path] = None
) -> Callable[[object], None]:
    """Register the real event-log witness verifier into the gate seam.

    Call this at the process wiring point (where the event_log / EventBus
    publisher is wired). Returns the registered callable so callers can clear it
    later via ``set_witness_verifier(None)`` if needed.
    """
    verifier = make_event_log_witness(project_root=project_root)
    set_witness_verifier(verifier)
    return verifier
