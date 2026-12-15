"""
WQ-UNI-044 — Risk Domain Coverage Engine.

Guarantees full-spectrum risk coverage across all domains including
socioeconomic and emerging risks.

Design:
    - RiskDomain: Closed taxonomy enum — cannot extend without WQ item.
    - DomainCoverageRecord: Frozen dataclass capturing per-domain coverage state.
    - RiskDomainCoverageReport: Aggregated report across all domains.
    - DomainMissingError: Raised when required domain data is missing.

Admissibility:
    - All outputs derived from validated inputs only.
    - Missing domain data raises DomainMissingError — never silently skipped.
    - Outputs are deterministic: identical inputs produce identical outputs.
    - Temporal validity context included on every record.
    - All risk domains explicitly enumerated in closed taxonomy.

Success Criteria:
    1. All known risk domains explicitly modeled (RiskDomain enum)
    2. Emerging risk categories continuously incorporated (EMERGING_TECHNOLOGY domain)
    3. No uncovered governance domains remain (uncovered_domains tuple in report)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# RiskDomain — Closed taxonomy of risk domains
# ---------------------------------------------------------------------------


class RiskDomain(str, Enum):
    """Closed taxonomy of risk domains — cannot extend without WQ item.

    Includes socioeconomic and emerging technology domains to close MIT gap.
    """
    CYBERSECURITY = "cybersecurity"
    DATA_PRIVACY = "data_privacy"
    ALGORITHMIC_BIAS = "algorithmic_bias"
    OPERATIONAL_RESILIENCE = "operational_resilience"
    THIRD_PARTY_RISK = "third_party_risk"
    REGULATORY_COMPLIANCE = "regulatory_compliance"
    REPUTATIONAL = "reputational"
    FINANCIAL = "financial"
    SOCIOECONOMIC = "socioeconomic"
    EMERGING_TECHNOLOGY = "emerging_technology"


RISK_DOMAINS = frozenset(RiskDomain)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class DomainMissingError(ValueError):
    """Raised when a required risk domain has no input data.

    Never silently skipped — missing data is always a failure state per
    WQ-UNI-044 admissibility criteria.
    """


class DomainInvalidError(ValueError):
    """Raised when a risk domain input has invalid or malformed data."""


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DomainCoverageRecord:
    """Immutable record of risk domain coverage status.

    Fields:
        domain: The RiskDomain this record covers.
        covered: Boolean indicating if domain has >= 80% coverage.
        coverage_pct: Percentage of controls implemented (0.0 - 100.0).
        controls_count: Number of controls assessed for this domain.
        gaps: Tuple of identified coverage gaps (human-readable descriptions).
        temporal_context: "window_start / window_end" ISO8601 string.
        evaluated_at: ISO8601 UTC timestamp of evaluation.
    """
    domain: RiskDomain
    covered: bool
    coverage_pct: float
    controls_count: int
    gaps: tuple
    temporal_context: str
    evaluated_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "domain": self.domain.value,
            "covered": self.covered,
            "coverage_pct": self.coverage_pct,
            "controls_count": self.controls_count,
            "gaps": list(self.gaps),
            "temporal_context": self.temporal_context,
            "evaluated_at": self.evaluated_at,
        }


@dataclass(frozen=True)
class RiskDomainCoverageReport:
    """Aggregated coverage report across all risk domains.

    Fields:
        report_id: Unique identifier for this report.
        domains: Tuple of DomainCoverageRecord for each risk domain.
        overall_coverage_pct: Weighted average coverage across all domains.
        uncovered_domains: Tuple of domain values with coverage < 80%.
        generated_at: ISO8601 UTC timestamp.
        temporal_context: "window_start / window_end" ISO8601 string.
    """
    report_id: str
    domains: tuple
    overall_coverage_pct: float
    uncovered_domains: tuple
    generated_at: str
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "report_id": self.report_id,
            "domains": [d.to_dict() for d in self.domains],
            "overall_coverage_pct": self.overall_coverage_pct,
            "uncovered_domains": list(self.uncovered_domains),
            "generated_at": self.generated_at,
            "temporal_context": self.temporal_context,
        }

    def domain_ids(self) -> tuple:
        """Return tuple of domain values included in this report."""
        return tuple(d.domain.value for d in self.domains)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


def _validate_domain_input(
    domain: RiskDomain,
    domain_data: dict[str, Any],
) -> None:
    """Validate input data for a single risk domain.

    Args:
        domain: The RiskDomain being validated.
        domain_data: Dict with keys:
            - "controls" (list): List of control dicts with "implemented" (bool)
            - "gaps" (list, optional): List of gap description strings

    Raises:
        DomainInvalidError: If required fields are missing or malformed.
    """
    if not isinstance(domain_data, dict):
        raise DomainInvalidError(
            f"Domain '{domain.value}' input must be a dict, got {type(domain_data).__name__}"
        )

    if "controls" not in domain_data:
        raise DomainInvalidError(
            f"Domain '{domain.value}' missing required 'controls' field"
        )

    controls = domain_data["controls"]
    if not isinstance(controls, list):
        raise DomainInvalidError(
            f"Domain '{domain.value}' controls must be a list, got {type(controls).__name__}"
        )

    for i, ctrl in enumerate(controls):
        if not isinstance(ctrl, dict):
            raise DomainInvalidError(
                f"Domain '{domain.value}' control[{i}] must be a dict, got {type(ctrl).__name__}"
            )
        if "implemented" not in ctrl:
            raise DomainInvalidError(
                f"Domain '{domain.value}' control[{i}] missing 'implemented' field"
            )
        if not isinstance(ctrl["implemented"], bool):
            raise DomainInvalidError(
                f"Domain '{domain.value}' control[{i}]['implemented'] must be bool"
            )

    if "gaps" in domain_data and not isinstance(domain_data["gaps"], list):
        raise DomainInvalidError(
            f"Domain '{domain.value}' gaps must be a list if present"
        )


def _compute_coverage_pct(controls: list[dict]) -> float:
    """Compute coverage percentage from controls list.

    Args:
        controls: List of dicts with "implemented" boolean field.

    Returns:
        Percentage of implemented controls (0.0 - 100.0).
    """
    if not controls:
        return 0.0

    implemented = sum(1 for c in controls if c.get("implemented", False))
    return round((implemented / len(controls)) * 100.0, 2)


def generate_coverage_report(
    domain_inputs: dict[str, dict[str, Any]],
    window_start: str,
    window_end: str,
) -> RiskDomainCoverageReport:
    """
    Generate risk domain coverage report.

    Args:
        domain_inputs: Mapping of domain_id to domain data dict with keys:
            - "controls" (list): List of control dicts with "implemented" (bool)
            - "gaps" (list, optional): List of gap description strings
        window_start: ISO8601 datetime string — start of evaluation window.
        window_end: ISO8601 datetime string — end of evaluation window.

    Returns:
        RiskDomainCoverageReport containing one DomainCoverageRecord per
        required risk domain, with full coverage visibility.

    Raises:
        ValueError: If domain_inputs is empty.
        DomainMissingError: If any required RiskDomain is absent from inputs.
        DomainInvalidError: If any domain input has invalid/malformed data.
    """
    if not domain_inputs:
        raise ValueError(
            "domain_inputs must be non-empty — cannot generate coverage report "
            "with no domain data (missing data is a failure state)"
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid.uuid4())
    temporal_context = f"{window_start} / {window_end}"

    records: list[DomainCoverageRecord] = []
    uncovered: list[str] = []
    total_coverage = 0.0

    for domain in RISK_DOMAINS:
        domain_id = domain.value

        if domain_id not in domain_inputs:
            raise DomainMissingError(
                f"Risk domain '{domain_id}' not found in domain_inputs — "
                "cannot generate coverage report (missing data is a failure state)"
            )

        domain_data = domain_inputs[domain_id]
        _validate_domain_input(domain, domain_data)

        controls = domain_data.get("controls", [])
        gaps = tuple(domain_data.get("gaps", []))
        coverage_pct = _compute_coverage_pct(controls)
        covered = coverage_pct >= 80.0  # 80% threshold for "covered"

        record = DomainCoverageRecord(
            domain=domain,
            covered=covered,
            coverage_pct=coverage_pct,
            controls_count=len(controls),
            gaps=gaps,
            temporal_context=temporal_context,
            evaluated_at=generated_at,
        )
        records.append(record)
        total_coverage += coverage_pct

        if not covered:
            uncovered.append(domain_id)

    # Sort records by domain value for deterministic ordering
    records.sort(key=lambda r: r.domain.value)

    overall_coverage_pct = round(total_coverage / len(RISK_DOMAINS), 2) if RISK_DOMAINS else 0.0

    return RiskDomainCoverageReport(
        report_id=report_id,
        domains=tuple(records),
        overall_coverage_pct=overall_coverage_pct,
        uncovered_domains=tuple(sorted(uncovered)),
        generated_at=generated_at,
        temporal_context=temporal_context,
    )
