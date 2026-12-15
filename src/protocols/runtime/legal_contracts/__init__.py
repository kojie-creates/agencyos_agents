"""
runtime.legal_contracts — Legal Contract Mapping & Compliance Alignment Layer (WQ-307).

Public surface
--------------
Schema:
    ContractStatus      — enumeration of contract lifecycle states
    ContractRecord      — frozen dataclass representing a legal contract
    ContractPolicyLink  — frozen dataclass linking a contract to a policy
    ContractRuleLink    — frozen dataclass linking a contract to a rule
    ContractArtifactRef — frozen dataclass for referencing contracts in decision artifacts

Registry:
    ContractRegistry    — register(), get(), list_all(), get_by_status()

Mapper:
    ContractMapper      — link_policy(), link_rule(), get_policies_for_contract(),
                          get_rules_for_contract(), get_contracts_for_policy()
"""

from .schema import (
    ContractStatus,
    ContractRecord,
    ContractPolicyLink,
    ContractRuleLink,
    ContractArtifactRef,
)
from .registry import ContractRegistry
from .mapper import ContractMapper

__all__ = [
    "ContractStatus",
    "ContractRecord",
    "ContractPolicyLink",
    "ContractRuleLink",
    "ContractArtifactRef",
    "ContractRegistry",
    "ContractMapper",
]
