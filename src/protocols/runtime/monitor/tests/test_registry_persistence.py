"""MonitorRegistry persistence tests (WQ-UNI-3408)."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.monitor import (
    AssuranceStatus,
    MonitorRegistry,
    MonitorTarget,
    UnknownMonitorError,
    VerificationResult,
)
from src.protocols.runtime.monitor.registry import SelfCertificationError


@pytest.fixture
def db_path() -> Path:
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    path = Path(tmp.name)
    yield path
    path.unlink(missing_ok=True)
    # Clean up WAL/SHM files
    for ext in (".db-wal", ".db-shm"):
        p = path.with_suffix(path.suffix + ext)
        p.unlink(missing_ok=True)


# ---------------------------------------------------------------------------


class TestInitPersistence:
    def test_no_db_path_creates_in_memory(self):
        reg = MonitorRegistry()
        assert not reg.is_persisted

    def test_db_path_creates_persisted(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        try:
            assert reg.is_persisted
            assert db_path.exists()
        finally:
            reg.close()

    def test_creates_parent_dir(self, tmp_path: Path):
        db = tmp_path / "sub" / "nested" / "registry.db"
        reg = MonitorRegistry(db_path=db)
        try:
            assert db.exists()
        finally:
            reg.close()


# ---------------------------------------------------------------------------


class TestRegisterPersistence:
    def test_register_persists_across_instances(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.close()

        reg2 = MonitorRegistry(db_path=db_path)
        try:
            items = reg2.list_monitors()
            assert len(items) == 1
            assert items[0]["monitor_id"] == "m1"
            assert items[0]["owner"] == "alice"
            assert items[0]["target"] == "monitor"
        finally:
            reg2.close()

    def test_re_register_persists_updated_owner(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="bob")
        reg.close()

        reg2 = MonitorRegistry(db_path=db_path)
        try:
            items = reg2.list_monitors()
            assert items[0]["owner"] == "bob"
        finally:
            reg2.close()

    def test_re_register_persists_dual_role(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.register(
            monitor_id="m1",
            target=MonitorTarget.monitor,
            owner="alice",
            dual_role_authorized=True,
        )
        reg.close()

        reg2 = MonitorRegistry(db_path=db_path)
        try:
            items = reg2.list_monitors()
            assert items[0]["dual_role_authorized"] is True
        finally:
            reg2.close()


# ---------------------------------------------------------------------------


class TestVerificationPersistence:
    def test_verification_persists_across_instances(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        reg.register(monitor_id="m1", target=MonitorTarget.claim_gate, owner="alice")
        reg.record_verification(
            VerificationResult(
                monitor_id="m1",
                target=MonitorTarget.claim_gate,
                status=AssuranceStatus.current,
            ),
            verifier="bob",
        )
        reg.close()

        reg2 = MonitorRegistry(db_path=db_path)
        try:
            assert reg2.status_for("m1") is AssuranceStatus.current
            assert len(reg2.history("m1")) == 1
        finally:
            reg2.close()

    def test_multiple_verifications_persist_in_order(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            VerificationResult(
                monitor_id="m1",
                target=MonitorTarget.monitor,
                status=AssuranceStatus.current,
            ),
            verifier="bob",
        )
        reg.record_verification(
            VerificationResult(
                monitor_id="m1",
                target=MonitorTarget.monitor,
                status=AssuranceStatus.failed,
            ),
            verifier="bob",
        )
        reg.close()

        reg2 = MonitorRegistry(db_path=db_path)
        try:
            assert reg2.status_for("m1") is AssuranceStatus.failed
            history = reg2.history("m1")
            assert len(history) == 2
            assert history[0].status is AssuranceStatus.current
            assert history[1].status is AssuranceStatus.failed
        finally:
            reg2.close()

    def test_evidence_persists(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            VerificationResult(
                monitor_id="m1",
                target=MonitorTarget.monitor,
                status=AssuranceStatus.current,
                evidence={"latency_ms": 42, "sample_size": 100},
                notes="all clear",
            ),
            verifier="bob",
        )
        reg.close()

        reg2 = MonitorRegistry(db_path=db_path)
        try:
            latest = reg2.latest("m1")
            assert latest is not None
            assert latest.evidence == {"latency_ms": 42, "sample_size": 100}
            assert latest.notes == "all clear"
        finally:
            reg2.close()

    def test_verification_without_monitor_still_rejected(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        try:
            with pytest.raises(UnknownMonitorError, match="not registered"):
                reg.record_verification(
                    VerificationResult(
                        monitor_id="ghost",
                        target=MonitorTarget.monitor,
                        status=AssuranceStatus.current,
                    ),
                    verifier="bob",
                )
        finally:
            reg.close()


# ---------------------------------------------------------------------------


class TestBackwardCompat:
    """In-memory only (no db_path) works identically to pre-3408 behavior."""

    def test_register_and_verify_no_persistence(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            VerificationResult(
                monitor_id="m1",
                target=MonitorTarget.monitor,
                status=AssuranceStatus.current,
            ),
            verifier="bob",
        )
        assert reg.status_for("m1") is AssuranceStatus.current
        assert len(reg.history("m1")) == 1

    def test_self_certification_still_rejected(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        with pytest.raises(SelfCertificationError):
            reg.record_verification(
                VerificationResult(
                    monitor_id="m1",
                    target=MonitorTarget.monitor,
                    status=AssuranceStatus.current,
                ),
                verifier="alice",
            )

    def test_auditor_export_works_without_persistence(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        export = reg.auditor_export()
        assert export["total_monitors"] == 1

    def test_close_is_noop_when_not_persisted(self):
        reg = MonitorRegistry()
        reg.close()  # no error
        assert not reg.is_persisted


# ---------------------------------------------------------------------------


class TestContextManager:
    def test_context_manager_closes_connection(self, db_path: Path):
        with MonitorRegistry(db_path=db_path) as reg:
            reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
            assert reg.is_persisted
        assert not reg.is_persisted

    def test_context_manager_in_memory(self):
        with MonitorRegistry() as reg:
            reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        assert not reg.is_persisted


# ---------------------------------------------------------------------------


class TestEmptyStore:
    def test_empty_db_loads_no_monitors(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        try:
            assert reg.list_monitors() == []
            assert reg.coverage_targets_missing() == list(MonitorTarget)
        finally:
            reg.close()


class TestSaturatedStatus:
    def test_saturated_status_persists(self, db_path: Path):
        reg = MonitorRegistry(db_path=db_path)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            VerificationResult(
                monitor_id="m1",
                target=MonitorTarget.monitor,
                status=AssuranceStatus.saturated,
            ),
            verifier="bob",
        )
        reg.close()

        reg2 = MonitorRegistry(db_path=db_path)
        try:
            assert reg2.status_for("m1") is AssuranceStatus.saturated
        finally:
            reg2.close()
