"""
Post-migration signature/integrity re-verification — WQ-323.

Per-family rules governing whether an existing signature or content hash
remains valid after a migration.
"""

from __future__ import annotations


def reverify_signature(family: str, migrated: dict, original: dict) -> bool:
    """Return whether the migrated artifact's integrity proof is still valid.

    Rules:
        admissibility_packet:
            ``packet_schema_version`` is part of the canonical bytes; callers
            must recompute ``packet_hash`` after migration.  This function
            returns False to force recomputation.
        decision_artifact / snapshot_record:
            Version is NOT in the canonical byte construction, so any existing
            Ed25519 signature remains valid across migrations.
        Other families:
            No cryptographic integrity field — trivially True.
    """
    if family == "admissibility_packet":
        return False
    if family in ("decision_artifact", "snapshot_record"):
        return True
    return True
