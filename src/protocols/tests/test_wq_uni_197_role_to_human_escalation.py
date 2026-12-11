"""
WQ-UNI-197 — Role-to-Human Escalation Contract test suite
=========================================================

Authority: context/governance/role_to_human_escalation_contract.md §9

Policy:
  - Uses a REAL ImmutableEventLog in a tmpdir (NO mocks of the log itself).
  - Binding loader is pointed at tmpdir yaml files (only acceptable mock
    surface per §9 test_acceptance_shape).
  - Replay-determinism: every emit_escalation_trigger test injects
    now_fn / event_id_fn and asserts byte-identical events across N>=5 runs.

Required test classes (per contract §9 required_tests):
  - schema_construction
  - severity_mapping
  - binding_registry
  - emission_happy_path
  - emission_unresolvable
  - audit_trail
  - boundary_preservation
"""

from __future__ import annotations

import importlib
import itertools
import uuid
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any, Dict

import pytest
import yaml

from src.protocols.runtime.state import immutable_event_log as _iel_module
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Baseline-repair shim — identical pattern to tests/test_wq_uni_193 lines 117-119.
# ---------------------------------------------------------------------------
# runtime/state/immutable_event_log.py references get_breach_handler in
# ImmutableEventLog.__init__ (line ~274) but only imports it locally inside
# a separate method. This is a pre-existing baseline bug tracked by
# WQ-UNI-240 — not introduced by WQ-UNI-197. Packet constraints forbid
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


def _load_module_with_bindings(bindings_path: Path):
    """
    Reload the escalation module with the provided binding file path so the
    module-level registry reflects the test's chosen fixture per WQ-UNI-297.

    Uses the lazy-loaded getter to initialize _OPERATOR_ROLE_BINDINGS to a
    real dict before mutating in-place, then replaces its content with the
    test-scoped fixture so the resolver sees the new registry.
    """
    import runtime.compliance.invariant.role_to_human_escalation as mod

    # Initialize the lazy cache with the test fixture, then mutate in-place
    new_registry = mod.load_operator_role_bindings(bindings_path)
    # Prime the lazy getter so _OPERATOR_ROLE_BINDINGS is a real dict (not None)
    mod._get_operator_role_bindings()
    mod._OPERATOR_ROLE_BINDINGS.clear()
    mod._OPERATOR_ROLE_BINDINGS.update(new_registry)
    return mod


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
def valid_bindings_entries() -> list[dict]:
    return [
        {
            "event_class": "UCL-020:critical",
            "operator_role": "DataGovernanceLead",
            "basis": "customer governance charter section 4.2",
        },
        {
            "event_class": "CUSTOM:event:class:override",
            "operator_role": "DataGovernanceLead",
            "basis": "customer governance charter section 4.2",
        },
        {
            "event_class": "UCL-013:high",
            "operator_role": "AuthorityReviewBoard",
            "basis": "customer governance charter section 5.1",
        },
        {
            "event_class": "UCL-011:critical",
            "operator_role": "IncidentResponseLead",
            "basis": "customer SLA framework section 2.3",
        },
    ]


@pytest.fixture
def loaded_mod(tmp_path: Path, valid_bindings_entries: list[dict]):
    """Escalation module with a valid binding registry loaded."""
    path = _write_bindings(tmp_path, valid_bindings_entries)
    return _load_module_with_bindings(path)


@pytest.fixture
def causal_context_fixture() -> Dict[str, Any]:
    return {
        "trace_id": "trace-t197-01",
        "turn_number": 7,
        "actor_id": "agent-42",
        "submitter": None,
        "violation_payload": {"hash_id": "abc123"},
        "enforcement_state": "blocked_hard",
        "resolution_type": "structural",
        "unblocking_conditions": [],
        "preceding_events": [],
    }


def _valid_emit_kwargs(mod, causal_context, event_log, **overrides):
    base = dict(
        violation_ref="violation-001",
        control_id="UCL-020",
        severity="critical",
        consequence_owner="Engineering",
        accountable_role="Architect",
        causal_context=causal_context,
        enforcement_decision_id="gdec_7_1",
        trace_id="trace-t197-01",
        turn_number=7,
        event_log=event_log,
        region="US",
        jurisdiction="US",
    )
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# schema_construction
# ---------------------------------------------------------------------------


class TestSchemaConstruction:
    """Contract §9 required_tests.schema_construction."""

    def test_construction_with_complete_field_set_succeeds(self, loaded_mod, causal_context_fixture):
        evt = loaded_mod.EscalationTriggerEvent(
            event_id="evt-001",
            emitted_at=PINNED_TIMESTAMP,
            event_class="UCL-020:critical",
            violation_ref="violation-001",
            control_id="UCL-020",
            severity="critical",
            consequence_owner="Engineering",
            accountable_role="Architect",
            causal_context=causal_context_fixture,
            resolved_operator_role="DataGovernanceLead",
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t197-01",
            turn_number=7,
        )
        assert evt.event_class == "UCL-020:critical"
        assert evt.resolved_operator_role == "DataGovernanceLead"

    def test_construction_is_frozen(self, loaded_mod, causal_context_fixture):
        evt = loaded_mod.EscalationTriggerEvent(
            event_id="evt-001",
            emitted_at=PINNED_TIMESTAMP,
            event_class="UCL-020:critical",
            violation_ref="violation-001",
            control_id="UCL-020",
            severity="critical",
            consequence_owner="Engineering",
            accountable_role="Architect",
            causal_context=causal_context_fixture,
            resolved_operator_role="DataGovernanceLead",
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t197-01",
            turn_number=7,
        )
        with pytest.raises(FrozenInstanceError):
            evt.severity = "low"  # type: ignore[misc]

    @pytest.mark.parametrize(
        "bad_field",
        [
            "event_id",
            "emitted_at",
            "event_class",
            "violation_ref",
            "control_id",
            "severity",
            "consequence_owner",
            "accountable_role",
            "resolved_operator_role",
            "enforcement_decision_id",
            "trace_id",
        ],
    )
    def test_construction_rejects_empty_required_field(
        self, loaded_mod, causal_context_fixture, bad_field
    ):
        fields: Dict[str, Any] = dict(
            event_id="evt-001",
            emitted_at=PINNED_TIMESTAMP,
            event_class="UCL-020:critical",
            violation_ref="violation-001",
            control_id="UCL-020",
            severity="critical",
            consequence_owner="Engineering",
            accountable_role="Architect",
            causal_context=causal_context_fixture,
            resolved_operator_role="DataGovernanceLead",
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t197-01",
            turn_number=7,
        )
        fields[bad_field] = "   "  # whitespace-only triggers construction failure
        with pytest.raises(ValueError):
            loaded_mod.EscalationTriggerEvent(**fields)

    def test_construction_rejects_negative_turn_number(self, loaded_mod, causal_context_fixture):
        with pytest.raises(ValueError):
            loaded_mod.EscalationTriggerEvent(
                event_id="evt-001",
                emitted_at=PINNED_TIMESTAMP,
                event_class="UCL-020:critical",
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="critical",
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context=causal_context_fixture,
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t197-01",
                turn_number=-1,
            )

    def test_construction_rejects_non_int_turn_number(self, loaded_mod, causal_context_fixture):
        with pytest.raises(ValueError):
            loaded_mod.EscalationTriggerEvent(
                event_id="evt-001",
                emitted_at=PINNED_TIMESTAMP,
                event_class="UCL-020:critical",
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="critical",
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context=causal_context_fixture,
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t197-01",
                turn_number="7",  # type: ignore[arg-type]
            )

    def test_construction_rejects_bool_turn_number(self, loaded_mod, causal_context_fixture):
        # bools subclass int in Python — explicitly excluded.
        with pytest.raises(ValueError):
            loaded_mod.EscalationTriggerEvent(
                event_id="evt-001",
                emitted_at=PINNED_TIMESTAMP,
                event_class="UCL-020:critical",
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="critical",
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context=causal_context_fixture,
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t197-01",
                turn_number=True,  # type: ignore[arg-type]
            )

    def test_construction_rejects_invalid_severity(self, loaded_mod, causal_context_fixture):
        with pytest.raises(ValueError):
            loaded_mod.EscalationTriggerEvent(
                event_id="evt-001",
                emitted_at=PINNED_TIMESTAMP,
                event_class="UCL-020:catastrophic",
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="catastrophic",  # not in closed vocabulary
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context=causal_context_fixture,
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t197-01",
                turn_number=7,
            )

    def test_construction_rejects_non_dict_causal_context(self, loaded_mod):
        with pytest.raises(ValueError):
            loaded_mod.EscalationTriggerEvent(
                event_id="evt-001",
                emitted_at=PINNED_TIMESTAMP,
                event_class="UCL-020:critical",
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="critical",
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context="not-a-dict",  # type: ignore[arg-type]
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t197-01",
                turn_number=7,
            )

    def test_construction_rejects_mismatched_event_class(self, loaded_mod, causal_context_fixture):
        """event_class must equal derive_event_class(control_id, severity) (§1.3)."""
        with pytest.raises(ValueError):
            loaded_mod.EscalationTriggerEvent(
                event_id="evt-001",
                emitted_at=PINNED_TIMESTAMP,
                event_class="UCL-099:high",  # mismatched against UCL-020:critical
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="critical",
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context=causal_context_fixture,
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id="trace-t197-01",
                turn_number=7,
            )

    def test_event_class_matches_derive_event_class(self, loaded_mod):
        assert loaded_mod.derive_event_class("UCL-020", "critical") == "UCL-020:critical"
        assert loaded_mod.derive_event_class("UCL-013", "high") == "UCL-013:high"
        assert loaded_mod.derive_event_class("UCL-011", "medium") == "UCL-011:medium"

    def test_derive_event_class_rejects_bad_inputs(self, loaded_mod):
        with pytest.raises(ValueError):
            loaded_mod.derive_event_class("", "critical")
        with pytest.raises(ValueError):
            loaded_mod.derive_event_class("UCL-020", "")
        with pytest.raises(ValueError):
            loaded_mod.derive_event_class("UCL-020", "catastrophic")


# ---------------------------------------------------------------------------
# severity_mapping
# ---------------------------------------------------------------------------


class TestSeverityMapping:
    """Contract §9 required_tests.severity_mapping."""

    def test_t1_blocked_hard_critical(self, loaded_mod):
        assert loaded_mod.map_severity("T1", "BLOCKED_HARD") == "critical"
        assert loaded_mod.map_severity("t1", "blocked_hard") == "critical"

    def test_t2_blocked_with_path_high(self, loaded_mod):
        assert loaded_mod.map_severity("T2", "BLOCKED_WITH_PATH") == "high"

    def test_t2_blocked_exception_high(self, loaded_mod):
        assert loaded_mod.map_severity("T2", "BLOCKED_EXCEPTION") == "high"

    def test_t3_blocked_with_path_medium(self, loaded_mod):
        assert loaded_mod.map_severity("T3", "BLOCKED_WITH_PATH") == "medium"

    def test_mapping_is_deterministic_across_repeats(self, loaded_mod):
        # Per contract §9: 5 repeated evaluations must return identical result.
        cases = [
            ("T1", "BLOCKED_HARD", "critical"),
            ("T2", "BLOCKED_WITH_PATH", "high"),
            ("T2", "BLOCKED_EXCEPTION", "high"),
            ("T3", "BLOCKED_WITH_PATH", "medium"),
        ]
        for tier, state, expected in cases:
            results = {loaded_mod.map_severity(tier, state) for _ in range(RUNS_PER_CASE)}
            assert results == {expected}

    def test_unmapped_combination_raises(self, loaded_mod):
        with pytest.raises(ValueError):
            loaded_mod.map_severity("T1", "BLOCKED_WITH_PATH")  # not defined
        with pytest.raises(ValueError):
            loaded_mod.map_severity("T3", "BLOCKED_HARD")
        with pytest.raises(ValueError):
            loaded_mod.map_severity("T4", "BLOCKED_HARD")

    def test_bad_input_types_raise(self, loaded_mod):
        with pytest.raises(ValueError):
            loaded_mod.map_severity("", "BLOCKED_HARD")
        with pytest.raises(ValueError):
            loaded_mod.map_severity("T1", "")


# ---------------------------------------------------------------------------
# binding_registry
# ---------------------------------------------------------------------------


class TestBindingRegistry:
    """Contract §9 required_tests.binding_registry."""

    def test_valid_yaml_loads(self, tmp_path, valid_bindings_entries):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        path = _write_bindings(tmp_path, valid_bindings_entries)
        registry = mod.load_operator_role_bindings(path)
        assert registry["UCL-020:critical"] == "DataGovernanceLead"
        assert registry["UCL-013:high"] == "AuthorityReviewBoard"
        assert registry["UCL-011:critical"] == "IncidentResponseLead"

    def test_missing_yaml_file_fail_closed(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        missing = tmp_path / "does-not-exist.yaml"
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(missing)

    def test_empty_yaml_loads_empty_registry(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        path = _write_bindings(tmp_path, empty_file=True)
        registry = mod.load_operator_role_bindings(path)
        assert registry == {}

    def test_empty_bindings_list_then_emission_raises_unresolvable(
        self, tmp_path, event_log, causal_context_fixture
    ):
        mod = _load_module_with_bindings(_write_bindings(tmp_path, []))
        with pytest.raises(mod.UnresolvableOperatorRoleError):
            mod.emit_escalation_trigger(
                **_valid_emit_kwargs(mod, causal_context_fixture, event_log),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

    def test_speculative_basis_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        path = _write_bindings(
            tmp_path,
            [
                {
                    "event_class": "UCL-020:critical",
                    "operator_role": "DataGovernanceLead",
                    "basis": "assumed to be the right owner",
                }
            ],
        )
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(path)

    def test_empty_operator_role_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        path = _write_bindings(
            tmp_path,
            [
                {
                    "event_class": "UCL-020:critical",
                    "operator_role": "   ",
                    "basis": "customer governance charter section 4.2",
                }
            ],
        )
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(path)

    def test_missing_top_level_key_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "malformed.yaml"
        target.write_text("other_key: []\n", encoding="utf-8")
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(target)

    def test_malformed_yaml_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "bad.yaml"
        target.write_text(":\n- oops\n  badly:indented:entry\n", encoding="utf-8")
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(target)

    def test_non_mapping_top_level_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "list.yaml"
        target.write_text("- just_a_list\n", encoding="utf-8")
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(target)

    def test_non_list_bindings_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "bad.yaml"
        target.write_text("operator_role_bindings: {}\n", encoding="utf-8")
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(target)

    def test_non_mapping_entry_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "bad.yaml"
        target.write_text(
            "operator_role_bindings:\n  - just-a-string\n", encoding="utf-8"
        )
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(target)

    # WQ-UNI-242: 4 targeted tests to close 97%→100% coverage gap
    def test_validate_binding_entry_non_mapping_raises(self):
        """Line 356: _validate_binding_entry raises when entry is not a Mapping."""
        from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
            _validate_binding_entry,
            BindingRegistryError,
        )

        with pytest.raises(BindingRegistryError, match="must be a mapping"):
            _validate_binding_entry("not-a-dict", index=0)

    def test_load_bindings_unsupported_schema_version_raises(self, tmp_path):
        """Line 445: unsupported schema_version raises BindingRegistryError."""
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "bad.yaml"
        target.write_text(
            'schema_version: "99.0"\noperator_role_bindings: []\n', encoding="utf-8"
        )
        with pytest.raises(mod.BindingRegistryError, match="unsupported"):
            mod.load_operator_role_bindings(target)

    def test_load_bindings_missing_key_raises(self, tmp_path):
        """Line 453: missing operator_role_bindings key raises BindingRegistryError."""
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "bad.yaml"
        target.write_text('schema_version: "1.0"\nother_key: []\n', encoding="utf-8")
        with pytest.raises(mod.BindingRegistryError, match="missing required key"):
            mod.load_operator_role_bindings(target)

    def test_load_bindings_not_a_list_raises(self, tmp_path):
        """Line 459: operator_role_bindings is not a list raises BindingRegistryError."""
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "bad.yaml"
        target.write_text(
            'schema_version: "1.0"\noperator_role_bindings: {}\n', encoding="utf-8"
        )
        with pytest.raises(mod.BindingRegistryError, match="must be a list"):
            mod.load_operator_role_bindings(target)

    def test_duplicate_event_class_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        path = _write_bindings(
            tmp_path,
            [
                {
                    "event_class": "UCL-020:critical",
                    "operator_role": "RoleA",
                    "basis": "customer governance charter section 4.2",
                },
                {
                    "event_class": "UCL-020:critical",
                    "operator_role": "RoleB",
                    "basis": "customer governance charter section 4.3",
                },
            ],
        )
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(path)

    def test_empty_event_class_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        path = _write_bindings(
            tmp_path,
            [
                {
                    "event_class": "   ",
                    "operator_role": "RoleA",
                    "basis": "customer governance charter section 4.2",
                }
            ],
        )
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(path)

    def test_missing_basis_rejected(self, tmp_path):
        import runtime.compliance.invariant.role_to_human_escalation as mod

        path = _write_bindings(
            tmp_path,
            [{"event_class": "UCL-020:critical", "operator_role": "RoleA"}],
        )
        with pytest.raises(mod.BindingRegistryError):
            mod.load_operator_role_bindings(path)


# ---------------------------------------------------------------------------
# emission_happy_path
# ---------------------------------------------------------------------------


class TestEmissionHappyPath:
    """Contract §9 required_tests.emission_happy_path."""

    def test_emit_returns_trigger_event_with_resolved_operator_role(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        evt = loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(loaded_mod, causal_context_fixture, event_log),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert isinstance(evt, loaded_mod.EscalationTriggerEvent)
        assert evt.resolved_operator_role == "DataGovernanceLead"
        assert evt.event_class == "UCL-020:critical"
        assert evt.emitted_at == PINNED_TIMESTAMP

    def test_emit_writes_send_event_to_log(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        evt = loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(loaded_mod, causal_context_fixture, event_log),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        events = event_log.get_events(trace_id="trace-t197-01")
        sent_events = [
            e for e in events if e.event_type == EventType.escalation_trigger_sent.value
        ]
        assert len(sent_events) == 1
        payload = sent_events[0].payload
        assert payload["event_id"] == evt.event_id
        assert payload["send_timestamp"] == evt.emitted_at
        assert payload["violation_ref"] == "violation-001"
        assert payload["event_class"] == "UCL-020:critical"
        assert payload["resolved_operator_role"] == "DataGovernanceLead"

    def test_emit_replay_deterministic_across_5_runs(
        self, tmp_path, valid_bindings_entries, causal_context_fixture
    ):
        """Inject pinned now_fn and event_id_fn; assert byte-identical events."""
        mod = _load_module_with_bindings(_write_bindings(tmp_path, valid_bindings_entries))

        events_seen: list[mod.EscalationTriggerEvent] = []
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
            evt = mod.emit_escalation_trigger(
                **_valid_emit_kwargs(mod, causal_context_fixture, elog),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("evt"),
            )
            events_seen.append(evt)

        # All constructed events MUST be field-identical.
        first = events_seen[0]
        for other in events_seen[1:]:
            assert other == first

    def test_emit_propagates_consequence_owner_and_accountable_role(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        evt = loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(loaded_mod, causal_context_fixture, event_log),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert evt.consequence_owner == "Engineering"
        assert evt.accountable_role == "Architect"

    def test_emit_produces_frozen_event(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        evt = loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(loaded_mod, causal_context_fixture, event_log),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        with pytest.raises(FrozenInstanceError):
            evt.severity = "low"  # type: ignore[misc]

    def test_emit_with_explicit_event_class_override_uses_override(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        """When caller provides event_class override, derived value is bypassed."""
        override_class = "CUSTOM:event:class:override"
        evt = loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(
                loaded_mod, causal_context_fixture, event_log,
                control_id="UCL-020",
                severity="critical",
                event_class=override_class,
            ),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert evt.event_class == override_class

    def test_emit_with_skip_derive_sets_skip_derive_true(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        """When caller provides event_class override, skip_derive_check=True is set."""
        override_class = "CUSTOM:event:class:override"
        evt = loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(
                loaded_mod, causal_context_fixture, event_log,
                control_id="UCL-020",
                severity="critical",
            ),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
            event_class=override_class,
        )
        assert evt.skip_derive_check is True


# ---------------------------------------------------------------------------
# emission_unresolvable
# ---------------------------------------------------------------------------


class TestEmissionUnresolvable:
    """Contract §9 required_tests.emission_unresolvable."""

    def test_unregistered_event_class_raises(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        with pytest.raises(loaded_mod.UnresolvableOperatorRoleError) as exc_info:
            loaded_mod.emit_escalation_trigger(
                **_valid_emit_kwargs(
                    loaded_mod,
                    causal_context_fixture,
                    event_log,
                    control_id="UCL-999",  # no binding for this
                    severity="critical",
                ),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

        exc = exc_info.value
        assert exc.failure_type == loaded_mod.UNRESOLVABLE_OPERATOR_ROLE
        assert exc.event_class == "UCL-999:critical"
        assert exc.control_id == "UCL-999"
        assert exc.severity == "critical"
        assert exc.violation_ref == "violation-001"
        assert isinstance(exc.registered_classes, tuple)
        assert "UCL-020:critical" in exc.registered_classes
        assert "UCL-999:critical" not in exc.registered_classes
        assert exc.detail
        assert "UCL-999:critical" in exc.detail

    def test_failure_is_logged_to_event_log(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        with pytest.raises(loaded_mod.UnresolvableOperatorRoleError):
            loaded_mod.emit_escalation_trigger(
                **_valid_emit_kwargs(
                    loaded_mod,
                    causal_context_fixture,
                    event_log,
                    control_id="UCL-999",
                    severity="critical",
                ),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

        events = event_log.get_events(trace_id="trace-t197-01")
        unresolved = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_unresolvable.value
        ]
        assert len(unresolved) == 1
        payload = unresolved[0].payload
        assert payload["failure_type"] == loaded_mod.UNRESOLVABLE_OPERATOR_ROLE
        assert payload["event_class"] == "UCL-999:critical"
        assert payload["control_id"] == "UCL-999"
        assert payload["severity"] == "critical"
        assert payload["violation_ref"] == "violation-001"
        assert "UCL-020:critical" in payload["registered_classes"]
        assert payload["timestamp"] == PINNED_TIMESTAMP

    def test_no_send_event_emitted_on_failure(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        """Failed emission MUST NOT produce escalation_trigger_sent."""
        with pytest.raises(loaded_mod.UnresolvableOperatorRoleError):
            loaded_mod.emit_escalation_trigger(
                **_valid_emit_kwargs(
                    loaded_mod,
                    causal_context_fixture,
                    event_log,
                    control_id="UCL-999",
                    severity="critical",
                ),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )
        events = event_log.get_events(trace_id="trace-t197-01")
        sent = [
            e for e in events if e.event_type == EventType.escalation_trigger_sent.value
        ]
        assert sent == []

    def test_registered_classes_is_deterministic_tuple(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        """registered_classes MUST be a tuple with deterministic ordering."""
        runs: list[tuple[str, ...]] = []
        for _ in range(RUNS_PER_CASE):
            try:
                loaded_mod.emit_escalation_trigger(
                    **_valid_emit_kwargs(
                        loaded_mod,
                        causal_context_fixture,
                        event_log,
                        control_id="UCL-999",
                        severity="critical",
                    ),
                    now_fn=_make_pinned_now(),
                    event_id_fn=_make_counter(),
                )
            except loaded_mod.UnresolvableOperatorRoleError as exc:
                runs.append(exc.registered_classes)
        assert len({r for r in runs}) == 1


# ---------------------------------------------------------------------------
# audit_trail
# ---------------------------------------------------------------------------


class TestAuditTrail:
    """Contract §9 required_tests.audit_trail."""

    def test_successful_emission_produces_exactly_one_sent_event(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(loaded_mod, causal_context_fixture, event_log),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        events = event_log.get_events(trace_id="trace-t197-01")
        sent = [
            e for e in events if e.event_type == EventType.escalation_trigger_sent.value
        ]
        unresolved = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_unresolvable.value
        ]
        assert len(sent) == 1
        assert len(unresolved) == 0

    def test_unresolvable_emission_produces_exactly_one_failure_event(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        with pytest.raises(loaded_mod.UnresolvableOperatorRoleError):
            loaded_mod.emit_escalation_trigger(
                **_valid_emit_kwargs(
                    loaded_mod,
                    causal_context_fixture,
                    event_log,
                    control_id="UCL-999",
                    severity="critical",
                ),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )
        events = event_log.get_events(trace_id="trace-t197-01")
        sent = [
            e for e in events if e.event_type == EventType.escalation_trigger_sent.value
        ]
        unresolved = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_unresolvable.value
        ]
        assert len(sent) == 0
        assert len(unresolved) == 1

    def test_no_silent_path_every_attempt_produces_exactly_one_event(
        self, tmp_path, valid_bindings_entries, causal_context_fixture
    ):
        """Every attempt MUST produce exactly one log entry — success or failure."""
        mod = _load_module_with_bindings(_write_bindings(tmp_path, valid_bindings_entries))

        log_dir = tmp_path / "mix_log"
        log_dir.mkdir()
        elog = ImmutableEventLog(
            log_path=log_dir / "event.log",
            wal_path=log_dir / "wal",
            fallback_path=log_dir / "fallback.log",
            enable_crypto=False,
        )

        # 2 successes
        mod.emit_escalation_trigger(
            **_valid_emit_kwargs(mod, causal_context_fixture, elog),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("ok1"),
        )
        mod.emit_escalation_trigger(
            **_valid_emit_kwargs(mod, causal_context_fixture, elog),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("ok2"),
        )

        # 1 failure
        with pytest.raises(mod.UnresolvableOperatorRoleError):
            mod.emit_escalation_trigger(
                **_valid_emit_kwargs(
                    mod,
                    causal_context_fixture,
                    elog,
                    control_id="UCL-999",
                    severity="critical",
                ),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("bad"),
            )

        events = elog.get_events(trace_id="trace-t197-01")
        sent = [e for e in events if e.event_type == EventType.escalation_trigger_sent.value]
        unresolved = [
            e for e in events if e.event_type == EventType.escalation_trigger_unresolvable.value
        ]
        assert len(sent) == 2
        assert len(unresolved) == 1


# ---------------------------------------------------------------------------
# boundary_preservation
# ---------------------------------------------------------------------------


class TestBoundaryPreservation:
    """Contract §9 required_tests.boundary_preservation."""

    def test_operator_role_not_validated_against_role_descriptions(self, tmp_path, event_log, causal_context_fixture):
        """
        Negative test: a customer-supplied operator_role that is NOT present in
        role_descriptions.md MUST be accepted (contract §2.1). This proves no
        parallel validator has been introduced for customer-side role strings.
        """
        # "DataGovernanceLead" is intentionally not in role_descriptions.md.
        mod = _load_module_with_bindings(
            _write_bindings(
                tmp_path,
                [
                    {
                        "event_class": "UCL-020:critical",
                        "operator_role": "SomeCustomerDefinedRoleXyz",
                        "basis": "customer governance charter section 4.2",
                    }
                ],
            )
        )
        evt = mod.emit_escalation_trigger(
            **_valid_emit_kwargs(mod, causal_context_fixture, event_log),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert evt.resolved_operator_role == "SomeCustomerDefinedRoleXyz"

    def test_consequence_owner_validated_via_role_resolver_positive(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        """Valid OBEXGATE-side roles resolve without error (§8)."""
        evt = loaded_mod.emit_escalation_trigger(
            **_valid_emit_kwargs(
                loaded_mod,
                causal_context_fixture,
                event_log,
                consequence_owner="Engineering",
                accountable_role="Architect",
            ),
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert evt.consequence_owner == "Engineering"
        assert evt.accountable_role == "Architect"

    def test_consequence_owner_validated_via_role_resolver_negative(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        """Unknown consequence_owner is rejected by the shared resolver."""
        with pytest.raises(ValueError):
            loaded_mod.emit_escalation_trigger(
                **_valid_emit_kwargs(
                    loaded_mod,
                    causal_context_fixture,
                    event_log,
                    consequence_owner="NotARealRole",
                ),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

    def test_accountable_role_validated_via_role_resolver_negative(
        self, loaded_mod, event_log, causal_context_fixture
    ):
        """Unknown accountable_role is rejected by the shared resolver."""
        with pytest.raises(ValueError):
            loaded_mod.emit_escalation_trigger(
                **_valid_emit_kwargs(
                    loaded_mod,
                    causal_context_fixture,
                    event_log,
                    accountable_role="NotARealRole",
                ),
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter(),
            )

    def test_event_type_enum_additions_categorized_as_action(self):
        """Contract §9: three new event_types MUST categorize as 'action'."""
        assert EventType.category(EventType.escalation_trigger_sent.value) == "action"
        assert EventType.category(EventType.escalation_trigger_unresolvable.value) == "action"
        assert EventType.category(EventType.escalation_trigger_acknowledged.value) == "action"

    def test_public_exports_present(self):
        """Contract §9 stop_condition: verify exported surface."""
        import runtime.compliance.invariant.role_to_human_escalation as mod

        for name in [
            "UNRESOLVABLE_OPERATOR_ROLE",
            "UnresolvableOperatorRoleError",
            "BindingRegistryError",
            "EscalationTriggerEvent",
            "derive_event_class",
            "map_severity",
            "load_operator_role_bindings",
            "resolve_operator_role",
            "emit_escalation_trigger",
        ]:
            assert hasattr(mod, name), f"public API surface missing: {name}"
        assert mod.UNRESOLVABLE_OPERATOR_ROLE == "UNRESOLVABLE_OPERATOR_ROLE"


# ---------------------------------------------------------------------------
# default-helper coverage (WQ-UNI-242)
# ---------------------------------------------------------------------------


class TestDefaultHelpers:
    """
    Direct-call tests for default-helper bodies that are unreachable from the
    emit_escalation_trigger path due to the §9 determinism mandate (now_fn /
    event_id_fn are pinned in all emit tests).

    Covers: role_to_human_escalation.py lines 101, 499, 504
    """

    def test_is_speculative_empty_string_returns_true(self, loaded_mod):
        """Line 101: _is_speculative early-return on empty string."""
        import runtime.compliance.invariant.role_to_human_escalation as mod

        result = mod._is_speculative("")
        assert result is True

    def test_default_now_returns_iso8601_utc(self):
        """Line 499: _default_now body returns UTC ISO-8601 string."""
        import runtime.compliance.invariant.role_to_human_escalation as mod
        from datetime import datetime, timezone

        result = mod._default_now()
        # Must be parseable by fromisoformat
        parsed = datetime.fromisoformat(result)
        assert parsed.tzinfo is not None
        # Must be UTC (+00:00 or Z)
        assert result.endswith("+00:00") or result.endswith("Z")

    def test_default_event_id_returns_valid_uuid4(self):
        """Line 504: _default_event_id body returns a valid UUID4 string."""
        import runtime.compliance.invariant.role_to_human_escalation as mod
        import uuid

        result = mod._default_event_id()
        # Must be a valid UUID4 string
        parsed = uuid.UUID(result, version=4)
        assert str(parsed) == result
        assert parsed.version == 4


# ---------------------------------------------------------------------------
# Lazy-load behavior (WQ-UNI-297)
# ---------------------------------------------------------------------------


class TestLazyLoadBehavior:
    """
    Tests for WQ-UNI-297: module imports succeed without YAML present;
    fail-closed at use-time per Invariant 3.
    """

    def test_module_imports_without_binding_file(self, tmp_path, monkeypatch):
        """
        Module imports succeed when runtime_state/customer_bindings/ does not exist.
        WQ-UNI-297: the import-time fail-closed bug is fixed.
        """
        import runtime.compliance.invariant.role_to_human_escalation as mod

        # Point the default path to a non-existent location
        monkeypatch.setattr(
            mod,
            "_DEFAULT_BINDINGS_PATH",
            tmp_path / "nonexistent" / "customer_bindings" / "operator_role_bindings.yaml",
        )
        # Reset lazy cache and sentinel so next call re-evaluates
        mod._get_operator_role_bindings.cache_clear()
        mod._OPERATOR_ROLE_BINDINGS = None

        # The lazy getter, when called, raises BindingRegistryError (fail-closed at use-time)
        with pytest.raises(mod.BindingRegistryError):
            mod._get_operator_role_bindings()

    def test_resolve_operator_role_fails_closed_without_yaml(self, tmp_path, monkeypatch):
        """
        resolve_operator_role raises UnresolvableOperatorRoleError when the registry
        is empty (YAML exists but has no matching binding). WQ-UNI-297: Invariant 3
        is preserved at the correct boundary (use-time, not import-time).
        """
        import runtime.compliance.invariant.role_to_human_escalation as mod

        # Write an empty-but-valid YAML so load succeeds with an empty registry
        target = tmp_path / "operator_role_bindings.yaml"
        target.write_text(
            'schema_version: "1.0"\noperator_role_bindings: []\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(mod, "_DEFAULT_BINDINGS_PATH", target)
        mod._get_operator_role_bindings.cache_clear()
        mod._OPERATOR_ROLE_BINDINGS = None

        # The registry is empty → UnresolvableOperatorRoleError at use-time (correct boundary)
        with pytest.raises(mod.UnresolvableOperatorRoleError):
            mod.resolve_operator_role(
                event_class="some:nonexistent",
                violation_ref="v-1",
                control_id="ctrl",
                severity="high",
            )

    def test_resolve_operator_role_resolves_with_yaml(self, tmp_path, monkeypatch):
        """
        resolve_operator_role returns correct binding when YAML is present.
        WQ-UNI-297: governance decisions still respect bindings when file is present.
        """
        import runtime.compliance.invariant.role_to_human_escalation as mod

        target = tmp_path / "operator_role_bindings.yaml"
        target.write_text(
            'schema_version: "1.0"\n'
            "operator_role_bindings:\n"
            "  - event_class: 'test:high'\n"
            "    operator_role: 'TestOperator'\n"
            "    basis: 'Test basis'\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(mod, "_DEFAULT_BINDINGS_PATH", target)
        mod._get_operator_role_bindings.cache_clear()
        mod._OPERATOR_ROLE_BINDINGS = None
        result = mod.resolve_operator_role(
            event_class="test:high",
            violation_ref="v-1",
            control_id="ctrl",
            severity="high",
        )
        assert result == "TestOperator"

    def test_registered_event_classes_fails_closed_without_yaml(self, tmp_path, monkeypatch):
        """
        _registered_event_classes raises BindingRegistryError when YAML is absent.
        WQ-UNI-297: lazy getter propagates fail-closed to all callers.
        """
        import runtime.compliance.invariant.role_to_human_escalation as mod

        monkeypatch.setattr(
            mod,
            "_DEFAULT_BINDINGS_PATH",
            tmp_path / "nonexistent" / "operator_role_bindings.yaml",
        )
        mod._get_operator_role_bindings.cache_clear()
        mod._OPERATOR_ROLE_BINDINGS = None

        with pytest.raises(mod.BindingRegistryError):
            mod._registered_event_classes()

