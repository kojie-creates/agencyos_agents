"""
Operational integrity subsystem - WQ-329.

Public exports for scoring, attestation persistence, and monitoring.
"""

from src.protocols.runtime.operational_integrity.attestation_store import AttestationStore
from src.protocols.runtime.operational_integrity.collectors import (
    sample_config_validity,
    sample_events,
    sample_failure_rate,
    sample_missing_log_rate,
)
from src.protocols.runtime.operational_integrity.monitor import IntegrityMonitor
from src.protocols.runtime.operational_integrity.schema import (
    IntegrityAttestation,
    IntegrityBand,
    IntegrityMonitorConfig,
    IntegritySubScores,
)
from src.protocols.runtime.operational_integrity.score import (
    classify_band,
    clamp01,
    compute_integrity_score,
)

__all__ = [
    "AttestationStore",
    "IntegrityAttestation",
    "IntegrityBand",
    "IntegrityMonitor",
    "IntegrityMonitorConfig",
    "IntegritySubScores",
    "classify_band",
    "clamp01",
    "compute_integrity_score",
    "sample_config_validity",
    "sample_events",
    "sample_failure_rate",
    "sample_missing_log_rate",
]
