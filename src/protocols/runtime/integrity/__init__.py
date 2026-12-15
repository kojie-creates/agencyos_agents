"""
WQ-UNI-058 — Societal & Workforce Impact Tracking

System integrity tracking with full traceability,
deterministic outputs, and explicit validation of all states.
"""

from .integrity_schema import (
    ValidationState,
    VALIDATION_STATES,
    IntegrityRecord,
    AdmissibilityCheck,
    ValidationResult,
    IntegrityViolation,
)
from .integrity_store import (
    IntegrityRecordStore,
    IntegrityViolationStore,
    IntegrityResultStore,
    get_integrity_record_store,
    get_integrity_violation_store,
    get_integrity_result_store,
)
from .integrity_service import (
    IntegrityTracker,
    validate_integrity,
    ADMISSIBILITY_CRITERIA,
)

__all__ = [
    # Schema
    "ValidationState",
    "VALIDATION_STATES",
    "IntegrityRecord",
    "AdmissibilityCheck",
    "ValidationResult",
    "IntegrityViolation",
    # Store
    "IntegrityRecordStore",
    "IntegrityViolationStore",
    "IntegrityResultStore",
    "get_integrity_record_store",
    "get_integrity_violation_store",
    "get_integrity_result_store",
    # Service
    "IntegrityTracker",
    "validate_integrity",
    "ADMISSIBILITY_CRITERIA",
]
