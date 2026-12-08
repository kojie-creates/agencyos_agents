"""
Contract Mapper — WQ-307.

Stores and queries declarative mappings between contracts, policies, rules,
and decision artifacts.

Design constraints:
    - All link records are immutable.
    - Append-only storage — no mutation of existing links.
    - No I/O in this module.
    - Thread-safe.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import List, Optional

from .schema import (
    ContractArtifactRef,
    ContractPolicyLink,
    ContractRuleLink,
)


class ContractMapper:
    """
    Records and queries contract-to-policy, contract-to-rule, and
    contract-to-decision-artifact relationships.

    Thread-safe. Append-only.

    Methods
    -------
    link_policy(contract_id, policy_id, contract_version, policy_version, linked_by)
        Record a contract-to-policy link.

    link_rule(contract_id, rule_id, contract_version, rule_version, linked_by)
        Record a contract-to-rule link.

    add_artifact_ref(decision_id, contract_id, contract_version, actor)
        Record a contract reference in a decision artifact.

    get_policies_for_contract(contract_id) -> List[ContractPolicyLink]
    get_contracts_for_policy(policy_id) -> List[ContractPolicyLink]
    get_rules_for_contract(contract_id) -> List[ContractRuleLink]
    get_contracts_for_rule(rule_id) -> List[ContractRuleLink]
    get_artifact_refs_for_contract(contract_id) -> List[ContractArtifactRef]
    get_contracts_for_decision(decision_id) -> List[ContractArtifactRef]
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._policy_links: List[ContractPolicyLink] = []
        self._rule_links: List[ContractRuleLink] = []
        self._artifact_refs: List[ContractArtifactRef] = []

    # ------------------------------------------------------------------
    # Policy links
    # ------------------------------------------------------------------

    def link_policy(
        self,
        contract_id: str,
        policy_id: str,
        contract_version: str,
        policy_version: str,
        linked_by: Optional[str] = None,
    ) -> ContractPolicyLink:
        now = datetime.now(timezone.utc).isoformat()
        lnk = ContractPolicyLink(
            contract_id=contract_id,
            policy_id=policy_id,
            contract_version=contract_version,
            policy_version=policy_version,
            linked_at=now,
            linked_by=linked_by,
        )
        with self._lock:
            self._policy_links.append(lnk)
        return lnk

    def get_policies_for_contract(self, contract_id: str) -> List[ContractPolicyLink]:
        with self._lock:
            return [lnk for lnk in self._policy_links if lnk.contract_id == contract_id]

    def get_contracts_for_policy(self, policy_id: str) -> List[ContractPolicyLink]:
        with self._lock:
            return [lnk for lnk in self._policy_links if lnk.policy_id == policy_id]

    # ------------------------------------------------------------------
    # Rule links
    # ------------------------------------------------------------------

    def link_rule(
        self,
        contract_id: str,
        rule_id: str,
        contract_version: str,
        rule_version: str,
        linked_by: Optional[str] = None,
    ) -> ContractRuleLink:
        now = datetime.now(timezone.utc).isoformat()
        lnk = ContractRuleLink(
            contract_id=contract_id,
            rule_id=rule_id,
            contract_version=contract_version,
            rule_version=rule_version,
            linked_at=now,
            linked_by=linked_by,
        )
        with self._lock:
            self._rule_links.append(lnk)
        return lnk

    def get_rules_for_contract(self, contract_id: str) -> List[ContractRuleLink]:
        with self._lock:
            return [lnk for lnk in self._rule_links if lnk.contract_id == contract_id]

    def get_contracts_for_rule(self, rule_id: str) -> List[ContractRuleLink]:
        with self._lock:
            return [lnk for lnk in self._rule_links if lnk.rule_id == rule_id]

    # ------------------------------------------------------------------
    # Artifact references
    # ------------------------------------------------------------------

    def add_artifact_ref(
        self,
        decision_id: str,
        contract_id: str,
        contract_version: str,
        actor: Optional[str] = None,
    ) -> ContractArtifactRef:
        now = datetime.now(timezone.utc).isoformat()
        ref = ContractArtifactRef(
            decision_id=decision_id,
            contract_id=contract_id,
            contract_version=contract_version,
            referenced_at=now,
            actor=actor,
        )
        with self._lock:
            self._artifact_refs.append(ref)
        return ref

    def get_artifact_refs_for_contract(
        self, contract_id: str
    ) -> List[ContractArtifactRef]:
        with self._lock:
            return [r for r in self._artifact_refs if r.contract_id == contract_id]

    def get_contracts_for_decision(
        self, decision_id: str
    ) -> List[ContractArtifactRef]:
        with self._lock:
            return [r for r in self._artifact_refs if r.decision_id == decision_id]
