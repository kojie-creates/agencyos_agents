"""
WQ-UNI-3376 — SYSTEM INTEGRITY ASSURANCE / SECOND-ORDER MONITOR VERIFICATION.

Applies OBEXGATE audit logic to OBEXGATE governance controls:
monitors, claim gates, evidence validators, reviewer checks, auditor exports,
admin override paths.

Assurance status:
  current, stale, failed, unknown

Stale/failed monitors block downstream verdicts from being represented as
assured. Assurance pass output is auditable testimony.

UX/copy framing: assurance OF the governance system, not surveillance of operators.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Assurance status
# ---------------------------------------------------------------------------

class AssuranceStatus(str, Enum):
    """Status of a governance control assurance check."""
    CURRENT = "current"
    STALE = "stale"
    FAILED = "failed"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Control class
# ---------------------------------------------------------------------------

class ControlClass(str, Enum):
    """Classes of governance controls subject to second-order assurance."""
    MONITOR = "monitor"
    CLAIM_GATE = "claim_gate"
    EVIDENCE_VALIDATOR = "evidence_validator"
    REVIEWER_CHECK = "reviewer_check"
    AUDITOR_EXPORT = "auditor_export"
    ADMIN_OVERRIDE = "admin_override"


# ---------------------------------------------------------------------------
# Assurance finding types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AssuranceFinding:
    """A specific finding from an assurance check."""
    finding_id: str
    control_id: str
    control_class: str
    finding_type: str              # "stale" | "failed" | "bypass_frequency" | "exception_drift" | "dashboard_mismatch" | "scope_mismatch" | "calibration_gap"
    detail: str
    severity: str                  # "high" | "medium" | "low"
    detected_at: str

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "control_id": self.control_id,
            "control_class": self.control_class,
            "finding_type": self.finding_type,
            "detail": self.detail,
            "severity": self.severity,
            "detected_at": self.detected_at,
        }


# ---------------------------------------------------------------------------
# Testimony output (auditable)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AssuranceTestimony:
    """Auditable testimony of an assurance pass.

    This is the output that can be presented to auditors.
    """
    testimony_id: str
    org_id: str
    pass_type: str                               # "scheduled" | "ad_hoc" | "incident_triggered"
    controls_assessed: list[dict]
    findings: list[dict]
    overall_status: str
    blocked_verdicts: list[str]                   # Verdicts that were blocked
    assessed_at: str
    assessed_by: str
    testimony_hash: str = ""

    def to_dict(self) -> dict:
        return {
            "testimony_id": self.testimony_id,
            "org_id": self.org_id,
            "pass_type": self.pass_type,
            "controls_assessed": list(self.controls_assessed),
            "findings": list(self.findings),
            "overall_status": self.overall_status,
            "blocked_verdicts": list(self.blocked_verdicts),
            "assessed_at": self.assessed_at,
            "assessed_by": self.assessed_by,
            "testimony_hash": self.testimony_hash,
        }


# ---------------------------------------------------------------------------
# Verdict block
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VerdictBlock:
    """Record of a blocked downstream verdict due to stale/failed assurance."""
    control_id: str
    control_class: str
    blocked_at: str
    reason: str
    assurance_status: str

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "control_class": self.control_class,
            "blocked_at": self.blocked_at,
            "reason": self.reason,
            "assurance_status": self.assurance_status,
        }


# ---------------------------------------------------------------------------
# Control assurance state
# ---------------------------------------------------------------------------

@dataclass
class ControlAssuranceState:
    """Assurance state for a single governance control."""
    control_id: str
    control_class: str
    status: AssuranceStatus = AssuranceStatus.UNKNOWN
    last_checked_at: Optional[str] = None
    last_passed_at: Optional[str] = None
    cadence_days: int = 30                       # Configurable per control class
    findings: list[AssuranceFinding] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "control_class": self.control_class if isinstance(self.control_class, str) else self.control_class.value,
            "status": self.status.value,
            "last_checked_at": self.last_checked_at,
            "last_passed_at": self.last_passed_at,
            "cadence_days": self.cadence_days,
            "findings_count": len(self.findings),
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# SystemIntegrityAssurance
# ---------------------------------------------------------------------------

class SystemIntegrityAssurance:
    """Second-order assurance for OBEXGATE's own governance controls.

    Usage::

        sia = SystemIntegrityAssurance()
        sia.register_control("mon-1", ControlClass.MONITOR, cadence_days=30)
        sia.record_finding("mon-1", "stale", "Monitor has not fired in 45 days", severity="high")
        result = sia.check_assured("mon-1")
        testimony = sia.run_assurance_pass(org_id="org-123", assessed_by="auditor-1")
    """

    def __init__(self) -> None:
        self._controls: dict[str, ControlAssuranceState] = {}
        self._verdict_blocks: list[VerdictBlock] = []
        self._testimonies: list[AssuranceTestimony] = []
        self._lock = threading.Lock()
        self._finding_counter = 0

    # ------------------------------------------------------------------ #
    # Registration
    # ------------------------------------------------------------------ #

    def register_control(
        self,
        control_id: str,
        control_class: ControlClass | str,
        cadence_days: int = 30,
    ) -> ControlAssuranceState:
        cls_name = control_class.value if isinstance(control_class, ControlClass) else control_class
        state = ControlAssuranceState(
            control_id=control_id,
            control_class=cls_name,
            cadence_days=cadence_days,
        )
        with self._lock:
            self._controls[control_id] = state
        return state

    def get_control(self, control_id: str) -> Optional[ControlAssuranceState]:
        with self._lock:
            state = self._controls.get(control_id)
            if state is None:
                return None
            return ControlAssuranceState(
                control_id=state.control_id,
                control_class=state.control_class,
                status=state.status,
                last_checked_at=state.last_checked_at,
                last_passed_at=state.last_passed_at,
                cadence_days=state.cadence_days,
                findings=list(state.findings),
                notes=state.notes,
            )

    # ------------------------------------------------------------------ #
    # Status updates
    # ------------------------------------------------------------------ #

    def record_pass(
        self,
        control_id: str,
        *,
        now_fn=None,
    ) -> Optional[ControlAssuranceState]:
        """Record that a control passed its assurance check."""
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        with self._lock:
            state = self._controls.get(control_id)
            if state is None:
                return None
            state.status = AssuranceStatus.CURRENT
            state.last_checked_at = _now().isoformat()
            state.last_passed_at = _now().isoformat()
            return state

    def record_failure(
        self,
        control_id: str,
        finding_type: str,
        detail: str,
        severity: str = "high",
        *,
        now_fn=None,
    ) -> Optional[ControlAssuranceState]:
        """Record that a control failed its assurance check."""
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        with self._lock:
            state = self._controls.get(control_id)
            if state is None:
                return None
            state.status = AssuranceStatus.FAILED
            state.last_checked_at = _now().isoformat()
            self._finding_counter += 1
            finding = AssuranceFinding(
                finding_id=f"find_{_now().strftime('%Y%m%d%H%M%S')}_{self._finding_counter}",
                control_id=control_id,
                control_class=state.control_class,
                finding_type=finding_type,
                detail=detail,
                severity=severity,
                detected_at=_now().isoformat(),
            )
            state.findings.append(finding)
            return state

    def mark_stale(
        self,
        control_id: str,
        notes: str = "",
        *,
        now_fn=None,
    ) -> Optional[ControlAssuranceState]:
        """Mark a control as stale (e.g., cadence exceeded)."""
        with self._lock:
            state = self._controls.get(control_id)
            if state is None:
                return None
            state.status = AssuranceStatus.STALE
            if notes:
                state.notes = notes
            return state

    def record_finding(
        self,
        control_id: str,
        finding_type: str,
        detail: str,
        severity: str = "medium",
        *,
        now_fn=None,
    ) -> Optional[AssuranceFinding]:
        """Record a finding without failing the control outright."""
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        with self._lock:
            state = self._controls.get(control_id)
            if state is None:
                return None
            self._finding_counter += 1
            finding = AssuranceFinding(
                finding_id=f"find_{_now().strftime('%Y%m%d%H%M%S')}_{self._finding_counter}",
                control_id=control_id,
                control_class=state.control_class,
                finding_type=finding_type,
                detail=detail,
                severity=severity,
                detected_at=_now().isoformat(),
            )
            state.findings.append(finding)
            return finding

    # ------------------------------------------------------------------ #
    # Assured verdict check
    # ------------------------------------------------------------------ #

    def check_assured(
        self,
        control_id: str,
        *,
        now_fn=None,
    ) -> dict:
        """Check whether a control can produce an assured verdict.

        Returns dict:
          assured: bool
          status: str
          reason: str
          block: dict | None
        """
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))

        with self._lock:
            state = self._controls.get(control_id)

        if state is None:
            return {
                "assured": False,
                "status": "unknown",
                "reason": f"Control '{control_id}' is not registered.",
                "block": None,
            }

        # Auto-stale based on cadence
        if state.status == AssuranceStatus.CURRENT and state.last_passed_at:
            try:
                passed = datetime.fromisoformat(state.last_passed_at.replace("Z", "+00:00"))
                _now_dt = _now()
                if hasattr(_now_dt - passed, "days"):
                    days_since = (_now_dt - passed).days
                    if days_since > state.cadence_days:
                        with self._lock:
                            state.status = AssuranceStatus.STALE
            except (ValueError, AttributeError):
                pass

        if state.status in (AssuranceStatus.STALE, AssuranceStatus.FAILED, AssuranceStatus.UNKNOWN):
            block = VerdictBlock(
                control_id=control_id,
                control_class=state.control_class,
                blocked_at=_now().isoformat(),
                reason=f"Assurance status is '{state.status.value}'. "
                       f"Cannot represent downstream verdict as assured.",
                assurance_status=state.status.value,
            )
            with self._lock:
                self._verdict_blocks.append(block)

            return {
                "assured": False,
                "status": state.status.value,
                "reason": f"Control '{control_id}' has status '{state.status.value}'. "
                          f"Verdict blocked from assured representation.",
                "block": block.to_dict(),
            }

        return {
            "assured": True,
            "status": state.status.value,
            "reason": f"Control '{control_id}' is current.",
            "block": None,
        }

    def is_dashboard_assured(self, control_ids: list[str], *, now_fn=None) -> dict:
        """Check whether a set of controls can collectively show assured.

        For dashboard rendering — if ANY control is stale/failed/unknown,
        dashboard cannot show current.
        """
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))

        all_current = True
        reasons: list[str] = []
        for cid in control_ids:
            result = self.check_assured(cid, now_fn=now_fn)
            if not result["assured"]:
                all_current = False
                reasons.append(f"{cid}: {result['reason']}")

        return {
            "dashboard_assured": all_current,
            "reason": "All controls current." if all_current else "; ".join(reasons),
        }

    # ------------------------------------------------------------------ #
    # Blocked verdicts
    # ------------------------------------------------------------------ #

    def get_blocked_verdicts(self) -> list[VerdictBlock]:
        with self._lock:
            return list(self._verdict_blocks)

    # ------------------------------------------------------------------ #
    # Assurance pass (auditable testimony)
    # ------------------------------------------------------------------ #

    def run_assurance_pass(
        self,
        org_id: str,
        assessed_by: str,
        pass_type: str = "scheduled",
        *,
        now_fn=None,
    ) -> AssuranceTestimony:
        """Run a full assurance pass over all registered controls.

        Returns auditable AssuranceTestimony.
        """
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        assessed_at = _now().isoformat()

        all_findings: list[dict] = []
        blocked: list[str] = []
        controls_assessed: list[dict] = []

        with self._lock:
            for cid, state in self._controls.items():
                c_dict = state.to_dict()
                controls_assessed.append(c_dict)
                for f in state.findings:
                    all_findings.append(f.to_dict())

                # Automatically mark overdue controls as stale
                if state.last_passed_at:
                    try:
                        passed_dt = datetime.fromisoformat(state.last_passed_at.replace("Z", "+00:00"))
                        _now_dt = _now()
                        if hasattr(_now_dt - passed_dt, "days") and (_now_dt - passed_dt).days > state.cadence_days:
                            state.status = AssuranceStatus.STALE
                    except (ValueError, AttributeError):
                        pass

                # Block verdicts for stale/failed/unknown
                if state.status in (AssuranceStatus.STALE, AssuranceStatus.FAILED, AssuranceStatus.UNKNOWN):
                    blocked.append(f"{cid} ({state.status.value})")
                    self._verdict_blocks.append(VerdictBlock(
                        control_id=cid,
                        control_class=state.control_class,
                        blocked_at=assessed_at,
                        reason=f"Assurance status is '{state.status.value}' during pass.",
                        assurance_status=state.status.value,
                    ))

            # Determine overall status
            statuses = {s.status for s in self._controls.values()}
            if AssuranceStatus.FAILED in statuses:
                overall = "failed"
            elif AssuranceStatus.STALE in statuses:
                overall = "degraded"
            elif not self._controls:
                overall = "unknown"
            else:
                overall = "current"

            testimony_id = f"testimony_{_now().strftime('%Y%m%d%H%M%S')}_{assessed_by[:8]}"

            testimony = AssuranceTestimony(
                testimony_id=testimony_id,
                org_id=org_id,
                pass_type=pass_type,
                controls_assessed=list(controls_assessed),
                findings=list(all_findings),
                overall_status=overall,
                blocked_verdicts=list(blocked),
                assessed_at=assessed_at,
                assessed_by=assessed_by,
            )
            self._testimonies.append(testimony)

        return testimony

    # ------------------------------------------------------------------ #
    # Pattern detection
    # ------------------------------------------------------------------ #

    def detect_bypass_pattern(self, threshold: int = 3) -> list[dict]:
        """Detect controls with bypass frequency above threshold.

        Returns list of control dicts with bypass findings.
        """
        bypass_findings: list[dict] = []
        with self._lock:
            for cid, state in self._controls.items():
                bypass_count = sum(
                    1 for f in state.findings
                    if f.finding_type in ("bypass_frequency", "exception_drift")
                )
                if bypass_count >= threshold:
                    bypass_findings.append({
                        "control_id": cid,
                        "control_class": state.control_class,
                        "bypass_findings": bypass_count,
                        "detail": f"Control '{cid}' has {bypass_count} bypass/exception findings.",
                    })
        return bypass_findings

    def detect_dashboard_mismatch(
        self,
        dashboard_status: str,
        internal_status: Optional[AssuranceStatus] = None,
    ) -> list[dict]:
        """Detect mismatches between dashboard display and actual assurance state."""
        mismatches: list[dict] = []
        with self._lock:
            for cid, state in self._controls.items():
                if state.status != AssuranceStatus.CURRENT and dashboard_status == "green":
                    mismatches.append({
                        "control_id": cid,
                        "dashboard_status": dashboard_status,
                        "actual_status": state.status.value,
                        "detail": f"Dashboard shows '{dashboard_status}' but control '{cid}' "
                                  f"has status '{state.status.value}'.",
                    })
        return mismatches

    # ------------------------------------------------------------------ #
    # Query helpers
    # ------------------------------------------------------------------ #

    def list_controls(self) -> list[ControlAssuranceState]:
        with self._lock:
            return [
                ControlAssuranceState(
                    control_id=s.control_id, control_class=s.control_class,
                    status=s.status, last_checked_at=s.last_checked_at,
                    last_passed_at=s.last_passed_at, cadence_days=s.cadence_days,
                    findings=list(s.findings), notes=s.notes,
                )
                for s in self._controls.values()
            ]

    def get_testimonies(self) -> list[AssuranceTestimony]:
        with self._lock:
            return list(self._testimonies)

    def get_findings_by_type(self, finding_type: str) -> list[AssuranceFinding]:
        with self._lock:
            return [
                f for state in self._controls.values()
                for f in state.findings
                if f.finding_type == finding_type
            ]
