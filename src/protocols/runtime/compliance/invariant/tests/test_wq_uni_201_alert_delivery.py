"""
WQ-UNI-201 — Alert Delivery Transport Contract: Test Suite
===========================================================
Governed test file.

Coverage targets:
  - runtime/compliance/invariant/alert_delivery_transport.py  (100%)
  - runtime/compliance/invariant/transports/__init__.py       (100%)
  - runtime/compliance/invariant/transports/webhook.py        (100%)
  - runtime/compliance/invariant/transports/pagerduty.py      (100%)
  - runtime/compliance/invariant/transports/opsgenie.py       (100%)
  - runtime/compliance/invariant/transports/credential_resolver.py (100%)

Policy: real ImmutableEventLog (tmpdir-scoped); in-memory fake adapters;
no mocks for event log; deterministic seams (now_fn, event_id_fn, sleep_fn).
"""
from __future__ import annotations

import itertools
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import patch, MagicMock

import pytest

from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog

# ---------------------------------------------------------------------------
# Module imports (the units under test)
# ---------------------------------------------------------------------------
from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
    ALERT_DELIVERY_UNCONFIRMED,
    AlertDeliveryAttempt,
    AlertDeliveryTransport,
    AlertDeliveryUnconfirmedError,
    TransportConfirmation,
    TransportConfirmError,
    TransportConfirmTimeout,
    TransportDescriptor,
    TransportRegistryError,
    TransportSendError,
    TransportSendHandle,
    TransportConfig,
    _RegionBindingEventLogProxy,
    _is_speculative,
    _latency_seconds,
    _parse_iso,
    _sorted_eligible_transports,
    build_transports_from_registry,
    dispatch_alert,
    get_registry_entries,
    load_alert_transport_registry,
    record_transport_state_change,
)
from src.protocols.runtime.compliance.invariant.role_to_human_escalation import EscalationTriggerEvent
from src.protocols.runtime.compliance.invariant.transports import (
    UnknownAdapterKind,
    _ADAPTER_FACTORIES,
    build_transport,
    get_adapter_factory,
    supported_adapter_kinds,
)
from src.protocols.runtime.compliance.invariant.transports.credential_resolver import (
    CREDENTIAL_SCHEME,
    CredentialResolverError,
    CredentialResolverUnavailable,
    MalformedCredentialReference,
    UnsupportedCredentialScheme,
    resolve_credential_reference,
)
from src.protocols.runtime.compliance.invariant.transports.opsgenie import OpsgenieAdapter
from src.protocols.runtime.compliance.invariant.transports.pagerduty import PagerDutyAdapter
from src.protocols.runtime.compliance.invariant.transports.webhook import WebhookAdapter


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

_TS_A = "2026-01-01T00:00:00+00:00"
_TS_B = "2026-01-01T00:01:00+00:00"
_counter = itertools.count(1)


def _ts_counter():
    """Return a strictly-incrementing fake ISO timestamp."""
    n = next(_counter)
    return f"2026-01-01T00:{n:02d}:00+00:00"


def _event_id_factory(prefix: str = "evt"):
    _n = itertools.count(1)
    return lambda: f"{prefix}-{next(_n)}"


def _make_log(tmp_path: Path) -> ImmutableEventLog:
    return ImmutableEventLog(tmp_path / "test_alert.jsonl", enable_crypto=False)


def _make_event(**overrides) -> EscalationTriggerEvent:
    defaults = dict(
        event_id="evt-001",
        emitted_at=_TS_A,
        event_class="UCL-TEST:high",
        violation_ref="VIO-001",
        control_id="UCL-TEST",
        severity="high",
        consequence_owner="Engineering",
        accountable_role="Engineering",
        causal_context={"reason": "test"},
        resolved_operator_role="on-call-eng",
        enforcement_decision_id="dec-001",
        trace_id="trace-001",
        turn_number=0,
        skip_derive_check=True,
    )
    defaults.update(overrides)
    return EscalationTriggerEvent(**defaults)


# ---------------------------------------------------------------------------
# Fake adapter — conforms to AlertDeliveryTransport Protocol
# ---------------------------------------------------------------------------

class _FakeAdapter:
    """
    In-memory adapter for testing. Honors the Protocol exactly.
    Behavior is configured at construction time so tests are deterministic.
    """

    adapter_kind: str = "webhook"

    def __init__(
        self,
        *,
        transport_id: str = "fake-1",
        enabled: bool = True,
        sla_confirm_seconds: float = 5.0,
        max_attempts: int = 2,
        send_raises=None,
        confirm_raises=None,
        confirm_result: Optional[TransportConfirmation] = None,
    ):
        self.transport_id = transport_id
        self.enabled = enabled
        self._sla = sla_confirm_seconds
        self._max = max_attempts
        self._send_raises = send_raises
        self._confirm_raises = confirm_raises
        self._confirm_result = confirm_result
        self.send_calls: List[Any] = []
        self.confirm_calls: List[Any] = []

    def send(self, event: EscalationTriggerEvent) -> TransportSendHandle:
        self.send_calls.append(event)
        if self._send_raises is not None:
            raise self._send_raises
        return TransportSendHandle(
            transport_id=self.transport_id,
            event_id=event.event_id,
            send_timestamp=_TS_A,
            transport_reference=f"ref-{self.transport_id}",
        )

    def confirm(self, handle: TransportSendHandle, *, timeout_seconds: float) -> TransportConfirmation:
        self.confirm_calls.append(handle)
        if self._confirm_raises is not None:
            raise self._confirm_raises
        if self._confirm_result is not None:
            return self._confirm_result
        return TransportConfirmation(
            transport_id=self.transport_id,
            event_id=handle.event_id,
            confirm_timestamp=_TS_B,
            transport_reference=handle.transport_reference,
            confirmation_detail="ok",
        )

    def describe(self) -> TransportDescriptor:
        return TransportDescriptor(
            transport_id=self.transport_id,
            adapter_kind=self.adapter_kind,
            sla_confirm_seconds=self._sla,
            max_attempts=self._max,
            backoff_policy="exponential 1s-30s (dispatcher-owned)",
        )


def _make_registry_row(
    transport_id: str = "fake-1",
    adapter_kind: str = "webhook",
    enabled: bool = True,
    max_attempts: int = 2,
    priority: int = 1,
) -> Dict[str, Any]:
    return {
        "transport_id": transport_id,
        "adapter_kind": adapter_kind,
        "enabled": enabled,
        "sla_confirm_seconds": 5.0,
        "max_attempts": max_attempts,
        "priority": priority,
        "basis": "Operator policy binding v1.0.",
        "credential_ref": "wq_uni_192://test/cred",
    }


# ---------------------------------------------------------------------------
# 1. Typed failures: constants and exception attributes
# ---------------------------------------------------------------------------

class TestTypedFailureConstants:
    def test_alert_delivery_unconfirmed_constant(self):
        assert ALERT_DELIVERY_UNCONFIRMED == "ALERT_DELIVERY_UNCONFIRMED"

    def test_alert_delivery_unconfirmed_error_attributes(self):
        attempt = AlertDeliveryAttempt(
            transport_id="t1",
            adapter_kind="webhook",
            attempt_number=1,
            send_timestamp=_TS_A,
            outcome="send_error",
            confirm_timestamp=None,
            detail="fail",
        )
        err = AlertDeliveryUnconfirmedError(
            event_id="e1",
            event_class="CLS",
            violation_ref="V1",
            severity="high",
            attempts=(attempt,),
            first_attempt_at=_TS_A,
            last_attempt_at=_TS_B,
            detail="custom detail",
        )
        assert err.failure_type == ALERT_DELIVERY_UNCONFIRMED
        assert err.event_id == "e1"
        assert err.event_class == "CLS"
        assert err.violation_ref == "V1"
        assert err.severity == "high"
        assert len(err.attempts) == 1
        assert err.attempts[0] is attempt
        assert err.detail == "custom detail"

    def test_alert_delivery_unconfirmed_error_default_detail(self):
        err = AlertDeliveryUnconfirmedError(
            event_id="e1",
            event_class="CLS",
            violation_ref="V1",
            severity="high",
            attempts=(),
            first_attempt_at=_TS_A,
            last_attempt_at=_TS_B,
        )
        assert "e1" in err.detail
        assert "CLS" in err.detail


# ---------------------------------------------------------------------------
# 2. Protocol conformance check
# ---------------------------------------------------------------------------

class TestProtocolConformance:
    def test_fake_adapter_is_protocol_instance(self):
        adapter = _FakeAdapter()
        assert isinstance(adapter, AlertDeliveryTransport)

    def test_class_without_confirm_fails_isinstance(self):
        class _BadAdapter:
            transport_id = "x"
            enabled = True
            def send(self, event): ...
            def describe(self): ...

        assert not isinstance(_BadAdapter(), AlertDeliveryTransport)

    def test_class_without_send_fails_isinstance(self):
        class _BadAdapter:
            transport_id = "x"
            enabled = True
            def confirm(self, handle, *, timeout_seconds): ...
            def describe(self): ...

        assert not isinstance(_BadAdapter(), AlertDeliveryTransport)


# ---------------------------------------------------------------------------
# 3. Dataclass construction validation
# ---------------------------------------------------------------------------

class TestTransportSendHandleValidation:
    def test_valid_construction(self):
        h = TransportSendHandle("t1", "e1", _TS_A, "ref")
        assert h.transport_id == "t1"

    def test_empty_transport_id_raises(self):
        with pytest.raises(ValueError, match="transport_id"):
            TransportSendHandle("", "e1", _TS_A, "ref")

    def test_empty_event_id_raises(self):
        with pytest.raises(ValueError, match="event_id"):
            TransportSendHandle("t1", "", _TS_A, "ref")

    def test_empty_send_timestamp_raises(self):
        with pytest.raises(ValueError, match="send_timestamp"):
            TransportSendHandle("t1", "e1", "", "ref")

    def test_empty_transport_reference_raises(self):
        with pytest.raises(ValueError, match="transport_reference"):
            TransportSendHandle("t1", "e1", _TS_A, "")


class TestTransportConfirmationValidation:
    def test_valid_construction(self):
        c = TransportConfirmation("t1", "e1", _TS_B, "ref", "ok")
        assert c.confirmation_detail == "ok"

    def test_empty_transport_id_raises(self):
        with pytest.raises(ValueError):
            TransportConfirmation("", "e1", _TS_B, "ref", "ok")

    def test_empty_event_id_raises(self):
        with pytest.raises(ValueError):
            TransportConfirmation("t1", "", _TS_B, "ref", "ok")

    def test_empty_confirm_timestamp_raises(self):
        with pytest.raises(ValueError):
            TransportConfirmation("t1", "e1", "", "ref", "ok")

    def test_empty_transport_reference_raises(self):
        with pytest.raises(ValueError):
            TransportConfirmation("t1", "e1", _TS_B, "", "ok")

    def test_empty_confirmation_detail_raises(self):
        with pytest.raises(ValueError):
            TransportConfirmation("t1", "e1", _TS_B, "ref", "")


class TestTransportDescriptorValidation:
    def test_valid_construction(self):
        d = TransportDescriptor("t1", "webhook", 5.0, 3, "exponential 1s-30s (dispatcher-owned)")
        assert d.adapter_kind == "webhook"

    def test_empty_transport_id_raises(self):
        with pytest.raises(ValueError):
            TransportDescriptor("", "webhook", 5.0, 3, "exp")

    def test_empty_adapter_kind_raises(self):
        with pytest.raises(ValueError):
            TransportDescriptor("t1", "", 5.0, 3, "exp")

    def test_empty_backoff_policy_raises(self):
        with pytest.raises(ValueError):
            TransportDescriptor("t1", "webhook", 5.0, 3, "")

    def test_zero_sla_raises(self):
        with pytest.raises(ValueError, match="sla_confirm_seconds"):
            TransportDescriptor("t1", "webhook", 0.0, 3, "exp")

    def test_negative_sla_raises(self):
        with pytest.raises(ValueError, match="sla_confirm_seconds"):
            TransportDescriptor("t1", "webhook", -1.0, 3, "exp")

    def test_bool_sla_raises(self):
        with pytest.raises(ValueError, match="sla_confirm_seconds"):
            TransportDescriptor("t1", "webhook", True, 3, "exp")

    def test_zero_max_attempts_raises(self):
        with pytest.raises(ValueError, match="max_attempts"):
            TransportDescriptor("t1", "webhook", 5.0, 0, "exp")

    def test_bool_max_attempts_raises(self):
        with pytest.raises(ValueError, match="max_attempts"):
            TransportDescriptor("t1", "webhook", 5.0, True, "exp")


class TestAlertDeliveryAttemptValidation:
    def test_valid_confirmed_attempt(self):
        a = AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "confirmed", _TS_B, "ok")
        assert a.outcome == "confirmed"

    def test_valid_send_error_attempt(self):
        a = AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "send_error", None, "err")
        assert a.confirm_timestamp is None

    def test_valid_confirm_timeout_attempt(self):
        a = AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "confirm_timeout", None, "err")
        assert a.outcome == "confirm_timeout"

    def test_valid_confirm_error_attempt(self):
        a = AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "confirm_error", None, "err")
        assert a.outcome == "confirm_error"

    def test_empty_transport_id_raises(self):
        with pytest.raises(ValueError):
            AlertDeliveryAttempt("", "webhook", 1, _TS_A, "send_error", None, "err")

    def test_empty_send_timestamp_raises(self):
        with pytest.raises(ValueError):
            AlertDeliveryAttempt("t1", "webhook", 1, "", "send_error", None, "err")

    def test_empty_detail_raises(self):
        with pytest.raises(ValueError):
            AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "send_error", None, "")

    def test_attempt_number_zero_raises(self):
        with pytest.raises(ValueError, match="attempt_number"):
            AlertDeliveryAttempt("t1", "webhook", 0, _TS_A, "send_error", None, "err")

    def test_attempt_number_bool_raises(self):
        with pytest.raises(ValueError, match="attempt_number"):
            AlertDeliveryAttempt("t1", "webhook", True, _TS_A, "send_error", None, "err")

    def test_invalid_outcome_raises(self):
        with pytest.raises(ValueError, match="outcome"):
            AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "bad_outcome", None, "err")

    def test_confirmed_outcome_requires_confirm_timestamp(self):
        with pytest.raises(ValueError, match="confirm_timestamp"):
            AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "confirmed", None, "ok")

    def test_non_confirmed_outcome_must_not_have_confirm_timestamp(self):
        with pytest.raises(ValueError, match="confirm_timestamp"):
            AlertDeliveryAttempt("t1", "webhook", 1, _TS_A, "send_error", _TS_B, "err")


class TestTransportConfigValidation:
    def test_valid_construction(self):
        cfg = TransportConfig(
            transport_id="t1",
            adapter_kind="webhook",
            enabled=True,
            sla_confirm_seconds=5.0,
            max_attempts=3,
            priority=1,
            basis="Policy v1.",
            credential_ref="wq_uni_192://x",
            credentials={"key": "val"},
        )
        assert cfg.transport_id == "t1"

    def test_enabled_must_be_bool(self):
        with pytest.raises(ValueError, match="enabled"):
            TransportConfig("t1", "webhook", "yes", 5.0, 3, 1, "basis", "wq_uni_192://x", {})

    def test_sla_below_1_raises(self):
        with pytest.raises(ValueError, match="sla_confirm_seconds"):
            TransportConfig("t1", "webhook", True, 0.5, 3, 1, "basis", "wq_uni_192://x", {})

    def test_max_attempts_zero_raises(self):
        with pytest.raises(ValueError, match="max_attempts"):
            TransportConfig("t1", "webhook", True, 5.0, 0, 1, "basis", "wq_uni_192://x", {})

    def test_priority_zero_raises(self):
        with pytest.raises(ValueError, match="priority"):
            TransportConfig("t1", "webhook", True, 5.0, 3, 0, "basis", "wq_uni_192://x", {})

    def test_credentials_must_be_dict(self):
        with pytest.raises(ValueError, match="credentials"):
            TransportConfig("t1", "webhook", True, 5.0, 3, 1, "basis", "wq_uni_192://x", "secret")


# ---------------------------------------------------------------------------
# 4. Registry loader
# ---------------------------------------------------------------------------

def _write_registry(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "alert_transport_registry.yaml"
    p.write_text(content, encoding="utf-8")
    return p


VALID_REGISTRY_YAML = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "Operator binding v1."
    credential_ref: "wq_uni_192://test/webhook"
  - transport_id: "pd-1"
    adapter_kind: "pagerduty"
    enabled: true
    sla_confirm_seconds: 15
    max_attempts: 2
    priority: 2
    basis: "Operator binding v1."
    credential_ref: "wq_uni_192://test/pagerduty"
  - transport_id: "og-1"
    adapter_kind: "opsgenie"
    enabled: false
    sla_confirm_seconds: 20
    max_attempts: 1
    priority: 3
    basis: "Operator binding v1."
    credential_ref: "wq_uni_192://test/opsgenie"
"""


class TestRegistryLoader:
    def test_valid_three_entry_registry_loads(self, tmp_path):
        path = _write_registry(tmp_path, VALID_REGISTRY_YAML)
        rows = load_alert_transport_registry(path=path)
        assert len(rows) == 3
        assert rows[0]["transport_id"] == "wh-1"
        assert rows[2]["transport_id"] == "og-1"

    def test_missing_file_raises_transport_registry_error(self, tmp_path):
        path = tmp_path / "nonexistent.yaml"
        with pytest.raises(TransportRegistryError, match="not found"):
            load_alert_transport_registry(path=path)

    def test_empty_file_returns_empty_list(self, tmp_path):
        path = _write_registry(tmp_path, "")
        rows = load_alert_transport_registry(path=path)
        assert rows == []

    def test_empty_alert_transport_registry_list_returns_empty(self, tmp_path):
        yaml_content = 'schema_version: "1.0"\nalert_transport_registry: []\n'
        path = _write_registry(tmp_path, yaml_content)
        rows = load_alert_transport_registry(path=path)
        assert rows == []

    def test_missing_schema_version_raises(self, tmp_path):
        yaml_content = "alert_transport_registry: []\n"
        path = _write_registry(tmp_path, yaml_content)
        with pytest.raises(TransportRegistryError, match="schema_version"):
            load_alert_transport_registry(path=path)

    def test_unsupported_schema_version_raises(self, tmp_path):
        yaml_content = 'schema_version: "9.9"\nalert_transport_registry: []\n'
        path = _write_registry(tmp_path, yaml_content)
        with pytest.raises(TransportRegistryError, match="unsupported"):
            load_alert_transport_registry(path=path)

    def test_non_mapping_top_level_raises(self, tmp_path):
        path = _write_registry(tmp_path, "- item1\n- item2\n")
        with pytest.raises(TransportRegistryError):
            load_alert_transport_registry(path=path)

    def test_missing_registry_key_raises(self, tmp_path):
        path = _write_registry(tmp_path, 'schema_version: "1.0"\nother_key: []\n')
        with pytest.raises(TransportRegistryError, match="alert_transport_registry"):
            load_alert_transport_registry(path=path)

    def test_registry_value_not_list_raises(self, tmp_path):
        path = _write_registry(tmp_path, 'schema_version: "1.0"\nalert_transport_registry: "string"\n')
        with pytest.raises(TransportRegistryError, match="list"):
            load_alert_transport_registry(path=path)

    def test_malformed_yaml_raises(self, tmp_path):
        path = _write_registry(tmp_path, "key: [\n  bad yaml\n")
        with pytest.raises(TransportRegistryError, match="Malformed yaml"):
            load_alert_transport_registry(path=path)

    def test_entry_missing_enabled_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="enabled"):
            load_alert_transport_registry(path=path)

    def test_entry_enabled_non_bool_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: "yes"
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="enabled"):
            load_alert_transport_registry(path=path)

    def test_unknown_adapter_kind_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "unknown_kind"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="adapter_kind"):
            load_alert_transport_registry(path=path)

    def test_embedded_credential_password_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://password=secret"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="credential material"):
            load_alert_transport_registry(path=path)

    def test_credential_ref_wrong_scheme_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "https://example.com/secret"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="scheme"):
            load_alert_transport_registry(path=path)

    def test_speculative_basis_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "derived from operator settings"
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="speculative"):
            load_alert_transport_registry(path=path)

    def test_empty_basis_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: ""
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="non-empty"):
            load_alert_transport_registry(path=path)

    def test_duplicate_transport_id_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
  - transport_id: "wh-1"
    adapter_kind: "pagerduty"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 2
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/pagerduty"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="Duplicate"):
            load_alert_transport_registry(path=path)

    def test_entry_not_mapping_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - "just a string"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="mapping"):
            load_alert_transport_registry(path=path)

    def test_forbidden_adapter_field_webhook_url_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
    webhook_url: "https://example.com/hook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="webhook_url"):
            load_alert_transport_registry(path=path)

    def test_sla_below_1_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 0.5
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="sla_confirm_seconds"):
            load_alert_transport_registry(path=path)

    def test_max_attempts_zero_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 0
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="max_attempts"):
            load_alert_transport_registry(path=path)

    def test_priority_zero_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 0
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="priority"):
            load_alert_transport_registry(path=path)

    def test_empty_transport_id_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: ""
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="transport_id"):
            load_alert_transport_registry(path=path)

    def test_empty_adapter_kind_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: ""
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: "wq_uni_192://test/webhook"
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="adapter_kind"):
            load_alert_transport_registry(path=path)

    def test_empty_credential_ref_raises(self, tmp_path):
        content = """\
schema_version: "1.0"
alert_transport_registry:
  - transport_id: "wh-1"
    adapter_kind: "webhook"
    enabled: true
    sla_confirm_seconds: 10
    max_attempts: 3
    priority: 1
    basis: "binding v1."
    credential_ref: ""
"""
        path = _write_registry(tmp_path, content)
        with pytest.raises(TransportRegistryError, match="credential_ref"):
            load_alert_transport_registry(path=path)


# ---------------------------------------------------------------------------
# 5. build_transports_from_registry
# ---------------------------------------------------------------------------

class TestBuildTransportsFromRegistry:
    def test_credential_resolver_unavailable_raises_registry_error(self):
        rows = [_make_registry_row()]
        with pytest.raises(TransportRegistryError, match="Credential resolution"):
            build_transports_from_registry(rows)

    def test_unknown_adapter_kind_raises_registry_error(self):
        # Patch credential resolver to succeed so we get to factory lookup
        rows = [_make_registry_row(adapter_kind="webhook")]
        rows[0] = dict(rows[0])
        rows[0]["adapter_kind"] = "nonexistent"

        from src.protocols.runtime.compliance.invariant.transports.credential_resolver import (
            resolve_credential_reference,
        )
        with patch(
            "runtime.compliance.invariant.alert_delivery_transport.resolve_credential_reference",
            return_value={"key": "val"},
        ):
            with patch(
                "runtime.compliance.invariant.alert_delivery_transport.get_adapter_factory",
                side_effect=UnknownAdapterKind("unknown"),
            ):
                with pytest.raises(TransportRegistryError, match="Adapter factory"):
                    build_transports_from_registry(rows)

    def test_non_conformant_adapter_raises_registry_error(self):
        rows = [_make_registry_row()]
        with patch(
            "runtime.compliance.invariant.alert_delivery_transport.resolve_credential_reference",
            return_value={"key": "val"},
        ):
            # Factory returns a non-Protocol object
            with patch(
                "runtime.compliance.invariant.alert_delivery_transport.get_adapter_factory",
                return_value=lambda cfg: object(),
            ):
                with pytest.raises(TransportRegistryError, match="does not conform"):
                    build_transports_from_registry(rows)

    def test_conformant_adapter_is_returned(self):
        rows = [_make_registry_row()]
        with patch(
            "runtime.compliance.invariant.alert_delivery_transport.resolve_credential_reference",
            return_value={"key": "val"},
        ):
            with patch(
                "runtime.compliance.invariant.alert_delivery_transport.get_adapter_factory",
                return_value=lambda cfg: _FakeAdapter(transport_id=cfg.transport_id),
            ):
                result = build_transports_from_registry(rows)
        assert len(result) == 1
        assert result[0].transport_id == "fake-1"


# ---------------------------------------------------------------------------
# 6. _sorted_eligible_transports helper
# ---------------------------------------------------------------------------

class TestSortedEligibleTransports:
    def test_disabled_adapter_excluded(self):
        adapter = _FakeAdapter(transport_id="t1", enabled=False)
        row = _make_registry_row("t1", enabled=True)
        result = _sorted_eligible_transports([adapter], [row])
        assert result == []

    def test_disabled_in_row_excluded(self):
        adapter = _FakeAdapter(transport_id="t1", enabled=True)
        row = _make_registry_row("t1", enabled=False)
        result = _sorted_eligible_transports([adapter], [row])
        assert result == []

    def test_priority_ordering(self):
        a1 = _FakeAdapter(transport_id="t1")
        a2 = _FakeAdapter(transport_id="t2")
        rows = [
            _make_registry_row("t1", priority=2),
            _make_registry_row("t2", priority=1),
        ]
        result = _sorted_eligible_transports([a1, a2], rows)
        assert result[0][0].transport_id == "t2"
        assert result[1][0].transport_id == "t1"

    def test_adapter_without_registry_row_excluded(self):
        adapter = _FakeAdapter(transport_id="t1")
        result = _sorted_eligible_transports([adapter], [])
        assert result == []


# ---------------------------------------------------------------------------
# 7. Happy path — single transport, confirms on first attempt
# ---------------------------------------------------------------------------

class TestHappyPathSingleTransport:
    def test_returns_transport_confirmation(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()
        adapter = _FakeAdapter(transport_id="t1")
        rows = [_make_registry_row("t1")]

        result = dispatch_alert(
            event=event,
            transports=[adapter],
            registry_entries=rows,
            event_log=log,
            now_fn=lambda: _TS_A,
            event_id_fn=lambda: "sub-evt-1",
        )
        assert isinstance(result, TransportConfirmation)
        assert result.transport_id == "t1"

    def test_emits_alert_dispatched_and_alert_confirmed(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event(event_id="evt-happy")
        adapter = _FakeAdapter(transport_id="t1")
        rows = [_make_registry_row("t1")]

        dispatch_alert(
            event=event,
            transports=[adapter],
            registry_entries=rows,
            event_log=log,
            now_fn=lambda: _TS_A,
        )

        events = log.get_events()
        event_types = [e.event_type for e in events]
        assert EventType.alert_dispatched.value in event_types
        assert EventType.alert_confirmed.value in event_types
        assert EventType.alert_delivery_failed.value not in event_types
        assert EventType.alert_delivery_unconfirmed.value not in event_types

    def test_event_is_frozen_and_unchanged_after_dispatch(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event(event_id="frozen-check")
        original_id = event.event_id
        adapter = _FakeAdapter()
        rows = [_make_registry_row()]

        dispatch_alert(
            event=event,
            transports=[adapter],
            registry_entries=rows,
            event_log=log,
        )
        # Frozen dataclass — identity and field equality
        assert event.event_id == original_id


# ---------------------------------------------------------------------------
# 8. Send error retry
# ---------------------------------------------------------------------------

class TestSendErrorRetry:
    def test_send_error_is_retried_then_falls_to_next_transport(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        # Transport 1: always raises TransportSendError
        adapter1 = _FakeAdapter(transport_id="t1", max_attempts=2, send_raises=TransportSendError("fail"))
        # Transport 2: succeeds
        adapter2 = _FakeAdapter(transport_id="t2")

        rows = [
            _make_registry_row("t1", priority=1, max_attempts=2),
            _make_registry_row("t2", priority=2),
        ]

        result = dispatch_alert(
            event=event,
            transports=[adapter1, adapter2],
            registry_entries=rows,
            event_log=log,
        )

        assert result.transport_id == "t2"
        # t1 should have been attempted twice (max_attempts cap=2)
        assert len(adapter1.send_calls) == 2

    def test_send_error_logs_alert_delivery_failed(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()
        adapter1 = _FakeAdapter(transport_id="t1", max_attempts=1, send_raises=TransportSendError("fail"))
        adapter2 = _FakeAdapter(transport_id="t2")

        rows = [
            _make_registry_row("t1", priority=1, max_attempts=1),
            _make_registry_row("t2", priority=2),
        ]

        dispatch_alert(
            event=event,
            transports=[adapter1, adapter2],
            registry_entries=rows,
            event_log=log,
        )

        events = log.get_events()
        types = [e.event_type for e in events]
        assert EventType.alert_delivery_failed.value in types


# ---------------------------------------------------------------------------
# 9. Confirm timeout retry
# ---------------------------------------------------------------------------

class TestConfirmTimeoutRetry:
    def test_confirm_timeout_is_retried(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        confirm_responses = [TransportConfirmTimeout("timeout"), None]
        call_count = {"n": 0}

        def _confirm_side_effect(handle, *, timeout_seconds):
            n = call_count["n"]
            call_count["n"] += 1
            if isinstance(confirm_responses[n], Exception):
                raise confirm_responses[n]
            return TransportConfirmation(
                transport_id="t1",
                event_id=handle.event_id,
                confirm_timestamp=_TS_B,
                transport_reference="ref",
                confirmation_detail="ok",
            )

        adapter = _FakeAdapter(transport_id="t1", max_attempts=3)
        adapter.confirm = _confirm_side_effect

        rows = [_make_registry_row("t1", max_attempts=3)]

        result = dispatch_alert(
            event=event,
            transports=[adapter],
            registry_entries=rows,
            event_log=log,
        )
        assert isinstance(result, TransportConfirmation)
        assert call_count["n"] == 2


# ---------------------------------------------------------------------------
# 10. Confirm error — terminal for that transport
# ---------------------------------------------------------------------------

class TestConfirmError:
    def test_confirm_error_breaks_loop_and_moves_to_next(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        adapter1 = _FakeAdapter(
            transport_id="t1",
            max_attempts=3,
            confirm_raises=TransportConfirmError("terminal"),
        )
        adapter2 = _FakeAdapter(transport_id="t2")

        rows = [
            _make_registry_row("t1", priority=1, max_attempts=3),
            _make_registry_row("t2", priority=2),
        ]

        result = dispatch_alert(
            event=event,
            transports=[adapter1, adapter2],
            registry_entries=rows,
            event_log=log,
        )

        # confirm_error is non-retriable — t1 send is called exactly once
        assert len(adapter1.send_calls) == 1
        assert result.transport_id == "t2"

    def test_confirm_error_logs_alert_delivery_failed(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        adapter1 = _FakeAdapter(
            transport_id="t1",
            max_attempts=3,
            confirm_raises=TransportConfirmError("terminal"),
        )
        adapter2 = _FakeAdapter(transport_id="t2")

        rows = [
            _make_registry_row("t1", priority=1, max_attempts=3),
            _make_registry_row("t2", priority=2),
        ]

        dispatch_alert(
            event=event,
            transports=[adapter1, adapter2],
            registry_entries=rows,
            event_log=log,
        )

        events = log.get_events()
        types = [e.event_type for e in events]
        assert EventType.alert_delivery_failed.value in types


# ---------------------------------------------------------------------------
# 11. Priority failover happy path
# ---------------------------------------------------------------------------

class TestPriorityFailoverHappyPath:
    def test_priority_1_fails_priority_2_confirms(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        adapter1 = _FakeAdapter(transport_id="t1", send_raises=TransportSendError("fail"), max_attempts=1)
        adapter2 = _FakeAdapter(transport_id="t2")

        rows = [
            _make_registry_row("t1", priority=1, max_attempts=1),
            _make_registry_row("t2", priority=2),
        ]

        result = dispatch_alert(
            event=event,
            transports=[adapter1, adapter2],
            registry_entries=rows,
            event_log=log,
        )

        assert result.transport_id == "t2"

        events = log.get_events()
        types = [e.event_type for e in events]
        assert types.count(EventType.alert_delivery_failed.value) == 1
        assert types.count(EventType.alert_confirmed.value) == 1


# ---------------------------------------------------------------------------
# 12. Total exhaustion — typed failure
# ---------------------------------------------------------------------------

class TestTotalExhaustion:
    def test_all_transports_exhausted_raises_alert_delivery_unconfirmed_error(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event(event_id="exhaust-test", severity="high")

        adapter1 = _FakeAdapter(transport_id="t1", max_attempts=1,
                                confirm_raises=TransportConfirmTimeout("timeout"))
        adapter2 = _FakeAdapter(transport_id="t2", max_attempts=1,
                                confirm_raises=TransportConfirmTimeout("timeout"))

        rows = [
            _make_registry_row("t1", priority=1, max_attempts=1),
            _make_registry_row("t2", priority=2, max_attempts=1),
        ]

        with pytest.raises(AlertDeliveryUnconfirmedError) as exc_info:
            dispatch_alert(
                event=event,
                transports=[adapter1, adapter2],
                registry_entries=rows,
                event_log=log,
                secondary_escalation_args=None,
            )

        err = exc_info.value
        assert err.failure_type == ALERT_DELIVERY_UNCONFIRMED
        assert err.event_id == "exhaust-test"
        assert err.severity == "high"
        assert len(err.attempts) == 2  # one per transport

    def test_attempts_tuple_covers_each_transport(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        adapter1 = _FakeAdapter(transport_id="t1", max_attempts=2,
                                confirm_raises=TransportConfirmTimeout("timeout"))
        rows = [_make_registry_row("t1", priority=1, max_attempts=2)]

        with pytest.raises(AlertDeliveryUnconfirmedError) as exc_info:
            dispatch_alert(
                event=event,
                transports=[adapter1],
                registry_entries=rows,
                event_log=log,
                secondary_escalation_args=None,
            )

        assert len(exc_info.value.attempts) == 2

    def test_alert_delivery_unconfirmed_emitted_to_log(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()
        adapter = _FakeAdapter(transport_id="t1", max_attempts=1,
                               confirm_raises=TransportConfirmTimeout("timeout"))
        rows = [_make_registry_row("t1", priority=1, max_attempts=1)]

        with pytest.raises(AlertDeliveryUnconfirmedError):
            dispatch_alert(
                event=event,
                transports=[adapter],
                registry_entries=rows,
                event_log=log,
                secondary_escalation_args=None,
            )

        events = log.get_events()
        types = [e.event_type for e in events]
        assert EventType.alert_delivery_unconfirmed.value in types

    def test_no_enabled_transports_raises_immediately(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        with pytest.raises(AlertDeliveryUnconfirmedError):
            dispatch_alert(
                event=event,
                transports=[],
                registry_entries=[],
                event_log=log,
                secondary_escalation_args=None,
            )


# ---------------------------------------------------------------------------
# 13. Dispatcher max attempts cap (_DISPATCHER_MAX_ATTEMPTS_CAP = 5)
# ---------------------------------------------------------------------------

class TestDispatcherMaxAttemptsCap:
    def test_max_attempts_capped_at_5(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        # Registry says max_attempts=10 but cap is 5
        adapter = _FakeAdapter(transport_id="t1", max_attempts=10,
                               send_raises=TransportSendError("fail"))
        rows = [_make_registry_row("t1", priority=1, max_attempts=10)]

        with pytest.raises(AlertDeliveryUnconfirmedError):
            dispatch_alert(
                event=event,
                transports=[adapter],
                registry_entries=rows,
                event_log=log,
                secondary_escalation_args=None,
            )

        assert len(adapter.send_calls) == 5


# ---------------------------------------------------------------------------
# 14. Region/jurisdiction validation
# ---------------------------------------------------------------------------

class TestRegionJurisdictionValidation:
    def test_empty_region_raises_value_error(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        with pytest.raises(ValueError, match="region"):
            dispatch_alert(
                event=event,
                transports=[],
                registry_entries=[],
                event_log=log,
                region="",
            )

    def test_empty_jurisdiction_raises_value_error(self, tmp_path):
        log = _make_log(tmp_path)
        event = _make_event()

        with pytest.raises(ValueError, match="jurisdiction"):
            dispatch_alert(
                event=event,
                transports=[],
                registry_entries=[],
                event_log=log,
                jurisdiction="",
            )


# ---------------------------------------------------------------------------
# 15. Secondary escalation path
# ---------------------------------------------------------------------------

class TestSecondaryEscalation:
    def test_secondary_escalation_none_logs_unrecoverable(self, tmp_path):
        """When secondary_escalation_args is None, the system logs
        alert_delivery_unconfirmed_unrecoverable via system_log and raises."""
        log = _make_log(tmp_path)
        event = _make_event()
        adapter = _FakeAdapter(transport_id="t1", max_attempts=1,
                               confirm_raises=TransportConfirmTimeout("timeout"))
        rows = [_make_registry_row("t1", priority=1, max_attempts=1)]

        with pytest.raises(AlertDeliveryUnconfirmedError):
            dispatch_alert(
                event=event,
                transports=[adapter],
                registry_entries=rows,
                event_log=log,
                secondary_escalation_args=None,
            )

        events = log.get_events()
        system_logs = [e for e in events if e.event_type == EventType.system_log.value]
        reasons = [e.payload.get("reason", "") for e in system_logs]
        assert any("alert_delivery_unconfirmed_unrecoverable" in r for r in reasons)

    def test_secondary_escalation_failure_logs_unrecoverable_and_re_raises_original(self, tmp_path):
        """When secondary emit_escalation_trigger raises, the original
        AlertDeliveryUnconfirmedError is re-raised."""
        log = _make_log(tmp_path)
        event = _make_event()
        adapter = _FakeAdapter(transport_id="t1", max_attempts=1,
                               confirm_raises=TransportConfirmTimeout("timeout"))
        rows = [_make_registry_row("t1", priority=1, max_attempts=1)]

        sec_args = {
            "consequence_owner": "Engineering",
            "accountable_role": "Engineering",
        }

        # emit_escalation_trigger will fail because there's no operator role binding
        with pytest.raises(AlertDeliveryUnconfirmedError):
            dispatch_alert(
                event=event,
                transports=[adapter],
                registry_entries=rows,
                event_log=log,
                secondary_escalation_args=sec_args,
            )

        events = log.get_events()
        system_logs = [e for e in events if e.event_type == EventType.system_log.value]
        reasons = [e.payload.get("reason", "") for e in system_logs]
        assert any("alert_delivery_unconfirmed_unrecoverable" in r for r in reasons)

    def test_secondary_escalation_succeeds_then_raises_original(self, tmp_path):
        """When emit_escalation_trigger succeeds (mocked), the original
        AlertDeliveryUnconfirmedError is still raised (fail-loud contract §3.5)."""
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import _handle_total_failure
        import runtime.compliance.invariant.alert_delivery_transport as adt_module

        log = _make_log(tmp_path)
        event = _make_event()

        sec_args = {
            "consequence_owner": "Engineering",
            "accountable_role": "Engineering",
        }

        with patch.object(adt_module, "emit_escalation_trigger", return_value=None) as mock_emit:
            with pytest.raises(AlertDeliveryUnconfirmedError):
                _handle_total_failure(
                    event=event,
                    attempts=(),
                    first_attempt_at=_TS_A,
                    last_attempt_at=_TS_A,
                    event_log=log,
                    secondary_escalation_args=sec_args,
                    sequence=0,
                    now_fn=lambda: _TS_A,
                    event_id_fn=None,
                    depth=0,
                    region="US-CA",
                    jurisdiction="US-CA",
                    detail="secondary succeeds path",
                )
            mock_emit.assert_called_once()

    def test_depth_bound_reached_logs_unrecoverable(self, tmp_path):
        """When _depth >= 1 (_SECONDARY_ESCALATION_DEPTH_BOUND), system logs
        unrecoverable and raises without calling emit_escalation_trigger."""
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import _handle_total_failure

        log = _make_log(tmp_path)
        event = _make_event()
        now_fn = lambda: _TS_A

        with pytest.raises(AlertDeliveryUnconfirmedError):
            _handle_total_failure(
                event=event,
                attempts=(),
                first_attempt_at=_TS_A,
                last_attempt_at=_TS_A,
                event_log=log,
                secondary_escalation_args={"consequence_owner": "Engineering", "accountable_role": "Engineering"},
                sequence=0,
                now_fn=now_fn,
                event_id_fn=None,
                depth=1,  # at bound
                region="US-CA",
                jurisdiction="US-CA",
                detail="at depth bound",
            )

        events = log.get_events()
        system_logs = [e for e in events if e.event_type == EventType.system_log.value]
        reasons = [e.payload.get("reason", "") for e in system_logs]
        assert any("alert_delivery_unconfirmed_unrecoverable" in r for r in reasons)


# ---------------------------------------------------------------------------
# 16. record_transport_state_change
# ---------------------------------------------------------------------------

class TestRecordTransportStateChange:
    def _make_transport(self, enabled: bool = True) -> _FakeAdapter:
        return _FakeAdapter(transport_id="t-audit", enabled=enabled)

    def test_disable_emits_alert_transport_disabled(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        record_transport_state_change(
            transport=transport,
            new_state=False,
            mutation_actor="Engineering",
            mutation_basis="Scheduled rotation per compliance policy.",
            event_log=log,
            trace_id="trace-1",
            turn_number=0,
            now_fn=lambda: _TS_A,
        )

        assert transport.enabled is False
        events = log.get_events()
        types = [e.event_type for e in events]
        assert EventType.alert_transport_disabled.value in types

    def test_enable_emits_alert_transport_enabled(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=False)

        record_transport_state_change(
            transport=transport,
            new_state=True,
            mutation_actor="Engineering",
            mutation_basis="Restored after maintenance window.",
            event_log=log,
            trace_id="trace-1",
            turn_number=0,
            now_fn=lambda: _TS_A,
        )

        assert transport.enabled is True
        events = log.get_events()
        types = [e.event_type for e in events]
        assert EventType.alert_transport_enabled.value in types

    def test_noop_flip_rejected(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        with pytest.raises(ValueError, match="no-op"):
            record_transport_state_change(
                transport=transport,
                new_state=True,  # same as prior
                mutation_actor="Engineering",
                mutation_basis="Policy basis.",
                event_log=log,
                trace_id="trace-1",
                turn_number=0,
            )

    def test_invalid_mutation_actor_rejected(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        with pytest.raises(ValueError, match="mutation_actor"):
            record_transport_state_change(
                transport=transport,
                new_state=False,
                mutation_actor="not-a-valid-role-xyz",
                mutation_basis="Policy basis.",
                event_log=log,
                trace_id="trace-1",
                turn_number=0,
            )

    def test_speculative_mutation_basis_rejected(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        with pytest.raises(ValueError, match="speculative"):
            record_transport_state_change(
                transport=transport,
                new_state=False,
                mutation_actor="Engineering",
                mutation_basis="probably needs disabling",
                event_log=log,
                trace_id="trace-1",
                turn_number=0,
            )

    def test_empty_mutation_basis_rejected(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        with pytest.raises(ValueError, match="mutation_basis"):
            record_transport_state_change(
                transport=transport,
                new_state=False,
                mutation_actor="Engineering",
                mutation_basis="",
                event_log=log,
                trace_id="trace-1",
                turn_number=0,
            )

    def test_non_bool_new_state_rejected(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        with pytest.raises(ValueError, match="new_state"):
            record_transport_state_change(
                transport=transport,
                new_state="false",  # type: ignore
                mutation_actor="Engineering",
                mutation_basis="Policy basis.",
                event_log=log,
                trace_id="trace-1",
                turn_number=0,
            )

    def test_empty_region_rejected(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        with pytest.raises(ValueError, match="region"):
            record_transport_state_change(
                transport=transport,
                new_state=False,
                mutation_actor="Engineering",
                mutation_basis="Policy basis.",
                event_log=log,
                trace_id="trace-1",
                turn_number=0,
                region="",
            )

    def test_empty_jurisdiction_rejected(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        with pytest.raises(ValueError, match="jurisdiction"):
            record_transport_state_change(
                transport=transport,
                new_state=False,
                mutation_actor="Engineering",
                mutation_basis="Policy basis.",
                event_log=log,
                trace_id="trace-1",
                turn_number=0,
                jurisdiction="",
            )

    def test_flip_true_then_false_produces_two_ordered_events(self, tmp_path):
        log = _make_log(tmp_path)
        transport = self._make_transport(enabled=True)

        record_transport_state_change(
            transport=transport,
            new_state=False,
            mutation_actor="Engineering",
            mutation_basis="Maintenance required.",
            event_log=log,
            trace_id="trace-1",
            turn_number=0,
        )
        record_transport_state_change(
            transport=transport,
            new_state=True,
            mutation_actor="Engineering",
            mutation_basis="Restored after maintenance.",
            event_log=log,
            trace_id="trace-1",
            turn_number=0,
        )

        events = log.get_events()
        types = [e.event_type for e in events]
        assert types[0] == EventType.alert_transport_disabled.value
        assert types[1] == EventType.alert_transport_enabled.value


# ---------------------------------------------------------------------------
# 17. _RegionBindingEventLogProxy
# ---------------------------------------------------------------------------

class TestRegionBindingEventLogProxy:
    def test_proxy_injects_region_and_jurisdiction(self, tmp_path):
        inner = MagicMock()
        inner.append_event.return_value = "evt-id-1"
        proxy = _RegionBindingEventLogProxy(inner, region="EU-DE", jurisdiction="EU-DE")

        proxy.append_event(
            trace_id="t1",
            turn_number=0,
            sequence=0,
            event_type=EventType.system_log.value,
            payload={"msg": "test"},
        )

        inner.append_event.assert_called_once()
        call_kwargs = inner.append_event.call_args[1]
        assert call_kwargs["region"] == "EU-DE"
        assert call_kwargs["jurisdiction"] == "EU-DE"

    def test_proxy_caller_region_overrides_default(self, tmp_path):
        inner = MagicMock()
        inner.append_event.return_value = "evt-id-2"
        proxy = _RegionBindingEventLogProxy(inner, region="EU-DE", jurisdiction="EU-DE")

        proxy.append_event(
            trace_id="t1",
            turn_number=0,
            sequence=0,
            event_type=EventType.system_log.value,
            payload={"msg": "test"},
            region="US-CA",
            jurisdiction="US-CA",
        )

        call_kwargs = inner.append_event.call_args[1]
        assert call_kwargs["region"] == "US-CA"

    def test_proxy_get_events_delegates(self, tmp_path):
        inner = _make_log(tmp_path)
        proxy = _RegionBindingEventLogProxy(inner, region="EU-DE", jurisdiction="EU-DE")
        assert proxy.get_events() == inner.get_events()

    def test_proxy_getattr_delegates_to_inner(self, tmp_path):
        inner = _make_log(tmp_path)
        proxy = _RegionBindingEventLogProxy(inner, region="EU-DE", jurisdiction="EU-DE")
        # Access an attribute only on the inner object
        assert proxy._log_path == inner._log_path


# ---------------------------------------------------------------------------
# 18. Helper functions
# ---------------------------------------------------------------------------

class TestHelperFunctions:
    def test_is_speculative_empty_string(self):
        assert _is_speculative("") is True

    def test_is_speculative_matches_pattern(self):
        assert _is_speculative("probably correct") is True
        assert _is_speculative("derived from policy") is True

    def test_is_speculative_clean_string(self):
        assert _is_speculative("Operator binding per contract v1.") is False

    def test_parse_iso_with_z_suffix(self):
        dt = _parse_iso("2026-01-01T00:00:00Z")
        assert dt.tzinfo is not None

    def test_parse_iso_with_offset(self):
        dt = _parse_iso("2026-01-01T00:00:00+00:00")
        assert dt.tzinfo is not None

    def test_latency_seconds_positive(self):
        lat = _latency_seconds("2026-01-01T00:00:00+00:00", "2026-01-01T00:01:00+00:00")
        assert lat == 60.0

    def test_default_now_returns_iso_string(self):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import _default_now
        ts = _default_now()
        assert isinstance(ts, str)
        assert "T" in ts

    def test_default_event_id_returns_uuid_string(self):
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import _default_event_id
        eid = _default_event_id()
        assert isinstance(eid, str)
        assert len(eid) == 36  # UUID4 string length


# ---------------------------------------------------------------------------
# 19. Credential resolver
# ---------------------------------------------------------------------------

class TestCredentialResolver:
    def test_credential_scheme_constant(self):
        assert CREDENTIAL_SCHEME == "wq_uni_192://"

    def test_none_ref_raises_malformed(self):
        with pytest.raises(MalformedCredentialReference):
            resolve_credential_reference("")  # type: ignore

    def test_non_wq_uni_192_scheme_raises_unsupported(self):
        with pytest.raises(UnsupportedCredentialScheme):
            resolve_credential_reference("https://example.com/secret")

    def test_wq_uni_192_scheme_raises_unavailable(self):
        with pytest.raises(CredentialResolverUnavailable):
            resolve_credential_reference("wq_uni_192://my/cred")

    def test_all_errors_are_subclasses_of_credential_resolver_error(self):
        assert issubclass(CredentialResolverUnavailable, CredentialResolverError)
        assert issubclass(UnsupportedCredentialScheme, CredentialResolverError)
        assert issubclass(MalformedCredentialReference, CredentialResolverError)


# ---------------------------------------------------------------------------
# 20. Adapter constructors — WebhookAdapter, PagerDutyAdapter, OpsgenieAdapter
# ---------------------------------------------------------------------------

class TestWebhookAdapterConstruction:
    def test_build_creates_instance(self):
        cfg = TransportConfig(
            transport_id="wh-test",
            adapter_kind="webhook",
            enabled=True,
            sla_confirm_seconds=10.0,
            max_attempts=3,
            priority=1,
            basis="Policy v1.",
            credential_ref="wq_uni_192://wh",
            credentials={"webhook_url": "https://example.com/hook"},
        )
        adapter = WebhookAdapter.build(cfg)
        assert adapter.transport_id == "wh-test"
        assert adapter.enabled is True

    def test_describe_returns_descriptor(self):
        adapter = WebhookAdapter(
            transport_id="wh-test",
            enabled=True,
            sla_confirm_seconds=10.0,
            max_attempts=3,
            credentials={},
        )
        desc = adapter.describe()
        assert isinstance(desc, TransportDescriptor)
        assert desc.adapter_kind == "webhook"

    def test_empty_transport_id_raises(self):
        with pytest.raises(ValueError, match="transport_id"):
            WebhookAdapter(transport_id="", enabled=True, sla_confirm_seconds=10.0,
                           max_attempts=3, credentials={})

    def test_non_bool_enabled_raises(self):
        with pytest.raises(ValueError, match="enabled"):
            WebhookAdapter(transport_id="t1", enabled="yes", sla_confirm_seconds=10.0,
                           max_attempts=3, credentials={})


class TestPagerDutyAdapterConstruction:
    def test_build_creates_instance(self):
        cfg = TransportConfig(
            transport_id="pd-test",
            adapter_kind="pagerduty",
            enabled=True,
            sla_confirm_seconds=10.0,
            max_attempts=3,
            priority=1,
            basis="Policy v1.",
            credential_ref="wq_uni_192://pd",
            credentials={"routing_key": "abc123"},
        )
        adapter = PagerDutyAdapter.build(cfg)
        assert adapter.transport_id == "pd-test"

    def test_describe_returns_descriptor(self):
        adapter = PagerDutyAdapter(
            transport_id="pd-test",
            enabled=True,
            sla_confirm_seconds=10.0,
            max_attempts=3,
            credentials={},
        )
        desc = adapter.describe()
        assert desc.adapter_kind == "pagerduty"

    def test_empty_transport_id_raises(self):
        with pytest.raises(ValueError, match="transport_id"):
            PagerDutyAdapter(transport_id="", enabled=True, sla_confirm_seconds=10.0,
                             max_attempts=3, credentials={})

    def test_non_bool_enabled_raises(self):
        with pytest.raises(ValueError, match="enabled"):
            PagerDutyAdapter(transport_id="t1", enabled="yes", sla_confirm_seconds=10.0,
                             max_attempts=3, credentials={})


class TestOpsgenieAdapterConstruction:
    def test_build_creates_instance(self):
        cfg = TransportConfig(
            transport_id="og-test",
            adapter_kind="opsgenie",
            enabled=True,
            sla_confirm_seconds=10.0,
            max_attempts=3,
            priority=1,
            basis="Policy v1.",
            credential_ref="wq_uni_192://og",
            credentials={"api_key": "xyz"},
        )
        adapter = OpsgenieAdapter.build(cfg)
        assert adapter.transport_id == "og-test"

    def test_describe_returns_descriptor(self):
        adapter = OpsgenieAdapter(
            transport_id="og-test",
            enabled=True,
            sla_confirm_seconds=10.0,
            max_attempts=3,
            credentials={},
        )
        desc = adapter.describe()
        assert desc.adapter_kind == "opsgenie"

    def test_empty_transport_id_raises(self):
        with pytest.raises(ValueError, match="transport_id"):
            OpsgenieAdapter(transport_id="", enabled=True, sla_confirm_seconds=10.0,
                            max_attempts=3, credentials={})

    def test_non_bool_enabled_raises(self):
        with pytest.raises(ValueError, match="enabled"):
            OpsgenieAdapter(transport_id="t1", enabled="yes", sla_confirm_seconds=10.0,
                            max_attempts=3, credentials={})


# ---------------------------------------------------------------------------
# 21. Transports __init__ — factory registry
# ---------------------------------------------------------------------------

class TestTransportsInit:
    def test_supported_adapter_kinds_returns_three(self):
        kinds = supported_adapter_kinds()
        assert kinds == frozenset({"webhook", "pagerduty", "opsgenie"})

    def test_get_adapter_factory_webhook(self):
        factory = get_adapter_factory("webhook")
        assert factory == WebhookAdapter.build

    def test_get_adapter_factory_pagerduty(self):
        factory = get_adapter_factory("pagerduty")
        assert factory == PagerDutyAdapter.build

    def test_get_adapter_factory_opsgenie(self):
        factory = get_adapter_factory("opsgenie")
        assert factory == OpsgenieAdapter.build

    def test_unknown_kind_raises_unknown_adapter_kind(self):
        with pytest.raises(UnknownAdapterKind, match="Unknown adapter_kind"):
            get_adapter_factory("unknown_kind_xyz")

    def test_empty_kind_raises_unknown_adapter_kind(self):
        with pytest.raises(UnknownAdapterKind, match="non-empty string"):
            get_adapter_factory("")

    def test_build_transport_convenience_wrapper(self):
        cfg = TransportConfig(
            transport_id="wh-1",
            adapter_kind="webhook",
            enabled=True,
            sla_confirm_seconds=10.0,
            max_attempts=3,
            priority=1,
            basis="Policy v1.",
            credential_ref="wq_uni_192://wh",
            credentials={},
        )
        adapter = build_transport(cfg)
        assert isinstance(adapter, WebhookAdapter)

    def test_adapter_factories_map_contains_three_keys(self):
        assert set(_ADAPTER_FACTORIES.keys()) == {"webhook", "pagerduty", "opsgenie"}

    def test_lazy_report_delivery_transport_attribute(self):
        """__getattr__ lazily resolves ReportDeliveryTransport."""
        import runtime.compliance.invariant.transports as transports_pkg
        rdt = transports_pkg.ReportDeliveryTransport
        assert rdt is not None

    def test_unknown_attribute_raises_attribute_error(self):
        import runtime.compliance.invariant.transports as transports_pkg
        with pytest.raises(AttributeError):
            _ = transports_pkg.nonexistent_attribute_xyz


# ---------------------------------------------------------------------------
# 22. EventType entries for WQ-UNI-201
# ---------------------------------------------------------------------------

class TestEventTypeEntries:
    def test_alert_dispatched_exists(self):
        assert EventType.alert_dispatched.value == "alert_dispatched"

    def test_alert_confirmed_exists(self):
        assert EventType.alert_confirmed.value == "alert_confirmed"

    def test_alert_delivery_failed_exists(self):
        assert EventType.alert_delivery_failed.value == "alert_delivery_failed"

    def test_alert_delivery_unconfirmed_exists(self):
        assert EventType.alert_delivery_unconfirmed.value == "alert_delivery_unconfirmed"

    def test_alert_transport_disabled_exists(self):
        assert EventType.alert_transport_disabled.value == "alert_transport_disabled"

    def test_alert_transport_enabled_exists(self):
        assert EventType.alert_transport_enabled.value == "alert_transport_enabled"


# ---------------------------------------------------------------------------
# 23. get_registry_entries
# ---------------------------------------------------------------------------

class TestGetRegistryEntries:
    def test_returns_list(self):
        result = get_registry_entries()
        assert isinstance(result, list)
