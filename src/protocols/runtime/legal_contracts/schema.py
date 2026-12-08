"""
Legal Contract Schema — WQ-307.

Defines ContractStatus enum, ContractRecord (definition), and link types
for contract-to-policy and contract-to-rule mappings.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - IDs are caller-assigned strings.
    - All types have to_dict() returning a plain dict safe for JSON serialisation.
    - No I/O in this module.
    - Mapping is declarative — no legal text interpretation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class ContractStatus(str, Enum):
    """
    Lifecycle states for a legal contract.

    draft      — Contract is being prepared; not yet effective.
    active     — Contract is in effect.
    expired    — Contract term has ended.
    terminated — Contract was terminated before natural expiry.
    superseded — Contract was replaced by a newer version.
    """

    draft = "draft"
    active = "active"
    expired = "expired"
    terminated = "terminated"
    superseded = "superseded"


@dataclass(frozen=True)
class ContractRecord:
    """
    Immutable representation of a legal contract.

    Fields
    ------
    contract_id      : Unique identifier string (e.g. "CONTRACT-001").
    name             : Human-readable contract name.
    version          : Semver string (e.g. "1.0.0").
    status           : ContractStatus lifecycle state.
    effective_date   : ISO8601 date string when the contract takes effect.
    expiry_date      : ISO8601 date string when the contract expires; None if open-ended.
    parties          : Tuple of party names or IDs bound by this contract.
    jurisdiction     : Regulatory jurisdiction (e.g. "EU", "GLOBAL").
    owner            : actor_id of the person responsible for this contract.
    created_at       : ISO8601 UTC timestamp.
    updated_at       : ISO8601 UTC timestamp.
    description      : Optional free-text description.
    """

    contract_id: str
    name: str
    version: str
    status: ContractStatus
    effective_date: str
    expiry_date: Optional[str]
    parties: tuple
    jurisdiction: str
    owner: str
    created_at: str
    updated_at: str
    description: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_id": self.contract_id,
            "name": self.name,
            "version": self.version,
            "status": self.status.value,
            "effective_date": self.effective_date,
            "expiry_date": self.expiry_date,
            "parties": list(self.parties),
            "jurisdiction": self.jurisdiction,
            "owner": self.owner,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "description": self.description,
        }


@dataclass(frozen=True)
class ContractPolicyLink:
    """
    Declarative link from a contract to a policy.

    Fields
    ------
    contract_id       : Contract identifier.
    policy_id         : Policy identifier.
    contract_version  : Version of the contract at link time.
    policy_version    : Version of the policy at link time.
    linked_at         : ISO8601 UTC timestamp.
    linked_by         : Optional actor_id who created this link.
    """

    contract_id: str
    policy_id: str
    contract_version: str
    policy_version: str
    linked_at: str
    linked_by: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_id": self.contract_id,
            "policy_id": self.policy_id,
            "contract_version": self.contract_version,
            "policy_version": self.policy_version,
            "linked_at": self.linked_at,
            "linked_by": self.linked_by,
        }


@dataclass(frozen=True)
class ContractRuleLink:
    """
    Declarative link from a contract to a governance rule.

    Fields
    ------
    contract_id       : Contract identifier.
    rule_id           : Governance rule identifier.
    contract_version  : Version of the contract at link time.
    rule_version      : Version of the rule at link time.
    linked_at         : ISO8601 UTC timestamp.
    linked_by         : Optional actor_id who created this link.
    """

    contract_id: str
    rule_id: str
    contract_version: str
    rule_version: str
    linked_at: str
    linked_by: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contract_id": self.contract_id,
            "rule_id": self.rule_id,
            "contract_version": self.contract_version,
            "rule_version": self.rule_version,
            "linked_at": self.linked_at,
            "linked_by": self.linked_by,
        }


@dataclass(frozen=True)
class ContractArtifactRef:
    """
    Reference to a contract included in a decision artifact.

    Fields
    ------
    decision_id       : Decision artifact identifier.
    contract_id       : Contract identifier.
    contract_version  : Version of the contract at reference time.
    referenced_at     : ISO8601 UTC timestamp.
    actor             : Optional actor_id who made the decision.
    """

    decision_id: str
    contract_id: str
    contract_version: str
    referenced_at: str
    actor: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
            "referenced_at": self.referenced_at,
            "actor": self.actor,
        }
