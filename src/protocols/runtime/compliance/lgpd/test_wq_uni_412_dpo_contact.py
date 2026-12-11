"""
WQ-UNI-412 — LGPD DPO contact control_violation_writer wiring tests.

Tests that emit_dpo_escalation_trigger emits a ControlViolationRecord
when the DPO record is missing or malformed (UCL-022: lgpd_dpo_registration_violation).

Covers:
  - violation emits when DPO record is missing
  - violation emits when DPO record is malformed yaml
  - None writer does not crash
"""

from __future__ import annotations

import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Optional

import pytest
import yaml

from src.protocols.runtime.compliance.lgpd.dpo_contact import (
    DpoRecordConstructionError,
    _emit_violation,
    emit_dpo_escalation_trigger,
)


# ---------------------------------------------------------------------------
# Helper: minimal valid DPO record yaml
# ---------------------------------------------------------------------------

def _valid_dpo_yaml(dpo_id: str = "dpo-001", **overrides: str) -> dict:
    base = {
        "schema_version": "1.0",
        "dpo_id": dpo_id,
        "full_name": "Maria Silva",
        "contact_email": "dpo@example.com",
        "scope": "LGPD data processing activities",
        "controller_name": "Acme Corp",
        "controller_jurisdiction": "BR",
        "designation_date": "2024-01-01T00:00:00Z",
        "designation_basis": "LGPD Art. 41",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Mock ControlViolationWriter and record sink
# ---------------------------------------------------------------------------

class MockControlViolationWriter:
    """Captures writes for assertion."""

    def __init__(self) -> None:
        self.records: list = []

    def write(self, violation, trace_id: str, turn_number: int, sequence: int) -> str:
        self.records.append(violation)
        return f"evt-{uuid.uuid4().hex[:8]}"


class NullControlViolationWriter:
    """Writer that does nothing — verifies no crash on None."""

    def write(self, violation, trace_id: str, turn_number: int, sequence: int) -> str:
        return f"evt-{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestEmitViolationUnit:
    """Unit tests for _emit_violation() — no file system needed."""

    def test_none_writer_does_not_crash(self) -> None:
        """Passing None as control_writer must not raise."""
        _emit_violation(
            control_writer=None,
            actor_id="actor-001",
            violation_ref="vref-001",
            detected_at="2024-01-01T00:00:00Z",
        )

    def test_emits_record_when_writer_present(self) -> None:
        """Writer receives a ControlViolationRecord with correct fields."""
        writer = MockControlViolationWriter()
        _emit_violation(
            control_writer=writer,
            actor_id="actor-001",
            violation_ref="vref-001",
            detected_at="2024-01-01T00:00:00Z",
        )
        assert len(writer.records) == 1
        record = writer.records[0]
        assert record.control_id == "UCL-022"
        assert record.violation_type == "lgpd_dpo_registration_violation"
        assert record.actor_id == "actor-001"
        assert record.blocked is False
        assert record.consequence_owner == "Engineering"
        assert record.accountable_role == "Architect"


class TestDpoRecordMissing:
    """Tests for missing DPO record file scenario."""

    def test_violation_emits_when_dpo_record_file_absent(self, tmp_path: Path) -> None:
        """
        When dpo_record.yaml does not exist, _get_dpo_record raises
        DpoRecordConstructionError AND emit_dpo_escalation_trigger emits
        a UCL-022 violation before re-raising.
        """
        # Point DPO record path to a non-existent location
        absent_path = tmp_path / "nonexistent" / "dpo_record.yaml"

        from src.protocols.runtime.compliance.lgpd import dpo_contact as dpo_module

        # Temporarily override the default path and reload the error state
        orig_default = dpo_module._DEFAULT_DPO_RECORD_PATH
        orig_dpo_record = dpo_module._DPO_RECORD
        orig_load_error = dpo_module._DPO_LOAD_ERROR

        try:
            # Swap to absent path and force a reload
            dpo_module._DEFAULT_DPO_RECORD_PATH = absent_path
            dpo_module._DPO_RECORD = None
            dpo_module._DPO_LOAD_ERROR = None

            # The module-level _get_dpo_record() will now see no file
            # We test via the module's _get_dpo_record directly
            # For emit_dpo_escalation_trigger, the trigger is _get_dpo_record raising
            # DpoRecordConstructionError

            writer = MockControlViolationWriter()

            # Build minimal required args for emit_dpo_escalation_trigger
            from unittest.mock import MagicMock
            mock_event_log = MagicMock()

            # Attempt emission — should raise DpoRecordConstructionError
            # but first emit a violation via _emit_violation
            with pytest.raises(DpoRecordConstructionError):
                emit_dpo_escalation_trigger(
                    source="ART18",
                    severity="high",
                    violation_ref="vref-412",
                    control_id="UCL-022",
                    causal_context={},
                    enforcement_decision_id="ed-001",
                    trace_id="trace-001",
                    turn_number=1,
                    event_log=mock_event_log,
                    region="BR",
                    jurisdiction="BR",
                    control_writer=writer,
                    now_fn=lambda: "2024-01-01T00:00:00Z",
                )

            # Violation should have been emitted before the re-raise
            assert len(writer.records) == 1
            record = writer.records[0]
            assert record.control_id == "UCL-022"
            assert record.violation_type == "lgpd_dpo_registration_violation"

        finally:
            dpo_module._DEFAULT_DPO_RECORD_PATH = orig_default
            dpo_module._DPO_RECORD = orig_dpo_record
            dpo_module._DPO_LOAD_ERROR = orig_load_error

    def test_none_writer_does_not_crash_on_missing_dpo_record(self, tmp_path: Path) -> None:
        """
        When control_writer is None and DPO record is missing,
        emit_dpo_escalation_trigger must raise DpoRecordConstructionError
        without crashing (no AttributeError on None).
        """
        from src.protocols.runtime.compliance.lgpd import dpo_contact as dpo_module

        orig_default = dpo_module._DEFAULT_DPO_RECORD_PATH
        orig_dpo_record = dpo_module._DPO_RECORD
        orig_load_error = dpo_module._DPO_LOAD_ERROR

        absent_path = tmp_path / "nonexistent" / "dpo_record.yaml"

        try:
            dpo_module._DEFAULT_DPO_RECORD_PATH = absent_path
            dpo_module._DPO_RECORD = None
            dpo_module._DPO_LOAD_ERROR = None

            from unittest.mock import MagicMock
            mock_event_log = MagicMock()

            # Must raise, not crash — and no violation should be emitted (writer is None)
            with pytest.raises(DpoRecordConstructionError):
                emit_dpo_escalation_trigger(
                    source="ART18",
                    severity="high",
                    violation_ref="vref-412",
                    control_id="UCL-022",
                    causal_context={},
                    enforcement_decision_id="ed-001",
                    trace_id="trace-001",
                    turn_number=1,
                    event_log=mock_event_log,
                    region="BR",
                    jurisdiction="BR",
                    control_writer=None,  # explicitly None
                    now_fn=lambda: "2024-01-01T00:00:00Z",
                )
        finally:
            dpo_module._DEFAULT_DPO_RECORD_PATH = orig_default
            dpo_module._DPO_RECORD = orig_dpo_record
            dpo_module._DPO_LOAD_ERROR = orig_load_error


class TestDpoRecordMalformed:
    """Tests for malformed DPO record yaml scenario."""

    def test_violation_emits_when_yaml_malformed(self, tmp_path: Path) -> None:
        """
        When dpo_record.yaml contains malformed yaml, _get_dpo_record raises
        DpoRecordConstructionError AND emit_dpo_escalation_trigger emits
        a UCL-022 violation before re-raising.
        """
        from src.protocols.runtime.compliance.lgpd import dpo_contact as dpo_module

        orig_default = dpo_module._DEFAULT_DPO_RECORD_PATH
        orig_dpo_record = dpo_module._DPO_RECORD
        orig_load_error = dpo_module._DPO_LOAD_ERROR

        bad_yaml_path = tmp_path / "dpo_record.yaml"
        bad_yaml_path.write_text("not: [valid: yaml: content", encoding="utf-8")

        try:
            dpo_module._DEFAULT_DPO_RECORD_PATH = bad_yaml_path
            dpo_module._DPO_RECORD = None
            dpo_module._DPO_LOAD_ERROR = None

            writer = MockControlViolationWriter()
            from unittest.mock import MagicMock
            mock_event_log = MagicMock()

            with pytest.raises(DpoRecordConstructionError):
                emit_dpo_escalation_trigger(
                    source="BREACH",
                    severity="critical",
                    violation_ref="vref-412-malformed",
                    control_id="UCL-022",
                    causal_context={},
                    enforcement_decision_id="ed-002",
                    trace_id="trace-002",
                    turn_number=1,
                    event_log=mock_event_log,
                    region="BR",
                    jurisdiction="BR",
                    control_writer=writer,
                    now_fn=lambda: "2024-01-01T00:00:00Z",
                )

            assert len(writer.records) == 1
            record = writer.records[0]
            assert record.control_id == "UCL-022"
            assert record.violation_type == "lgpd_dpo_registration_violation"

        finally:
            dpo_module._DEFAULT_DPO_RECORD_PATH = orig_default
            dpo_module._DPO_RECORD = orig_dpo_record
            dpo_module._DPO_LOAD_ERROR = orig_load_error


# ---------------------------------------------------------------------------
# WQ-ATTEST-15: dpo_contact 57% -> >=90% — real behavioral coverage.
# Email validation, URL verification (urllib mocked, no network), record loader,
# event-class derivation, escalation happy/unreachable paths, engine wrapper.
# ---------------------------------------------------------------------------

from unittest.mock import MagicMock, patch  # noqa: E402

from src.protocols.runtime.compliance.lgpd.dpo_contact import (  # noqa: E402
    DpoRecord,
    VerificationResult,
    _validate_email_format,
    _verify_public_url,
    verify_dpo_public_contact,
    _derive_dpo_event_class,
    _load_dpo_record,
    record_dpo_unreachable_violation,
    LGPDDPOEngine,
)
from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (  # noqa: E402
    UnresolvableOperatorRoleError,
)


def _make_dpo_record(**over) -> DpoRecord:
    kw = dict(
        dpo_id="dpo-001", full_name="Maria Silva", contact_email="dpo@example.com",
        scope="LGPD processing", controller_name="Acme", controller_jurisdiction="BR",
        designation_date="2024-01-01T00:00:00Z", designation_basis="LGPD Art. 41",
        asserted_public_url="https://example.com/dpo",
    )
    kw.update(over)
    return DpoRecord(**kw)


class _CapturingEventLog:
    """ImmutableEventLog stand-in capturing append_event kwargs."""
    def __init__(self):
        self.events = []

    def append_event(self, **kw):
        self.events.append(kw)
        return f"evt-{len(self.events)}"


class TestValidateEmailFormat:
    def test_valid_and_invalid(self):
        assert _validate_email_format("dpo@example.com") is True
        assert _validate_email_format("") is False
        assert _validate_email_format("not-an-email") is False
        assert _validate_email_format(None) is False  # type: ignore[arg-type]


class TestVerifyPublicUrl:
    """_verify_public_url with urllib mocked — no real network."""

    def test_empty_url_is_dns_failure(self):
        r = _verify_public_url("")
        assert r.status == "failed"
        assert r.failure_reason == "dns_failure"

    def test_success(self):
        resp = MagicMock()
        resp.status = 200
        ctx = MagicMock()
        ctx.__enter__ = MagicMock(return_value=resp)
        ctx.__exit__ = MagicMock(return_value=False)
        with patch("urllib.request.urlopen", return_value=ctx):
            r = _verify_public_url("https://example.com/dpo")
        assert r.status == "success"
        assert r.http_status == 200

    def test_http_error(self):
        import urllib.error
        err = urllib.error.HTTPError("https://x", 404, "Not Found", {}, None)  # type: ignore[arg-type]
        with patch("urllib.request.urlopen", side_effect=err):
            r = _verify_public_url("https://example.com/missing")
        assert r.status == "failed"
        assert r.failure_reason == "http_error"
        assert r.http_status == 404

    def test_url_error_dns(self):
        import urllib.error
        err = urllib.error.URLError("Name or service not known")
        with patch("urllib.request.urlopen", side_effect=err):
            r = _verify_public_url("https://nonexistent.invalid")
        assert r.status == "failed"
        assert r.failure_reason == "dns_failure"

    def test_timeout(self):
        with patch("urllib.request.urlopen", side_effect=TimeoutError()):
            r = _verify_public_url("https://slow.example.com")
        assert r.status == "failed"
        assert r.failure_reason == "timeout"

    def test_generic_exception(self):
        with patch("urllib.request.urlopen", side_effect=RuntimeError("boom")):
            r = _verify_public_url("https://example.com")
        assert r.status == "failed"
        assert r.failure_reason == "http_error"


class TestVerifyDpoPublicContact:
    """verify_dpo_public_contact emits verified/failed events."""

    def test_success_emits_verified_event(self):
        rec = _make_dpo_record()
        log = _CapturingEventLog()
        success = VerificationResult(status="success", http_status=200, response_time_ms=12)
        with patch("runtime.compliance.lgpd.dpo_contact._verify_public_url",
                   return_value=success):
            result = verify_dpo_public_contact(rec, log, trace_id="t-1")
        assert result.status == "success"
        assert any(e["event_type"] == "dpo_public_contact_verified" for e in log.events)

    def test_failure_emits_failed_event(self):
        rec = _make_dpo_record()
        log = _CapturingEventLog()
        failed = VerificationResult(status="failed", failure_reason="timeout", detail="t/o")
        with patch("runtime.compliance.lgpd.dpo_contact._verify_public_url",
                   return_value=failed):
            result = verify_dpo_public_contact(rec, log, trace_id="t-1")
        assert result.status == "failed"
        assert any(e["event_type"] == "dpo_public_contact_verification_failed"
                   for e in log.events)

    def test_no_url_emits_failed_event(self):
        rec = _make_dpo_record(asserted_public_url=None)
        log = _CapturingEventLog()
        result = verify_dpo_public_contact(rec, log, trace_id="t-1")
        assert result.status == "failed"
        assert any(e["event_type"] == "dpo_public_contact_verification_failed"
                   for e in log.events)


class TestDeriveDpoEventClass:
    def test_happy(self):
        assert _derive_dpo_event_class("BREACH", "high") == "lgpd-breach:high:dpo"
        assert _derive_dpo_event_class("ART18", "critical") == "lgpd-art18:critical:dpo"

    def test_empty_source_raises(self):
        with pytest.raises(ValueError):
            _derive_dpo_event_class("", "high")

    def test_invalid_severity_raises(self):
        with pytest.raises(ValueError):
            _derive_dpo_event_class("BREACH", "catastrophic")


class TestLoadDpoRecord:
    def test_absent_file_returns_none(self, tmp_path: Path):
        assert _load_dpo_record(path=tmp_path / "nope.yaml") is None

    def test_valid_yaml_loads(self, tmp_path: Path):
        p = tmp_path / "dpo_record.yaml"
        p.write_text(yaml.safe_dump(_valid_dpo_yaml()), encoding="utf-8")
        rec = _load_dpo_record(path=p)
        assert rec is not None
        assert rec.dpo_id == "dpo-001"

    def test_missing_schema_version_raises(self, tmp_path: Path):
        data = _valid_dpo_yaml()
        del data["schema_version"]
        p = tmp_path / "dpo_record.yaml"
        p.write_text(yaml.safe_dump(data), encoding="utf-8")
        with pytest.raises(DpoRecordConstructionError):
            _load_dpo_record(path=p)

    def test_unsupported_schema_version_raises(self, tmp_path: Path):
        p = tmp_path / "dpo_record.yaml"
        p.write_text(yaml.safe_dump(_valid_dpo_yaml(schema_version="9.9")), encoding="utf-8")
        with pytest.raises(DpoRecordConstructionError):
            _load_dpo_record(path=p)

    def test_empty_yaml_raises(self, tmp_path: Path):
        p = tmp_path / "dpo_record.yaml"
        p.write_text("", encoding="utf-8")
        with pytest.raises(DpoRecordConstructionError):
            _load_dpo_record(path=p)

    def test_non_mapping_yaml_raises(self, tmp_path: Path):
        p = tmp_path / "dpo_record.yaml"
        p.write_text(yaml.safe_dump(["a", "b"]), encoding="utf-8")
        with pytest.raises(DpoRecordConstructionError):
            _load_dpo_record(path=p)


class TestEmitDpoEscalationTriggerHappy:
    """Happy + unreachable paths with a loaded DPO record."""

    def _with_record(self, fn):
        from src.protocols.runtime.compliance.lgpd import dpo_contact as dpo_module
        orig_rec, orig_err = dpo_module._DPO_RECORD, dpo_module._DPO_LOAD_ERROR
        dpo_module._DPO_RECORD = _make_dpo_record()
        dpo_module._DPO_LOAD_ERROR = None
        try:
            return fn(dpo_module)
        finally:
            dpo_module._DPO_RECORD, dpo_module._DPO_LOAD_ERROR = orig_rec, orig_err

    def test_happy_delegates_to_escalation(self):
        def run(dpo_module):
            sentinel = object()
            log = _CapturingEventLog()
            with patch.object(dpo_module, "_emit_escalation_trigger",
                              return_value=sentinel) as m:
                out = emit_dpo_escalation_trigger(
                    source="BREACH", severity="high", violation_ref="vref",
                    control_id="UCL-021", causal_context={"base": 1},
                    enforcement_decision_id="ed-1", trace_id="t-1", turn_number=1,
                    event_log=log, region="BR", jurisdiction="BR",
                )
            assert out is sentinel
            kw = m.call_args.kwargs
            assert kw["event_class"] == "lgpd-breach:high:dpo"
            assert kw["causal_context"]["dpo_id"] == "dpo-001"
        self._with_record(run)

    def test_unreachable_records_violation_and_raises(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoUnreachableError

        def run(dpo_module):
            log = _CapturingEventLog()
            err = UnresolvableOperatorRoleError(
                event_class="lgpd-breach:high:dpo",
                control_id="UCL-021",
                severity="high",
                violation_ref="vref",
                registered_classes=("other:high",),
                detail="no dpo binding",
            )
            with patch.object(dpo_module, "_emit_escalation_trigger", side_effect=err):
                with pytest.raises(DpoUnreachableError):
                    emit_dpo_escalation_trigger(
                        source="BREACH", severity="high", violation_ref="vref",
                        control_id="UCL-021", causal_context={}, enforcement_decision_id="ed-1",
                        trace_id="t-1", turn_number=1, event_log=log,
                        region="BR", jurisdiction="BR",
                    )
            assert any(e["event_type"] == "dpo_unreachable_violation" for e in log.events)
        self._with_record(run)


class TestRecordDpoUnreachableViolation:
    def test_appends_violation_event(self):
        log = _CapturingEventLog()
        record_dpo_unreachable_violation(
            dpo_id="dpo-001", event_class="lgpd-breach:high:dpo", violation_ref="vref",
            control_id="UCL-021", severity="high", registered_classes=("x:high",),
            detail="unreachable", trace_id="t-1", turn_number=1, sequence=2, event_log=log,
        )
        assert len(log.events) == 1
        e = log.events[0]
        assert e["event_type"] == "dpo_unreachable_violation"
        assert e["payload"]["failure_type"] == "UNRESOLVABLE_OPERATOR_ROLE"
        assert e["payload"]["logged_to_immutable"] is True


class TestLGPDDPOEngine:
    def test_check_registration_no_writer_returns_false(self):
        engine = LGPDDPOEngine(control_writer=None)
        assert engine.check_registration("actor", "vref", "2024-01-01T00:00:00Z") is False

    def test_check_registration_with_writer_emits(self):
        writer = MockControlViolationWriter()
        engine = LGPDDPOEngine(control_writer=writer)
        assert engine.check_registration("actor", "vref", "2024-01-01T00:00:00Z") is True
        assert len(writer.records) == 1
        assert writer.records[0].control_id == "UCL-022"
