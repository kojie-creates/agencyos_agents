"""
WQ-323 — Version Compatibility & Artifact Longevity.

Verifies the artifact-family version registry, migrator BFS path planning,
single and multi-step migrations, unmigratable errors, per-family field-name
routing, and integrity-field semantics (canonical-bytes invariance for
CanonicalDecisionArtifact; packet_schema_version inclusion for the
AdmissibilityDecisionPacket).
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.versioning import (
    CURRENT_VERSIONS,
    UnmigratableArtifactError,
    load,
)
from src.protocols.runtime.versioning.migrator import Migrator
from src.protocols.runtime.versioning.registry import version_field


# ---------------------------------------------------------------------------
# Case 1 — Passthrough (no migrations registered)
# ---------------------------------------------------------------------------


def test_load_passthrough_when_already_at_target():
    artifact = {"schema_version": "1.0", "payload": {"a": 1}}
    loaded = load(artifact, "decision_artifact")
    assert loaded == artifact
    assert loaded is not artifact  # copy to avoid aliasing


# ---------------------------------------------------------------------------
# Case 2 — Missing version field treated as "1.0"
# ---------------------------------------------------------------------------


def test_missing_version_field_defaults_to_1_0():
    artifact = {"payload": {"a": 1}}  # no schema_version
    loaded = load(artifact, "decision_artifact")
    # Detected "1.0" == target "1.0" -> passthrough copy, no field injected
    assert loaded == artifact
    assert loaded is not artifact


# ---------------------------------------------------------------------------
# Case 3 — Single-step migration
# ---------------------------------------------------------------------------


def test_single_step_migration_fresh_migrator():
    m = Migrator()
    m.register("test_family", "1.0", "1.1", lambda d: {**d, "added": True})
    migrated = m.migrate({"schema_version": "1.0", "x": 1}, "test_family", "1.1")
    assert migrated["schema_version"] == "1.1"
    assert migrated["added"] is True
    assert migrated["x"] == 1


# ---------------------------------------------------------------------------
# Case 4 — Chained migration (1.0 -> 1.1 -> 1.2)
# ---------------------------------------------------------------------------


def test_chained_migration_fresh_migrator():
    m = Migrator()
    m.register("test_family", "1.0", "1.1", lambda d: {**d, "step1": True})
    m.register("test_family", "1.1", "1.2", lambda d: {**d, "step2": True})
    migrated = m.migrate({"schema_version": "1.0"}, "test_family", "1.2")
    assert migrated["schema_version"] == "1.2"
    assert migrated["step1"] is True
    assert migrated["step2"] is True


# ---------------------------------------------------------------------------
# Case 5 — Unmigratable raises
# ---------------------------------------------------------------------------


def test_unmigratable_raises():
    m = Migrator()
    m.register("test_family", "1.0", "1.1", lambda d: d)
    # No edge from 1.1 -> 2.0
    with pytest.raises(UnmigratableArtifactError):
        m.migrate({"schema_version": "1.0"}, "test_family", "2.0")


# ---------------------------------------------------------------------------
# Case 6 — CanonicalDecisionArtifact: version NOT in canonical bytes
# ---------------------------------------------------------------------------


def test_canonical_decision_artifact_version_excluded_from_canonical_bytes():
    from src.protocols.runtime.decision_artifact.schema import build_canonical_artifact_bytes

    common = dict(
        decision_id="d-1",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="a" * 64,
        rule_set=({"rule_id": "GOV-R001", "version": "1.0.0"},),
        trace_hash="b" * 64,
        decision="pass",
        execution_metadata={"host": "h1"},
        artifact_metadata={"generator": "g"},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
    )
    bytes_v1 = build_canonical_artifact_bytes(**common)
    bytes_v2 = build_canonical_artifact_bytes(**common)
    # Version is not an input to canonical bytes at all — signatures remain valid
    assert bytes_v1 == bytes_v2
    # The schema_version field is intentionally absent from the canonical construction
    assert b"schema_version" not in bytes_v1


# ---------------------------------------------------------------------------
# Case 7 — AdmissibilityDecisionPacket: version IN canonical bytes,
#          hash unchanged at target == 1.0
# ---------------------------------------------------------------------------


def test_admissibility_packet_hash_stable_at_target_1_0():
    from src.protocols.runtime.admissibility.decision_packet import (
        AdmissibilityDecisionPacket,
        FreshnessToken,
        compute_packet_hash,
    )

    packet = AdmissibilityDecisionPacket(
        candidate_snapshot={"candidate_admissibility": {}},
        authority_snapshot={},
        context_snapshot_ref={"snapshot_id": "s1", "snapshot_hash": "h1"},
        freshness_token=FreshnessToken(
            evaluated_at="2026-04-12T00:00:00+00:00",
            time_source="system_utc",
            ttl_seconds=60,
        ),
        evidence_bundle={},
        packet_id="p-1",
    )
    h1 = compute_packet_hash(packet)

    # Simulate load-through-migrator at the current target — no migration
    # is required so packet_schema_version stays 1.0 and hash is unchanged.
    loaded = load(
        {
            "packet_schema_version": packet.packet_schema_version,
            "packet_id": packet.packet_id,
        },
        "admissibility_packet",
    )
    assert loaded["packet_schema_version"] == "1.0"

    # Reconstruct an equivalent packet from the loaded dict fields and
    # verify the hash is identical.
    packet2 = AdmissibilityDecisionPacket(
        candidate_snapshot={"candidate_admissibility": {}},
        authority_snapshot={},
        context_snapshot_ref={"snapshot_id": "s1", "snapshot_hash": "h1"},
        freshness_token=FreshnessToken(
            evaluated_at="2026-04-12T00:00:00+00:00",
            time_source="system_utc",
            ttl_seconds=60,
        ),
        evidence_bundle={},
        packet_id="p-1",
        packet_schema_version=loaded["packet_schema_version"],
    )
    assert compute_packet_hash(packet2) == h1


# ---------------------------------------------------------------------------
# Case 8 — Per-family field-name routing
# ---------------------------------------------------------------------------


def test_per_family_field_name_routing():
    assert version_field("evidence_normalized_event") == "normalization_version"
    assert version_field("admissibility_packet") == "packet_schema_version"
    assert version_field("decision_artifact") == "schema_version"
    assert version_field("retention_policy") == "schema_version"


def test_load_reads_per_family_version_field():
    # evidence_normalized_event uses normalization_version — schema_version
    # should be ignored.
    artifact = {
        "normalization_version": "1.0",
        "schema_version": "0.0",  # irrelevant for this family
        "event_id": "e-1",
    }
    loaded = load(artifact, "evidence_normalized_event")
    assert loaded["normalization_version"] == "1.0"


# ---------------------------------------------------------------------------
# Case 9 — Registry completeness
# ---------------------------------------------------------------------------


def test_registry_completeness():
    expected = {
        "decision_artifact",
        "admissibility_packet",
        "evidence_normalized_event",
        "snapshot_system_state",
        "snapshot_record",
        "retention_policy",
        "retention_deletion_record",
        "retention_legal_hold",
        "governance_change_proposal",
        "governance_change_approval",
        "governance_versioned_change",
        "governance_approval_chain",
        "compliance_report",
        "report_registry_entry",
        "audit_workflow_input",
        "monitor_baseline",
        "workflow_version",
    }
    assert set(CURRENT_VERSIONS.keys()) == expected
