"""ISO 42001 Clause 10 -- Improvement.

WQ-UNI-3531: Nonconformity handling, corrective action lifecycle, and
continual improvement process per ISO 42001 10.1 and 10.2.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class NonconformitySeverity(str, enum.Enum):
    minor = "minor"
    major = "major"
    critical = "critical"


class NonconformityStatus(str, enum.Enum):
    detected = "detected"
    evaluating = "evaluating"
    corrective_action_defined = "corrective_action_defined"
    corrective_action_implemented = "corrective_action_implemented"
    effectiveness_reviewed = "effectiveness_reviewed"
    closed = "closed"


class ImprovementStatus(str, enum.Enum):
    identified = "identified"
    selected = "selected"
    implemented = "implemented"
    measured = "measured"
    sustained = "sustained"


@dataclass(frozen=True)
class NonconformityRecord:
    """One detected nonconformity with its corrective action lifecycle."""

    nc_id: str
    clause_ref: str
    severity: NonconformitySeverity
    description: str
    detected_at: str
    detected_by: str
    status: NonconformityStatus
    root_cause: Optional[str]
    corrective_action: Optional[str]
    action_responsible: Optional[str]
    action_target_date: Optional[str]
    action_completed_at: Optional[str]
    effectiveness_review_result: Optional[str]
    effectiveness_reviewed_at: Optional[str]
    risk_opportunity_updated: bool
    evidence_refs: List[str]

    def to_dict(self) -> dict:
        return {
            "nc_id": self.nc_id,
            "clause_ref": self.clause_ref,
            "severity": self.severity.value,
            "description": self.description,
            "detected_at": self.detected_at,
            "detected_by": self.detected_by,
            "status": self.status.value,
            "root_cause": self.root_cause,
            "corrective_action": self.corrective_action,
            "action_responsible": self.action_responsible,
            "action_target_date": self.action_target_date,
            "action_completed_at": self.action_completed_at,
            "effectiveness_review_result": self.effectiveness_review_result,
            "effectiveness_reviewed_at": self.effectiveness_reviewed_at,
            "risk_opportunity_updated": self.risk_opportunity_updated,
            "evidence_refs": self.evidence_refs,
        }


@dataclass(frozen=True)
class ImprovementRecord:
    """One continual improvement opportunity with its lifecycle."""

    imp_id: str
    title: str
    source: str
    description: str
    identified_at: str
    identified_by: str
    status: ImprovementStatus
    expected_benefit: str
    affected_clause: str
    implementation_plan: Optional[str]
    implemented_at: Optional[str]
    measurement_result: Optional[str]
    sustained_since: Optional[str]
    evidence_refs: List[str]

    def to_dict(self) -> dict:
        return {
            "imp_id": self.imp_id,
            "title": self.title,
            "source": self.source,
            "description": self.description,
            "identified_at": self.identified_at,
            "identified_by": self.identified_by,
            "status": self.status.value,
            "expected_benefit": self.expected_benefit,
            "affected_clause": self.affected_clause,
            "implementation_plan": self.implementation_plan,
            "implemented_at": self.implemented_at,
            "measurement_result": self.measurement_result,
            "sustained_since": self.sustained_since,
            "evidence_refs": self.evidence_refs,
        }


class NonconformityStore:
    """Thread-safe store for nonconformity records."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, NonconformityRecord] = {}

    def add(self, record: NonconformityRecord) -> None:
        with self._lock:
            self._records[record.nc_id] = record

    def get(self, nc_id: str) -> Optional[NonconformityRecord]:
        with self._lock:
            return self._records.get(nc_id)

    def all(self) -> list[NonconformityRecord]:
        with self._lock:
            return list(self._records.values())

    def by_status(self, status: NonconformityStatus) -> list[NonconformityRecord]:
        with self._lock:
            return [r for r in self._records.values() if r.status == status]

    def count(self) -> int:
        with self._lock:
            return len(self._records)


class ImprovementStore:
    """Thread-safe store for continual improvement records."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, ImprovementRecord] = {}

    def add(self, record: ImprovementRecord) -> None:
        with self._lock:
            self._records[record.imp_id] = record

    def get(self, imp_id: str) -> Optional[ImprovementRecord]:
        with self._lock:
            return self._records.get(imp_id)

    def all(self) -> list[ImprovementRecord]:
        with self._lock:
            return list(self._records.values())

    def by_status(self, status: ImprovementStatus) -> list[ImprovementRecord]:
        with self._lock:
            return [r for r in self._records.values() if r.status == status]

    def count(self) -> int:
        with self._lock:
            return len(self._records)


class ImprovementEngine:
    """Clause 10 engine: nonconformity handling, corrective action, and
    continual improvement for the AIMS.

    Covers ISO 42001 10.1 (continual improvement) and 10.2 (nonconformity
    and corrective action). All records carry evidence references and
    follow documented lifecycle states.
    """

    def __init__(
        self,
        nc_store: Optional[NonconformityStore] = None,
        improvement_store: Optional[ImprovementStore] = None,
    ) -> None:
        self._nc_store = nc_store or NonconformityStore()
        self._improvement_store = improvement_store or ImprovementStore()

    # -- 10.2 Nonconformity and corrective action --------------------------

    def detect_nonconformity(
        self,
        clause_ref: str,
        severity: NonconformitySeverity,
        description: str,
        detected_by: str,
    ) -> NonconformityRecord:
        """React to a detected nonconformity per 10.2(a)."""
        record = NonconformityRecord(
            nc_id=str(uuid.uuid4()),
            clause_ref=clause_ref,
            severity=severity,
            description=description,
            detected_at=datetime.now(timezone.utc).isoformat(),
            detected_by=detected_by,
            status=NonconformityStatus.detected,
            root_cause=None,
            corrective_action=None,
            action_responsible=None,
            action_target_date=None,
            action_completed_at=None,
            effectiveness_review_result=None,
            effectiveness_reviewed_at=None,
            risk_opportunity_updated=False,
            evidence_refs=[],
        )
        self._nc_store.add(record)
        return record

    def evaluate_nonconformity(
        self,
        nc_id: str,
        root_cause: str,
    ) -> Optional[NonconformityRecord]:
        """Evaluate need for corrective action per 10.2(b)."""
        record = self._nc_store.get(nc_id)
        if record is None:
            return None
        updated = NonconformityRecord(
            nc_id=record.nc_id,
            clause_ref=record.clause_ref,
            severity=record.severity,
            description=record.description,
            detected_at=record.detected_at,
            detected_by=record.detected_by,
            status=NonconformityStatus.evaluating,
            root_cause=root_cause,
            corrective_action=record.corrective_action,
            action_responsible=record.action_responsible,
            action_target_date=record.action_target_date,
            action_completed_at=record.action_completed_at,
            effectiveness_review_result=record.effectiveness_review_result,
            effectiveness_reviewed_at=record.effectiveness_reviewed_at,
            risk_opportunity_updated=record.risk_opportunity_updated,
            evidence_refs=record.evidence_refs,
        )
        self._nc_store.add(updated)
        return updated

    def define_corrective_action(
        self,
        nc_id: str,
        corrective_action: str,
        action_responsible: str,
        action_target_date: str,
    ) -> Optional[NonconformityRecord]:
        """Define corrective action per 10.2(c)."""
        record = self._nc_store.get(nc_id)
        if record is None:
            return None
        updated = NonconformityRecord(
            nc_id=record.nc_id,
            clause_ref=record.clause_ref,
            severity=record.severity,
            description=record.description,
            detected_at=record.detected_at,
            detected_by=record.detected_by,
            status=NonconformityStatus.corrective_action_defined,
            root_cause=record.root_cause,
            corrective_action=corrective_action,
            action_responsible=action_responsible,
            action_target_date=action_target_date,
            action_completed_at=record.action_completed_at,
            effectiveness_review_result=record.effectiveness_review_result,
            effectiveness_reviewed_at=record.effectiveness_reviewed_at,
            risk_opportunity_updated=record.risk_opportunity_updated,
            evidence_refs=record.evidence_refs,
        )
        self._nc_store.add(updated)
        return updated

    def implement_corrective_action(
        self,
        nc_id: str,
        evidence_refs: list[str],
    ) -> Optional[NonconformityRecord]:
        """Implement corrective action per 10.2(c), attach evidence."""
        record = self._nc_store.get(nc_id)
        if record is None:
            return None
        updated = NonconformityRecord(
            nc_id=record.nc_id,
            clause_ref=record.clause_ref,
            severity=record.severity,
            description=record.description,
            detected_at=record.detected_at,
            detected_by=record.detected_by,
            status=NonconformityStatus.corrective_action_implemented,
            root_cause=record.root_cause,
            corrective_action=record.corrective_action,
            action_responsible=record.action_responsible,
            action_target_date=record.action_target_date,
            action_completed_at=datetime.now(timezone.utc).isoformat(),
            effectiveness_review_result=record.effectiveness_review_result,
            effectiveness_reviewed_at=record.effectiveness_reviewed_at,
            risk_opportunity_updated=record.risk_opportunity_updated,
            evidence_refs=evidence_refs,
        )
        self._nc_store.add(updated)
        return updated

    def review_corrective_action_effectiveness(
        self,
        nc_id: str,
        result: str,
    ) -> Optional[NonconformityRecord]:
        """Review effectiveness of corrective action per 10.2(d)."""
        record = self._nc_store.get(nc_id)
        if record is None:
            return None
        updated = NonconformityRecord(
            nc_id=record.nc_id,
            clause_ref=record.clause_ref,
            severity=record.severity,
            description=record.description,
            detected_at=record.detected_at,
            detected_by=record.detected_by,
            status=NonconformityStatus.effectiveness_reviewed,
            root_cause=record.root_cause,
            corrective_action=record.corrective_action,
            action_responsible=record.action_responsible,
            action_target_date=record.action_target_date,
            action_completed_at=record.action_completed_at,
            effectiveness_review_result=result,
            effectiveness_reviewed_at=datetime.now(timezone.utc).isoformat(),
            risk_opportunity_updated=record.risk_opportunity_updated,
            evidence_refs=record.evidence_refs,
        )
        self._nc_store.add(updated)
        return updated

    def update_risk_after_nonconformity(
        self,
        nc_id: str,
    ) -> Optional[NonconformityRecord]:
        """Update risks and opportunities after nonconformity per 10.2(e)."""
        record = self._nc_store.get(nc_id)
        if record is None:
            return None
        updated = NonconformityRecord(
            nc_id=record.nc_id,
            clause_ref=record.clause_ref,
            severity=record.severity,
            description=record.description,
            detected_at=record.detected_at,
            detected_by=record.detected_by,
            status=record.status,
            root_cause=record.root_cause,
            corrective_action=record.corrective_action,
            action_responsible=record.action_responsible,
            action_target_date=record.action_target_date,
            action_completed_at=record.action_completed_at,
            effectiveness_review_result=record.effectiveness_review_result,
            effectiveness_reviewed_at=record.effectiveness_reviewed_at,
            risk_opportunity_updated=True,
            evidence_refs=record.evidence_refs,
        )
        self._nc_store.add(updated)
        return updated

    def close_nonconformity(self, nc_id: str) -> Optional[NonconformityRecord]:
        """Close nonconformity record when all steps complete."""
        record = self._nc_store.get(nc_id)
        if record is None:
            return None
        updated = NonconformityRecord(
            nc_id=record.nc_id,
            clause_ref=record.clause_ref,
            severity=record.severity,
            description=record.description,
            detected_at=record.detected_at,
            detected_by=record.detected_by,
            status=NonconformityStatus.closed,
            root_cause=record.root_cause,
            corrective_action=record.corrective_action,
            action_responsible=record.action_responsible,
            action_target_date=record.action_target_date,
            action_completed_at=record.action_completed_at,
            effectiveness_review_result=record.effectiveness_review_result,
            effectiveness_reviewed_at=record.effectiveness_reviewed_at,
            risk_opportunity_updated=record.risk_opportunity_updated,
            evidence_refs=record.evidence_refs,
        )
        self._nc_store.add(updated)
        return updated

    def get_nonconformity(self, nc_id: str) -> Optional[NonconformityRecord]:
        return self._nc_store.get(nc_id)

    def all_nonconformities(self) -> list[NonconformityRecord]:
        return self._nc_store.all()

    def nonconformities_by_status(
        self, status: NonconformityStatus
    ) -> list[NonconformityRecord]:
        return self._nc_store.by_status(status)

    def nonconformity_count(self) -> int:
        return self._nc_store.count()

    # -- 10.1 Continual improvement ----------------------------------------

    def identify_improvement(
        self,
        title: str,
        source: str,
        description: str,
        identified_by: str,
        expected_benefit: str,
        affected_clause: str,
    ) -> ImprovementRecord:
        """Identify a continual improvement opportunity per 10.1.

        Improvements may be drawn from audit findings, management reviews,
        metrics trends, stakeholder feedback, or nonconformity analysis.
        """
        record = ImprovementRecord(
            imp_id=str(uuid.uuid4()),
            title=title,
            source=source,
            description=description,
            identified_at=datetime.now(timezone.utc).isoformat(),
            identified_by=identified_by,
            status=ImprovementStatus.identified,
            expected_benefit=expected_benefit,
            affected_clause=affected_clause,
            implementation_plan=None,
            implemented_at=None,
            measurement_result=None,
            sustained_since=None,
            evidence_refs=[],
        )
        self._improvement_store.add(record)
        return record

    def select_improvement(
        self,
        imp_id: str,
        implementation_plan: str,
    ) -> Optional[ImprovementRecord]:
        """Select improvement opportunity and define plan per 10.1."""
        record = self._improvement_store.get(imp_id)
        if record is None:
            return None
        updated = ImprovementRecord(
            imp_id=record.imp_id,
            title=record.title,
            source=record.source,
            description=record.description,
            identified_at=record.identified_at,
            identified_by=record.identified_by,
            status=ImprovementStatus.selected,
            expected_benefit=record.expected_benefit,
            affected_clause=record.affected_clause,
            implementation_plan=implementation_plan,
            implemented_at=record.implemented_at,
            measurement_result=record.measurement_result,
            sustained_since=record.sustained_since,
            evidence_refs=record.evidence_refs,
        )
        self._improvement_store.add(updated)
        return updated

    def implement_improvement(
        self,
        imp_id: str,
        evidence_refs: list[str],
    ) -> Optional[ImprovementRecord]:
        """Implement improvement and attach evidence per 10.1."""
        record = self._improvement_store.get(imp_id)
        if record is None:
            return None
        updated = ImprovementRecord(
            imp_id=record.imp_id,
            title=record.title,
            source=record.source,
            description=record.description,
            identified_at=record.identified_at,
            identified_by=record.identified_by,
            status=ImprovementStatus.implemented,
            expected_benefit=record.expected_benefit,
            affected_clause=record.affected_clause,
            implementation_plan=record.implementation_plan,
            implemented_at=datetime.now(timezone.utc).isoformat(),
            measurement_result=record.measurement_result,
            sustained_since=record.sustained_since,
            evidence_refs=evidence_refs,
        )
        self._improvement_store.add(updated)
        return updated

    def measure_improvement(
        self,
        imp_id: str,
        result: str,
    ) -> Optional[ImprovementRecord]:
        """Measure improvement effectiveness per 10.1."""
        record = self._improvement_store.get(imp_id)
        if record is None:
            return None
        updated = ImprovementRecord(
            imp_id=record.imp_id,
            title=record.title,
            source=record.source,
            description=record.description,
            identified_at=record.identified_at,
            identified_by=record.identified_by,
            status=ImprovementStatus.measured,
            expected_benefit=record.expected_benefit,
            affected_clause=record.affected_clause,
            implementation_plan=record.implementation_plan,
            implemented_at=record.implemented_at,
            measurement_result=result,
            sustained_since=record.sustained_since,
            evidence_refs=record.evidence_refs,
        )
        self._improvement_store.add(updated)
        return updated

    def sustain_improvement(
        self,
        imp_id: str,
    ) -> Optional[ImprovementRecord]:
        """Mark improvement as sustained in AIMS operations per 10.1."""
        record = self._improvement_store.get(imp_id)
        if record is None:
            return None
        updated = ImprovementRecord(
            imp_id=record.imp_id,
            title=record.title,
            source=record.source,
            description=record.description,
            identified_at=record.identified_at,
            identified_by=record.identified_by,
            status=ImprovementStatus.sustained,
            expected_benefit=record.expected_benefit,
            affected_clause=record.affected_clause,
            implementation_plan=record.implementation_plan,
            implemented_at=record.implemented_at,
            measurement_result=record.measurement_result,
            sustained_since=datetime.now(timezone.utc).isoformat(),
            evidence_refs=record.evidence_refs,
        )
        self._improvement_store.add(updated)
        return updated

    def get_improvement(self, imp_id: str) -> Optional[ImprovementRecord]:
        return self._improvement_store.get(imp_id)

    def all_improvements(self) -> list[ImprovementRecord]:
        return self._improvement_store.all()

    def improvements_by_status(
        self, status: ImprovementStatus
    ) -> list[ImprovementRecord]:
        return self._improvement_store.by_status(status)

    def improvement_count(self) -> int:
        return self._improvement_store.count()

    # -- Combined summary -------------------------------------------------

    def clause_10_summary(self) -> dict:
        return {
            "clause": "10",
            "nonconformities_total": self._nc_store.count(),
            "nonconformities_open": len(
                self._nc_store.by_status(NonconformityStatus.detected)
                + self._nc_store.by_status(NonconformityStatus.evaluating)
                + self._nc_store.by_status(NonconformityStatus.corrective_action_defined)
                + self._nc_store.by_status(NonconformityStatus.corrective_action_implemented)
            ),
            "nonconformities_closed": len(
                self._nc_store.by_status(NonconformityStatus.closed)
            ),
            "improvements_total": self._improvement_store.count(),
            "improvements_sustained": len(
                self._improvement_store.by_status(ImprovementStatus.sustained)
            ),
        }
