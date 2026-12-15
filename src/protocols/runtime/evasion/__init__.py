"""
runtime.evasion — Adversarial Misuse & Evasion Detection (WQ-313, WQ-UNI-3541).
"""

from src.protocols.runtime.evasion.detector import EvasionDetector, EvasionEvent
from src.protocols.runtime.evasion.evasion_log import EvasionLog

# WQ-UNI-3541 — scoring
from src.protocols.runtime.evasion.scorer import (
    compute_anomaly_score,
    severity_level,
    severity_from_event,
    SEVERITY_THRESHOLD_LOW,
    SEVERITY_THRESHOLD_MEDIUM,
    SEVERITY_THRESHOLD_HIGH,
)

# WQ-UNI-3541 — audit log
from src.protocols.runtime.evasion.audit_log import (
    EvasionAuditRecord,
    ChainIntegrityReport,
    EvasionAuditLog,
    EVASION_GENESIS_HASH,
)

# WQ-UNI-3541 — witness bridge
from src.protocols.runtime.evasion.witness_bridge import EvasionWitnessBridge

__all__ = [
    # WQ-313
    "EvasionDetector",
    "EvasionEvent",
    "EvasionLog",
    # WQ-UNI-3541 scorer
    "compute_anomaly_score",
    "severity_level",
    "severity_from_event",
    "SEVERITY_THRESHOLD_LOW",
    "SEVERITY_THRESHOLD_MEDIUM",
    "SEVERITY_THRESHOLD_HIGH",
    # WQ-UNI-3541 audit
    "EvasionAuditRecord",
    "ChainIntegrityReport",
    "EvasionAuditLog",
    "EVASION_GENESIS_HASH",
    # WQ-UNI-3541 witness
    "EvasionWitnessBridge",
]
