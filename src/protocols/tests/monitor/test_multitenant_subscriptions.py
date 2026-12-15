"""Integration tests for multi-tenant subscription management (WQ-219)."""
from __future__ import annotations
import json
import os
import pytest
from unittest.mock import patch

import monitor.subscription as sub_module
from monitor.schema import PlanTier, Organization


def _make_org(org_id: str, plan: PlanTier = PlanTier.STARTER) -> Organization:
    _ceilings = {PlanTier.STARTER: 1, PlanTier.PRO: 10, PlanTier.ENTERPRISE: 50}
    ceiling = _ceilings[plan]
    return Organization(
        org_id=org_id,
        api_key_hash="hash",
        name=org_id,
        created_at="2026-01-01T00:00:00+00:00",
        plan_tier=plan,
        workflow_quota_ceiling=ceiling,
        plan_changed_at=None,
        billing_webhook_url=None,
    )


@pytest.fixture(autouse=True)
def isolated_subscriptions(tmp_path, monkeypatch):
    tmp_file = str(tmp_path / "subscriptions.json")
    monkeypatch.setattr(sub_module, "_SUBSCRIPTIONS_PATH", tmp_file)
    yield tmp_file


def test_two_orgs_same_workflow_name():
    """Two orgs with same workflow name get independent subscriptions."""
    orgs = {
        "org_a": _make_org("org_a"),
        "org_b": _make_org("org_b"),
    }
    with patch("monitor.subscription.load_orgs", return_value=orgs):
        s1 = sub_module.register("org_a", "my_workflow", None)
        s2 = sub_module.register("org_b", "my_workflow", None)
    assert s1.org_id == "org_a"
    assert s2.org_id == "org_b"
    assert s1.workflow_name == s2.workflow_name == "my_workflow"


def test_free_tier_quota_is_per_org():
    """Free tier limit applies per org — org A at limit does not block org B."""
    orgs = {
        "org_a": _make_org("org_a", PlanTier.STARTER),
        "org_b": _make_org("org_b", PlanTier.STARTER),
    }
    with patch("monitor.subscription.load_orgs", return_value=orgs):
        sub_module.register("org_a", "wf1", None)
        with pytest.raises(ValueError, match="ceiling"):
            sub_module.register("org_a", "wf2", None)
        s = sub_module.register("org_b", "wf1", None)
    assert s.org_id == "org_b"


def test_list_all_scoped_to_org():
    """list_all returns only subscriptions belonging to the requested org."""
    orgs = {
        "org_a": _make_org("org_a", PlanTier.STARTER),
        "org_b": _make_org("org_b", PlanTier.PRO),
    }
    with patch("monitor.subscription.load_orgs", return_value=orgs):
        sub_module.register("org_a", "wf1", None)
        sub_module.register("org_b", "wf2", None)
        sub_module.register("org_b", "wf3", "https://hook.example.com")

    a_subs = sub_module.list_all("org_a")
    b_subs = sub_module.list_all("org_b")

    assert len(a_subs) == 1
    assert a_subs[0].workflow_name == "wf1"
    assert len(b_subs) == 2
    names = {s.workflow_name for s in b_subs}
    assert names == {"wf2", "wf3"}


def test_subscription_persists_across_reload(isolated_subscriptions):
    """Subscription written to JSON is readable after the module re-reads the file."""
    orgs = {"org_x": _make_org("org_x", PlanTier.PRO)}
    with patch("monitor.subscription.load_orgs", return_value=orgs):
        sub_module.register("org_x", "persistent_wf", "https://wh.example.com")

    assert os.path.exists(isolated_subscriptions)
    with open(isolated_subscriptions) as f:
        data = json.load(f)
    assert "org_x::persistent_wf" in data

    fetched = sub_module.get("org_x", "persistent_wf")
    assert fetched is not None
    assert fetched.org_id == "org_x"
    assert fetched.webhook_url == "https://wh.example.com"
