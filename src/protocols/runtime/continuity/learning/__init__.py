"""continuity.learning — facade re-export of learning lifecycle.

REQ-3412-004. Re-exports the learning-lifecycle primitives from the
existing implementation at
``runtime/governance/resilience/learning_lifecycle.py`` (WQ-UNI-3295), so
consumers can import the Memory-node surface via
``from src.protocols.runtime.continuity import learning``.

Design/code naming reconciliation
---------------------------------
The architect design (WQ-UNI-3412 §4.2) speculatively named two types
``LearningObservation`` and ``LifecycleHandle`` that do not exist on disk.
The actual on-disk surface uses ``LearningProposal`` (the state-carrying
object) and ``LearningReceipt`` (the per-transition receipt). ``submit_observation``
returns ``tuple[LearningProposal, LearningReceipt]``. This facade
re-exports the actual symbols. The design-vs-code naming drift is flagged
in team/handoffs/WQ-UNI-3412_implementation_report.md and should be
reconciled by the per-family engineering ticket WQ-UNI-3415.

Source module: runtime/governance/resilience/learning_lifecycle.py
"""
from __future__ import annotations

from src.protocols.runtime.governance.resilience.learning_lifecycle import (  # noqa: F401
    LearningReceiptLedger,
    apply_approved,
    approve_proposal,
    export_ledger,
    promote_to_proposal,
    promote_to_recommendation,
    reject,
    submit_observation,
    withdraw,
)
from src.protocols.runtime.governance.resilience.learning_receipt import (  # noqa: F401
    LearningProposal,
    LearningReceipt,
    LearningState,
)

__all__ = [
    "LearningProposal",
    "LearningReceipt",
    "LearningReceiptLedger",
    "LearningState",
    "apply_approved",
    "approve_proposal",
    "export_ledger",
    "promote_to_proposal",
    "promote_to_recommendation",
    "reject",
    "submit_observation",
    "withdraw",
]
