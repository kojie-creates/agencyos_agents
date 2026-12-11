# WQ-UNI-109
"""
WQ-UNI-109 — HITRUST CSF 09.ad Log Retention Policy Module.

This module implements log retention policies satisfying HITRUST CSF 09.ad
(Administrator and Operator Logs) requirements.

Exports:
  - schema: LogType, RetentionTier, ComplianceFramework, RetentionPeriod,
            LogRetentionPolicy, RetentionComplianceReport
  - engine: LogRetentionEngine, create_hitrust_compliant_engine,
            get_minimum_retention_requirements

UCL-014 Integration:
  This module builds on UCL-014 (Unified Control Layer) log infrastructure
  and does NOT duplicate log storage mechanisms. All policies reference
  runtime.state.immutable_event_log as the implementation mechanism.

Compliance Alignment:
  - HITRUST CSF 09.ad: 1 year online, 3 years archived minimum
  - FINRA 17a-4: 6 years total for financial audit logs
"""

from src.protocols.runtime.compliance.log_retention.schema import (
    ComplianceFramework,
    LogRetentionPolicy,
    LogType,
    RetentionComplianceReport,
    RetentionPeriod,
    RetentionTier,
)
from src.protocols.runtime.compliance.log_retention.engine import (
    LogRetentionEngine,
    create_hitrust_compliant_engine,
    get_minimum_retention_requirements,
)

__all__ = [
    # Schema
    "ComplianceFramework",
    "LogRetentionPolicy",
    "LogType",
    "RetentionComplianceReport",
    "RetentionPeriod",
    "RetentionTier",
    # Engine
    "LogRetentionEngine",
    "create_hitrust_compliant_engine",
    "get_minimum_retention_requirements",
]
