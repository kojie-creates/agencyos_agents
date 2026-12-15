"""
WQ-UNI-2994 — Organization.theme_policy schema + auto-migration.

Uses the autouse + explicit `isolated_runtime_state` fixtures from
tests/conftest.py so no real `runtime_state/monitor/orgs.json` is touched.
"""
from __future__ import annotations

import json

from monitor.org import create_org, load_orgs, save_orgs


def test_new_orgs_default_theme_policy(isolated_runtime_state):
    org, _raw = create_org("NewCo")
    assert org.theme_policy == {
        "locked_theme": None, "locked_contrast": None, "skin": None, "brand_seed_hex": None,
    }

    # Round-trip through disk.
    orgs = load_orgs()
    assert orgs[org.org_id].theme_policy == {
        "locked_theme": None, "locked_contrast": None, "skin": None, "brand_seed_hex": None,
    }


def test_pre_theme_policy_records_auto_migrate(isolated_runtime_state):
    """Simulate a persisted orgs.json from before theme_policy existed."""
    legacy = {
        "legacy-org": {
            "org_id": "legacy-org",
            "api_key_hash": "deadbeef",
            "name": "LegacyCo",
            "created_at": "2026-01-01T00:00:00+00:00",
            "plan_tier": "starter",
            "workflow_quota_ceiling": 1,
            "plan_changed_at": None,
            "billing_webhook_url": None,
            "stripe_customer_id": None,
            "subscription_ends_at": None,
            "payment_grace_deadline": None,
            "starter_expires_at": None,
            "total_submissions": 0,
            "demo_mode": False,
            "enforcement_mode": "observer",
            # NOTE: no `theme_policy` key
            "api_keys": [],
        }
    }
    with open(isolated_runtime_state["orgs"], "w", encoding="utf-8") as f:
        json.dump(legacy, f)

    orgs = load_orgs()
    assert orgs["legacy-org"].theme_policy == {
        "locked_theme": None,
        "locked_contrast": None,
        "skin": None,
        "brand_seed_hex": None,
    }


def test_theme_policy_round_trips(isolated_runtime_state):
    org, _raw = create_org("LockCo")
    org.theme_policy = {"locked_theme": "dark", "skin": None}
    save_orgs({org.org_id: org})

    reloaded = load_orgs()[org.org_id]
    assert reloaded.theme_policy == {
        "locked_theme": "dark", "locked_contrast": None, "skin": None, "brand_seed_hex": None,
    }


def test_partial_theme_policy_dict_is_filled(isolated_runtime_state):
    """Record saved with only locked_theme key gets skin back-filled."""
    legacy = {
        "partial-org": {
            "org_id": "partial-org",
            "api_key_hash": "feedface",
            "name": "PartialCo",
            "created_at": "2026-01-01T00:00:00+00:00",
            "plan_tier": "starter",
            "workflow_quota_ceiling": 1,
            "plan_changed_at": None,
            "billing_webhook_url": None,
            "stripe_customer_id": None,
            "subscription_ends_at": None,
            "payment_grace_deadline": None,
            "starter_expires_at": None,
            "total_submissions": 0,
            "demo_mode": False,
            "enforcement_mode": "observer",
            "theme_policy": {"locked_theme": "light"},
            "api_keys": [],
        }
    }
    with open(isolated_runtime_state["orgs"], "w", encoding="utf-8") as f:
        json.dump(legacy, f)

    orgs = load_orgs()
    assert orgs["partial-org"].theme_policy == {
        "locked_theme": "light",
        "locked_contrast": None,
        "skin": None,
        "brand_seed_hex": None,
    }


def test_resolver_contract_locked_wins_over_user_pref():
    """
    Python-side mirror of the TypeScript resolver precedence contract.
    Keeps the invariant tested in this suite: when an org has a
    locked_theme, it must beat any user preference. The TS resolver is
    unit-tested separately in dashboard/src/lib/theme.test.ts.
    """
    def resolve(user_pref, org_policy):
        if org_policy and org_policy.get("locked_theme") in ("dark", "light", "hc"):
            return org_policy["locked_theme"]
        if user_pref in ("dark", "light", "hc"):
            return user_pref
        return "dark"

    assert resolve("light", {"locked_theme": "hc", "skin": None}) == "hc"
    assert resolve("hc", {"locked_theme": "dark", "skin": None}) == "dark"
    assert resolve("light", {"locked_theme": None, "skin": None}) == "light"
    assert resolve("auto", None) == "dark"
