"""
SharedCanonicalRoleResolver — WQ-UNI-146.

Loads knowledge/wiki/raw/role_descriptions.md once at construction and
provides canonical role resolution for all downstream consumers
(WQ-UNI-147, Harness B, Harness C, OBEXGATE resolver path, intake engine).

Per role_identity_authority.md: all code that resolves a role name MUST
resolve against the single canonical file. No hardcoded frozensets.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import ClassVar


class InvalidRoleError(Exception):
    """
    Raised when a role name is not found in role_descriptions.md.

    Per role_identity_authority.md: reject any role name not present in
    the file with a typed construction failure.
    """

    pass


# Canonical path — per role_identity_authority.md section 1
_ROLE_DESCRIPTIONS_PATH = Path(
    os.environ.get(
        "ORIN_ROOT",
        str(Path(__file__).resolve().parents[3]),  # runtime/compliance/rbac -> Orin
    )
) / "knowledge" / "wiki" / "raw" / "role_descriptions.md"

# Singleton cache across all resolver instances
_cached_role_names: frozenset[str] | None = None
_cache_lock = object()


def _load_role_names_from_canonical() -> frozenset[str]:
    """
    Load all role names from the canonical role_descriptions.md file.

    Parses the markdown for lines that start with ## or ##/ (section headers)
    and extracts the role name. Role names are matched case-insensitively.

    Returns
    -------
    frozenset[str]: Canonical role names, lowercased for case-insensitive matching.
    """
    global _cached_role_names

    if _cached_role_names is not None:
        return _cached_role_names

    path = _ROLE_DESCRIPTIONS_PATH
    if not path.exists():
        # Fallback for environments where ORIN_ROOT is not set correctly
        path = Path(__file__).resolve().parents[3] / "knowledge" / "wiki" / "raw" / "role_descriptions.md"

    role_names: set[str] = set()

    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise RuntimeError(
            f"Canonical role_descriptions.md not found at {path}. "
            "Set ORIN_ROOT environment variable or ensure the file exists."
        )

    # Parse section headers: ## RoleName or ### RoleName (markdown headers)
    for line in content.splitlines():
        stripped = line.strip()
        # Match ## followed by role name (captures the name after ## or ###)
        m = re.match(r"^#{2,3}\s+([A-Za-z][A-Za-z0-9 _\-]+)$", stripped)
        if m:
            name = m.group(1).strip()
            # Normalize: lowercase, collapse internal whitespace
            normalized = re.sub(r"\s+", "_", name.lower())
            role_names.add(normalized)

    _cached_role_names = frozenset(role_names)
    return _cached_role_names


class SharedCanonicalRoleResolver:
    """
    Resolves role names against the canonical role_descriptions.md.

    This is the single shared resolver for all downstream consumers.
    Per role_identity_authority.md section 4, no ticket may implement
    a parallel resolver.

    Usage
    -----
    resolver = SharedCanonicalRoleResolver()
    canonical = resolver.resolve("Engineering")   # returns "engineering"
    canonical = resolver.resolve("engineering")     # returns "engineering"
    resolver.resolve("InvalidRole")                # raises InvalidRoleError
    """

    _instance: ClassVar["SharedCanonicalRoleResolver | None"] = None
    _role_names: frozenset[str]

    def __new__(cls) -> "SharedCanonicalRoleResolver":
        """Singleton — one resolver per process."""
        if cls._instance is None:
            instance = super().__new__(cls)
            instance._role_names = _load_role_names_from_canonical()
            cls._instance = instance
        return cls._instance

    def resolve(self, role_name: str) -> str:
        """
        Resolve a role name to its canonical form.

        Resolution is case-insensitive with leading/trailing whitespace trimmed.
        Returns the canonical lowercase underscore-separated form
        (e.g., "Engineering" -> "engineering").

        Parameters
        ----------
        role_name: str
            The role name to resolve.

        Returns
        -------
        str: Canonical role name (lowercase, underscore-separated).

        Raises
        ------
        InvalidRoleError
            If the role name is not found in role_descriptions.md.
        """
        if not role_name:
            raise InvalidRoleError("Role name cannot be empty.")

        normalized = role_name.strip().lower()
        if normalized not in self._role_names:
            raise InvalidRoleError(
                f"Role '{role_name}' is not a canonical role. "
                f"Canonical roles: {sorted(self._role_names)}."
            )
        return normalized

    def is_valid(self, role_name: str) -> bool:
        """
        Check if a role name is valid without raising.

        Parameters
        ----------
        role_name: str
            The role name to check.

        Returns
        -------
        bool: True if valid, False otherwise.
        """
        try:
            self.resolve(role_name)
            return True
        except InvalidRoleError:
            return False
