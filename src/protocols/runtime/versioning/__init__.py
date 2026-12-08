"""
Version compatibility and artifact longevity — WQ-323.

Public API:
    load                       — load an artifact, migrating if necessary.
    register_migration         — register a migration edge for a family.
    MIGRATOR                   — module-level Migrator singleton.
    CURRENT_VERSIONS           — canonical current version per artifact family.
    UnmigratableArtifactError  — raised when no migration path exists.
"""

from runtime.versioning.loader import load
from runtime.versioning.migrator import (
    MIGRATOR,
    UnmigratableArtifactError,
    register_migration,
)
from runtime.versioning.registry import CURRENT_VERSIONS

__all__ = [
    "load",
    "register_migration",
    "MIGRATOR",
    "CURRENT_VERSIONS",
    "UnmigratableArtifactError",
]
