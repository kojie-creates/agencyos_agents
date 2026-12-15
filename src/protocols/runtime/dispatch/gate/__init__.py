"""
Pre-Dispatch EVF Gate package (WQ-UNI-295.2).

Public surface — siblings import from this module:

    Brief            — dispatch-time brief (§1.3)
    evaluate_brief   — primary entry (§1.2)
    GateVerdict      — Union[GatePass, GateReject]
    GatePass         — pass verdict (§1.4)
    GateReject       — reject verdict (§1.4)
    Violation        — per-invariant failure (§2.1)
    LedgerUnavailable — infrastructure failure (§1.2, §3.3)
    LedgerUnsigned   — unsigned entry on ledger (§3.4)

Stratum discipline: the gate consumes the dispatch-stratum ledger and
emits ``stratum="dispatch"`` audit events. Must not import from
``runtime/compliance/invariant/``.
"""

from src.protocols.runtime.dispatch.gate.brief import Brief  # noqa: F401
from src.protocols.runtime.dispatch.gate.gate import evaluate_brief  # noqa: F401
from src.protocols.runtime.dispatch.gate.ledger_reader import (  # noqa: F401
    CustodyRecord,
    LedgerReader,
    UnknownInvariant,
)
from src.protocols.runtime.dispatch.gate.rejection import (  # noqa: F401
    GatePass,
    GateReject,
    GateVerdict,
    LedgerUnavailable,
    LedgerUnsigned,
    Violation,
)
from src.protocols.runtime.dispatch.gate.testimony import (  # noqa: F401
    SCHEMA_VERSION as DISPATCH_ADMISSION_TESTIMONY_SCHEMA_VERSION,
    build_dispatch_admission_testimony,
    emit_dispatch_admission_testimony,
)
