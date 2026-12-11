"""continuity.action_memory — facade re-export of governance action memory.

REQ-3412-003. Re-exports the action-memory primitives from the existing
implementation at ``runtime/governance/infrastructure/action_memory.py``
(WQ-UNI-3290), so consumers can import the Memory-node surface via
``from src.protocols.runtime.continuity import action_memory``.

Design/code naming reconciliation
---------------------------------
The architect design (WQ-UNI-3412 §4.1) speculatively named two function
symbols ``record_action_pattern`` and ``query_action_memory`` that do not
exist on disk. The actual on-disk surface (per
``runtime/governance/infrastructure/action_memory.py.__all__``) is built
around ``observe`` (write path) and ``evaluate_thresholds`` /
``export_memory`` (read path). This facade re-exports the actual symbols.
The design-vs-code naming drift is flagged in
team/handoffs/WQ-UNI-3412_implementation_report.md and should be
reconciled by the per-family engineering ticket WQ-UNI-3414 (which may
either add the design-named convenience wrappers or update the design to
match the code).

Source module: runtime/governance/infrastructure/action_memory.py
Type sources: runtime/governance/infrastructure/pattern_signature.py,
              runtime/governance/infrastructure/alert_threshold.py
"""
from __future__ import annotations

from src.protocols.runtime.governance.infrastructure.action_memory import (  # noqa: F401
    ActionMemory,
    AlertReceipt,
    MemoryEntry,
    MemoryUpdateResult,
    confidence_for_count,
    evaluate_thresholds,
    export_alerts,
    export_memory,
    iter_expiring,
    observe,
    parse_iso_duration,
    persist_alert,
    persist_entry,
    recommend_from_alert,
)
from src.protocols.runtime.governance.infrastructure.alert_threshold import (  # noqa: F401
    AlertThreshold,
    AlertThresholdPolicy,
)
from src.protocols.runtime.governance.infrastructure.pattern_signature import (  # noqa: F401
    PatternKind,
    PatternSignature,
)

__all__ = [
    "ActionMemory",
    "AlertReceipt",
    "AlertThreshold",
    "AlertThresholdPolicy",
    "MemoryEntry",
    "MemoryUpdateResult",
    "PatternKind",
    "PatternSignature",
    "confidence_for_count",
    "evaluate_thresholds",
    "export_alerts",
    "export_memory",
    "iter_expiring",
    "observe",
    "parse_iso_duration",
    "persist_alert",
    "persist_entry",
    "recommend_from_alert",
]
