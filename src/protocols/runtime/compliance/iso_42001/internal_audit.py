"""ISO 42001 Clause 9.2 -- Internal audit.

WQ-UNI-3530: Internal audit program with defined intervals, criteria,
scope, auditor independence, and management reporting per ISO 42001 9.2.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class AuditStatus(str, enum.Enum):
    planned = "planned"
    in_progress = "in_progress"
    reported = "reported"
    closed = "closed"


class FindingSeverity(str, enum.Enum):
    observation = "observation"
    minor_nonconformity = "minor_nonconformity"
    major_nonconformity = "major_nonconformity"


class FindingStatus(str, enum.Enum):
    open = "open"
    corrective_action_planned = "corrective_action_planned"
    resolved = "resolved"
    verified = "verified"


@dataclass(frozen=True)
class AuditProgram:
    program_id: str
    scope: str
    criteria: str
    interval_days: int
    next_audit_date: str
    auditor_name: str
    auditor_independent: bool
    created_at: str

    def to_dict(self) -> dict:
        return {
            "program_id": self.program_id,
            "scope": self.scope,
            "criteria": self.criteria,
            "interval_days": self.interval_days,
            "next_audit_date": self.next_audit_date,
            "auditor_name": self.auditor_name,
            "auditor_independent": self.auditor_independent,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class AuditFinding:
    finding_id: str
    audit_id: str
    clause_ref: str
    description: str
    severity: FindingSeverity
    status: FindingStatus
    evidence: str
    reported_at: str

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "audit_id": self.audit_id,
            "clause_ref": self.clause_ref,
            "description": self.description,
            "severity": self.severity.value,
            "status": self.status.value,
            "evidence": self.evidence,
            "reported_at": self.reported_at,
        }


@dataclass(frozen=True)
class AuditRecord:
    audit_id: str
    program_id: str
    status: AuditStatus
    started_at: str
    completed_at: Optional[str]
    reported_to: str
    report_summary: Optional[str]
    findings: List[str]

    def to_dict(self) -> dict:
        return {
            "audit_id": self.audit_id,
            "program_id": self.program_id,
            "status": self.status.value,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "reported_to": self.reported_to,
            "report_summary": self.report_summary,
            "findings": self.findings,
        }


class InternalAuditStore:
    """In-memory, thread-safe store for audit programs, records, and findings."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._programs: dict[str, AuditProgram] = {}
        self._audits: dict[str, AuditRecord] = {}
        self._findings: dict[str, AuditFinding] = {}

    def add_program(self, program: AuditProgram) -> None:
        with self._lock:
            self._programs[program.program_id] = program

    def get_program(self, program_id: str) -> Optional[AuditProgram]:
        with self._lock:
            return self._programs.get(program_id)

    def list_programs(self) -> List[AuditProgram]:
        with self._lock:
            return list(self._programs.values())

    def add_audit(self, audit: AuditRecord) -> None:
        with self._lock:
            self._audits[audit.audit_id] = audit

    def get_audit(self, audit_id: str) -> Optional[AuditRecord]:
        with self._lock:
            return self._audits.get(audit_id)

    def list_audits(self) -> List[AuditRecord]:
        with self._lock:
            return list(self._audits.values())

    def add_finding(self, finding: AuditFinding) -> None:
        with self._lock:
            self._findings[finding.finding_id] = finding

    def get_finding(self, finding_id: str) -> Optional[AuditFinding]:
        with self._lock:
            return self._findings.get(finding_id)

    def list_findings_by_audit(self, audit_id: str) -> List[AuditFinding]:
        with self._lock:
            return [f for f in self._findings.values() if f.audit_id == audit_id]

    def list_all_findings(self) -> List[AuditFinding]:
        with self._lock:
            return list(self._findings.values())


class InternalAuditEngine:
    """Orchestrates internal AIMS audits per ISO 42001 Clause 9.2."""

    def __init__(self, store: Optional[InternalAuditStore] = None) -> None:
        self._store = store or InternalAuditStore()

    def establish_audit_program(
        self,
        scope: str,
        criteria: str,
        interval_days: int,
        auditor_name: str,
        auditor_independent: bool = True,
        program_id: Optional[str] = None,
    ) -> AuditProgram:
        program_id = program_id or f"AP-{uuid.uuid4().hex[:8].upper()}"
        from datetime import timedelta
        next_date = (datetime.now(timezone.utc) + timedelta(days=interval_days)).date().isoformat()
        program = AuditProgram(
            program_id=program_id,
            scope=scope,
            criteria=criteria,
            interval_days=interval_days,
            next_audit_date=next_date,
            auditor_name=auditor_name,
            auditor_independent=auditor_independent,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.add_program(program)
        return program

    def initiate_audit(
        self,
        program_id: str,
        reported_to: str,
        audit_id: Optional[str] = None,
    ) -> Optional[AuditRecord]:
        program = self._store.get_program(program_id)
        if program is None:
            return None
        audit_id = audit_id or f"AUDIT-{uuid.uuid4().hex[:8].upper()}"
        audit = AuditRecord(
            audit_id=audit_id,
            program_id=program_id,
            status=AuditStatus.in_progress,
            started_at=datetime.now(timezone.utc).isoformat(),
            completed_at=None,
            reported_to=reported_to,
            report_summary=None,
            findings=[],
        )
        self._store.add_audit(audit)
        return audit

    def record_finding(
        self,
        audit_id: str,
        clause_ref: str,
        description: str,
        severity: FindingSeverity,
        evidence: str,
        finding_id: Optional[str] = None,
    ) -> AuditFinding:
        finding_id = finding_id or f"FIND-{uuid.uuid4().hex[:8].upper()}"
        finding = AuditFinding(
            finding_id=finding_id,
            audit_id=audit_id,
            clause_ref=clause_ref,
            description=description,
            severity=severity,
            status=FindingStatus.open,
            evidence=evidence,
            reported_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.add_finding(finding)
        audit = self._store.get_audit(audit_id)
        if audit is not None:
            updated = AuditRecord(
                audit_id=audit.audit_id,
                program_id=audit.program_id,
                status=audit.status,
                started_at=audit.started_at,
                completed_at=audit.completed_at,
                reported_to=audit.reported_to,
                report_summary=audit.report_summary,
                findings=audit.findings + [finding_id],
            )
            self._store.add_audit(updated)
        return finding

    def complete_audit(
        self,
        audit_id: str,
        report_summary: str,
    ) -> Optional[AuditRecord]:
        audit = self._store.get_audit(audit_id)
        if audit is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        completed = AuditRecord(
            audit_id=audit.audit_id,
            program_id=audit.program_id,
            status=AuditStatus.reported,
            started_at=audit.started_at,
            completed_at=now,
            reported_to=audit.reported_to,
            report_summary=report_summary,
            findings=audit.findings,
        )
        self._store.add_audit(completed)
        return completed

    def resolve_finding(
        self,
        finding_id: str,
    ) -> Optional[AuditFinding]:
        finding = self._store.get_finding(finding_id)
        if finding is None:
            return None
        resolved = AuditFinding(
            finding_id=finding.finding_id,
            audit_id=finding.audit_id,
            clause_ref=finding.clause_ref,
            description=finding.description,
            severity=finding.severity,
            status=FindingStatus.resolved,
            evidence=finding.evidence,
            reported_at=finding.reported_at,
        )
        self._store.add_finding(resolved)
        return resolved

    def list_open_findings(self) -> List[AuditFinding]:
        return [
            f for f in self._store.list_all_findings()
            if f.status in (FindingStatus.open, FindingStatus.corrective_action_planned)
        ]

    def list_programs(self) -> List[AuditProgram]:
        return self._store.list_programs()

    def list_audits(self) -> List[AuditRecord]:
        return self._store.list_audits()

    def list_all_findings(self) -> List[AuditFinding]:
        return self._store.list_all_findings()

    def get_audit(self, audit_id: str) -> Optional[AuditRecord]:
        return self._store.get_audit(audit_id)
