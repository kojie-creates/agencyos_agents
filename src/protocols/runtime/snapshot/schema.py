"""
Snapshot schema types — WQ-267.

All types are frozen dataclasses.  No mutable state; safe to pass across
thread boundaries and to serialize to JSON.

Note on naming: ``RuleVersionEntry`` here is distinct from the identically-
named class in ``runtime/rule_engine/version_store.py``.  The version_store
entry carries full lifecycle metadata; the snapshot entry is a minimal
(rule_id, version) pair representing the ACTIVE version at capture time.
Engineering must not conflate the two.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# SnapshotKind
# ---------------------------------------------------------------------------

class SnapshotKind(str, enum.Enum):
    """
    Trigger category for a system state snapshot.

    Values:
        decision_point  — snapshot taken immediately before or after a
                          governance decision is evaluated.  ``decision_id``
                          on the parent ``SystemStateSnapshot`` is always set.
        rule_change     — snapshot taken when a rule lifecycle transition is
                          recorded (e.g. DRAFT -> ACTIVE).  ``decision_id``
                          may be None.
        policy_change   — snapshot taken when a policy version is promoted.
                          ``decision_id`` may be None.
    """

    decision_point = "decision_point"
    rule_change = "rule_change"
    policy_change = "policy_change"


# ---------------------------------------------------------------------------
# RuleVersionEntry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RuleVersionEntry:
    """
    Minimal record of a single rule's active version at snapshot capture time.

    This is intentionally smaller than ``runtime.rule_engine.version_store.
    RuleVersionEntry``, which carries full lifecycle metadata.  The snapshot
    entry exists solely to answer "what version was active for rule X when
    this snapshot was taken?" — no lifecycle state or author provenance.

    Fields:
        rule_id:  Governance rule identifier (e.g. "GOV-R004").  Matches
                  rule_id in ``context/governance/rules/`` and
                  ``rule_framework_mappings.json``.
        version:  Semver string of the active version at capture time
                  (e.g. "1.0.0").  Sourced from
                  ``RuleVersionStore.get_current_version()``.
    """

    rule_id: str
    version: str


# ---------------------------------------------------------------------------
# SystemStateSnapshot
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SystemStateSnapshot:
    """
    Immutable record of full system state at a decision point.

    Enables an auditor to reconstruct the exact configuration that governed a
    decision: which rule versions were active, which policy versions were bound,
    and what environment metadata was present.

    Fields:
        snapshot_id:           UUID4 string (no hyphens stripped).  Assigned by
                               ``SnapshotCapturer`` at capture time.
        kind:                  ``SnapshotKind`` indicating what triggered this
                               capture.
        decision_id:           Identifier of the governance decision this
                               snapshot is anchored to.  None when ``kind`` is
                               not ``decision_point`` or when the caller does
                               not provide one.
        rule_versions:         Tuple of ``RuleVersionEntry``, one per rule that
                               had an ACTIVE entry in the version store at
                               capture time.  Empty tuple when the version store
                               is empty or unavailable.
        policy_versions:       Dict mapping policy_id -> version string for all
                               policies that were resolvable at capture time.
                               Empty dict when no policy store is wired
                               (policy_store is optional per hard constraint 5).
        environment_metadata:  Arbitrary key/value pairs describing runtime
                               environment at capture time (e.g. host,
                               process_id, git_sha, model_host).  Engineering
                               populates via ``extra_metadata`` passed to
                               ``SnapshotCapturer.capture()``.  Must be JSON-
                               serialisable.
        captured_at:           ISO8601 UTC timestamp of capture.
    """

    snapshot_id: str
    kind: SnapshotKind
    decision_id: str | None
    rule_versions: tuple[RuleVersionEntry, ...]
    policy_versions: dict[str, str]
    environment_metadata: dict
    captured_at: str
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """
        Return a JSON-safe plain dict representation.

        Converts ``SnapshotKind`` enum to its string value and
        ``RuleVersionEntry`` tuples to lists of dicts so the result survives
        ``json.dumps`` without a custom encoder.

        Returns:
            dict with keys matching field names; nested types are plain Python
            primitives (str, int, list, dict).
        """
        return {
            "snapshot_id": self.snapshot_id,
            "kind": self.kind.value,
            "decision_id": self.decision_id,
            "rule_versions": [
                {"rule_id": rv.rule_id, "version": rv.version}
                for rv in self.rule_versions
            ],
            "policy_versions": dict(self.policy_versions),
            "environment_metadata": dict(self.environment_metadata),
            "captured_at": self.captured_at,
            "schema_version": self.schema_version,
        }
