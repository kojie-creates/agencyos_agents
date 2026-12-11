"""WQ-UNI-3376 tests: System Integrity Assurance."""
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.governance.system_integrity_assurance import (
    AssuranceStatus, ControlClass, AssuranceFinding,
    ControlAssuranceState, AssuranceTestimony, VerdictBlock,
    SystemIntegrityAssurance,
)


class TestAssuranceStatus:
    def test_enum_values(self):
        assert AssuranceStatus.CURRENT.value == "current"
        assert AssuranceStatus.STALE.value == "stale"
        assert AssuranceStatus.FAILED.value == "failed"
        assert AssuranceStatus.UNKNOWN.value == "unknown"


class TestControlClass:
    def test_enum_values(self):
        assert ControlClass.MONITOR.value == "monitor"
        assert ControlClass.CLAIM_GATE.value == "claim_gate"
        assert ControlClass.EVIDENCE_VALIDATOR.value == "evidence_validator"
        assert ControlClass.REVIEWER_CHECK.value == "reviewer_check"
        assert ControlClass.AUDITOR_EXPORT.value == "auditor_export"
        assert ControlClass.ADMIN_OVERRIDE.value == "admin_override"


class TestSystemIntegrityAssurance:
    def setup_method(self):
        self.sia = SystemIntegrityAssurance()

    def _now_fn(self):
        return datetime(2026, 5, 12, 12, 0, 0, tzinfo=timezone.utc)

    def test_register_control(self):
        state = self.sia.register_control("mon-1", ControlClass.MONITOR,
                                           cadence_days=30)
        assert state.control_id == "mon-1"
        assert state.control_class == "monitor"
        assert state.cadence_days == 30
        assert state.status == AssuranceStatus.UNKNOWN

    def test_record_pass(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        state = self.sia.record_pass("mon-1", now_fn=self._now_fn)
        assert state is not None
        assert state.status == AssuranceStatus.CURRENT
        assert state.last_checked_at is not None
        assert state.last_passed_at is not None

    def test_record_failure(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        state = self.sia.record_failure(
            "mon-1", "stale", "Monitor has not fired in 45 days",
            severity="high", now_fn=self._now_fn,
        )
        assert state is not None
        assert state.status == AssuranceStatus.FAILED
        assert len(state.findings) == 1
        assert state.findings[0].finding_type == "stale"

    def test_stale_monitor_blocks_assured_verdict(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.mark_stale("mon-1", now_fn=self._now_fn)
        result = self.sia.check_assured("mon-1", now_fn=self._now_fn)
        assert result["assured"] is False
        assert result["status"] == "stale"
        assert result["block"] is not None

    def test_failed_validator_blocks_assured_verdict(self):
        self.sia.register_control("val-1", ControlClass.EVIDENCE_VALIDATOR)
        self.sia.record_failure("val-1", "failed",
                                "Validator returned error",
                                now_fn=self._now_fn)
        result = self.sia.check_assured("val-1", now_fn=self._now_fn)
        assert result["assured"] is False
        assert result["status"] == "failed"
        assert result["block"] is not None

    def test_current_control_allows_assured(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.record_pass("mon-1", now_fn=self._now_fn)
        result = self.sia.check_assured("mon-1", now_fn=self._now_fn)
        assert result["assured"] is True
        assert result["status"] == "current"

    def test_dashboard_assurance_cannot_show_current_when_stale(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.register_control("val-1", ControlClass.EVIDENCE_VALIDATOR)
        self.sia.record_pass("mon-1", now_fn=self._now_fn)
        self.sia.mark_stale("val-1", now_fn=self._now_fn)

        result = self.sia.is_dashboard_assured(
            ["mon-1", "val-1"], now_fn=self._now_fn,
        )
        assert result["dashboard_assured"] is False
        assert "val-1" in result["reason"]

    def test_dashboard_assured_all_current(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.register_control("val-1", ControlClass.EVIDENCE_VALIDATOR)
        self.sia.record_pass("mon-1", now_fn=self._now_fn)
        self.sia.record_pass("val-1", now_fn=self._now_fn)

        result = self.sia.is_dashboard_assured(
            ["mon-1", "val-1"], now_fn=self._now_fn,
        )
        assert result["dashboard_assured"] is True

    def test_assurance_pass_is_auditable_testimony(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.register_control("val-1", ControlClass.EVIDENCE_VALIDATOR)
        self.sia.record_pass("mon-1", now_fn=self._now_fn)
        self.sia.record_failure("val-1", "failed", "Broken",
                                now_fn=self._now_fn)

        testimony = self.sia.run_assurance_pass(
            org_id="org-123", assessed_by="auditor-1",
            pass_type="scheduled", now_fn=self._now_fn,
        )
        assert isinstance(testimony, AssuranceTestimony)
        assert testimony.org_id == "org-123"
        assert testimony.assessed_by == "auditor-1"
        assert testimony.overall_status == "failed"
        assert len(testimony.controls_assessed) == 2
        assert len(testimony.findings) >= 1
        assert len(testimony.blocked_verdicts) >= 1
        assert testimony.testimony_id.startswith("testimony_")

    def test_assurance_pass_blocks_stale_verdicts(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.mark_stale("mon-1", notes="Overdue check",
                            now_fn=self._now_fn)

        testimony = self.sia.run_assurance_pass(
            org_id="org-123", assessed_by="auditor-1",
            now_fn=self._now_fn,
        )
        assert len(testimony.blocked_verdicts) >= 1
        blocked_verdicts = self.sia.get_blocked_verdicts()
        assert len(blocked_verdicts) >= 1

    def test_unknown_control_not_assured(self):
        result = self.sia.check_assured("nonexistent")
        assert result["assured"] is False
        assert "not registered" in result["reason"]

    def test_record_finding(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        finding = self.sia.record_finding(
            "mon-1", "bypass_frequency",
            "Bypass count exceeds threshold (5 in 30 days)",
            severity="medium", now_fn=self._now_fn,
        )
        assert finding is not None
        assert finding.finding_type == "bypass_frequency"
        assert finding.severity == "medium"

    def test_bypass_pattern_detection(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        # Add bypass findings above threshold
        for i in range(4):
            self.sia.record_finding(
                "mon-1", "bypass_frequency",
                f"Bypass event {i}", severity="medium",
                now_fn=self._now_fn,
            )

        patterns = self.sia.detect_bypass_pattern(threshold=3)
        assert len(patterns) >= 1
        assert patterns[0]["control_id"] == "mon-1"
        assert patterns[0]["bypass_findings"] >= 3

    def test_dashboard_mismatch_detection(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.record_failure("mon-1", "failed", "Broken",
                                now_fn=self._now_fn)
        mismatches = self.sia.detect_dashboard_mismatch(dashboard_status="green")
        assert len(mismatches) >= 1
        assert mismatches[0]["actual_status"] == "failed"

    def test_get_findings_by_type(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.record_finding("mon-1", "exception_drift",
                                "Exception rate increasing",
                                now_fn=self._now_fn)
        findings = self.sia.get_findings_by_type("exception_drift")
        assert len(findings) >= 1

    def test_auto_stale_on_cadence_exceeded(self):
        """Control that passed long ago auto-stales when checked."""
        early = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.sia.register_control("mon-1", ControlClass.MONITOR,
                                   cadence_days=30)
        self.sia.record_pass("mon-1", now_fn=lambda: early)

        result = self.sia.check_assured("mon-1", now_fn=self._now_fn)
        # Cadence exceeded (>30 days since Jan 1)
        assert result["assured"] is False

    def test_multiple_controls_all_current(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.register_control("gate-1", ControlClass.CLAIM_GATE)
        self.sia.register_control("val-1", ControlClass.EVIDENCE_VALIDATOR)
        self.sia.register_control("rev-1", ControlClass.REVIEWER_CHECK)
        self.sia.register_control("aud-1", ControlClass.AUDITOR_EXPORT)
        self.sia.register_control("adm-1", ControlClass.ADMIN_OVERRIDE)

        for cid in ("mon-1", "gate-1", "val-1", "rev-1", "aud-1", "adm-1"):
            self.sia.record_pass(cid, now_fn=self._now_fn)

        result = self.sia.is_dashboard_assured(
            ["mon-1", "gate-1", "val-1", "rev-1", "aud-1", "adm-1"],
            now_fn=self._now_fn,
        )
        assert result["dashboard_assured"] is True

    def test_assurance_testimony_has_required_fields(self):
        self.sia.register_control("mon-1", ControlClass.MONITOR)
        self.sia.record_pass("mon-1", now_fn=self._now_fn)

        testimony = self.sia.run_assurance_pass(
            org_id="org-123", assessed_by="auditor-1",
            now_fn=self._now_fn,
        )
        td = testimony.to_dict()
        assert td["org_id"] == "org-123"
        assert td["assessed_by"] == "auditor-1"
        assert td["pass_type"] == "scheduled"
        assert isinstance(td["blocked_verdicts"], list)
        assert isinstance(td["findings"], list)
        assert isinstance(td["controls_assessed"], list)
