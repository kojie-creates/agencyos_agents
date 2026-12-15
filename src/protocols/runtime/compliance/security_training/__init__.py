# WQ-UNI-111
"""
WQ-UNI-111 — HITRUST CSF 07.b Security Awareness & Training Program.

This module provides:
  - schema: Frozen dataclasses (TrainingProgram, TrainingRecord,
    CompletionStatus, TrainingRequirement) for training program structure.
  - engine: SecurityTrainingEngine with assign_training(),
    track_completion(), and generate_compliance_report().

Aligns with ISO 42001 Clause 7.2 (Competence) and Clause 7.3 (Awareness).
"""

from .schema import (
    CompletionStatus,
    PersonnelCategory,
    TrainingComplianceReport,
    TrainingProgram,
    TrainingRecord,
    TrainingRequirement,
    TrainingType,
)
from .engine import SecurityTrainingEngine

__all__ = [
    "CompletionStatus",
    "PersonnelCategory",
    "TrainingComplianceReport",
    "TrainingProgram",
    "TrainingRecord",
    "TrainingRequirement",
    "TrainingType",
    "SecurityTrainingEngine",
]
