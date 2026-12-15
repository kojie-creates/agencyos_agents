"""
ART-10 Data Governance Record — WQ-UNI-086
=========================================
EU AI Act Article 10 compliance: training, validation, and testing data
governance for high-risk AI systems.

Governed artifact — do not modify without architectural review.

Article 10(2) requires that high-risk AI systems use data that is:
  (a) relevant — appropriate for the intended purpose
  (b) representative — free of bias and reflective of the target population
  (c) free of errors — subject to appropriate data quality management
  (d) complete — covers the required input space adequately

This module provides the ART-10 data governance record writer.
The record is written to the ImmutableEventLog under eu_ai_act governance events.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


# ---------------------------------------------------------------------------
# ART-10 Data Quality Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataQualityCriteria:
    """
    The four data quality criteria required by EU AI Act Article 10(2).

    All fields are required. Each criterion must be attested as True for
    the data to pass ART-10 governance.
    """

    relevance: bool
    representativeness: bool
    error_free: bool
    completeness: bool

    def all_satisfied(self) -> bool:
        """Return True only if all four criteria are satisfied."""
        return all([self.relevance, self.representativeness, self.error_free, self.completeness])

    def unsatisfied_reasons(self) -> tuple[str, ...]:
        """Return human-readable list of unsatisfied criteria."""
        reasons = []
        if not self.relevance:
            reasons.append("relevance: data is not appropriate for the intended purpose")
        if not self.representativeness:
            reasons.append("representativeness: data is not free of bias or not reflective of target population")
        if not self.error_free:
            reasons.append("error_free: data quality management has not been applied or errors remain")
        if not self.completeness:
            reasons.append("completeness: data does not adequately cover the required input space")
        return tuple(reasons)


# ---------------------------------------------------------------------------
# ART-10 Data Governance Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ART10GovernanceRecord:
    """
    EU AI Act Article 10 data governance record.

    Produced when high-risk AI system training, validation, or testing data
    passes all four ART-10(2) quality criteria. Written to the ImmutableEventLog
    as a governable artifact under the eu_ai_act framework.

    Attributes:
        record_id:         Unique identifier for this record (UUID v4).
        dataset_id:        Identifier of the dataset being attested.
        dataset_version:    Version string of the dataset at time of attestation.
        criteria:          DataQualityCriteria — all four ART-10(2) criteria.
        attestor:          Role or actor that attested the criteria.
        attestor_authority: Authority basis for the attestation.
        relevance_documentation:     Description of how relevance was established.
        representativeness_documentation: Description of representativeness assurance.
        error_free_attestation:     Description of data quality management applied.
        completeness_hash:          SHA256 hash of data demonstrating completeness coverage.
        timestamp:                 ISO8601 UTC timestamp of record creation.
        jurisdiction:             Jurisdiction identifier (default "EU").
        framework:                Compliance framework (default "EU_AI_ACT").
        correlation_hash:         Deterministic hash for cross-record correlation.
    """

    record_id: str
    dataset_id: str
    dataset_version: str
    criteria: DataQualityCriteria
    attestor: str
    attestor_authority: str
    relevance_documentation: str
    representativeness_documentation: str
    error_free_attestation: str
    completeness_hash: str
    timestamp: str
    jurisdiction: str
    framework: str
    correlation_hash: str


# ---------------------------------------------------------------------------
# ART-10 Data Quality Check Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataQualityCheckResult:
    """
    Result of an ART-10 data quality evaluation.

    Used by the enforcement gate to determine whether to emit a violation.
    """

    dataset_id: str
    passed: bool
    criteria: DataQualityCriteria
    timestamp: str
    violation_id: Optional[str] = None
    unsatisfied_reasons: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_criteria(
        cls,
        dataset_id: str,
        criteria: DataQualityCriteria,
        *,
        now_fn: Optional[callable] = None,
    ) -> "DataQualityCheckResult":
        """
        Construct a check result from a DataQualityCriteria assessment.

        If all criteria are satisfied, returns a passing result.
        Otherwise returns a failing result with the violation_id set to None
        (caller must assign the violation_id before writing the violation record).
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(tz=timezone.utc).isoformat())
        passed = criteria.all_satisfied()
        if passed:
            return cls(
                dataset_id=dataset_id,
                passed=True,
                criteria=criteria,
                timestamp=_now(),
                unsatisfied_reasons=(),
            )
        else:
            return cls(
                dataset_id=dataset_id,
                passed=False,
                criteria=criteria,
                timestamp=_now(),
                violation_id=None,
                unsatisfied_reasons=criteria.unsatisfied_reasons(),
            )


# ---------------------------------------------------------------------------
# ART-10 Data Quality Record Writer
# ---------------------------------------------------------------------------

class ART10GovernanceRecordWriter:
    """
    Writes ART-10 data governance records.

    Follows the writer pattern: constructs a frozen ART10GovernanceRecord
    from attestor-supplied criteria and documentation.

    The record is NOT automatically persisted — callers write it to the
    ImmutableEventLog as a eu_ai_act_art10_governance_record event.
    """

    def __init__(self, default_attestor: str = "governance-attestor"):
        """
        Initialize the writer.

        Parameters
        ----------
        default_attestor:
            Default attestor role when not supplied to write().
        """
        self._default_attestor = default_attestor
        self._default_authority = "EU AI Act Article 10 compliance attestation"

    def write(
        self,
        dataset_id: str,
        dataset_version: str,
        criteria: DataQualityCriteria,
        *,
        attestor: Optional[str] = None,
        attestor_authority: Optional[str] = None,
        relevance_documentation: str = "",
        representativeness_documentation: str = "",
        error_free_attestation: str = "",
        completeness_hash: Optional[str] = None,
        jurisdiction: str = "EU",
        framework: str = "EU_AI_ACT",
        now_fn: Optional[callable] = None,
        record_id_fn: Optional[callable] = None,
    ) -> ART10GovernanceRecord:
        """
        Write an ART-10 data governance record.

        Parameters
        ----------
        dataset_id:
            Unique identifier of the dataset being attested.
        dataset_version:
            Version string of the dataset.
        criteria:
            DataQualityCriteria — all four ART-10(2) criteria.
        attestor:
            Role or actor making the attestation. Defaults to constructor default.
        attestor_authority:
            Authority basis for the attestation. Defaults to constructor default.
        relevance_documentation:
            Description of how dataset relevance was established.
        representativeness_documentation:
            Description of representativeness assurance methodology.
        error_free_attestation:
            Description of data quality management applied.
        completeness_hash:
            SHA256 hash of data demonstrating completeness coverage.
            If not supplied, computed from dataset_id + dataset_version.
        jurisdiction:
            Jurisdiction identifier (default "EU").
        framework:
            Compliance framework (default "EU_AI_ACT").
        now_fn:
            Override for testing.
        record_id_fn:
            Override for testing.

        Returns
        -------
        ART10GovernanceRecord
            The frozen governance record.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(tz=timezone.utc).isoformat())
        _new_id = record_id_fn if record_id_fn is not None else (lambda: str(uuid.uuid4()))

        if completeness_hash is None:
            completeness_hash = hashlib.sha256(
                f"{dataset_id}:{dataset_version}".encode("utf-8")
            ).hexdigest()

        record = ART10GovernanceRecord(
            record_id=_new_id(),
            dataset_id=dataset_id,
            dataset_version=dataset_version,
            criteria=criteria,
            attestor=attestor or self._default_attestor,
            attestor_authority=attestor_authority or self._default_authority,
            relevance_documentation=relevance_documentation,
            representativeness_documentation=representativeness_documentation,
            error_free_attestation=error_free_attestation,
            completeness_hash=completeness_hash,
            timestamp=_now(),
            jurisdiction=jurisdiction,
            framework=framework,
            correlation_hash=self._compute_correlation_hash(dataset_id, dataset_version, completeness_hash),
        )
        return record

    @staticmethod
    def _compute_correlation_hash(dataset_id: str, dataset_version: str, completeness_hash: str) -> str:
        """Compute a deterministic correlation hash for the record."""
        raw = f"{dataset_id}:{dataset_version}:{completeness_hash}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

ART10_RECORD_WRITER = ART10GovernanceRecordWriter()


def check_art10_data_quality(
    dataset_id: str,
    dataset_version: str,
    criteria: DataQualityCriteria,
    *,
    now_fn: Optional[callable] = None,
) -> DataQualityCheckResult:
    """
    Evaluate a dataset against the four ART-10(2) data quality criteria.

    Parameters
    ----------
    dataset_id:
        Identifier of the dataset.
    dataset_version:
        Version of the dataset.
    criteria:
        DataQualityCriteria — the four ART-10(2) criteria assessments.
    now_fn:
        Override for testing.

    Returns
    -------
    DataQualityCheckResult
        Passing result if all criteria are satisfied; failing result otherwise.
    """
    return DataQualityCheckResult.from_criteria(
        dataset_id=dataset_id,
        criteria=criteria,
        now_fn=now_fn,
    )


__all__ = [
    "DataQualityCriteria",
    "ART10GovernanceRecord",
    "DataQualityCheckResult",
    "ART10GovernanceRecordWriter",
    "ART10_RECORD_WRITER",
    "check_art10_data_quality",
]
