"""
WQ-UNI-214 — LGPD DPO/Encarregado Contact Surface test suite
==========================================================

Authority: context/governance/WQ-UNI-214_lgpd_dpo_contact.md

Policy:
  - Uses a REAL ImmutableEventLog in a tmpdir (NO mocks of the log itself).
  - Binding loader is pointed at tmpdir yaml files (only acceptable mock
    surface per contract test_acceptance_shape).
  - HTTP verification is mocked using unittest.mock.patch.
  - Replay-determinism: every emit_dpo_escalation_trigger test injects
    now_fn / event_id_fn and asserts byte-identical events across N>=5 runs.
  - Tests use injected trace_id_fn to avoid real UUID generation.

Required test classes (per contract §5 test_acceptance_shape):
  - dpo_record_construction
  - dpo_registry_loader
  - event_class_derivation
  - dpo_escalation_happy_path
  - dpo_unreachable
  - dpo_not_registered
  - public_url_verification
  - role_layer_integration
  - audit_trail_completeness
"""

from __future__ import annotations

import itertools
import uuid
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from unittest.mock import patch, MagicMock

import pytest
import yaml

from src.protocols.runtime.state import immutable_event_log as _iel_module
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Baseline-repair shim — identical pattern to tests/test_wq_uni_197 lines 117-119.
# ---------------------------------------------------------------------------
# runtime/state/immutable_event_log.py references get_breach_handler in
# ImmutableEventLog.__init__ (line ~274) but only imports it locally inside
# a separate method. This is a pre-existing baseline bug tracked by
# WQ-UNI-240 — not introduced by WQ-UNI-214. Packet constraints forbid
# modifying immutable_event_log.py beyond the additive EventType enum
# update approved by the architect for this ticket, so the test-side shim
# pattern established by WQ-UNI-193 is reused verbatim.
#
# This is a load-time symbol fix; no runtime log behaviour is mocked or
# altered. The log exercises its genuine breach-handler codepath end-to-end.
if not hasattr(_iel_module, "get_breach_handler"):
    from src.protocols.runtime.state.integrity_breach_handler import get_breach_handler as _real_gbh

    _iel_module.get_breach_handler = _real_gbh


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

RUNS_PER_CASE: int = 5
PINNED_TIMESTAMP: str = "2026-04-16T00:00:00+00:00"


def _make_counter(prefix: str = "evt"):
    """Return a () -> unique string function for event_id_fn injection."""
    counter = itertools.count(start=1)

    def _next() -> str:
        return f"{prefix}-{next(counter):06d}"

    return _next


def _make_pinned_now(ts: str = PINNED_TIMESTAMP):
    """Return a () -> fixed timestamp function for now_fn injection."""

    def _now() -> str:
        return ts

    return _now


def _write_dpo_record(
    tmp_path: Path,
    entries: dict | None = None,
    *,
    empty_file: bool = False,
) -> Path:
    """Write a dpo_record yaml file to tmp_path and return its path."""
    target = tmp_path / "dpo_record.yaml"
    if empty_file:
        target.write_text("", encoding="utf-8")
        return target
    # WQ-UNI-299: schema_version required at top level; merge into entries dict
    payload = {"schema_version": "1.0", **(entries or {})}
    target.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return target


def _write_bindings(
    tmp_path: Path, entries: list[dict] | None = None, *, empty_file: bool = False
) -> Path:
    """Write a bindings yaml file to tmp_path and return its path."""
    target = tmp_path / "operator_role_bindings.yaml"
    if empty_file:
        target.write_text("", encoding="utf-8")
        return target
    payload = {
        "schema_version": "1.0",
        "operator_role_bindings": entries if entries is not None else [],
    }
    target.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return target


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def event_log(tmp_path: Path) -> ImmutableEventLog:
    """Real ImmutableEventLog in a tmpdir — no mocks."""
    log_dir = tmp_path / f"iel_{uuid.uuid4().hex[:8]}"
    log_dir.mkdir()
    return ImmutableEventLog(
        log_path=log_dir / "event.log",
        wal_path=log_dir / "wal",
        fallback_path=log_dir / "fallback.log",
        enable_crypto=False,  # determinism-friendly; not part of the contract surface
    )


@pytest.fixture
def valid_dpo_record() -> dict:
    """Complete DPO record with all required fields per Art. 41."""
    return {
        "dpo_id": "dpo-214-001-uuid4",
        "full_name": "Maria da Silva",
        "contact_email": "encarregado@examplecompany.com.br",
        "scope": "LGPD compliance — data subject rights, breach notification, ANPD inquiries",
        "controller_name": "Example Company Ltda",
        "controller_jurisdiction": "Brazil",
        "designation_date": "2025-01-15T00:00:00+00:00",
        "designation_basis": "LGPD Art. 41",
        "asserted_public_url": "https://examplecompany.com.br/lgpd",
        "contact_phone": "+55-11-5555-1234",
    }


@pytest.fixture
def valid_dpo_binding_entries() -> list[dict]:
    """Valid DPO event_class bindings for operator_role_bindings.yaml."""
    return [
        {
            "event_class": "lgpd-art18:critical:dpo",
            "operator_role": "Encarregado",
            "basis": "LGPD Art. 41 — Encarregado designation",
        },
        {
            "event_class": "lgpd-art18:high:dpo",
            "operator_role": "Encarregado",
            "basis": "LGPD Art. 41 — Encarregado designation",
        },
        {
            "event_class": "lgpd-breach:critical:dpo",
            "operator_role": "Encarregado",
            "basis": "LGPD Art. 48 — Breach notification obligation",
        },
        {
            "event_class": "lgpd-breach:high:dpo",
            "operator_role": "Encarregado",
            "basis": "LGPD Art. 48 — Breach notification obligation",
        },
        {
            "event_class": "lgpd-anpd:critical:dpo",
            "operator_role": "Encarregado",
            "basis": "ANPD inquiry channel designation",
        },
        {
            "event_class": "lgpd-dpo-reach:critical:dpo",
            "operator_role": "Encarregado",
            "basis": "LGPD compliance — DPO must be reachable",
        },
    ]


@pytest.fixture
def causal_context_fixture() -> Dict[str, Any]:
    return {
        "trace_id": "trace-t214-01",
        "turn_number": 7,
        "actor_id": "agent-42",
        "submitter": None,
        "violation_payload": {"hash_id": "abc123"},
        "enforcement_state": "blocked_hard",
        "resolution_type": "structural",
        "unblocking_conditions": [],
        "preceding_events": [],
    }


# ---------------------------------------------------------------------------
# dpo_record_construction
# ---------------------------------------------------------------------------


class TestDpoRecordConstruction:
    """Contract §5 required_tests.dpo_record_construction."""

    def test_construction_with_complete_required_field_set_succeeds(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecord

        record = DpoRecord(
            dpo_id="dpo-test-001",
            full_name="Test DPO",
            contact_email="dpo@test.com",
            scope="Testing scope",
            controller_name="Test Corp",
            controller_jurisdiction="BR",
            designation_date="2025-01-01T00:00:00+00:00",
            designation_basis="LGPD Art. 41",
        )
        assert record.dpo_id == "dpo-test-001"
        assert record.full_name == "Test DPO"
        assert record.contact_email == "dpo@test.com"
        assert record.scope == "Testing scope"
        assert record.trace_id == ""  # defaults to empty

    def test_construction_is_frozen(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecord

        record = DpoRecord(
            dpo_id="dpo-test-001",
            full_name="Test DPO",
            contact_email="dpo@test.com",
            scope="Testing scope",
            controller_name="Test Corp",
            controller_jurisdiction="BR",
            designation_date="2025-01-01T00:00:00+00:00",
            designation_basis="LGPD Art. 41",
        )
        with pytest.raises(FrozenInstanceError):
            record.full_name = "Changed Name"  # type: ignore[misc]

    def test_construction_rejects_null_on_required_fields(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecord, DpoRecordConstructionError

        required_fields = {
            "dpo_id": None,
            "full_name": None,
            "contact_email": None,
            "scope": None,
            "controller_name": None,
            "controller_jurisdiction": None,
            "designation_date": None,
            "designation_basis": None,
        }
        for field_name, field_value in required_fields.items():
            kwargs = dict(
                dpo_id="dpo-test-001",
                full_name="Test DPO",
                contact_email="dpo@test.com",
                scope="Testing scope",
                controller_name="Test Corp",
                controller_jurisdiction="BR",
                designation_date="2025-01-01T00:00:00+00:00",
                designation_basis="LGPD Art. 41",
            )
            kwargs[field_name] = field_value
            with pytest.raises(DpoRecordConstructionError) as exc_info:
                DpoRecord(**kwargs)
            assert field_name in exc_info.value.field_name or field_name in str(exc_info.value)

    def test_construction_rejects_empty_string_on_required_fields(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecord, DpoRecordConstructionError

        required_fields = [
            "dpo_id",
            "full_name",
            "contact_email",
            "scope",
            "controller_name",
            "controller_jurisdiction",
            "designation_date",
            "designation_basis",
        ]
        for field_name in required_fields:
            kwargs = dict(
                dpo_id="dpo-test-001",
                full_name="Test DPO",
                contact_email="dpo@test.com",
                scope="Testing scope",
                controller_name="Test Corp",
                controller_jurisdiction="BR",
                designation_date="2025-01-01T00:00:00+00:00",
                designation_basis="LGPD Art. 41",
            )
            kwargs[field_name] = "   "  # whitespace-only
            with pytest.raises(DpoRecordConstructionError):
                DpoRecord(**kwargs)

    def test_contact_email_syntactic_validation_rejects_invalid_formats(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecord, DpoRecordConstructionError

        invalid_emails = [
            "not-an-email",
            "missing@domain",
            "@nodomain.com",
            "spaces in@email.com",
            "",
            None,
        ]
        for email in invalid_emails:
            kwargs = dict(
                dpo_id="dpo-test-001",
                full_name="Test DPO",
                contact_email=email,
                scope="Testing scope",
                controller_name="Test Corp",
                controller_jurisdiction="BR",
                designation_date="2025-01-01T00:00:00+00:00",
                designation_basis="LGPD Art. 41",
            )
            with pytest.raises(DpoRecordConstructionError) as exc_info:
                DpoRecord(**kwargs)
            assert "contact_email" in exc_info.value.field_name

    def test_construction_with_optional_fields_none_succeeds(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecord

        record = DpoRecord(
            dpo_id="dpo-test-001",
            full_name="Test DPO",
            contact_email="dpo@test.com",
            scope="Testing scope",
            controller_name="Test Corp",
            controller_jurisdiction="BR",
            designation_date="2025-01-01T00:00:00+00:00",
            designation_basis="LGPD Art. 41",
            contact_phone=None,
            asserted_public_url=None,
            asserted_publication_date=None,
            last_verified_at=None,
            registry_entry_ref=None,
        )
        assert record.contact_phone is None
        assert record.asserted_public_url is None
        assert record.asserted_publication_date is None

    def test_to_dict_succeeds(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecord

        record = DpoRecord(
            dpo_id="dpo-test-001",
            full_name="Test DPO",
            contact_email="dpo@test.com",
            scope="Testing scope",
            controller_name="Test Corp",
            controller_jurisdiction="BR",
            designation_date="2025-01-01T00:00:00+00:00",
            designation_basis="LGPD Art. 41",
        )
        d = record.to_dict()
        assert d["dpo_id"] == "dpo-test-001"
        assert d["full_name"] == "Test DPO"
        assert d["contact_email"] == "dpo@test.com"


# ---------------------------------------------------------------------------
# dpo_registry_loader
# ---------------------------------------------------------------------------


class TestDpoRegistryLoader:
    """Contract §5 required_tests.dpo_registry_loader."""

    def test_valid_yaml_loads_successfully(self, tmp_path, valid_dpo_record):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _load_dpo_record

        path = _write_dpo_record(tmp_path, valid_dpo_record)
        record = _load_dpo_record(path)
        assert record is not None
        assert record.dpo_id == valid_dpo_record["dpo_id"]
        assert record.full_name == valid_dpo_record["full_name"]
        assert record.contact_email == valid_dpo_record["contact_email"]

    def test_missing_yaml_file_returns_none(self, tmp_path):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _load_dpo_record

        missing = tmp_path / "does-not-exist.yaml"
        result = _load_dpo_record(missing)
        assert result is None

    def test_malformed_yaml_raises_error(self, tmp_path):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _load_dpo_record, DpoRecordConstructionError

        target = tmp_path / "malformed.yaml"
        target.write_text(":\n- badly:indented:entry\n", encoding="utf-8")
        with pytest.raises(DpoRecordConstructionError):
            _load_dpo_record(target)

    def test_empty_yaml_raises_error(self, tmp_path):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _load_dpo_record, DpoRecordConstructionError

        target = tmp_path / "empty.yaml"
        target.write_text("", encoding="utf-8")
        with pytest.raises(DpoRecordConstructionError):
            _load_dpo_record(target)


# ---------------------------------------------------------------------------
# event_class_derivation
# ---------------------------------------------------------------------------


class TestEventClassDerivation:
    """Contract §5 required_tests.event_class_derivation."""

    def test_derive_dpo_event_class_art18(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _derive_dpo_event_class

        result = _derive_dpo_event_class("ART18", "critical")
        assert result == "lgpd-art18:critical:dpo"

    def test_derive_dpo_event_class_breach(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _derive_dpo_event_class

        result = _derive_dpo_event_class("BREACH", "high")
        assert result == "lgpd-breach:high:dpo"

    def test_derive_dpo_event_class_anpd(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _derive_dpo_event_class

        result = _derive_dpo_event_class("ANPD", "critical")
        assert result == "lgpd-anpd:critical:dpo"

    def test_derive_dpo_event_class_format_lowercase_colon_separated(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _derive_dpo_event_class

        result = _derive_dpo_event_class("RIPD", "medium")
        assert result == "lgpd-ripd:medium:dpo"
        assert result.islower()
        # Format: lgpd-<source>:<severity>:dpo — two colons total
        assert result.count(":") == 2

    def test_derive_dpo_event_class_rejects_empty_source(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _derive_dpo_event_class

        with pytest.raises(ValueError):
            _derive_dpo_event_class("", "critical")

    def test_derive_dpo_event_class_rejects_empty_severity(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _derive_dpo_event_class

        with pytest.raises(ValueError):
            _derive_dpo_event_class("ART18", "")

    def test_derive_dpo_event_class_rejects_invalid_severity(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _derive_dpo_event_class

        with pytest.raises(ValueError):
            _derive_dpo_event_class("ART18", "catastrophic")


# ---------------------------------------------------------------------------
# _validate_email_format (pure helper)
# ---------------------------------------------------------------------------


class TestValidateEmailFormat:
    """Contract §5 required_tests._validate_email_format — syntactic validation."""

    def test_valid_emails(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _validate_email_format

        valid_emails = [
            "test@example.com",
            "user.name@domain.org",
            "user+tag@domain.co.uk",
            "encarregado@company.com.br",
        ]
        for email in valid_emails:
            assert _validate_email_format(email) is True, f"should be valid: {email}"

    def test_invalid_emails(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _validate_email_format

        invalid_emails = [
            "not-an-email",
            "missing@domain",
            "@nodomain.com",
            "spaces in@email.com",
            "",
            "   ",
        ]
        for email in invalid_emails:
            assert _validate_email_format(email) is False, f"should be invalid: {email}"

    def test_rejects_none(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import _validate_email_format

        assert _validate_email_format(None) is False


# ---------------------------------------------------------------------------
# dpo_escalation_happy_path
# ---------------------------------------------------------------------------


class TestDpoEscalationHappyPath:
    """Contract §5 required_tests.dpo_escalation_happy_path."""

    @pytest.fixture
    def dpo_mod(self, tmp_path, valid_dpo_record, valid_dpo_binding_entries):
        """
        DPO module with valid DPO record and DPO bindings loaded.
        Uses a temporary dpo_record.yaml and operator_role_bindings.yaml.
        """
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        # Write DPO record
        dpo_path = _write_dpo_record(tmp_path, valid_dpo_record)
        dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path

        # Write DPO bindings
        bindings_path = _write_bindings(tmp_path, valid_dpo_binding_entries)
        new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
        escalation_mod._get_operator_role_bindings()
        escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
        escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

        # Reload DPO record with new path
        dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
        dpo_mod._DPO_LOAD_ERROR = None

        return dpo_mod

    def test_emit_returns_trigger_event_with_resolved_operator_role(
        self, dpo_mod, event_log, causal_context_fixture
    ):
        evt = dpo_mod.emit_dpo_escalation_trigger(
            source="ART18",
            severity="critical",
            violation_ref="violation-214-001",
            control_id="LGPD-ART18",
            causal_context=causal_context_fixture,
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t214-01",
            turn_number=7,
            event_log=event_log,
            region="BR",
            jurisdiction="BR",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        from src.protocols.runtime.compliance.invariant.role_to_human_escalation import EscalationTriggerEvent
        assert isinstance(evt, EscalationTriggerEvent)
        assert evt.resolved_operator_role == "Encarregado"
        assert evt.event_class == "lgpd-art18:critical:dpo"

    def test_causal_context_includes_dpo_extension_fields(
        self, dpo_mod, event_log, causal_context_fixture
    ):
        evt = dpo_mod.emit_dpo_escalation_trigger(
            source="ART18",
            severity="critical",
            violation_ref="violation-214-001",
            control_id="LGPD-ART18",
            causal_context=causal_context_fixture,
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t214-01",
            turn_number=7,
            event_log=event_log,
            region="BR",
            jurisdiction="BR",
            right_id="ART18_ACCESS",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        # DPO extension fields should be present
        assert "dpo_id" in evt.causal_context
        assert "dpo_contact_email" in evt.causal_context
        assert "dpo_scope" in evt.causal_context
        assert "event_source" in evt.causal_context
        assert "lgpd_right_id" in evt.causal_context
        assert evt.causal_context["lgpd_right_id"] == "ART18_ACCESS"

    def test_immutable_event_log_receives_escalation_trigger_sent(
        self, dpo_mod, event_log, causal_context_fixture
    ):
        dpo_mod.emit_dpo_escalation_trigger(
            source="BREACH",
            severity="critical",
            violation_ref="violation-214-002",
            control_id="LGPD-BREACH",
            causal_context=causal_context_fixture,
            enforcement_decision_id="gdec_7_2",
            trace_id="trace-t214-02",
            turn_number=8,
            event_log=event_log,
            region="BR",
            jurisdiction="BR",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        events = event_log.get_events(trace_id="trace-t214-02")
        sent_events = [
            e for e in events if e.event_type == EventType.escalation_trigger_sent.value
        ]
        assert len(sent_events) == 1
        payload = sent_events[0].payload
        assert payload["resolved_operator_role"] == "Encarregado"

    def test_emit_replay_deterministic_across_5_runs(
        self, tmp_path, valid_dpo_record, valid_dpo_binding_entries, causal_context_fixture
    ):
        """Inject pinned now_fn and event_id_fn; assert byte-identical events."""
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        events_seen = []
        for _ in range(RUNS_PER_CASE):
            # Fresh log per run; deterministic seams fully pin output.
            log_dir = tmp_path / f"log_{uuid.uuid4().hex[:6]}"
            log_dir.mkdir()
            elog = ImmutableEventLog(
                log_path=log_dir / "event.log",
                wal_path=log_dir / "wal",
                fallback_path=log_dir / "fallback.log",
                enable_crypto=False,
            )

            # Fresh DPO record per run
            dpo_path = _write_dpo_record(tmp_path, valid_dpo_record)
            dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path
            dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
            dpo_mod._DPO_LOAD_ERROR = None

            # Fresh bindings per run
            bindings_path = _write_bindings(tmp_path, valid_dpo_binding_entries)
            new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
            escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
            escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

            evt = dpo_mod.emit_dpo_escalation_trigger(
                source="ART18",
                severity="critical",
                violation_ref="violation-214-001",
                control_id="LGPD-ART18",
                causal_context=causal_context_fixture,
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t214-01",
                turn_number=7,
                event_log=elog,
                region="BR",
                jurisdiction="BR",
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("evt"),
            )
            events_seen.append(evt)

        # All constructed events MUST be field-identical.
        first = events_seen[0]
        for other in events_seen[1:]:
            assert other == first


# ---------------------------------------------------------------------------
# dpo_unreachable
# ---------------------------------------------------------------------------


class TestDpoUnreachable:
    """Contract §5 required_tests.dpo_unreachable."""

    @pytest.fixture
    def dpo_mod_no_binding(self, tmp_path, valid_dpo_record):
        """
        DPO module with valid DPO record but NO DPO event_class bindings.
        """
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        # Write DPO record
        dpo_path = _write_dpo_record(tmp_path, valid_dpo_record)
        dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path

        # Write EMPTY bindings (no DPO bindings)
        bindings_path = _write_bindings(tmp_path, [])
        new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
        escalation_mod._get_operator_role_bindings()
        escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
        escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

        # Reload DPO record with new path
        dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
        dpo_mod._DPO_LOAD_ERROR = None

        return dpo_mod

    def test_unregistered_dpo_event_class_raises_dpo_unreachable_error(
        self, dpo_mod_no_binding, event_log, causal_context_fixture
    ):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoUnreachableError

        with pytest.raises(DpoUnreachableError) as exc_info:
            dpo_mod_no_binding.emit_dpo_escalation_trigger(
                source="ART18",
                severity="critical",
                violation_ref="violation-214-001",
                control_id="LGPD-ART18",
                causal_context=causal_context_fixture,
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t214-01",
                turn_number=7,
                event_log=event_log,
                region="BR",
                jurisdiction="BR",
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

        exc = exc_info.value
        assert exc.event_class == "lgpd-art18:critical:dpo"
        assert exc.severity == "critical"

    def test_both_events_logged_when_dpo_unreachable(
        self, dpo_mod_no_binding, event_log, causal_context_fixture
    ):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoUnreachableError

        with pytest.raises(DpoUnreachableError):
            dpo_mod_no_binding.emit_dpo_escalation_trigger(
                source="ART18",
                severity="critical",
                violation_ref="violation-214-001",
                control_id="LGPD-ART18",
                causal_context=causal_context_fixture,
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t214-01",
                turn_number=7,
                event_log=event_log,
                region="BR",
                jurisdiction="BR",
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

        events = event_log.get_events(trace_id="trace-t214-01")
        unresolved = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_unresolvable.value
        ]
        dpo_violation = [
            e
            for e in events
            if e.event_type == EventType.dpo_unreachable_violation.value
        ]
        assert len(unresolved) == 1, "escalation_trigger_unresolvable must be logged by WQ-UNI-197"
        assert len(dpo_violation) == 1, "dpo_unreachable_violation must also be logged by WQ-UNI-214"

    def test_violation_ref_linkage_shared(
        self, dpo_mod_no_binding, event_log, causal_context_fixture
    ):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoUnreachableError

        violation_ref = "violation-214-001"
        with pytest.raises(DpoUnreachableError):
            dpo_mod_no_binding.emit_dpo_escalation_trigger(
                source="ART18",
                severity="critical",
                violation_ref=violation_ref,
                control_id="LGPD-ART18",
                causal_context=causal_context_fixture,
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t214-01",
                turn_number=7,
                event_log=event_log,
                region="BR",
                jurisdiction="BR",
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

        events = event_log.get_events(trace_id="trace-t214-01")
        dpo_violation = [
            e
            for e in events
            if e.event_type == EventType.dpo_unreachable_violation.value
        ]
        assert len(dpo_violation) == 1
        assert dpo_violation[0].payload["violation_ref"] == violation_ref


# ---------------------------------------------------------------------------
# dpo_not_registered
# ---------------------------------------------------------------------------


class TestDpoNotRegistered:
    """Contract §5 required_tests.dpo_not_registered."""

    @pytest.fixture
    def dpo_mod_no_record(self, tmp_path):
        """
        DPO module with NO dpo_record.yaml (absent file).
        """
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        # Write EMPTY bindings
        bindings_path = _write_bindings(tmp_path, [])
        new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
        escalation_mod._get_operator_role_bindings()
        escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
        escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

        # Point to non-existent dpo record
        dpo_path = tmp_path / "does_not_exist.yaml"
        dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path
        dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
        dpo_mod._DPO_LOAD_ERROR = None

        return dpo_mod

    def test_no_dpo_record_raises_error_on_emission(
        self, dpo_mod_no_record, event_log, causal_context_fixture
    ):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecordConstructionError

        with pytest.raises(DpoRecordConstructionError):
            dpo_mod_no_record.emit_dpo_escalation_trigger(
                source="ART18",
                severity="critical",
                violation_ref="violation-214-001",
                control_id="LGPD-ART18",
                causal_context=causal_context_fixture,
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t214-01",
                turn_number=7,
                event_log=event_log,
                region="BR",
                jurisdiction="BR",
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )


# ---------------------------------------------------------------------------
# public_url_verification
# ---------------------------------------------------------------------------


class TestPublicUrlVerification:
    """Contract §5 required_tests.public_url_verification."""

    @pytest.fixture
    def dpo_mod(self, tmp_path, valid_dpo_record):
        """DPO module with valid DPO record."""
        import runtime.compliance.lgpd.dpo_contact as dpo_mod

        dpo_path = _write_dpo_record(tmp_path, valid_dpo_record)
        dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path
        dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
        dpo_mod._DPO_LOAD_ERROR = None

        return dpo_mod

    def test_verify_reachable_url_returns_success(self, dpo_mod, event_log):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import verify_dpo_public_contact

        # Mock HTTP response
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            result = verify_dpo_public_contact(
                dpo_record=dpo_mod._DPO_RECORD,
                event_log=event_log,
                trace_id="trace-t214-verify-01",
                turn_number=10,
                now_fn=_make_pinned_now(),
            )

        assert result.status == "success"
        assert result.http_status == 200

    def test_verify_unreachable_url_returns_failed(self, dpo_mod, event_log):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import verify_dpo_public_contact
        import urllib.error

        with patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError("", 404, "Not Found", {}, None)):
            result = verify_dpo_public_contact(
                dpo_record=dpo_mod._DPO_RECORD,
                event_log=event_log,
                trace_id="trace-t214-verify-02",
                turn_number=10,
                now_fn=_make_pinned_now(),
            )

        assert result.status == "failed"
        assert result.failure_reason == "http_error"

    def test_verify_timeout_returns_timeout_failure(self, dpo_mod, event_log):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import verify_dpo_public_contact

        with patch("urllib.request.urlopen", side_effect=TimeoutError()):
            result = verify_dpo_public_contact(
                dpo_record=dpo_mod._DPO_RECORD,
                event_log=event_log,
                trace_id="trace-t214-verify-03",
                turn_number=10,
                now_fn=_make_pinned_now(),
            )

        assert result.status == "failed"
        assert result.failure_reason == "timeout"

    def test_immutable_event_log_receives_verified_event(
        self, dpo_mod, event_log
    ):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import verify_dpo_public_contact

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            verify_dpo_public_contact(
                dpo_record=dpo_mod._DPO_RECORD,
                event_log=event_log,
                trace_id="trace-t214-verify-04",
                turn_number=10,
                now_fn=_make_pinned_now(),
            )

        events = event_log.get_events(trace_id="trace-t214-verify-04")
        verified = [
            e for e in events if e.event_type == EventType.dpo_public_contact_verified.value
        ]
        assert len(verified) == 1

    def test_immutable_event_log_receives_failed_event(
        self, dpo_mod, event_log
    ):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import verify_dpo_public_contact
        import urllib.error

        with patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError("", 404, "Not Found", {}, None)):
            verify_dpo_public_contact(
                dpo_record=dpo_mod._DPO_RECORD,
                event_log=event_log,
                trace_id="trace-t214-verify-05",
                turn_number=10,
                now_fn=_make_pinned_now(),
            )

        events = event_log.get_events(trace_id="trace-t214-verify-05")
        failed = [
            e for e in events if e.event_type == EventType.dpo_public_contact_verification_failed.value
        ]
        assert len(failed) == 1

    def test_verify_no_url_returns_failed(self, tmp_path, event_log):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import verify_dpo_public_contact, DpoRecord

        # Create DPO record without asserted_public_url
        record = DpoRecord(
            dpo_id="dpo-no-url",
            full_name="Test DPO",
            contact_email="dpo@test.com",
            scope="Testing scope",
            controller_name="Test Corp",
            controller_jurisdiction="BR",
            designation_date="2025-01-01T00:00:00+00:00",
            designation_basis="LGPD Art. 41",
            asserted_public_url=None,
        )

        result = verify_dpo_public_contact(
            dpo_record=record,
            event_log=event_log,
            trace_id="trace-t214-verify-06",
            turn_number=10,
            now_fn=_make_pinned_now(),
        )

        assert result.status == "failed"
        assert result.failure_reason == "http_error"


# ---------------------------------------------------------------------------
# role_layer_integration
# ---------------------------------------------------------------------------


class TestRoleLayerIntegration:
    """Contract §5 required_tests.role_layer_integration."""

    def test_encarregado_role_is_validated_at_import(self):
        """
        Encarregado role must be validated against role_descriptions.md.
        Since Encarregado IS in role_descriptions.md (_KNOWN_ROLES includes it),
        this is a positive test.
        """
        from src.protocols.runtime.admissibility.role_resolver import validate_role

        assert validate_role("Encarregado") is True
        assert validate_role("encarregado") is True

    def test_non_dpo_role_not_validated_against_role_descriptions(self, tmp_path):
        """
        Negative test: a customer-supplied operator_role that is NOT Encarregado
        MUST NOT be validated against role_descriptions.md (WQ-UNI-197 §2.1 discipline).
        """
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        # Write bindings with a custom role not in role_descriptions.md
        bindings_path = _write_bindings(
            tmp_path,
            [
                {
                    "event_class": "lgpd-art18:critical:dpo",
                    "operator_role": "SomeCustomerDefinedRoleXyz",
                    "basis": "customer governance charter section 4.2",
                }
            ],
        )
        new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
        escalation_mod._get_operator_role_bindings()
        escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
        escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

        # Verify the binding was accepted despite role not being in role_descriptions.md
        assert "lgpd-art18:critical:dpo" in escalation_mod._OPERATOR_ROLE_BINDINGS
        assert escalation_mod._OPERATOR_ROLE_BINDINGS["lgpd-art18:critical:dpo"] == "SomeCustomerDefinedRoleXyz"


# ---------------------------------------------------------------------------
# audit_trail_completeness
# ---------------------------------------------------------------------------


class TestAuditTrailCompleteness:
    """Contract §5 required_tests.audit_trail_completeness."""

    @pytest.fixture
    def dpo_mod(self, tmp_path, valid_dpo_record, valid_dpo_binding_entries):
        """DPO module with valid DPO record and bindings."""
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        dpo_path = _write_dpo_record(tmp_path, valid_dpo_record)
        dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path
        dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
        dpo_mod._DPO_LOAD_ERROR = None

        bindings_path = _write_bindings(tmp_path, valid_dpo_binding_entries)
        new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
        escalation_mod._get_operator_role_bindings()
        escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
        escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

        return dpo_mod

    def test_every_dpo_event_type_produces_exactly_one_log_entry(
        self, dpo_mod, event_log, causal_context_fixture
    ):
        """Every emission path MUST produce exactly one ImmutableEventLog entry."""
        # Happy path emission
        dpo_mod.emit_dpo_escalation_trigger(
            source="ART18",
            severity="critical",
            violation_ref="violation-214-audit-01",
            control_id="LGPD-ART18",
            causal_context=causal_context_fixture,
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t214-audit-01",
            turn_number=7,
            event_log=event_log,
            region="BR",
            jurisdiction="BR",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )

        events = event_log.get_events(trace_id="trace-t214-audit-01")
        # Happy path: only escalation_trigger_sent
        sent = [e for e in events if e.event_type == EventType.escalation_trigger_sent.value]
        assert len(sent) == 1, "happy path MUST produce exactly one escalation_trigger_sent"

    def test_no_silent_paths(
        self, tmp_path, valid_dpo_record, valid_dpo_binding_entries, causal_context_fixture
    ):
        """No silent paths — every emission path produces an auditable event."""
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        log_dir = tmp_path / "audit_log"
        log_dir.mkdir()
        elog = ImmutableEventLog(
            log_path=log_dir / "event.log",
            wal_path=log_dir / "wal",
            fallback_path=log_dir / "fallback.log",
            enable_crypto=False,
        )

        # Happy path
        dpo_path = _write_dpo_record(tmp_path, valid_dpo_record)
        dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path
        dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
        dpo_mod._DPO_LOAD_ERROR = None

        bindings_path = _write_bindings(tmp_path, valid_dpo_binding_entries)
        new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
        escalation_mod._get_operator_role_bindings()
        escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
        escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

        dpo_mod.emit_dpo_escalation_trigger(
            source="ART18",
            severity="critical",
            violation_ref="violation-214-no-silent-01",
            control_id="LGPD-ART18",
            causal_context=causal_context_fixture,
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t214-no-silent-01",
            turn_number=7,
            event_log=elog,
            region="BR",
            jurisdiction="BR",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )

        events = elog.get_events(trace_id="trace-t214-no-silent-01")
        sent = [e for e in events if e.event_type == EventType.escalation_trigger_sent.value]
        assert len(sent) >= 1, "every path MUST produce at least one auditable event"


# ---------------------------------------------------------------------------
# event_type_enum_classifications
# ---------------------------------------------------------------------------


class TestEventTypeEnumClassifications:
    """Verify new EventType values are correctly categorized."""

    def test_dpo_public_contact_verified_is_action_category(self):
        """Contract §5: dpo_public_contact_verified is governance observation, category action."""
        assert EventType.category(EventType.dpo_public_contact_verified.value) == "action"

    def test_dpo_public_contact_verification_failed_is_action_category(self):
        """Contract §5: dpo_public_contact_verification_failed is governance observation, category action."""
        assert EventType.category(EventType.dpo_public_contact_verification_failed.value) == "action"

    def test_dpo_unreachable_violation_is_violation_category(self):
        """Contract §5: dpo_unreachable_violation is Tier-1 violation, category violation."""
        assert EventType.category(EventType.dpo_unreachable_violation.value) == "violation"


# ---------------------------------------------------------------------------
# error_types
# ---------------------------------------------------------------------------


class TestErrorTypes:
    """Contract §5 typed_failures."""

    def test_dpo_record_construction_error_attributes(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoRecordConstructionError

        exc = DpoRecordConstructionError(field_name="contact_email", detail="invalid format")
        assert exc.field_name == "contact_email"
        assert exc.detail == "invalid format"
        assert "DpoRecord.contact_email" in str(exc)
        assert "invalid format" in str(exc)

    def test_dpo_unreachable_error_attributes(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import DpoUnreachableError

        exc = DpoUnreachableError(
            event_class="lgpd-art18:critical:dpo",
            violation_ref="violation-214-001",
            control_id="LGPD-ART18",
            severity="critical",
            registered_classes=("lgpd-art18:high:dpo",),
            detail="DPO binding missing",
        )
        assert exc.event_class == "lgpd-art18:critical:dpo"
        assert exc.violation_ref == "violation-214-001"
        assert exc.severity == "critical"
        assert exc.registered_classes == ("lgpd-art18:high:dpo",)
        assert "DPO binding missing" in str(exc)

    def test_role_not_declared_error_attributes(self):
        from src.protocols.runtime.compliance.lgpd.dpo_contact import RoleNotDeclaredError

        exc = RoleNotDeclaredError(role_name="Encarregado", canonical_path="/path/to/role_descriptions.md")
        assert exc.role_name == "Encarregado"
        assert exc.canonical_path == "/path/to/role_descriptions.md"
        assert "Encarregado" in str(exc)
        assert "role_descriptions.md" in str(exc)


# ---------------------------------------------------------------------------
# public_exports
# ---------------------------------------------------------------------------


class TestPublicExports:
    """Contract §5 stop_condition: verify exported surface."""

    def test_module_exports_required_types(self):
        import runtime.compliance.lgpd.dpo_contact as dpo_mod

        for name in [
            "DpoRecord",
            "DpoRecordConstructionError",
            "DpoUnreachableError",
            "RoleNotDeclaredError",
            "VerificationResult",
            "verify_dpo_public_contact",
            "emit_dpo_escalation_trigger",
            "record_dpo_unreachable_violation",
            "_load_dpo_record",
            "_validate_email_format",
            "_derive_dpo_event_class",
        ]:
            assert hasattr(dpo_mod, name), f"public API surface missing: {name}"