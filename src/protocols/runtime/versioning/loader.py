"""
Artifact loader entry point — WQ-323.

A single function that, given a raw artifact dict and its family, returns a
dict at the current (or caller-specified) target version.  No-op when the
artifact is already at the target version; otherwise delegates to the module
migrator.
"""

from __future__ import annotations

from src.protocols.runtime.versioning.migrator import MIGRATOR
from src.protocols.runtime.versioning.registry import current_version, version_field


def load(
    artifact: dict,
    family: str,
    *,
    target_version: str | None = None,
) -> dict:
    """Return ``artifact`` at ``target_version`` (defaults to the family current).

    Steps:
        1. Look up the version field for ``family``.
        2. Read the artifact's detected version (default "1.0" when absent).
        3. Short-circuit (returns a shallow copy) when detected == target.
        4. Otherwise, delegate to ``MIGRATOR.migrate``.
    """
    field = version_field(family)
    detected = artifact.get(field, "1.0")
    target = target_version or current_version(family)
    if detected == target:
        return dict(artifact)
    return MIGRATOR.migrate(artifact, family, target)
