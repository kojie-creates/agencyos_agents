"""
Regulatory Intelligence Agent — WQ-UNI-023.

Processes regulatory change records, detects impacted rules, and produces
actionable intelligence reports with recommended actions based on severity.

Integrates with detect_impacted_rules from impact_detector.py.
"""
# WQ-UNI-023
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from .impact_detector import detect_impacted_rules
from .regulatory_framework import RegulatoryFrameworkStore
from .regulation_amendment import (
    AmendmentScope,
    RegulationAmendment,
    RegulationAmendmentStore,
)


class RegulatoryChangeType(str, Enum):
    """Type of regulatory change."""
    new_requirement = "new_requirement"
    amendment = "amendment"
    repeal = "repeal"
    guidance = "guidance"


class Severity(str, Enum):
    """Severity level of a regulatory change."""
    critical = "critical"
    major = "major"
    minor = "minor"


@dataclass(frozen=True)
class RegulatoryChangeRecord:
    """A single regulatory change to be processed by the intelligence agent."""
    change_id: str
    framework_id: str
    change_type: RegulatoryChangeType
    description: str
    effective_date: str   # ISO8601
    severity: Severity
    source_ref: str


@dataclass(frozen=True)
class RegulatoryIntelligenceReport:
    """Output report produced by RegulatoryIntelligenceAgent for one change."""
    change_id: str
    framework_id: str
    impacted_rules: list[str]
    impact_level: str
    recommended_actions: list[str]
    processed_at: str   # ISO8601


_SEVERITY_ACTIONS: dict[Severity, list[str]] = {
    Severity.critical: [
        "Immediate review required",
        "Suspend affected operations",
    ],
    Severity.major: [
        "Review within 30 days",
    ],
    Severity.minor: [
        "Review at next cycle",
    ],
}


class RegulatoryIntelligenceAgent:
    """
    Processes regulatory change records into actionable intelligence reports.

    Uses detect_impacted_rules to identify affected rules and maps severity
    to recommended_actions. rules_registry may be injected for testability;
    defaults to an empty registry when not provided.

    When change_type == amendment, also produces a RegulationAmendment record
    via the injected RegulationAmendmentStore (WQ-UNI-200).
    """

    def __init__(
        self,
        store: RegulatoryFrameworkStore | None = None,
        rules_registry: dict[str, Any] | None = None,
        amendment_store: RegulationAmendmentStore | None = None,
    ) -> None:
        self._store = store if store is not None else RegulatoryFrameworkStore()
        self._rules_registry: dict[str, Any] = rules_registry if rules_registry is not None else {}
        self._amendment_store = amendment_store

    def process_change(
        self,
        record: RegulatoryChangeRecord,
        previous_version: str | None = None,
        applicability_scope: str = "",
    ) -> RegulatoryIntelligenceReport | tuple[RegulatoryIntelligenceReport, RegulationAmendment]:
        """
        Process a single RegulatoryChangeRecord and return an intelligence report.

        When record.change_type == RegulatoryChangeType.amendment and an
        amendment_store is configured, also produces and stores a RegulationAmendment
        (WQ-UNI-200) and returns it alongside the report as a tuple.

        Args:
            record: The regulatory change to analyse.
            previous_version: Required when change_type == amendment. The version
                being superseded by this amendment.
            applicability_scope: Free-text scope description for amendment
                applicability (used for MINOR amendments). Default empty = framework-wide.

        Returns:
            RegulatoryIntelligenceReport — always returned.
            RegulationAmendment — also returned (as second tuple element) when
                change_type == amendment and amendment_store is configured.

        Raises:
            ValueError: If change_type == amendment but previous_version is None.
        """
        impacted = detect_impacted_rules(
            framework_id=record.framework_id,
            store=self._store,
            rules_registry=self._rules_registry,
        )
        impacted_rule_ids = [r.rule_id for r in impacted]

        # impact_level mirrors severity unless no rules are impacted
        if impacted_rule_ids:
            impact_level = record.severity.value
        else:
            impact_level = "none"

        recommended_actions = list(_SEVERITY_ACTIONS.get(record.severity, []))

        report = RegulatoryIntelligenceReport(
            change_id=record.change_id,
            framework_id=record.framework_id,
            impacted_rules=impacted_rule_ids,
            impact_level=impact_level,
            recommended_actions=recommended_actions,
            processed_at=datetime.now(timezone.utc).isoformat(),
        )

        # WQ-UNI-200: produce RegulationAmendment when change_type == amendment
        amendment: RegulationAmendment | None = None
        if (
            record.change_type == RegulatoryChangeType.amendment
            and self._amendment_store is not None
        ):
            if previous_version is None:
                raise ValueError(
                    f"process_change: previous_version is required when "
                    f"change_type == amendment (change_id={record.change_id})"
                )
            amendment = self._amendment_store.create_amendment(
                framework_id=record.framework_id,
                previous_version=previous_version,
                new_version=record.source_ref,  # source_ref used as version identifier
                new_effective_date=record.effective_date,
                change_scope=AmendmentScope.MAJOR,  # severity maps to scope; default MAJOR
                detected_by="RegulatoryIntelligenceAgent",
                source_ref=record.source_ref,
                applicability_scope=applicability_scope,
            )

        if amendment is not None:
            return report, amendment
        return report

    def batch_process(
        self, records: list[RegulatoryChangeRecord]
    ) -> list[RegulatoryIntelligenceReport]:
        """
        Process a list of RegulatoryChangeRecords and return one report per record.

        Args:
            records: List of regulatory changes to analyse.

        Returns:
            List of RegulatoryIntelligenceReport in the same order as records.
        """
        return [self.process_change(r) for r in records]
