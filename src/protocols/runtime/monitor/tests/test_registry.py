"""MonitorRegistry tests (WQ-UNI-3376)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.monitor import (
    AssuranceStatus,
    MonitorRegistry,
    MonitorTarget,
    UnknownMonitorError,
    VerificationResult,
)
from src.protocols.runtime.monitor.registry import (
    MonitorRegistryError,
    SelfCertificationError,
)


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------


class TestRegister:
    def test_register_then_list(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        items = reg.list_monitors()
        assert len(items) == 1
        assert items[0]["monitor_id"] == "m1"
        assert items[0]["owner"] == "alice"

    def test_re_register_updates_owner(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="bob")
        assert reg.list_monitors()[0]["owner"] == "bob"

    def test_blank_id_rejected(self):
        reg = MonitorRegistry()
        with pytest.raises(ValueError, match="monitor_id"):
            reg.register(monitor_id="", target=MonitorTarget.monitor, owner="x")

    def test_blank_owner_rejected(self):
        reg = MonitorRegistry()
        with pytest.raises(ValueError, match="owner"):
            reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="")


# ---------------------------------------------------------------------------
# record_verification
# ---------------------------------------------------------------------------


def _result(monitor_id="m1", target=MonitorTarget.monitor, status=AssuranceStatus.current):
    return VerificationResult(monitor_id=monitor_id, target=target, status=status)


class TestRecordVerification:
    def test_records_for_registered_monitor(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        assert len(reg.history("m1")) == 1

    def test_unknown_monitor_rejected(self):
        reg = MonitorRegistry()
        with pytest.raises(UnknownMonitorError, match="not registered"):
            reg.record_verification(_result(monitor_id="missing"), verifier="bob")

    def test_target_mismatch_rejected(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        with pytest.raises(MonitorRegistryError, match="target mismatch"):
            reg.record_verification(
                _result(target=MonitorTarget.claim_gate),
                verifier="bob",
            )

    def test_self_certification_rejected(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        with pytest.raises(SelfCertificationError, match="self-certify"):
            reg.record_verification(_result(), verifier="alice")

    def test_self_certification_allowed_when_dual_role(self):
        reg = MonitorRegistry()
        reg.register(
            monitor_id="m1",
            target=MonitorTarget.monitor,
            owner="alice",
            dual_role_authorized=True,
        )
        reg.record_verification(_result(), verifier="alice")
        assert reg.history("m1")[0].status is AssuranceStatus.current


# ---------------------------------------------------------------------------
# status_for + latest
# ---------------------------------------------------------------------------


class TestStatus:
    def test_status_unknown_when_no_verification(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        assert reg.status_for("m1") is AssuranceStatus.unknown

    def test_status_returns_latest(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(status=AssuranceStatus.current), verifier="bob")
        reg.record_verification(_result(status=AssuranceStatus.failed), verifier="bob")
        assert reg.status_for("m1") is AssuranceStatus.failed

    def test_status_for_unknown_monitor_raises(self):
        reg = MonitorRegistry()
        with pytest.raises(UnknownMonitorError):
            reg.status_for("missing")

    def test_latest_for_unknown_monitor_raises(self):
        reg = MonitorRegistry()
        with pytest.raises(UnknownMonitorError):
            reg.latest("missing")

    def test_history_for_unknown_monitor_raises(self):
        reg = MonitorRegistry()
        with pytest.raises(UnknownMonitorError):
            reg.history("missing")


# ---------------------------------------------------------------------------
# auditor_export + coverage
# ---------------------------------------------------------------------------


class TestAuditorExport:
    def test_export_summarises_by_status(self):
        reg = MonitorRegistry()
        for i, target in enumerate(MonitorTarget):
            mid = f"m{i}"
            reg.register(monitor_id=mid, target=target, owner=f"o{i}")
            reg.record_verification(
                VerificationResult(
                    monitor_id=mid,
                    target=target,
                    status=AssuranceStatus.current,
                ),
                verifier="auditor",
            )
        export = reg.auditor_export()
        assert export["total_monitors"] == 6
        assert export["summary"]["current"] == 6
        for s in ("stale", "failed", "saturated", "unknown"):
            assert export["summary"][s] == 0

    def test_export_marks_never_verified_as_unknown(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        export = reg.auditor_export()
        assert export["monitors"][0]["status"] == "unknown"
        assert export["monitors"][0]["latest"] is None

    def test_export_monitors_sorted(self):
        reg = MonitorRegistry()
        for mid in ("z", "a", "m"):
            reg.register(monitor_id=mid, target=MonitorTarget.monitor, owner="o")
        ids = [m["monitor_id"] for m in reg.auditor_export()["monitors"]]
        assert ids == ["a", "m", "z"]


class TestCoverage:
    def test_iter_targets_dedup(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="o")
        reg.register(monitor_id="m2", target=MonitorTarget.monitor, owner="o")
        reg.register(monitor_id="m3", target=MonitorTarget.claim_gate, owner="o")
        targets = set(reg.iter_targets())
        assert targets == {MonitorTarget.monitor, MonitorTarget.claim_gate}

    def test_coverage_targets_missing(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="o")
        missing = reg.coverage_targets_missing()
        assert MonitorTarget.monitor not in missing
        assert MonitorTarget.claim_gate in missing
        assert len(missing) == 5

    def test_full_coverage_reports_empty_missing(self):
        reg = MonitorRegistry()
        for t in MonitorTarget:
            reg.register(monitor_id=f"m-{t.value}", target=t, owner="o")
        assert reg.coverage_targets_missing() == []
