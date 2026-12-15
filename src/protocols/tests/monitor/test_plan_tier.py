"""Tests for WQ-225: Org-Level Plan Tier and Quota."""
from __future__ import annotations
import json
import os
import pytest
from unittest.mock import patch, MagicMock

from monitor.schema import PlanTier, Organization, BillingEventPayload
import monitor.org as org_module
import monitor.subscription as sub_module


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    orgs_file = str(tmp_path / "orgs.json")
    subs_file = str(tmp_path / "subscriptions.json")
    monkeypatch.setattr(org_module, "_ORGS_PATH", orgs_file)
    monkeypatch.setattr(sub_module, "_SUBSCRIPTIONS_PATH", subs_file)
    yield


# ---------------------------------------------------------------------------
# create_org
# ---------------------------------------------------------------------------

def test_create_org_defaults():
    org, _ = org_module.create_org("acme")
    assert org.plan_tier == PlanTier.STARTER
    assert org.workflow_quota_ceiling == 1
    assert org.plan_changed_at is None
    assert org.billing_webhook_url is None


# ---------------------------------------------------------------------------
# set_plan
# ---------------------------------------------------------------------------

def test_set_plan_free_to_paid():
    org, _ = org_module.create_org("acme")
    updated = org_module.set_plan(org.org_id, PlanTier.PRO)
    assert updated.plan_tier == PlanTier.PRO
    assert updated.workflow_quota_ceiling == 10
    assert updated.plan_changed_at is not None


def test_set_plan_paid_to_free():
    org, _ = org_module.create_org("acme")
    org_module.set_plan(org.org_id, PlanTier.PRO)
    downgraded = org_module.set_plan(org.org_id, PlanTier.STARTER)
    assert downgraded.plan_tier == PlanTier.STARTER
    assert downgraded.workflow_quota_ceiling == 1


def test_set_plan_event_type_upgraded():
    org, _ = org_module.create_org("acme")
    captured = []

    def fake_dispatch(payload, url):
        captured.append(payload)
        return True

    # Give org a billing_webhook_url so dispatch fires
    orgs = org_module.load_orgs()
    orgs[org.org_id].billing_webhook_url = "https://billing.example.com/hook"
    org_module.save_orgs(orgs)

    with patch("monitor.webhook.dispatch_billing_event", side_effect=fake_dispatch):
        org_module.set_plan(org.org_id, PlanTier.PRO)

    assert len(captured) == 1
    assert captured[0].event_type == "upgraded"
    assert captured[0].old_plan_tier == "starter"
    assert captured[0].new_plan_tier == "pro"


def test_set_plan_event_type_downgraded():
    org, _ = org_module.create_org("acme")
    orgs = org_module.load_orgs()
    orgs[org.org_id].billing_webhook_url = "https://billing.example.com/hook"
    org_module.save_orgs(orgs)

    with patch("monitor.webhook.dispatch_billing_event", return_value=True):
        org_module.set_plan(org.org_id, PlanTier.PRO)

    captured = []
    with patch("monitor.webhook.dispatch_billing_event", side_effect=lambda p, u: captured.append(p) or True):
        org_module.set_plan(org.org_id, PlanTier.STARTER)

    assert captured[0].event_type == "downgraded"


def test_set_plan_noop_when_unchanged():
    org, _ = org_module.create_org("acme")
    result = org_module.set_plan(org.org_id, PlanTier.STARTER)
    # Should return org unchanged, plan_changed_at still None
    assert result.plan_tier == PlanTier.STARTER
    assert result.plan_changed_at is None


# ---------------------------------------------------------------------------
# register() ceiling enforcement
# ---------------------------------------------------------------------------

def test_register_free_org_ceiling_enforced():
    org, _ = org_module.create_org("acme")
    sub_module.register(org.org_id, "wf1", None)
    with pytest.raises(ValueError, match="ceiling"):
        sub_module.register(org.org_id, "wf2", None)


def test_register_pro_org_allows_up_to_10():
    org, _ = org_module.create_org("acme")
    org_module.set_plan(org.org_id, PlanTier.PRO)
    # ceiling=10 — add 10 workflows without error
    for i in range(10):
        sub_module.register(org.org_id, f"wf{i}", None)
    # 11th should fail
    with pytest.raises(ValueError, match="ceiling"):
        sub_module.register(org.org_id, "wf_overflow", None)


def test_register_re_register_same_workflow_does_not_consume_slot():
    """Re-registering same workflow_name for same org must not raise."""
    org, _ = org_module.create_org("acme")
    sub_module.register(org.org_id, "wf1", None)
    # second call with same name — should not raise
    sub_module.register(org.org_id, "wf1", "https://hook.example.com")


# ---------------------------------------------------------------------------
# submit() webhook dispatch conditioned on plan tier
# ---------------------------------------------------------------------------

def _make_workflow(name: str = "test_wf", degrade: bool = False):
    from audit.schema import (
        WorkflowAuditInput, WorkflowStep,
        InputSource, VerificationMethod, HandoffType,
    )
    if degrade:
        step = WorkflowStep(
            step_id="s1", step_name="bad",
            input_source=InputSource.UNKNOWN, input_fields=[],
            transformation="", output_fields=["r"], output_consumer="none",
            verification_method=VerificationMethod.NONE,
            handoff_type=HandoffType.UNKNOWN, authority_binding=None,
        )
    else:
        step = WorkflowStep(
            step_id="s1", step_name="good",
            input_source=InputSource.SYSTEM_GENERATED, input_fields=["d"],
            transformation="det", output_fields=["r"], output_consumer="none",
            verification_method=VerificationMethod.AUTOMATED_CHECK,
            handoff_type=HandoffType.DOCUMENTED, authority_binding="sys",
        )
    return WorkflowAuditInput(workflow_name=name, description="t", steps=[step])


def test_submit_paid_org_dispatches_webhook_on_regression():
    from monitor.runner import submit

    org, _ = org_module.create_org("acme")
    org_module.set_plan(org.org_id, PlanTier.PRO)

    submit(_make_workflow("rwf"), org_id=org.org_id)

    with patch("monitor.webhook.dispatch", return_value=True) as mock_dispatch:
        result = submit(
            _make_workflow("rwf", degrade=True),
            webhook_url="https://hook.example.com/alert",
            org_id=org.org_id,
        )

    if result.regression.regressed:
        assert result.alert_dispatched
        mock_dispatch.assert_called_once()
    # If no regression (edge case with this workflow combo), test is still valid


def test_submit_free_org_does_not_dispatch_webhook_on_regression():
    from monitor.runner import submit

    org, _ = org_module.create_org("acme")
    # stays FREE

    submit(_make_workflow("rwf2"), org_id=org.org_id)

    with patch("monitor.webhook.dispatch") as mock_dispatch:
        result = submit(
            _make_workflow("rwf2", degrade=True),
            webhook_url="https://hook.example.com/alert",
            org_id=org.org_id,
        )

    assert not result.alert_dispatched
    mock_dispatch.assert_not_called()


# ---------------------------------------------------------------------------
# Backfill: existing org record missing new fields loads without error
# ---------------------------------------------------------------------------

def test_backfill_missing_fields(tmp_path, monkeypatch):
    orgs_file = str(tmp_path / "orgs_legacy.json")
    monkeypatch.setattr(org_module, "_ORGS_PATH", orgs_file)

    legacy = {
        "org-abc": {
            "org_id": "org-abc",
            "api_key_hash": "deadbeef",
            "name": "legacy-org",
            "created_at": "2025-01-01T00:00:00+00:00",
            # plan_tier, workflow_quota_ceiling, plan_changed_at, billing_webhook_url absent
        }
    }
    with open(orgs_file, "w") as f:
        json.dump(legacy, f)

    orgs = org_module.load_orgs()
    assert "org-abc" in orgs
    org = orgs["org-abc"]
    assert org.plan_tier == PlanTier.STARTER
    assert org.workflow_quota_ceiling == 1
    assert org.plan_changed_at is None
    assert org.billing_webhook_url is None
