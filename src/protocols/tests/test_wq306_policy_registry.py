"""
WQ-306 — Organizational Policy Framework & Governance Binding.

Tests covering:
1. PolicyObjectRegistry: register, get, list_all, get_by_jurisdiction
2. PolicyObjectRegistry: duplicate raises PolicyAlreadyRegisteredError
3. PolicyObjectRegistry: unknown id raises PolicyNotFoundError
4. PolicyObjectRegistry: add_version and get_versions
5. PolicyObjectRegistry: get_active_policies filters by lifecycle_state
6. PolicyRuleLinker: link_rule, get_rules_for_policy, get_policies_for_rule, list_all
7. PolicyDecisionLinker: link_decision, get_decisions_for_policy, get_policies_for_decision
8. Thread safety for registry
9. to_dict() on RulePolicyLink and DecisionPolicyLink is JSON-serialisable
10. /api/policy/register endpoint present in server.py
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.governance.policy_schema import (
    PolicyLifecycleState,
    PolicyObject,
    PolicyVersionEntry,
)
from src.protocols.runtime.policy_registry.registry import (
    PolicyAlreadyRegisteredError,
    PolicyNotFoundError,
    PolicyObjectRegistry,
)
from src.protocols.runtime.policy_registry.linker import (
    DecisionPolicyLink,
    PolicyDecisionLinker,
    PolicyRuleLinker,
    RulePolicyLink,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = datetime.now(timezone.utc).isoformat()


def make_policy(policy_id: str = "POL-001", jurisdiction: str = "EU") -> PolicyObject:
    return PolicyObject(
        policy_id=policy_id,
        name=f"Policy {policy_id}",
        version="1.0.0",
        jurisdiction=jurisdiction,
        created_at=NOW,
        updated_at=NOW,
        owner="compliance-team",
    )


def make_version(
    policy_id: str = "POL-001",
    version: str = "1.0.0",
    state: PolicyLifecycleState = PolicyLifecycleState.ACTIVE,
) -> PolicyVersionEntry:
    return PolicyVersionEntry(
        policy_id=policy_id,
        version=version,
        lifecycle_state=state,
        timestamp=NOW,
        author="compliance-team",
        approver=None,
    )


# ---------------------------------------------------------------------------
# Registry tests
# ---------------------------------------------------------------------------


class TestPolicyObjectRegistry:
    def test_register_and_get(self):
        reg = PolicyObjectRegistry()
        p = make_policy()
        reg.register(p)
        assert reg.get("POL-001") is p

    def test_list_all(self):
        reg = PolicyObjectRegistry()
        reg.register(make_policy("POL-001"))
        reg.register(make_policy("POL-002", jurisdiction="US-CA"))
        assert len(reg.list_all()) == 2

    def test_duplicate_raises(self):
        reg = PolicyObjectRegistry()
        reg.register(make_policy("POL-001"))
        with pytest.raises(PolicyAlreadyRegisteredError):
            reg.register(make_policy("POL-001"))

    def test_not_found_raises(self):
        reg = PolicyObjectRegistry()
        with pytest.raises(PolicyNotFoundError):
            reg.get("POL-NONEXISTENT")

    def test_get_by_jurisdiction(self):
        reg = PolicyObjectRegistry()
        reg.register(make_policy("POL-001", jurisdiction="EU"))
        reg.register(make_policy("POL-002", jurisdiction="US-CA"))
        eu_policies = reg.get_by_jurisdiction("EU")
        assert len(eu_policies) == 1
        assert eu_policies[0].policy_id == "POL-001"

    def test_add_and_get_versions(self):
        reg = PolicyObjectRegistry()
        reg.register(make_policy("POL-001"))
        v1 = make_version("POL-001", "1.0.0", PolicyLifecycleState.DRAFT)
        v2 = make_version("POL-001", "1.1.0", PolicyLifecycleState.ACTIVE)
        reg.add_version(v1)
        reg.add_version(v2)
        versions = reg.get_versions("POL-001")
        assert len(versions) == 2
        assert versions[0].version == "1.0.0"
        assert versions[1].version == "1.1.0"

    def test_get_active_policies(self):
        reg = PolicyObjectRegistry()
        reg.register(make_policy("POL-001"))
        reg.register(make_policy("POL-002"))
        reg.add_version(make_version("POL-001", "1.0.0", PolicyLifecycleState.ACTIVE))
        reg.add_version(make_version("POL-002", "1.0.0", PolicyLifecycleState.DRAFT))
        active = reg.get_active_policies()
        assert len(active) == 1
        assert active[0].policy_id == "POL-001"

    def test_get_active_policies_no_version(self):
        reg = PolicyObjectRegistry()
        reg.register(make_policy("POL-001"))
        # No version entries added — should not appear in active
        assert reg.get_active_policies() == []

    def test_add_version_unknown_policy_raises(self):
        reg = PolicyObjectRegistry()
        with pytest.raises(PolicyNotFoundError):
            reg.add_version(make_version("POL-NONEXISTENT"))

    def test_thread_safety(self):
        reg = PolicyObjectRegistry()
        errors = []

        def register(idx):
            try:
                reg.register(make_policy(f"POL-{idx:04d}"))
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=register, args=(i,)) for i in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(errors) == 0
        assert len(reg.list_all()) == 50


# ---------------------------------------------------------------------------
# Linker tests
# ---------------------------------------------------------------------------


class TestPolicyRuleLinker:
    def test_link_rule(self):
        linker = PolicyRuleLinker()
        lnk = linker.link_rule("POL-001", "GOV-R001", "1.0.0", "1.0.0", "actor-001")
        assert lnk.policy_id == "POL-001"
        assert lnk.rule_id == "GOV-R001"
        assert lnk.linked_by == "actor-001"

    def test_get_rules_for_policy(self):
        linker = PolicyRuleLinker()
        linker.link_rule("POL-001", "GOV-R001", "1.0.0", "1.0.0")
        linker.link_rule("POL-001", "GOV-R002", "1.0.0", "2.0.0")
        linker.link_rule("POL-002", "GOV-R003", "1.0.0", "1.0.0")
        rules_for_pol1 = linker.get_rules_for_policy("POL-001")
        assert len(rules_for_pol1) == 2
        rule_ids = {lnk.rule_id for lnk in rules_for_pol1}
        assert "GOV-R001" in rule_ids
        assert "GOV-R002" in rule_ids

    def test_get_policies_for_rule(self):
        linker = PolicyRuleLinker()
        linker.link_rule("POL-001", "GOV-R001", "1.0.0", "1.0.0")
        linker.link_rule("POL-002", "GOV-R001", "1.0.0", "1.0.0")
        policies = linker.get_policies_for_rule("GOV-R001")
        assert len(policies) == 2

    def test_list_all(self):
        linker = PolicyRuleLinker()
        linker.link_rule("POL-001", "GOV-R001", "1.0.0", "1.0.0")
        linker.link_rule("POL-002", "GOV-R002", "1.0.0", "1.0.0")
        assert len(linker.list_all()) == 2

    def test_to_dict_json_serialisable(self):
        linker = PolicyRuleLinker()
        lnk = linker.link_rule("POL-001", "GOV-R001", "1.0.0", "1.0.0", "actor")
        json.dumps(lnk.to_dict())

    def test_empty_results(self):
        linker = PolicyRuleLinker()
        assert linker.get_rules_for_policy("POL-MISSING") == []
        assert linker.get_policies_for_rule("GOV-MISSING") == []


class TestPolicyDecisionLinker:
    def test_link_decision(self):
        linker = PolicyDecisionLinker()
        lnk = linker.link_decision("DEC-001", "POL-001", "1.0.0", actor="actor-001")
        assert lnk.decision_id == "DEC-001"
        assert lnk.policy_id == "POL-001"
        assert lnk.actor == "actor-001"

    def test_get_decisions_for_policy(self):
        linker = PolicyDecisionLinker()
        linker.link_decision("DEC-001", "POL-001", "1.0.0")
        linker.link_decision("DEC-002", "POL-001", "1.0.0")
        linker.link_decision("DEC-003", "POL-002", "1.0.0")
        decisions = linker.get_decisions_for_policy("POL-001")
        assert len(decisions) == 2

    def test_get_policies_for_decision(self):
        linker = PolicyDecisionLinker()
        linker.link_decision("DEC-001", "POL-001", "1.0.0")
        linker.link_decision("DEC-001", "POL-002", "1.0.0")
        policies = linker.get_policies_for_decision("DEC-001")
        assert len(policies) == 2

    def test_to_dict_json_serialisable(self):
        linker = PolicyDecisionLinker()
        lnk = linker.link_decision("DEC-001", "POL-001", "1.0.0", "actor")
        json.dumps(lnk.to_dict())

    def test_list_all(self):
        linker = PolicyDecisionLinker()
        linker.link_decision("DEC-001", "POL-001", "1.0.0")
        assert len(linker.list_all()) == 1

    def test_empty_results(self):
        linker = PolicyDecisionLinker()
        assert linker.get_decisions_for_policy("POL-MISSING") == []
        assert linker.get_policies_for_decision("DEC-MISSING") == []


# ---------------------------------------------------------------------------
# API endpoint test
# ---------------------------------------------------------------------------


class TestPolicyRegisterAPIEndpoint:
    def test_endpoint_registered_in_server(self):
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        assert os.path.exists(server_path)
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/policy/register" in content, (
            "/api/policy/register endpoint must be registered in dashboard/server.py"
        )

    def test_registry_list_json_serialisable(self):
        reg = PolicyObjectRegistry()
        reg.register(make_policy("POL-001", jurisdiction="EU"))
        reg.register(make_policy("POL-002", jurisdiction="GLOBAL"))
        result = [p.to_dict() for p in reg.list_all()]
        json.dumps(result)
