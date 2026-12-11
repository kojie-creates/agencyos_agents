"""
WQ-307 — Legal Contract Mapping & Compliance Alignment Layer.

Tests covering:
1. ContractStatus enum values
2. ContractRecord construction and to_dict()
3. ContractPolicyLink, ContractRuleLink, ContractArtifactRef to_dict()
4. ContractRegistry: register, get, list_all, get_by_status, get_by_jurisdiction, get_by_party
5. ContractRegistry: duplicate raises ContractAlreadyRegisteredError
6. ContractRegistry: unknown id raises ContractNotFoundError
7. ContractMapper: link_policy, get_policies_for_contract, get_contracts_for_policy
8. ContractMapper: link_rule, get_rules_for_contract, get_contracts_for_rule
9. ContractMapper: add_artifact_ref, get_artifact_refs_for_contract, get_contracts_for_decision
10. Empty results for unknown lookups
11. All to_dict() outputs are JSON-serialisable
12. /api/contracts endpoint present in server.py
"""

from __future__ import annotations

import json
import threading
import os
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.legal_contracts.schema import (
    ContractArtifactRef,
    ContractPolicyLink,
    ContractRecord,
    ContractRuleLink,
    ContractStatus,
)
from src.protocols.runtime.legal_contracts.registry import (
    ContractAlreadyRegisteredError,
    ContractNotFoundError,
    ContractRegistry,
)
from src.protocols.runtime.legal_contracts.mapper import ContractMapper


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = datetime.now(timezone.utc).isoformat()
TODAY = datetime.now(timezone.utc).date().isoformat()


def make_contract(
    contract_id: str = "CONTRACT-001",
    status: ContractStatus = ContractStatus.active,
    jurisdiction: str = "EU",
    parties: tuple = ("OrgA", "OrgB"),
) -> ContractRecord:
    return ContractRecord(
        contract_id=contract_id,
        name=f"Test Contract {contract_id}",
        version="1.0.0",
        status=status,
        effective_date=TODAY,
        expiry_date=None,
        parties=parties,
        jurisdiction=jurisdiction,
        owner="legal-team",
        created_at=NOW,
        updated_at=NOW,
        description="A test contract.",
    )


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestContractStatus:
    def test_all_values(self):
        values = {e.value for e in ContractStatus}
        assert {"draft", "active", "expired", "terminated", "superseded"} == values


class TestContractRecord:
    def test_construction(self):
        c = make_contract()
        assert c.contract_id == "CONTRACT-001"
        assert c.status == ContractStatus.active
        assert "OrgA" in c.parties

    def test_to_dict(self):
        c = make_contract()
        d = c.to_dict()
        assert d["contract_id"] == "CONTRACT-001"
        assert d["status"] == "active"
        assert isinstance(d["parties"], list)
        json.dumps(d)

    def test_frozen(self):
        c = make_contract()
        with pytest.raises((AttributeError, TypeError)):
            c.contract_id = "X"  # type: ignore[misc]


class TestLinkTypes:
    def test_contract_policy_link_to_dict(self):
        lnk = ContractPolicyLink(
            contract_id="CONTRACT-001", policy_id="POL-001",
            contract_version="1.0.0", policy_version="1.0.0",
            linked_at=NOW, linked_by="actor-001"
        )
        json.dumps(lnk.to_dict())

    def test_contract_rule_link_to_dict(self):
        lnk = ContractRuleLink(
            contract_id="CONTRACT-001", rule_id="GOV-R001",
            contract_version="1.0.0", rule_version="1.0.0",
            linked_at=NOW
        )
        d = lnk.to_dict()
        assert d["linked_by"] is None
        json.dumps(d)

    def test_contract_artifact_ref_to_dict(self):
        ref = ContractArtifactRef(
            decision_id="DEC-001", contract_id="CONTRACT-001",
            contract_version="1.0.0", referenced_at=NOW, actor="actor-001"
        )
        json.dumps(ref.to_dict())


# ---------------------------------------------------------------------------
# Registry tests
# ---------------------------------------------------------------------------


class TestContractRegistry:
    def test_register_and_get(self):
        reg = ContractRegistry()
        c = make_contract()
        reg.register(c)
        assert reg.get("CONTRACT-001") is c

    def test_list_all(self):
        reg = ContractRegistry()
        reg.register(make_contract("CONTRACT-001"))
        reg.register(make_contract("CONTRACT-002", status=ContractStatus.draft))
        assert len(reg.list_all()) == 2

    def test_duplicate_raises(self):
        reg = ContractRegistry()
        reg.register(make_contract("CONTRACT-001"))
        with pytest.raises(ContractAlreadyRegisteredError):
            reg.register(make_contract("CONTRACT-001"))

    def test_not_found_raises(self):
        reg = ContractRegistry()
        with pytest.raises(ContractNotFoundError):
            reg.get("CONTRACT-NONEXISTENT")

    def test_get_by_status(self):
        reg = ContractRegistry()
        reg.register(make_contract("CONTRACT-001", status=ContractStatus.active))
        reg.register(make_contract("CONTRACT-002", status=ContractStatus.draft))
        active = reg.get_by_status(ContractStatus.active)
        assert len(active) == 1
        assert active[0].contract_id == "CONTRACT-001"

    def test_get_by_jurisdiction(self):
        reg = ContractRegistry()
        reg.register(make_contract("CONTRACT-001", jurisdiction="EU"))
        reg.register(make_contract("CONTRACT-002", jurisdiction="US-CA"))
        eu = reg.get_by_jurisdiction("EU")
        assert len(eu) == 1

    def test_get_by_party(self):
        reg = ContractRegistry()
        reg.register(make_contract("CONTRACT-001", parties=("OrgA", "OrgB")))
        reg.register(make_contract("CONTRACT-002", parties=("OrgC", "OrgD")))
        matches = reg.get_by_party("OrgA")
        assert len(matches) == 1
        assert matches[0].contract_id == "CONTRACT-001"

    def test_thread_safety(self):
        reg = ContractRegistry()
        errors = []

        def register(idx):
            try:
                reg.register(make_contract(f"CONTRACT-{idx:04d}"))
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
# Mapper tests
# ---------------------------------------------------------------------------


class TestContractMapper:
    def test_link_policy(self):
        mapper = ContractMapper()
        lnk = mapper.link_policy("CONTRACT-001", "POL-001", "1.0.0", "1.0.0", "actor")
        assert lnk.contract_id == "CONTRACT-001"
        assert lnk.policy_id == "POL-001"

    def test_get_policies_for_contract(self):
        mapper = ContractMapper()
        mapper.link_policy("CONTRACT-001", "POL-001", "1.0.0", "1.0.0")
        mapper.link_policy("CONTRACT-001", "POL-002", "1.0.0", "1.0.0")
        mapper.link_policy("CONTRACT-002", "POL-003", "1.0.0", "1.0.0")
        result = mapper.get_policies_for_contract("CONTRACT-001")
        assert len(result) == 2

    def test_get_contracts_for_policy(self):
        mapper = ContractMapper()
        mapper.link_policy("CONTRACT-001", "POL-001", "1.0.0", "1.0.0")
        mapper.link_policy("CONTRACT-002", "POL-001", "1.0.0", "1.0.0")
        result = mapper.get_contracts_for_policy("POL-001")
        assert len(result) == 2

    def test_link_rule(self):
        mapper = ContractMapper()
        lnk = mapper.link_rule("CONTRACT-001", "GOV-R001", "1.0.0", "1.0.0", "actor")
        assert lnk.rule_id == "GOV-R001"

    def test_get_rules_for_contract(self):
        mapper = ContractMapper()
        mapper.link_rule("CONTRACT-001", "GOV-R001", "1.0.0", "1.0.0")
        mapper.link_rule("CONTRACT-001", "GOV-R002", "1.0.0", "1.0.0")
        result = mapper.get_rules_for_contract("CONTRACT-001")
        assert len(result) == 2

    def test_get_contracts_for_rule(self):
        mapper = ContractMapper()
        mapper.link_rule("CONTRACT-001", "GOV-R001", "1.0.0", "1.0.0")
        mapper.link_rule("CONTRACT-002", "GOV-R001", "1.0.0", "1.0.0")
        result = mapper.get_contracts_for_rule("GOV-R001")
        assert len(result) == 2

    def test_add_artifact_ref(self):
        mapper = ContractMapper()
        ref = mapper.add_artifact_ref("DEC-001", "CONTRACT-001", "1.0.0", "actor-001")
        assert ref.decision_id == "DEC-001"
        assert ref.contract_id == "CONTRACT-001"

    def test_get_artifact_refs_for_contract(self):
        mapper = ContractMapper()
        mapper.add_artifact_ref("DEC-001", "CONTRACT-001", "1.0.0")
        mapper.add_artifact_ref("DEC-002", "CONTRACT-001", "1.0.0")
        result = mapper.get_artifact_refs_for_contract("CONTRACT-001")
        assert len(result) == 2

    def test_get_contracts_for_decision(self):
        mapper = ContractMapper()
        mapper.add_artifact_ref("DEC-001", "CONTRACT-001", "1.0.0")
        mapper.add_artifact_ref("DEC-001", "CONTRACT-002", "1.0.0")
        result = mapper.get_contracts_for_decision("DEC-001")
        assert len(result) == 2

    def test_empty_lookups(self):
        mapper = ContractMapper()
        assert mapper.get_policies_for_contract("X") == []
        assert mapper.get_contracts_for_policy("X") == []
        assert mapper.get_rules_for_contract("X") == []
        assert mapper.get_contracts_for_rule("X") == []
        assert mapper.get_artifact_refs_for_contract("X") == []
        assert mapper.get_contracts_for_decision("X") == []

    def test_all_link_types_json_serialisable(self):
        mapper = ContractMapper()
        pl = mapper.link_policy("C", "P", "1.0.0", "1.0.0")
        rl = mapper.link_rule("C", "R", "1.0.0", "1.0.0")
        ar = mapper.add_artifact_ref("D", "C", "1.0.0")
        json.dumps(pl.to_dict())
        json.dumps(rl.to_dict())
        json.dumps(ar.to_dict())


# ---------------------------------------------------------------------------
# API endpoint test
# ---------------------------------------------------------------------------


class TestContractsAPIEndpoint:
    def test_endpoint_registered_in_server(self):
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        assert os.path.exists(server_path)
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/contracts" in content, (
            "/api/contracts endpoint must be registered in dashboard/server.py"
        )

    def test_registry_json_serialisable(self):
        reg = ContractRegistry()
        reg.register(make_contract("CONTRACT-001"))
        result = [c.to_dict() for c in reg.list_all()]
        json.dumps(result)
