"""continuity.provenance.ingestion_gate -- re-export of runtime.evidence.ingestion_gate + shared_envelope state (WQ-UNI-3374).

Document ingestion verification gate: ``IngestionGate`` enforcer +
``IngestionResult`` / ``IngestionRecord`` dataclasses + ``VALID_TARGETS``
downstream-target frozenset + ``IngestionVerificationState`` enum.
Surface re-exported verbatim; no behavior duplication.

Sources:
- ``runtime/evidence/ingestion_gate.py``
- ``runtime/evidence/shared_envelope.py`` (``IngestionVerificationState``)
"""
from __future__ import annotations

from src.protocols.runtime.evidence.ingestion_gate import (  # noqa: F401
    IngestionResult,
    IngestionRecord,
    IngestionGate,
    VALID_TARGETS,
)
from src.protocols.runtime.evidence.shared_envelope import (  # noqa: F401
    IngestionVerificationState,
)

__all__ = [
    "IngestionResult",
    "IngestionRecord",
    "IngestionGate",
    "VALID_TARGETS",
    "IngestionVerificationState",
]
