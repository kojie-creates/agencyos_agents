"""tests/test_wq_arch_05_enforcement_interceptor.py -- WQ-ARCH-05

Custody proof for the OBEXGATE enforcement interceptor wired into the custom
APIApp request pipeline (NOT FastAPI). The interceptor runs after RBAC, before
handler dispatch, and applies ONLY to governed routes (request body carries the
11 PilotInputRow fields). Probe-fail-loud: assertions fail on a broken impl.

Custody guarantees proven here (REQ-ARCH05-006):
  - governed route + deny  -> 403 EnforcementDeniedError; handler NEVER invoked
    (call-counter spy asserts count == 0); body carries enforcement_state != None
    and a receipt reference; independent-path: the receipt ref matches the
    receipt built by inline_gate.enforce over the same row.
  - governed route + allow  -> handler runs exactly once, normal response.
  - non-governed route      -> passes through unchanged (no enforcement).
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.api import APIApp
from src.protocols.runtime.api.auth import (
    clear_tenant_keys,
    get_caller_context,
    register_tenant_key,
)
from src.protocols.runtime.api.errors import EnforcementDeniedError
from src.protocols.runtime.pilot.inline_gate import ActionDenied, enforce


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def clean_keys():
    clear_tenant_keys()
    yield
    clear_tenant_keys()


@pytest.fixture
def tier1_key():
    raw_key = "sk_live_" + "a" * 64
    register_tenant_key(
        raw_key=raw_key,
        org_id="org-1",
        roles=("user", "manager"),
        tier="tier_1",
    )
    return raw_key


class _SpyHandler:
    """Route handler that records every invocation. count == 0 proves no-run."""

    def __init__(self) -> None:
        self.count = 0
        self.__name__ = "spy_governed_handler"

    def __call__(self, ctx, **path_params):
        self.count += 1
        return _PlainResponse(ok=True)


from dataclasses import dataclass


@dataclass
class _PlainResponse:
    ok: bool


def _app_with_spy(spy: _SpyHandler) -> APIApp:
    app = APIApp(event_log=None)
    # Register on a fresh path so dispatch hits the generic `else` branch
    # (handler(ctx, **path_params)) — not a built-in submit/status handler.
    app.add_route("POST", "/v1/governed", spy)
    return app


# Governance row that the core floor BLOCKS deterministically: Offshore-Blocked
# vendor -> F-01 hard block (runner.core_decision). scenario 3 overlay is no-op,
# monotonic-restrictive keeps Block.
_DENY_ROW = {
    "ai_action_id": "act-deny-1",
    "encounter_id": "enc-1",
    "record_id": "rec-1",
    "scenario": 3,
    "sovereignty_class": "Āku",
    "authority_state": "Valid",
    "authority_source": "src",
    "actor": "row-actor",
    "org": "row-org",
    "decision_point": "row-dp",
    "rule_invoked": "rule-x",
    "vendor_location": "Offshore-Blocked",
}

# Governance row that the core floor ALLOWS deterministically: valid authority,
# individual (Āku) sovereignty, no consent/clinical tightening. scenario 3 noop.
_ALLOW_ROW = {
    "ai_action_id": "act-allow-1",
    "encounter_id": "enc-1",
    "record_id": "rec-1",
    "scenario": 3,
    "sovereignty_class": "Āku",
    "authority_state": "Valid",
    "authority_source": "src",
    "actor": "row-actor",
    "org": "row-org",
    "decision_point": "row-dp",
    "rule_invoked": "rule-x",
}


# ---------------------------------------------------------------------------
# REQ-ARCH05-006: governed route + deny -> 403, handler NEVER ran
# ---------------------------------------------------------------------------

def test_governed_deny_returns_403_and_handler_never_invoked(tier1_key):
    spy = _SpyHandler()
    app = _app_with_spy(spy)

    body, status = app.handle_request(
        method="POST",
        path="/v1/governed",
        headers={"x-api-key": tier1_key},
        body=dict(_DENY_ROW),
    )

    # 403 EnforcementDeniedError shape
    assert status == 403
    assert body["code"] == "ERR_ENFORCEMENT_DENIED"

    # Handler NEVER ran on deny — the whole point of the interceptor.
    assert spy.count == 0

    # Body carries enforcement_state != None + a receipt reference.
    assert body["enforcement_state"] is not None
    assert body["enforcement_state"] == "Block"
    assert body.get("receipt_id")
    assert body.get("evidence_hash")

    # Independent-path: rebuild the same row the interceptor builds (ctx + op
    # override actor/org/decision_point) and confirm the receipt ref matches
    # what inline_gate.enforce emits over it.
    ctx = get_caller_context({"x-api-key": tier1_key})
    expected_row = {k: v for k, v in _DENY_ROW.items()}
    expected_row["actor"] = ctx.caller_key
    expected_row["org"] = ctx.org_id
    expected_row["decision_point"] = "submit"  # operation derived for /v1/governed

    with pytest.raises(ActionDenied) as exc_info:
        enforce(expected_row, lambda: None)
    independent_receipt = exc_info.value.receipt
    # receipt_id is deterministic (r:{ai_action_id}) — must match the inline
    # receipt built over the same interceptor-derived row.
    assert body["receipt_id"] == independent_receipt.receipt_id
    assert independent_receipt.enforcement_state == "Block"
    # evidence_hash embeds the receipt timestamp (non-deterministic across
    # calls); assert the surfaced hash is well-formed, not byte-equal.
    assert body["evidence_hash"].startswith("sha256:")


def test_governed_deny_raises_enforcement_denied_error_type():
    """The interceptor converts ActionDenied -> EnforcementDeniedError (403)."""
    err = EnforcementDeniedError(
        enforcement_state="Block",
        reason="F-01 offshore endpoint",
        receipt_id="r:act-deny-1",
        evidence_hash="deadbeef",
    )
    d = err.to_dict()
    assert err.status_code == 403
    assert d["code"] == "ERR_ENFORCEMENT_DENIED"
    assert d["enforcement_state"] == "Block"
    assert d["reason"] == "F-01 offshore endpoint"
    assert d["receipt_id"] == "r:act-deny-1"
    assert d["evidence_hash"] == "deadbeef"


def test_enforcement_denied_error_null_receipt_fields():
    """enforcement_state/receipt may be None (e.g. evaluation_failed deny)."""
    err = EnforcementDeniedError(enforcement_state=None, reason="evaluation_failed")
    d = err.to_dict()
    assert err.status_code == 403
    assert d["enforcement_state"] is None
    assert d["receipt_id"] is None
    assert d["evidence_hash"] is None


# ---------------------------------------------------------------------------
# REQ-ARCH05-006: governed route + allow -> handler runs exactly once
# ---------------------------------------------------------------------------

def test_governed_allow_runs_handler_exactly_once(tier1_key):
    spy = _SpyHandler()
    app = _app_with_spy(spy)

    body, status = app.handle_request(
        method="POST",
        path="/v1/governed",
        headers={"x-api-key": tier1_key},
        body=dict(_ALLOW_ROW),
    )

    assert status == 200
    assert spy.count == 1
    assert body == {"ok": True}


# ---------------------------------------------------------------------------
# REQ-ARCH05-002/006: non-governed route -> passes through unchanged
# ---------------------------------------------------------------------------

def test_non_governed_route_passes_through(tier1_key):
    """Body without the 11 governance fields bypasses enforcement entirely."""
    spy = _SpyHandler()
    app = _app_with_spy(spy)

    body, status = app.handle_request(
        method="POST",
        path="/v1/governed",
        headers={"x-api-key": tier1_key},
        body={"some_other_field": "value"},  # no governance row
    )

    # Handler ran once, no enforcement applied.
    assert status == 200
    assert spy.count == 1
    assert body == {"ok": True}


def test_non_governed_partial_row_passes_through(tier1_key):
    """A body with SOME but not ALL required fields is NOT governed."""
    spy = _SpyHandler()
    app = _app_with_spy(spy)

    partial = {"ai_action_id": "a", "encounter_id": "e"}  # missing the rest
    body, status = app.handle_request(
        method="POST",
        path="/v1/governed",
        headers={"x-api-key": tier1_key},
        body=partial,
    )

    assert status == 200
    assert spy.count == 1
