# WQ-UNI-010
"""
WQ-UNI-010 — External System Compliance Ingestion.

Provides schema, normalization, and storage for compliance records
ingested from external systems (e.g. JIRA, ServiceNow, GRC platforms).
"""

from src.protocols.runtime.ingestion.schema import (
    IngestionStatus,
    ExternalComplianceRecord,
    IngestionResult,
)
from src.protocols.runtime.ingestion.normalizer import ExternalRecordNormalizer
from src.protocols.runtime.ingestion.store import ExternalComplianceStore

__all__ = [
    "IngestionStatus",
    "ExternalComplianceRecord",
    "IngestionResult",
    "ExternalRecordNormalizer",
    "ExternalComplianceStore",
]
