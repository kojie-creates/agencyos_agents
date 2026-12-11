"""
WQ-325 — Governance Isolation Boundary tests.

Covers the admission gate (origin, hash, malformed, SoD delegation), the
output-facade immutability, unchanged read API on immutable_event_log, and an
end-to-end round-trip via a writer's submit() method.
"""
from __future__ import annotations

import inspect
import uuid
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from types import MappingProxyType

import pytest

from src.protocols.runtime.isolation import (
    GovernanceInput,
    GovernanceIsolationViolation,
    active_policies,
    admit,
    compute_hash,
    make_envelope,
)
from src.protocols.runtime.isolation.output_facade import FrozenPolicy


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _binding_payload():
    return {
        "binding_id": str(uuid.uuid4()),
        "rule_id": "GOV-R001",
        "rule_version": "1.0.0",
        "policy_id": "POL-001",
        "policy_version": "1.0.0",
        "bound_at": datetime.now(timezone.utc).isoformat(),
        "bound_by": "actor_test",
        "org_id": "org-test",
    }


# ---------------------------------------------------------------------------
# 1. Origin rejection
# ---------------------------------------------------------------------------

def test_governed_system_origin_rejected():
    env = make_envelope(
        payload={"x": 1},
        origin="governed_system",
        actor_id="actor_a",
    )
    with pytest.raises(GovernanceIsolationViolation) as exc:
        admit(env)
    assert exc.value.reason == "origin_rejected"


# ---------------------------------------------------------------------------
# 2. Hash mismatch
# ---------------------------------------------------------------------------

def test_tampered_payload_rejected():
    env = make_envelope(
        payload={"x": 1},
        origin="governance",
        actor_id="actor_a",
    )
    # Construct a new envelope with a bad hash (simulating tampering).
    tampered = GovernanceInput(
        payload=env.payload,
        origin=env.origin,
        actor_id=env.actor_id,
        submitted_at=env.submitted_at,
        payload_hash="0" * 64,
        nonce=env.nonce,
    )
    with pytest.raises(GovernanceIsolationViolation) as exc:
        admit(tampered)
    assert exc.value.reason == "hash_mismatch"


# ---------------------------------------------------------------------------
# 3. Valid admission
# ---------------------------------------------------------------------------

def test_valid_governance_input_accepted():
    payload = {"foo": "bar", "n": 42}
    env = make_envelope(payload, origin="governance", actor_id="actor_a")
    result = admit(env)
    assert result == payload
    # Admitted dict must be a mutable copy, not the frozen view.
    result["injected"] = True
    assert "injected" not in env.payload


# ---------------------------------------------------------------------------
# 4. Malformed envelope
# ---------------------------------------------------------------------------

def test_malformed_envelope_rejected():
    payload = {"x": 1}
    h = compute_hash(payload)
    env = GovernanceInput(
        payload=MappingProxyType(dict(payload)),
        origin="governance",
        actor_id="",  # empty — should trigger missing_actor
        submitted_at=datetime.now(timezone.utc).isoformat(),
        payload_hash=h,
        nonce="n1",
    )
    with pytest.raises(GovernanceIsolationViolation) as exc:
        admit(env)
    assert exc.value.reason in ("missing_actor", "malformed_envelope")


# ---------------------------------------------------------------------------
# 5. Output façade immutability
# ---------------------------------------------------------------------------

class _FakeBindingStore:
    def __init__(self, bindings):
        self._bindings = list(bindings)

    def list_all_bindings(self):
        return list(self._bindings)


def test_output_facade_frozen():
    from src.protocols.runtime.governance.policy_schema import PolicyBinding

    binding = PolicyBinding(
        binding_id="b1",
        rule_id="GOV-R001",
        rule_version="1.0.0",
        policy_id="POL-001",
        policy_version="1.0.0",
        bound_at=datetime.now(timezone.utc).isoformat(),
        bound_by="actor_a",
        org_id="org-test",
    )
    store = _FakeBindingStore([binding])
    out = active_policies(store)
    assert isinstance(out, tuple)
    assert isinstance(out[0], FrozenPolicy)
    with pytest.raises(FrozenInstanceError):
        out[0].rule_id = "evil"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 6. Immutable event log read-API signature is unchanged
# ---------------------------------------------------------------------------

def test_immutable_event_log_read_api_unchanged():
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    sig = inspect.signature(ImmutableEventLog.get_events)
    assert list(sig.parameters.keys()) == [
        "self",
        "trace_id",
        "org_id",
        "workflow_id",
        "start_date",
        "end_date",
    ]


# ---------------------------------------------------------------------------
# 7. Round-trip via gate — PolicyBindingStore.submit
# ---------------------------------------------------------------------------

def test_round_trip_via_gate(tmp_path):
    from src.protocols.runtime.governance.policy_binding_store import PolicyBindingStore

    bindings_path = tmp_path / "policy_bindings.json"
    store = PolicyBindingStore(bindings_path=str(bindings_path))

    payload = _binding_payload()
    env = make_envelope(payload, origin="governance", actor_id="actor_a")
    store.submit(env)

    all_bindings = store.list_all_bindings()
    assert len(all_bindings) == 1
    assert all_bindings[0].binding_id == payload["binding_id"]
    assert all_bindings[0].rule_id == payload["rule_id"]


# ---------------------------------------------------------------------------
# 8. SoD delegation
# ---------------------------------------------------------------------------

class _RejectingSoD:
    def authorize(self, *, actor_id):
        return False


class _RaisingSoD:
    def authorize(self, *, actor_id):
        raise PermissionError("nope")


def test_sod_delegation_returns_false():
    env = make_envelope({"x": 1}, origin="governance", actor_id="actor_a")
    with pytest.raises(GovernanceIsolationViolation) as exc:
        admit(env, sod_enforcer=_RejectingSoD())
    assert exc.value.reason == "origin_rejected"


def test_sod_delegation_raises():
    env = make_envelope({"x": 1}, origin="governance", actor_id="actor_a")
    with pytest.raises(GovernanceIsolationViolation) as exc:
        admit(env, sod_enforcer=_RaisingSoD())
    assert exc.value.reason == "origin_rejected"
