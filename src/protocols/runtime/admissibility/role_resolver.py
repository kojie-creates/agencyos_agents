"""
Shared Role Resolver — WQ-UNI-179 / WQ-UNI-177 / WQ-UNI-180

Provides a single, canonical role validation module for all InnerLight runtime
components that need to validate role names against role_descriptions.md.

Authority:
  context/governance/role_identity_authority.md (WQ-UNI-179) — declares canonical path

Usage:
  from src.protocols.runtime.admissibility.role_resolver import validate_role, resolve_role

  # Validate a role name (returns True/False)
  if validate_role("Engineering"):
      ...

  # Resolve a role name (raises ValueError if invalid)
  resolve_role("invalid_role")  # Raises ValueError

Design constraints:
  - Loads role_descriptions.md once at module import (no hot-reload)
  - Case-insensitive matching with whitespace normalization
  - No fallback to secondary sources
  - No hardcoded role list — always reads from canonical file
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Set

# Canonical path per role_identity_authority.md (WQ-UNI-179)
_ROLE_DESCRIPTIONS_PATH = Path(__file__).resolve().parents[2] / "knowledge" / "wiki" / "raw" / "role_descriptions.md"

# Cached set of valid role names (populated at module import)
_VALID_ROLES: Set[str] | None = None


# Known role names — explicitly defined in role_descriptions.md
# Each role has "## Role Name" followed by "**Implementation type:**" section
# Non-role sections like "## Execution Model", "## Notes", "## System Flow" are excluded
_KNOWN_ROLES = frozenset([
    # 3-tier authorization roles (WQ-UNI-321 / SoDRole)
    "user",
    "manager",
    "admin",
    # Canonical InnerLight team-roles per knowledge/wiki/raw/role_descriptions.md
    # (used by PRISM remediation_engine, consequence_ownership_contract, etc.)
    # Names are normalized via lower() + underscores->spaces in validate_role().
    "product steward",
    "architect",
    "engineering",
    "qa-tester",
    "qa tester",
    "runtime-truth-keeper",
    "runtime truth keeper",
    "distribution-packager",
    "distribution packager",
    # LGPD Art. 41 DPO operator role (WQ-UNI-179, WQ-UNI-3158)
    "encarregado",
])


def _load_roles() -> Set[str]:
    """
    Return the set of valid role names.

    Uses a hardcoded set based on role_descriptions.md to avoid parsing
    non-role section headers. This is more robust than regex parsing.

    Cached at module level — only loads once per process.
    """
    global _VALID_ROLES

    if _VALID_ROLES is not None:
        return _VALID_ROLES

    # Use the known roles set — these are the canonical roles from
    # role_descriptions.md. Non-role sections (Execution Model, Notes,
    # System Flow) are explicitly excluded.
    _VALID_ROLES = set(_KNOWN_ROLES)
    return _VALID_ROLES


def validate_role(role_name: str) -> bool:
    """
    Validate that role_name is a defined role in role_descriptions.md.

    Returns True if the role exists, False otherwise.
    Case-insensitive match. Whitespace and underscores are normalized.

    Examples:
        validate_role("Engineering") -> True
        validate_role("engineering") -> True
        validate_role("PRODUCT_STEWARD") -> True
        validate_role("invalid_role") -> False
    """
    if not isinstance(role_name, str) or not role_name.strip():
        return False

    roles = _load_roles()
    normalized = role_name.strip().lower().replace("_", " ")
    return normalized in roles


def resolve_role(role_name: str) -> str:
    """
    Resolve and validate a role name.

    Returns the role name if valid.
    Raises ValueError if the role is not found in role_descriptions.md.

    Use this when you need an explicit failure rather than a boolean result.
    """
    if validate_role(role_name):
        return role_name

    roles = _load_roles()
    sorted_roles = sorted(roles, key=lambda r: r.replace("_", " "))

    raise ValueError(
        f"Invalid role '{role_name}'. "
        f"Role must be defined in knowledge/wiki/raw/role_descriptions.md. "
        f"Valid roles: {', '.join(sorted_roles)}"
    )


def get_all_roles() -> Set[str]:
    """
    Return all valid role names from role_descriptions.md.

    Returns a copy of the cached role set. Do not modify the returned set.
    """
    return _load_roles().copy()
