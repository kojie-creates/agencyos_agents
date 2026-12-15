"""
WQ-UNI-042 — Temporal Validity Engine: Multi-Domain Evaluator

Multi-domain temporal validity evaluator that integrates with:
  - RegulatoryFrameworkStore (regulatory frameworks)
  - AlgorithmRegistry (cryptographic algorithms)
  - Rule versioning (rule lifecycle states)
  - Workflow lifecycle (workflow states)

Produces unified validity reports across all domains.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING

from .validity_window import (
    ValidityCondition,
    TemporalValidityWindow,
    ValidityReport,
)
from .temporal_validity import (
    evaluate_framework_validity,
    evaluate_algorithm_validity,
    evaluate_temporal_validity,
)


if TYPE_CHECKING:
    from src.protocols.runtime.compliance.regulatory_framework import RegulatoryFrameworkStore
    from src.protocols.runtime.secrets_management.crypto_timeline import AlgorithmRegistry, DeprecationEngine


@dataclass
class DomainValidityResult:
    """
    Validity result for a single domain.

    Fields:
        domain: Domain name (e.g., "regulatory", "cryptographic", "rule", "workflow")
        total_entities: Number of entities evaluated in this domain
        valid_count: Number with VALID condition
        expired_count: Number with EXPIRED condition
        deprecated_count: Number with DEPRECATED condition
        not_yet_valid_count: Number with NOT_YET_VALID condition
        windows: List of TemporalValidityWindow for each entity
    """
    domain: str
    total_entities: int
    valid_count: int
    expired_count: int
    deprecated_count: int
    not_yet_valid_count: int
    windows: list[TemporalValidityWindow]


@dataclass
class CrossDomainValidityReport:
    """
    Aggregated validity report across all domains.

    Fields:
        report_id: Unique report identifier
        evaluated_at: ISO8601 timestamp of evaluation
        domains: List of DomainValidityResult per domain
        overall_valid_count: Total VALID across all domains
        overall_expired_count: Total EXPIRED across all domains
        overall_deprecated_count: Total DEPRECATED across all domains
        overall_not_yet_valid_count: Total NOT_YET_VALID across all domains
    """
    report_id: str
    evaluated_at: str
    domains: list[DomainValidityResult]
    overall_valid_count: int
    overall_expired_count: int
    overall_deprecated_count: int
    overall_not_yet_valid_count: int

    @property
    def has_expired(self) -> bool:
        """True if any domain has expired entities."""
        return self.overall_expired_count > 0

    @property
    def has_deprecated(self) -> bool:
        """True if any domain has deprecated entities."""
        return self.overall_deprecated_count > 0

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "evaluated_at": self.evaluated_at,
            "domains": [
                {
                    "domain": d.domain,
                    "total_entities": d.total_entities,
                    "valid_count": d.valid_count,
                    "expired_count": d.expired_count,
                    "deprecated_count": d.deprecated_count,
                    "not_yet_valid_count": d.not_yet_valid_count,
                    "windows": [w.to_dict() for w in d.windows],
                }
                for d in self.domains
            ],
            "overall_valid_count": self.overall_valid_count,
            "overall_expired_count": self.overall_expired_count,
            "overall_deprecated_count": self.overall_deprecated_count,
            "overall_not_yet_valid_count": self.overall_not_yet_valid_count,
        }


class TemporalValidityEvaluator:
    """
    Multi-domain temporal validity evaluator.

    Integrates with existing domain-specific stores and engines
    to produce unified validity reports.

    Usage:
        evaluator = TemporalValidityEvaluator(
            framework_store=framework_store,
            algorithm_registry=algorithm_registry,
        )
        report = evaluator.evaluate_all_domains()
        if report.has_expired:
            # Handle expired entities
    """

    def __init__(
        self,
        framework_store: Optional["RegulatoryFrameworkStore"] = None,
        algorithm_registry: Optional["AlgorithmRegistry"] = None,
    ):
        """
        Initialize evaluator with domain-specific stores.

        Args:
            framework_store: RegulatoryFrameworkStore for framework validity
            algorithm_registry: AlgorithmRegistry for crypto algorithm validity
        """
        self._framework_store = framework_store
        self._algorithm_registry = algorithm_registry

    def evaluate_regulatory_domain(
        self,
        evaluated_at: Optional[datetime] = None,
    ) -> DomainValidityResult:
        """
        Evaluate validity of all regulatory frameworks.

        Args:
            evaluated_at: Reference datetime

        Returns:
            DomainValidityResult for regulatory domain
        """
        if evaluated_at is None:
            evaluated_at = datetime.now(timezone.utc)

        windows = []
        counts = {c: 0 for c in ValidityCondition}

        if self._framework_store:
            for fid, raw in self._framework_store._current.items():
                window = evaluate_framework_validity(
                    framework_id=fid,
                    effective_date=raw.get("effective_date"),
                    expires_at=raw.get("expires_at"),
                    evaluated_at=evaluated_at,
                )
                windows.append(window)
                counts[window.condition] += 1

        return DomainValidityResult(
            domain="regulatory",
            total_entities=len(windows),
            valid_count=counts[ValidityCondition.VALID],
            expired_count=counts[ValidityCondition.EXPIRED],
            deprecated_count=counts[ValidityCondition.DEPRECATED],
            not_yet_valid_count=counts[ValidityCondition.NOT_YET_VALID],
            windows=windows,
        )

    def evaluate_cryptographic_domain(
        self,
        evaluated_at: Optional[datetime] = None,
    ) -> DomainValidityResult:
        """
        Evaluate validity of all cryptographic algorithms.

        Args:
            evaluated_at: Reference datetime

        Returns:
            DomainValidityResult for cryptographic domain
        """
        if evaluated_at is None:
            evaluated_at = datetime.now(timezone.utc)

        windows = []
        counts = {c: 0 for c in ValidityCondition}

        if self._algorithm_registry:
            for record in self._algorithm_registry.all_records():
                window = evaluate_algorithm_validity(
                    algorithm_id=record.algorithm_id,
                    activation_date=record.activation_date.isoformat(),
                    sunset_date=record.sunset_date.isoformat(),
                    hard_deadline=record.hard_deadline.isoformat(),
                    evaluated_at=evaluated_at,
                )
                windows.append(window)
                counts[window.condition] += 1

        return DomainValidityResult(
            domain="cryptographic",
            total_entities=len(windows),
            valid_count=counts[ValidityCondition.VALID],
            expired_count=counts[ValidityCondition.EXPIRED],
            deprecated_count=counts[ValidityCondition.DEPRECATED],
            not_yet_valid_count=counts[ValidityCondition.NOT_YET_VALID],
            windows=windows,
        )

    def evaluate_all_domains(
        self,
        evaluated_at: Optional[datetime] = None,
    ) -> CrossDomainValidityReport:
        """
        Evaluate validity across all domains.

        Args:
            evaluated_at: Reference datetime

        Returns:
            CrossDomainValidityReport with aggregated results
        """
        if evaluated_at is None:
            evaluated_at = datetime.now(timezone.utc)

        domains = [
            self.evaluate_regulatory_domain(evaluated_at),
            self.evaluate_cryptographic_domain(evaluated_at),
        ]

        overall_valid = sum(d.valid_count for d in domains)
        overall_expired = sum(d.expired_count for d in domains)
        overall_deprecated = sum(d.deprecated_count for d in domains)
        overall_not_yet_valid = sum(d.not_yet_valid_count for d in domains)

        return CrossDomainValidityReport(
            report_id=str(uuid.uuid4()),
            evaluated_at=evaluated_at.isoformat(),
            domains=domains,
            overall_valid_count=overall_valid,
            overall_expired_count=overall_expired,
            overall_deprecated_count=overall_deprecated,
            overall_not_yet_valid_count=overall_not_yet_valid,
        )
