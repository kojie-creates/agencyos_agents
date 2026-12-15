"""
WQ-UNI-201 — Alert Delivery Transport Contract test suite
==========================================================

Authority: context/governance/alert_delivery_transport_contract.md §9
Handoff packet test_acceptance_shape (WQ-UNI-201-ENG).

Policy:
  - Uses a REAL ImmutableEventLog in a tmpdir (NO mocks of the log itself).
  - Uses the REAL runtime/admissibility/role_resolver.validate_role for
    mutation_actor validation (no mocks).
  - Uses the REAL runtime.compliance.invariant.role_to_human_escalation.
    emit_escalation_trigger for the secondary-escalation path (tmpdir-
    scoped operator_role_bindings.yaml; no mocks of the function itself).
  - Adapter implementations ARE stubbed at the Protocol boundary (contract
    §9 required_tests.policy): FakeConformantAdapter, FakeTimingOutAdapter,
    FakeSendErrorAdapter, FakeConfirmErrorAdapter.

Required test categories (per handoff packet):
  - protocol_conformance
  - dataclass_construction
  - registry_loader
  - dispatch_happy_path
  - dispatch_retry_then_succeed
  - dispatch_total_failure
  - transport_enable_disable_audit
  - credential_shim
  - boundary_preservation
  - replay_determinism
"""

from __future__ import annotations

import itertools
import uuid
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
import yaml

from src.protocols.runtime.state import immutable_event_log as _iel_module
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Baseline-repair shim — same pattern as tests/test_wq_uni_197.
# ---------------------------------------------------------------------------
if not hasattr(_iel_module, "get_breach_handler"):
    from src.protocols.runtime.state.integrity_breach_handler import (
        get_breach_handler as _real_gbh,
    )

    _iel_module.get_breach_handler = _real_gbh


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

RUNS_PER_CASE: int = 5
PINNED_SEND_TS: str = "2026-04-16T00:00:00+00:00"
PINNED_CONFIRM_TS: str = "2026-04-16T00:00:01.500000+00:00"


def _make_counter(prefix: str = "evt"):
    counter = itertools.count(start=1)

    def _next() -> str:
        return f"{prefix}-{next(counter):06d}"

    return _next


def _make_pinned_now(ts: str = PINNED_SEND_TS):
    def _now() -> str:
        return ts

    return _now


def _write_registry(
    tmp_path: Path,
    entries: Optional[list] = None,
    *,
    empty_file: bool = False,
    raw_text: Optional[str] = None,
    filename: str = "alert_transport_registry.yaml",
) -> Path:
    target = tmp_path / filename
    if raw_text is not None:
        target.write_text(raw_text, encoding="utf-8")
        return target
    if empty_file:
        target.write_text("", encoding="utf-8")
        return target
    payload = {
        "schema_version": "1.0",
        "alert_transport_registry": entries if entries is not None else [],
    }
    target.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return target


def _write_bindings(tmp_path: Path, entries: Optional[list] = None) -> Path:
    target = tmp_path / "operator_role_bindings.yaml"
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
        enable_crypto=False,
    )


@pytest.fixture
def adt_module():
    """Import the alert_delivery_transport module once per test."""
    import runtime.compliance.invariant.alert_delivery_transport as m

    return m


@pytest.fixture
def valid_registry_entries() -> list:
    return [
        {
            "transport_id": "pagerduty.tier1",
            "adapter_kind": "pagerduty",
            "enabled": True,
            "sla_confirm_seconds": 30,
            "max_attempts": 3,
            "priority": 1,
            "basis": "customer SLA framework section 2.3",
            "credential_ref": "wq_uni_192://credentials/pagerduty_tier1",
        },
        {
            "transport_id": "opsgenie.ops",
            "adapter_kind": "opsgenie",
            "enabled": True,
            "sla_confirm_seconds": 30,
            "max_attempts": 3,
            "priority": 2,
            "basis": "customer SLA framework section 2.4",
            "credential_ref": "wq_uni_192://credentials/opsgenie_ops",
        },
        {
            "transport_id": "webhook.fallback",
            "adapter_kind": "webhook",
            "enabled": True,
            "sla_confirm_seconds": 30,
            "max_attempts": 3,
            "priority": 3,
            "basis": "customer governance charter section 6.2",
            "credential_ref": "wq_uni_192://credentials/webhook_fallback",
        },
    ]


@pytest.fixture
def escalation_event(adt_module):
    """Build a valid EscalationTriggerEvent fixture for dispatch tests."""
    from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
        EscalationTriggerEvent,
    )

    return EscalationTriggerEvent(
        event_id="evt-t201-001",
        emitted_at=PINNED_SEND_TS,
        event_class="UCL-020:critical",
        violation_ref="violation-001",
        control_id="UCL-020",
        severity="critical",
        consequence_owner="Engineering",
        accountable_role="Architect",
        causal_context={"k": "v"},
        resolved_operator_role="DataGovernanceLead",
        enforcement_decision_id="gdec_7_1",
        trace_id="trace-t201-01",
        turn_number=7,
    )


# ---------------------------------------------------------------------------
# Stub adapters
# ---------------------------------------------------------------------------


class FakeConformantAdapter:
    """Adapter whose send() succeeds and confirm() returns a confirmation."""

    adapter_kind = "webhook"

    def __init__(
        self,
        transport_id: str,
        *,
        enabled: bool = True,
        sla_confirm_seconds: float = 30.0,
        max_attempts: int = 3,
        send_ts: str = PINNED_SEND_TS,
        confirm_ts: str = PINNED_CONFIRM_TS,
        transport_reference: str = "ref-001",
        confirmation_detail: str = "202 Accepted",
    ) -> None:
        self.transport_id = transport_id
        self.enabled = enabled
        self._sla = sla_confirm_seconds
        self._max_attempts = max_attempts
        self._send_ts = send_ts
        self._confirm_ts = confirm_ts
        self._ref = transport_reference
        self._detail = confirmation_detail
        self.send_calls: List[str] = []
        self.confirm_calls: List[str] = []

    def send(self, event):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportSendHandle,
        )

        self.send_calls.append(event.event_id)
        return TransportSendHandle(
            transport_id=self.transport_id,
            event_id=event.event_id,
            send_timestamp=self._send_ts,
            transport_reference=self._ref,
        )

    def confirm(self, handle, *, timeout_seconds: float):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportConfirmation,
        )

        self.confirm_calls.append(handle.event_id)
        return TransportConfirmation(
            transport_id=self.transport_id,
            event_id=handle.event_id,
            confirm_timestamp=self._confirm_ts,
            transport_reference=handle.transport_reference,
            confirmation_detail=self._detail,
        )

    def describe(self):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportDescriptor,
        )

        return TransportDescriptor(
            transport_id=self.transport_id,
            adapter_kind=self.adapter_kind,
            sla_confirm_seconds=self._sla,
            max_attempts=self._max_attempts,
            backoff_policy="exponential 1s-30s",
        )


class FakeTimingOutAdapter(FakeConformantAdapter):
    """send() succeeds; confirm() always times out."""

    adapter_kind = "pagerduty"

    def confirm(self, handle, *, timeout_seconds: float):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportConfirmTimeout,
        )

        self.confirm_calls.append(handle.event_id)
        raise TransportConfirmTimeout(
            f"confirm timeout after {timeout_seconds}s"
        )


class FakeSendErrorAdapter(FakeConformantAdapter):
    """send() always raises TransportSendError."""

    adapter_kind = "opsgenie"

    def send(self, event):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportSendError,
        )

        self.send_calls.append(event.event_id)
        raise TransportSendError("synthetic send error")


class FakeConfirmErrorAdapter(FakeConformantAdapter):
    """send() succeeds; confirm() raises TransportConfirmError (non-retriable)."""

    adapter_kind = "webhook"

    def confirm(self, handle, *, timeout_seconds: float):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportConfirmError,
        )

        self.confirm_calls.append(handle.event_id)
        raise TransportConfirmError("synthetic confirm error")


class DeficientAdapterNoConfirm:
    """Missing confirm() — should fail Protocol isinstance()."""

    adapter_kind = "webhook"
    transport_id = "def.noc"
    enabled = True

    def send(self, event):  # pragma: no cover
        raise NotImplementedError

    def describe(self):  # pragma: no cover
        raise NotImplementedError


class DeficientAdapterNoSend:
    """Missing send() — should fail Protocol isinstance()."""

    adapter_kind = "webhook"
    transport_id = "def.nos"
    enabled = True

    def confirm(self, handle, *, timeout_seconds: float):  # pragma: no cover
        raise NotImplementedError

    def describe(self):  # pragma: no cover
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Helper: stub the role_to_human_escalation binding registry to permit the
# secondary escalation event_class ALERT_DELIVERY_UNCONFIRMED:{severity}.
# ---------------------------------------------------------------------------


def _stub_secondary_bindings(tmp_path: Path, severity: str = "critical"):
    """Point the role_to_human_escalation module at a tmpdir bindings file
    that registers the ALERT_DELIVERY_UNCONFIRMED:{severity} event class so
    the dispatcher's secondary escalation call succeeds."""
    import runtime.compliance.invariant.role_to_human_escalation as rhe
    from pathlib import Path as P

    bindings_path = _write_bindings(
        tmp_path,
        [
            {
                "event_class": f"ALERT_DELIVERY_UNCONFIRMED:{severity}",
                "operator_role": "SecondaryEscalationOwner",
                "basis": "customer governance charter section 6.3",
            }
        ],
    )
    # WQ-UNI-297: the tmp file must be the default path so _get_operator_role_bindings
    # reloads from it (not the real runtime_state path) when the cache is cleared.
    original_default = rhe._DEFAULT_BINDINGS_PATH
    rhe._DEFAULT_BINDINGS_PATH = P(bindings_path)
    rhe._get_operator_role_bindings.cache_clear()
    # Prime the cache with the stub dict so _get_operator_role_bindings returns it
    # without re-reading the (now stale) tmp path on subsequent calls.
    rhe._OPERATOR_ROLE_BINDINGS = rhe.load_operator_role_bindings(bindings_path)
    rhe._get_operator_role_bindings()  # populate cache
    rhe._DEFAULT_BINDINGS_PATH = original_default  # restore; tmp file still exists
    return rhe


def _clear_bindings():
    """Clear the in-process binding registry so secondary escalation misses."""
    import runtime.compliance.invariant.role_to_human_escalation as rhe

    rhe._get_operator_role_bindings.cache_clear()
    rhe._OPERATOR_ROLE_BINDINGS = {}  # empty dict = no bindings = Unresolvable on use


# ---------------------------------------------------------------------------
# protocol_conformance
# ---------------------------------------------------------------------------


class TestProtocolConformance:
    def test_conformant_adapter_passes_isinstance(self, adt_module):
        a = FakeConformantAdapter("t.1")
        assert isinstance(a, adt_module.AlertDeliveryTransport)

    def test_adapter_without_confirm_fails_isinstance(self, adt_module):
        a = DeficientAdapterNoConfirm()
        assert not isinstance(a, adt_module.AlertDeliveryTransport)

    def test_adapter_without_send_fails_isinstance(self, adt_module):
        a = DeficientAdapterNoSend()
        assert not isinstance(a, adt_module.AlertDeliveryTransport)

    def test_timing_out_adapter_still_protocol_conformant(self, adt_module):
        assert isinstance(FakeTimingOutAdapter("t.2"), adt_module.AlertDeliveryTransport)

    def test_send_error_adapter_still_protocol_conformant(self, adt_module):
        assert isinstance(FakeSendErrorAdapter("t.3"), adt_module.AlertDeliveryTransport)

    def test_confirm_error_adapter_still_protocol_conformant(self, adt_module):
        assert isinstance(
            FakeConfirmErrorAdapter("t.4"), adt_module.AlertDeliveryTransport
        )


# ---------------------------------------------------------------------------
# dataclass_construction
# ---------------------------------------------------------------------------


class TestDataclassConstruction:
    def test_transport_send_handle_frozen(self, adt_module):
        h = adt_module.TransportSendHandle(
            transport_id="t.1",
            event_id="evt-1",
            send_timestamp=PINNED_SEND_TS,
            transport_reference="ref-1",
        )
        with pytest.raises(FrozenInstanceError):
            h.transport_id = "other"  # type: ignore[misc]

    @pytest.mark.parametrize(
        "field",
        ["transport_id", "event_id", "send_timestamp", "transport_reference"],
    )
    def test_transport_send_handle_rejects_empty_strings(self, adt_module, field):
        kwargs = dict(
            transport_id="t.1",
            event_id="evt-1",
            send_timestamp=PINNED_SEND_TS,
            transport_reference="ref-1",
        )
        kwargs[field] = "   "
        with pytest.raises(ValueError):
            adt_module.TransportSendHandle(**kwargs)

    def test_transport_confirmation_frozen(self, adt_module):
        c = adt_module.TransportConfirmation(
            transport_id="t.1",
            event_id="evt-1",
            confirm_timestamp=PINNED_CONFIRM_TS,
            transport_reference="ref-1",
            confirmation_detail="202 Accepted",
        )
        with pytest.raises(FrozenInstanceError):
            c.event_id = "other"  # type: ignore[misc]

    @pytest.mark.parametrize(
        "field",
        [
            "transport_id",
            "event_id",
            "confirm_timestamp",
            "transport_reference",
            "confirmation_detail",
        ],
    )
    def test_transport_confirmation_rejects_empty_strings(self, adt_module, field):
        kwargs = dict(
            transport_id="t.1",
            event_id="evt-1",
            confirm_timestamp=PINNED_CONFIRM_TS,
            transport_reference="ref-1",
            confirmation_detail="202 Accepted",
        )
        kwargs[field] = "   "
        with pytest.raises(ValueError):
            adt_module.TransportConfirmation(**kwargs)

    def test_transport_descriptor_frozen_and_validates(self, adt_module):
        d = adt_module.TransportDescriptor(
            transport_id="t.1",
            adapter_kind="webhook",
            sla_confirm_seconds=30.0,
            max_attempts=3,
            backoff_policy="exponential 1s-30s",
        )
        with pytest.raises(FrozenInstanceError):
            d.adapter_kind = "other"  # type: ignore[misc]

        with pytest.raises(ValueError):
            adt_module.TransportDescriptor(
                transport_id="t.1",
                adapter_kind="webhook",
                sla_confirm_seconds=0.0,
                max_attempts=3,
                backoff_policy="exp",
            )
        with pytest.raises(ValueError):
            adt_module.TransportDescriptor(
                transport_id="t.1",
                adapter_kind="webhook",
                sla_confirm_seconds=30.0,
                max_attempts=0,
                backoff_policy="exp",
            )
        with pytest.raises(ValueError):
            adt_module.TransportDescriptor(
                transport_id="t.1",
                adapter_kind="webhook",
                sla_confirm_seconds=True,  # bool rejected
                max_attempts=3,
                backoff_policy="exp",
            )
        with pytest.raises(ValueError):
            adt_module.TransportDescriptor(
                transport_id="t.1",
                adapter_kind="webhook",
                sla_confirm_seconds=30.0,
                max_attempts=True,  # bool rejected
                backoff_policy="exp",
            )

    def test_alert_delivery_attempt_frozen(self, adt_module):
        a = adt_module.AlertDeliveryAttempt(
            transport_id="t.1",
            adapter_kind="webhook",
            attempt_number=1,
            send_timestamp=PINNED_SEND_TS,
            outcome="confirmed",
            confirm_timestamp=PINNED_CONFIRM_TS,
            detail="202 Accepted",
        )
        with pytest.raises(FrozenInstanceError):
            a.outcome = "send_error"  # type: ignore[misc]

    def test_alert_delivery_attempt_outcome_validated(self, adt_module):
        with pytest.raises(ValueError):
            adt_module.AlertDeliveryAttempt(
                transport_id="t.1",
                adapter_kind="webhook",
                attempt_number=1,
                send_timestamp=PINNED_SEND_TS,
                outcome="weird",  # invalid
                confirm_timestamp=None,
                detail="d",
            )

    def test_alert_delivery_attempt_confirmed_requires_timestamp(self, adt_module):
        with pytest.raises(ValueError):
            adt_module.AlertDeliveryAttempt(
                transport_id="t.1",
                adapter_kind="webhook",
                attempt_number=1,
                send_timestamp=PINNED_SEND_TS,
                outcome="confirmed",
                confirm_timestamp=None,
                detail="d",
            )

    def test_alert_delivery_attempt_non_confirmed_forbids_timestamp(self, adt_module):
        with pytest.raises(ValueError):
            adt_module.AlertDeliveryAttempt(
                transport_id="t.1",
                adapter_kind="webhook",
                attempt_number=1,
                send_timestamp=PINNED_SEND_TS,
                outcome="send_error",
                confirm_timestamp=PINNED_CONFIRM_TS,
                detail="d",
            )

    def test_alert_delivery_attempt_rejects_non_positive_attempt_number(
        self, adt_module
    ):
        with pytest.raises(ValueError):
            adt_module.AlertDeliveryAttempt(
                transport_id="t.1",
                adapter_kind="webhook",
                attempt_number=0,
                send_timestamp=PINNED_SEND_TS,
                outcome="send_error",
                confirm_timestamp=None,
                detail="d",
            )

    def test_transport_config_validates(self, adt_module):
        good = adt_module.TransportConfig(
            transport_id="t.1",
            adapter_kind="webhook",
            enabled=True,
            sla_confirm_seconds=30.0,
            max_attempts=3,
            priority=1,
            basis="customer governance charter section 4.2",
            credential_ref="wq_uni_192://credentials/x",
            credentials={"webhook_url": "https://example.com/"},
        )
        assert good.transport_id == "t.1"
        with pytest.raises(ValueError):
            adt_module.TransportConfig(
                transport_id="t.1",
                adapter_kind="webhook",
                enabled=True,
                sla_confirm_seconds=0.5,  # < 1.0
                max_attempts=3,
                priority=1,
                basis="x",
                credential_ref="wq_uni_192://c/x",
                credentials={},
            )


# ---------------------------------------------------------------------------
# registry_loader
# ---------------------------------------------------------------------------


class TestRegistryLoader:
    def test_valid_yaml_loads(self, tmp_path, valid_registry_entries, adt_module):
        path = _write_registry(tmp_path, valid_registry_entries)
        rows = adt_module.load_alert_transport_registry(path)
        assert len(rows) == 3
        assert rows[0]["transport_id"] == "pagerduty.tier1"
        assert rows[0]["priority"] == 1

    def test_missing_file_fail_closed(self, tmp_path, adt_module):
        missing = tmp_path / "nope.yaml"
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(missing)

    def test_empty_file_permitted(self, tmp_path, adt_module):
        path = _write_registry(tmp_path, empty_file=True)
        rows = adt_module.load_alert_transport_registry(path)
        assert rows == []

    def test_empty_entries_list_permitted(self, tmp_path, adt_module):
        path = _write_registry(tmp_path, [])
        rows = adt_module.load_alert_transport_registry(path)
        assert rows == []

    def test_malformed_yaml_rejected(self, tmp_path, adt_module):
        path = _write_registry(
            tmp_path, raw_text=":\n- oops\n  badly:indented:entry\n"
        )
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_missing_top_level_key_rejected(self, tmp_path, adt_module):
        path = _write_registry(tmp_path, raw_text="other_key: []\n")
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_non_mapping_top_level_rejected(self, tmp_path, adt_module):
        path = _write_registry(tmp_path, raw_text="- just_a_list\n")
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_non_list_entries_rejected(self, tmp_path, adt_module):
        path = _write_registry(
            tmp_path, raw_text="alert_transport_registry: {}\n"
        )
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_unknown_adapter_kind_rejected(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        entries = [dict(valid_registry_entries[0])]
        entries[0]["adapter_kind"] = "slack"  # not supported
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_duplicate_transport_id_rejected(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        entries = [
            dict(valid_registry_entries[0]),
            dict(valid_registry_entries[0]),  # same id
        ]
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_credential_ref_without_scheme_rejected(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        entries = [dict(valid_registry_entries[0])]
        entries[0]["credential_ref"] = "plain-string"
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    @pytest.mark.parametrize(
        "embedded",
        [
            "wq_uni_192://credentials/x?api_key=abc",
            "wq_uni_192://credentials/x?password=abc",
            "wq_uni_192://credentials/x?token=abc",
            "wq_uni_192://credentials/x?secret=abc",
            "wq_uni_192://credentials/x?auth=Bearer abc",
        ],
    )
    def test_inline_credential_substring_rejected(
        self, tmp_path, valid_registry_entries, adt_module, embedded
    ):
        entries = [dict(valid_registry_entries[0])]
        entries[0]["credential_ref"] = embedded
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    @pytest.mark.parametrize(
        "forbidden_field",
        ["webhook_url", "bearer_token", "routing_key", "api_key"],
    )
    def test_adapter_specific_field_outside_credential_ref_rejected(
        self, tmp_path, valid_registry_entries, adt_module, forbidden_field
    ):
        entries = [dict(valid_registry_entries[0])]
        entries[0][forbidden_field] = "some-value"
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_speculative_basis_rejected(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        entries = [dict(valid_registry_entries[0])]
        entries[0]["basis"] = "assumed fallback owner"
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_missing_required_field_rejected(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        entries = [dict(valid_registry_entries[0])]
        del entries[0]["enabled"]
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_enabled_non_bool_rejected(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        entries = [dict(valid_registry_entries[0])]
        entries[0]["enabled"] = "yes"
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_sla_below_one_rejected(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        entries = [dict(valid_registry_entries[0])]
        entries[0]["sla_confirm_seconds"] = 0.5
        path = _write_registry(tmp_path, entries)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)

    def test_build_transports_surfaces_credential_resolver_failure(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        """Credential resolver currently fail-closes; loader must surface it."""
        path = _write_registry(tmp_path, valid_registry_entries)
        rows = adt_module.load_alert_transport_registry(path)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.build_transports_from_registry(rows)

    def test_non_mapping_entry_rejected(self, tmp_path, adt_module):
        path = _write_registry(
            tmp_path,
            raw_text="alert_transport_registry:\n  - just-a-string\n",
        )
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.load_alert_transport_registry(path)


# ---------------------------------------------------------------------------
# dispatch_happy_path
# ---------------------------------------------------------------------------


class TestDispatchHappyPath:
    def test_single_conformant_adapter_confirms(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        adapter = FakeConformantAdapter(
            transport_id="pagerduty.tier1",
            sla_confirm_seconds=30.0,
            max_attempts=3,
        )
        rows = [valid_registry_entries[0]]
        confirmation = adt_module.dispatch_alert(
            event=escalation_event,
            transports=[adapter],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        assert confirmation.transport_id == "pagerduty.tier1"
        assert confirmation.confirm_timestamp == PINNED_CONFIRM_TS

    def test_emits_both_dispatched_and_confirmed_events(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        adapter = FakeConformantAdapter("pagerduty.tier1")
        rows = [valid_registry_entries[0]]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[adapter],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        kinds = [e.event_type for e in events]
        assert EventType.alert_dispatched.value in kinds
        assert EventType.alert_confirmed.value in kinds

    def test_latency_seconds_correct(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        adapter = FakeConformantAdapter(
            "pagerduty.tier1",
            send_ts="2026-04-16T00:00:00+00:00",
            confirm_ts="2026-04-16T00:00:02.250000+00:00",
        )
        rows = [valid_registry_entries[0]]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[adapter],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        confirmed = [
            e for e in events if e.event_type == EventType.alert_confirmed.value
        ]
        assert len(confirmed) == 1
        assert confirmed[0].payload["latency_seconds"] == pytest.approx(2.25)

    def test_timestamps_ordered(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        adapter = FakeConformantAdapter("pagerduty.tier1")
        rows = [valid_registry_entries[0]]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[adapter],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        confirmed = [
            e for e in events if e.event_type == EventType.alert_confirmed.value
        ][0]
        send_ts = confirmed.payload["send_timestamp"]
        confirm_ts = confirmed.payload["confirm_timestamp"]
        assert send_ts < confirm_ts

    def test_dispatch_walks_priority_order(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        """Lower priority = tried first."""
        # Priority-1 adapter is fine; priority-3 never touched.
        primary = FakeConformantAdapter("pagerduty.tier1")
        tertiary = FakeConformantAdapter("webhook.fallback")
        rows = [valid_registry_entries[0], valid_registry_entries[2]]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[primary, tertiary],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        assert primary.send_calls == [escalation_event.event_id]
        assert tertiary.send_calls == []


# ---------------------------------------------------------------------------
# dispatch_retry_then_succeed
# ---------------------------------------------------------------------------


class TestDispatchRetryThenSucceed:
    def test_timing_out_primary_then_fallback_confirms(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        primary = FakeTimingOutAdapter(
            transport_id="pagerduty.tier1", max_attempts=2
        )
        fallback = FakeConformantAdapter(
            transport_id="webhook.fallback", max_attempts=1
        )
        rows = [
            {**valid_registry_entries[0], "max_attempts": 2},
            valid_registry_entries[2],
        ]
        confirmation = adt_module.dispatch_alert(
            event=escalation_event,
            transports=[primary, fallback],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        assert confirmation.transport_id == "webhook.fallback"
        # Primary attempted the full cap count.
        assert len(primary.confirm_calls) == 2
        assert len(fallback.confirm_calls) == 1

    def test_attempt_numbers_recorded_on_failed_attempts(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        primary = FakeTimingOutAdapter(transport_id="pagerduty.tier1")
        fallback = FakeConformantAdapter(transport_id="webhook.fallback")
        rows = [
            {**valid_registry_entries[0], "max_attempts": 3},
            valid_registry_entries[2],
        ]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[primary, fallback],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        failed = [
            e
            for e in events
            if e.event_type == EventType.alert_delivery_failed.value
        ]
        assert [e.payload["attempt_number"] for e in failed] == [1, 2, 3]

    def test_confirm_error_moves_to_next_transport_immediately(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        """TransportConfirmError is non-retriable for that transport (§1.5)."""
        primary = FakeConfirmErrorAdapter(
            transport_id="pagerduty.tier1", max_attempts=3
        )
        fallback = FakeConformantAdapter("webhook.fallback")
        rows = [
            {**valid_registry_entries[0], "max_attempts": 3},
            valid_registry_entries[2],
        ]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[primary, fallback],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        # Primary called exactly once (no retry on confirm_error).
        assert len(primary.confirm_calls) == 1
        assert len(fallback.confirm_calls) == 1

    def test_dispatcher_caps_at_five_even_if_adapter_claims_more(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        primary = FakeTimingOutAdapter(
            transport_id="pagerduty.tier1", max_attempts=50
        )
        fallback = FakeConformantAdapter("webhook.fallback")
        rows = [
            {**valid_registry_entries[0], "max_attempts": 50},
            valid_registry_entries[2],
        ]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[primary, fallback],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        # Hard cap is 5 (contract §1.5).
        assert len(primary.confirm_calls) == 5


# ---------------------------------------------------------------------------
# dispatch_total_failure
# ---------------------------------------------------------------------------


class TestDispatchTotalFailure:
    def test_all_transports_fail_raises_unconfirmed(
        self,
        tmp_path,
        adt_module,
        event_log,
        escalation_event,
        valid_registry_entries,
    ):
        _stub_secondary_bindings(tmp_path, severity="critical")
        primary = FakeTimingOutAdapter(
            transport_id="pagerduty.tier1", max_attempts=2
        )
        fallback = FakeSendErrorAdapter(
            transport_id="webhook.fallback", max_attempts=2
        )
        rows = [
            {**valid_registry_entries[0], "max_attempts": 2},
            {**valid_registry_entries[2], "max_attempts": 2},
        ]
        secondary = {
            "consequence_owner": "Engineering",
            "accountable_role": "Architect",
        }
        with pytest.raises(adt_module.AlertDeliveryUnconfirmedError) as exc_info:
            adt_module.dispatch_alert(
                event=escalation_event,
                transports=[primary, fallback],
                registry_entries=rows,
                event_log=event_log,
                secondary_escalation_args=secondary,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
            )
        exc = exc_info.value
        assert exc.failure_type == adt_module.ALERT_DELIVERY_UNCONFIRMED
        assert exc.event_id == escalation_event.event_id
        assert exc.event_class == escalation_event.event_class
        assert exc.violation_ref == escalation_event.violation_ref
        assert exc.severity == "critical"
        assert isinstance(exc.attempts, tuple)
        # primary timed out 2x, fallback send_error'd 2x.
        assert len(exc.attempts) == 4
        assert exc.first_attempt_at
        assert exc.last_attempt_at

    def test_total_failure_emits_unconfirmed_log_entry(
        self,
        tmp_path,
        adt_module,
        event_log,
        escalation_event,
        valid_registry_entries,
    ):
        _stub_secondary_bindings(tmp_path, severity="critical")
        primary = FakeSendErrorAdapter(
            transport_id="pagerduty.tier1", max_attempts=1
        )
        rows = [{**valid_registry_entries[0], "max_attempts": 1}]
        secondary = {
            "consequence_owner": "Engineering",
            "accountable_role": "Architect",
        }
        with pytest.raises(adt_module.AlertDeliveryUnconfirmedError):
            adt_module.dispatch_alert(
                event=escalation_event,
                transports=[primary],
                registry_entries=rows,
                event_log=event_log,
                secondary_escalation_args=secondary,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
            )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        unconfirmed = [
            e
            for e in events
            if e.event_type == EventType.alert_delivery_unconfirmed.value
        ]
        assert len(unconfirmed) == 1
        payload = unconfirmed[0].payload
        assert payload["failure_type"] == adt_module.ALERT_DELIVERY_UNCONFIRMED
        assert isinstance(payload["attempts"], list)

    def test_total_failure_triggers_secondary_escalation(
        self,
        tmp_path,
        adt_module,
        event_log,
        escalation_event,
        valid_registry_entries,
    ):
        _stub_secondary_bindings(tmp_path, severity="critical")

        primary = FakeSendErrorAdapter(
            transport_id="pagerduty.tier1", max_attempts=1
        )
        rows = [{**valid_registry_entries[0], "max_attempts": 1}]
        secondary = {
            "consequence_owner": "Engineering",
            "accountable_role": "Architect",
        }
        with pytest.raises(adt_module.AlertDeliveryUnconfirmedError):
            adt_module.dispatch_alert(
                event=escalation_event,
                transports=[primary],
                registry_entries=rows,
                event_log=event_log,
                secondary_escalation_args=secondary,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
            )
        events = event_log.get_events(trace_id=escalation_event.trace_id)

        sent = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_sent.value
        ]
        assert len(sent) == 1
        assert (
            sent[0].payload["event_class"]
            == f"ALERT_DELIVERY_UNCONFIRMED:{escalation_event.severity}"
        )

    def test_total_failure_missing_secondary_binding_logs_unrecoverable(
        self,
        adt_module,
        event_log,
        escalation_event,
        valid_registry_entries,
    ):
        _clear_bindings()
        primary = FakeSendErrorAdapter(
            transport_id="pagerduty.tier1", max_attempts=1
        )
        rows = [{**valid_registry_entries[0], "max_attempts": 1}]
        secondary = {
            "consequence_owner": "Engineering",
            "accountable_role": "Architect",
        }
        with pytest.raises(adt_module.AlertDeliveryUnconfirmedError):
            adt_module.dispatch_alert(
                event=escalation_event,
                transports=[primary],
                registry_entries=rows,
                event_log=event_log,
                secondary_escalation_args=secondary,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
            )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        unrecoverable_logs = [
            e
            for e in events
            if e.event_type == EventType.system_log.value
            and e.payload.get("reason") == "alert_delivery_unconfirmed_unrecoverable"
        ]
        assert len(unrecoverable_logs) == 1
        # No second escalation_trigger_sent (only the primary binding failure
        # was ever attempted; it raised UnresolvableOperatorRoleError).
        sent = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_sent.value
        ]
        assert sent == []

    def test_total_failure_no_secondary_args_logs_unrecoverable(
        self,
        adt_module,
        event_log,
        escalation_event,
        valid_registry_entries,
    ):
        primary = FakeSendErrorAdapter(
            transport_id="pagerduty.tier1", max_attempts=1
        )
        rows = [{**valid_registry_entries[0], "max_attempts": 1}]
        with pytest.raises(adt_module.AlertDeliveryUnconfirmedError):
            adt_module.dispatch_alert(
                event=escalation_event,
                transports=[primary],
                registry_entries=rows,
                event_log=event_log,
                secondary_escalation_args=None,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
            )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        unrecoverable_logs = [
            e
            for e in events
            if e.event_type == EventType.system_log.value
            and e.payload.get("reason") == "alert_delivery_unconfirmed_unrecoverable"
        ]
        assert len(unrecoverable_logs) == 1

    def test_no_tertiary_escalation_on_depth_bound(
        self,
        tmp_path,
        adt_module,
        event_log,
        escalation_event,
        valid_registry_entries,
    ):
        _stub_secondary_bindings(tmp_path, severity="critical")
        primary = FakeSendErrorAdapter(
            transport_id="pagerduty.tier1", max_attempts=1
        )
        rows = [{**valid_registry_entries[0], "max_attempts": 1}]
        secondary = {
            "consequence_owner": "Engineering",
            "accountable_role": "Architect",
        }
        # Invoke with _depth=1 directly — should NOT recurse further, should
        # log unrecoverable and re-raise.
        with pytest.raises(adt_module.AlertDeliveryUnconfirmedError):
            adt_module.dispatch_alert(
                event=escalation_event,
                transports=[primary],
                registry_entries=rows,
                event_log=event_log,
                secondary_escalation_args=secondary,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
                region="US-CA",
                jurisdiction="US-CA",
                _depth=1,
            )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        unrecoverable = [
            e
            for e in events
            if e.event_type == EventType.system_log.value
            and e.payload.get("reason") == "alert_delivery_unconfirmed_unrecoverable"
        ]
        assert len(unrecoverable) == 1
        sent = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_sent.value
        ]
        assert sent == []  # no secondary triggered when depth bound hit

    def test_no_enabled_transports_raises_unconfirmed(
        self,
        tmp_path,
        adt_module,
        event_log,
        escalation_event,
        valid_registry_entries,
    ):
        _stub_secondary_bindings(tmp_path, severity="critical")
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=False)
        rows = [valid_registry_entries[0]]
        secondary = {
            "consequence_owner": "Engineering",
            "accountable_role": "Architect",
        }
        with pytest.raises(adt_module.AlertDeliveryUnconfirmedError):
            adt_module.dispatch_alert(
                event=escalation_event,
                transports=[adapter],
                registry_entries=rows,
                event_log=event_log,
                secondary_escalation_args=secondary,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
            )


# ---------------------------------------------------------------------------
# transport_enable_disable_audit
# ---------------------------------------------------------------------------


class TestTransportEnableDisableAudit:
    def test_disable_emits_event(self, adt_module, event_log):
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=True)
        adt_module.record_transport_state_change(
            transport=adapter,
            new_state=False,
            mutation_actor="Runtime-Truth-Keeper",
            mutation_basis="customer governance charter section 6.4",
            event_log=event_log,
            trace_id="trace-t201-01",
            turn_number=7,
            region="US-CA",
            jurisdiction="US-CA",
            now_fn=_make_pinned_now(),
        )
        assert adapter.enabled is False
        events = event_log.get_events(trace_id="trace-t201-01")
        disabled = [
            e
            for e in events
            if e.event_type == EventType.alert_transport_disabled.value
        ]
        assert len(disabled) == 1
        p = disabled[0].payload
        assert p["transport_id"] == "pagerduty.tier1"
        assert p["mutation_actor"] == "Runtime-Truth-Keeper"
        assert p["prior_state"] == "enabled"
        assert p["new_state"] == "disabled"

    def test_enable_emits_event(self, adt_module, event_log):
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=False)
        adt_module.record_transport_state_change(
            transport=adapter,
            new_state=True,
            mutation_actor="Architect",
            mutation_basis="customer governance charter section 6.4",
            event_log=event_log,
            trace_id="trace-t201-01",
            turn_number=7,
            now_fn=_make_pinned_now(),
        )
        assert adapter.enabled is True
        events = event_log.get_events(trace_id="trace-t201-01")
        enabled = [
            e
            for e in events
            if e.event_type == EventType.alert_transport_enabled.value
        ]
        assert len(enabled) == 1
        assert enabled[0].payload["prior_state"] == "disabled"
        assert enabled[0].payload["new_state"] == "enabled"

    def test_speculative_basis_rejected(self, adt_module, event_log):
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=True)
        with pytest.raises(ValueError):
            adt_module.record_transport_state_change(
                transport=adapter,
                new_state=False,
                mutation_actor="Architect",
                mutation_basis="assumed to be correct owner",
                event_log=event_log,
                trace_id="trace-t201-01",
                turn_number=7,
            )

    def test_invalid_mutation_actor_rejected(self, adt_module, event_log):
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=True)
        with pytest.raises(ValueError):
            adt_module.record_transport_state_change(
                transport=adapter,
                new_state=False,
                mutation_actor="NotARealRole",
                mutation_basis="customer governance charter section 6.4",
                event_log=event_log,
                trace_id="trace-t201-01",
                turn_number=7,
            )

    def test_noop_flip_rejected(self, adt_module, event_log):
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=True)
        with pytest.raises(ValueError):
            adt_module.record_transport_state_change(
                transport=adapter,
                new_state=True,  # same as prior
                mutation_actor="Architect",
                mutation_basis="customer governance charter section 6.4",
                event_log=event_log,
                trace_id="trace-t201-01",
                turn_number=7,
            )

    def test_empty_basis_rejected(self, adt_module, event_log):
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=True)
        with pytest.raises(ValueError):
            adt_module.record_transport_state_change(
                transport=adapter,
                new_state=False,
                mutation_actor="Architect",
                mutation_basis="   ",
                event_log=event_log,
                trace_id="trace-t201-01",
                turn_number=7,
            )

    def test_new_state_non_bool_rejected(self, adt_module, event_log):
        adapter = FakeConformantAdapter("pagerduty.tier1", enabled=True)
        with pytest.raises(ValueError):
            adt_module.record_transport_state_change(
                transport=adapter,
                new_state="yes",  # type: ignore[arg-type]
                mutation_actor="Architect",
                mutation_basis="customer governance charter section 6.4",
                event_log=event_log,
                trace_id="trace-t201-01",
                turn_number=7,
            )

    def test_disabled_transport_skipped_in_dispatch(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        disabled = FakeConformantAdapter(
            "pagerduty.tier1", enabled=False
        )
        enabled = FakeConformantAdapter("webhook.fallback", enabled=True)
        rows = [valid_registry_entries[0], valid_registry_entries[2]]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[disabled, enabled],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        assert disabled.send_calls == []
        assert enabled.send_calls == [escalation_event.event_id]


# ---------------------------------------------------------------------------
# credential_shim
# ---------------------------------------------------------------------------


class TestCredentialShim:
    def test_wq_uni_192_scheme_raises_unavailable(self):
        from src.protocols.runtime.compliance.invariant.transports.credential_resolver import (
            CredentialResolverUnavailable,
            resolve_credential_reference,
        )

        with pytest.raises(CredentialResolverUnavailable):
            resolve_credential_reference("wq_uni_192://credentials/x")

    def test_other_scheme_raises_unsupported(self):
        from src.protocols.runtime.compliance.invariant.transports.credential_resolver import (
            UnsupportedCredentialScheme,
            resolve_credential_reference,
        )

        with pytest.raises(UnsupportedCredentialScheme):
            resolve_credential_reference("env://SOME_VAR")

    def test_malformed_ref_raises_malformed(self):
        from src.protocols.runtime.compliance.invariant.transports.credential_resolver import (
            MalformedCredentialReference,
            resolve_credential_reference,
        )

        with pytest.raises(MalformedCredentialReference):
            resolve_credential_reference("")
        with pytest.raises(MalformedCredentialReference):
            resolve_credential_reference(None)  # type: ignore[arg-type]
        with pytest.raises(MalformedCredentialReference):
            resolve_credential_reference(123)  # type: ignore[arg-type]

    def test_registry_loader_surfaces_resolver_failure(
        self, tmp_path, valid_registry_entries, adt_module
    ):
        path = _write_registry(tmp_path, valid_registry_entries)
        rows = adt_module.load_alert_transport_registry(path)
        with pytest.raises(adt_module.TransportRegistryError):
            adt_module.build_transports_from_registry(rows)


# ---------------------------------------------------------------------------
# boundary_preservation
# ---------------------------------------------------------------------------


class TestBoundaryPreservation:
    def test_no_escalation_trigger_acknowledged_ever_emitted(
        self, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        adapter = FakeConformantAdapter("pagerduty.tier1")
        rows = [valid_registry_entries[0]]
        adt_module.dispatch_alert(
            event=escalation_event,
            transports=[adapter],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        events = event_log.get_events(trace_id=escalation_event.trace_id)
        acks = [
            e
            for e in events
            if e.event_type == EventType.escalation_trigger_acknowledged.value
        ]
        assert acks == []

    def test_alert_dispatched_distinct_from_escalation_trigger_sent(self):
        assert (
            EventType.alert_dispatched.value
            != EventType.escalation_trigger_sent.value
        )

    def test_escalation_trigger_event_frozen(self, escalation_event):
        with pytest.raises(FrozenInstanceError):
            escalation_event.severity = "low"  # type: ignore[misc]

    def test_six_new_event_types_categorize_as_action(self):
        for name in (
            "alert_dispatched",
            "alert_confirmed",
            "alert_delivery_failed",
            "alert_delivery_unconfirmed",
            "alert_transport_disabled",
            "alert_transport_enabled",
        ):
            value = getattr(EventType, name).value
            assert EventType.category(value) == "action", (
                f"{name} must categorize as 'action' (contract §5)"
            )

    def test_no_event_category_unknown_for_new_types(self):
        """Six new event types MUST resolve to a known category, not 'unknown'."""
        for name in (
            "alert_dispatched",
            "alert_confirmed",
            "alert_delivery_failed",
            "alert_delivery_unconfirmed",
            "alert_transport_disabled",
            "alert_transport_enabled",
        ):
            value = getattr(EventType, name).value
            assert EventType.category(value) != "unknown"

    def test_public_exports_present(self, adt_module):
        for name in [
            "ALERT_DELIVERY_UNCONFIRMED",
            "AlertDeliveryTransport",
            "AlertDeliveryAttempt",
            "AlertDeliveryUnconfirmedError",
            "TransportSendHandle",
            "TransportConfirmation",
            "TransportDescriptor",
            "TransportConfig",
            "TransportSendError",
            "TransportConfirmError",
            "TransportConfirmTimeout",
            "TransportRegistryError",
            "load_alert_transport_registry",
            "build_transports_from_registry",
            "dispatch_alert",
            "record_transport_state_change",
        ]:
            assert hasattr(adt_module, name), f"missing public symbol: {name}"

    def test_dispatcher_does_not_call_role_resolver_on_operator_role(
        self, tmp_path, adt_module, event_log, escalation_event, valid_registry_entries
    ):
        """
        WQ-UNI-197 §2.1 boundary: operator_role is customer-side and NOT
        validated against role_descriptions.md. Constructing an
        EscalationTriggerEvent with a customer-specific role and running
        dispatch_alert MUST succeed without touching the role resolver.
        """
        from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
            EscalationTriggerEvent,
        )

        event = EscalationTriggerEvent(
            event_id="evt-custom-001",
            emitted_at=PINNED_SEND_TS,
            event_class="UCL-020:critical",
            violation_ref="violation-001",
            control_id="UCL-020",
            severity="critical",
            consequence_owner="Engineering",
            accountable_role="Architect",
            causal_context={"k": "v"},
            resolved_operator_role="SomeCustomerDefinedRoleXyz",  # not in role_descriptions.md
            enforcement_decision_id="gdec_7_1",
            trace_id="trace-t201-02",
            turn_number=7,
        )
        adapter = FakeConformantAdapter("pagerduty.tier1")
        rows = [valid_registry_entries[0]]
        confirmation = adt_module.dispatch_alert(
            event=event,
            transports=[adapter],
            registry_entries=rows,
            event_log=event_log,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("disp"),
            region="US-CA",
            jurisdiction="US-CA",
        )
        assert confirmation.transport_id == "pagerduty.tier1"


# ---------------------------------------------------------------------------
# replay_determinism
# ---------------------------------------------------------------------------


class TestReplayDeterminism:
    def test_dispatch_happy_path_byte_identical_across_5_runs(
        self, tmp_path, adt_module, valid_registry_entries
    ):
        """Inject pinned now_fn/event_id_fn and assert byte-identical confirmations."""
        from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
            EscalationTriggerEvent,
        )

        confirmations: list = []
        for _ in range(RUNS_PER_CASE):
            log_dir = tmp_path / f"log_{uuid.uuid4().hex[:6]}"
            log_dir.mkdir()
            elog = ImmutableEventLog(
                log_path=log_dir / "event.log",
                wal_path=log_dir / "wal",
                fallback_path=log_dir / "fallback.log",
                enable_crypto=False,
            )
            adapter = FakeConformantAdapter(
                "pagerduty.tier1",
                send_ts=PINNED_SEND_TS,
                confirm_ts=PINNED_CONFIRM_TS,
                transport_reference="ref-stable",
                confirmation_detail="202 Accepted",
            )
            event = EscalationTriggerEvent(
                event_id="evt-pinned-001",
                emitted_at=PINNED_SEND_TS,
                event_class="UCL-020:critical",
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="critical",
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context={"k": "v"},
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id=f"trace-t201-repl-{uuid.uuid4().hex[:6]}",
                turn_number=7,
            )
            confirmation = adt_module.dispatch_alert(
                event=event,
                transports=[adapter],
                registry_entries=[valid_registry_entries[0]],
                event_log=elog,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("disp"),
            )
            confirmations.append(confirmation)

        first = confirmations[0]
        for other in confirmations[1:]:
            assert other == first

    def test_attempts_tuple_deterministic_across_5_runs(
        self,
        tmp_path,
        adt_module,
        valid_registry_entries,
    ):
        _stub_secondary_bindings(tmp_path, severity="critical")
        from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
            EscalationTriggerEvent,
        )

        attempts_runs: list = []
        for _ in range(RUNS_PER_CASE):
            log_dir = tmp_path / f"log_{uuid.uuid4().hex[:6]}"
            log_dir.mkdir()
            elog = ImmutableEventLog(
                log_path=log_dir / "event.log",
                wal_path=log_dir / "wal",
                fallback_path=log_dir / "fallback.log",
                enable_crypto=False,
            )
            primary = FakeSendErrorAdapter(
                "pagerduty.tier1", max_attempts=2
            )
            event = EscalationTriggerEvent(
                event_id="evt-pinned-002",
                emitted_at=PINNED_SEND_TS,
                event_class="UCL-020:critical",
                violation_ref="violation-001",
                control_id="UCL-020",
                severity="critical",
                consequence_owner="Engineering",
                accountable_role="Architect",
                causal_context={"k": "v"},
                resolved_operator_role="DataGovernanceLead",
                enforcement_decision_id="gdec_7_1",
                trace_id=f"trace-t201-repl-{uuid.uuid4().hex[:6]}",
                turn_number=7,
            )
            rows = [{**valid_registry_entries[0], "max_attempts": 2}]
            try:
                adt_module.dispatch_alert(
                    event=event,
                    transports=[primary],
                    registry_entries=rows,
                    event_log=elog,
                    secondary_escalation_args={
                        "consequence_owner": "Engineering",
                        "accountable_role": "Architect",
                    },
                    now_fn=_make_pinned_now(),
                    event_id_fn=_make_counter("disp"),
                )
            except adt_module.AlertDeliveryUnconfirmedError as exc:
                # Tuple ordering is deterministic: compare by outcome sequence.
                attempts_runs.append(
                    tuple(
                        (a.transport_id, a.attempt_number, a.outcome, a.detail)
                        for a in exc.attempts
                    )
                )

        assert len(attempts_runs) == RUNS_PER_CASE
        first = attempts_runs[0]
        for other in attempts_runs[1:]:
            assert other == first
