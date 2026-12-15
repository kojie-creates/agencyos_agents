"""
Artifact family registry — WQ-323.

Defines the canonical current version for each persisted artifact family and
the name of the version field that carries it on the artifact dict.
"""

from __future__ import annotations


CURRENT_VERSIONS: dict[str, str] = {
    "decision_artifact": "1.0",
    "admissibility_packet": "1.0",
    "evidence_normalized_event": "1.0",
    "snapshot_system_state": "1.0",
    "snapshot_record": "1.0",
    "retention_policy": "1.0",
    "retention_deletion_record": "1.0",
    "retention_legal_hold": "1.0",
    "governance_change_proposal": "1.0",
    "governance_change_approval": "1.0",
    "governance_versioned_change": "1.0",
    "governance_approval_chain": "1.0",
    "compliance_report": "1.0",
    "report_registry_entry": "1.0",
    "audit_workflow_input": "1.0",
    "monitor_baseline": "1.0",
    "workflow_version": "1.0",
}


FIELD_NAMES: dict[str, str] = {
    "admissibility_packet": "packet_schema_version",
    "evidence_normalized_event": "normalization_version",
}
DEFAULT_FIELD_NAME = "schema_version"


def current_version(family: str) -> str:
    """Return the canonical current version for ``family``.

    Raises:
        KeyError: if ``family`` is not registered.
    """
    return CURRENT_VERSIONS[family]


def version_field(family: str) -> str:
    """Return the name of the version field on artifacts of ``family``."""
    return FIELD_NAMES.get(family, DEFAULT_FIELD_NAME)
