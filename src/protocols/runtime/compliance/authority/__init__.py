"""Compliance authority registry — WQ-UNI-3059.

Public API:
  - RuleAuthority, AuthorityDeclaration, AuthorityConflict
  - AuthorityRegistry
  - ConflictResolver
  - create_router() — FastAPI router for POST /api/v1/authority/rules
  - register_all_authorities() — register authority declarations at startup
"""

from src.protocols.runtime.compliance.authority.schema import (
    AuthorityConflict,
    AuthorityDeclaration,
    RuleAuthority,
    OWNERSHIP_BASIS_CONTRACTUAL,
    OWNERSHIP_BASIS_REGULATORY,
    OWNERSHIP_BASIS_ORGANISATIONAL,
)

from src.protocols.runtime.compliance.authority.registry import AuthorityRegistry
from src.protocols.runtime.compliance.authority.conflict_resolver import ConflictResolver
from src.protocols.runtime.compliance.authority.rest_api import create_router
from src.protocols.runtime.compliance.authority.authority_registration import (
    register_all_authorities,
)

__all__ = [
    "AuthorityConflict",
    "AuthorityDeclaration",
    "RuleAuthority",
    "OWNERSHIP_BASIS_CONTRACTUAL",
    "OWNERSHIP_BASIS_REGULATORY",
    "OWNERSHIP_BASIS_ORGANISATIONAL",
    "AuthorityRegistry",
    "ConflictResolver",
    "create_router",
    "register_all_authorities",
]
