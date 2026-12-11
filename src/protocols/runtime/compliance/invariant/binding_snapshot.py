"""
WQ-UNI-515 — Cross-domain consistent snapshot for enforcement gate inputs.

Defines a content-addressed SHA-256 snapshot mechanism that freezes all
EnforcementGate.evaluate() inputs at a single bind-time point, ensuring
deterministic replayability across EVF domains.

Components:
  - BindingSnapshot: frozen dataclass capturing all gate inputs
  - compute_snapshot_hash(): deterministic SHA-256 content hash
  - SnapshotReplayResult: replay verification result
  - replay_snapshot(): verify hash + re-evaluate against EnforcementGate

Design authority: team/design/wq-uni-515-consistent-snapshot.md
Pattern: adapts AdmissibilityDecisionPacket content-addressed snapshot
(decision_packet.py) for the enforcement gate input domain.

Invariants:
  - Same snapshot -> identical EnforcementDecision across hosts and time
  - No ambient state reads in snapshot construction
  - No distributed consensus protocol
  - No vector clocks
  - EnforcementGate.evaluate() signature is unchanged
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementGate,
    ResolutionType,
    ViolationTier,
    UnblockingCondition,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord


# ---------------------------------------------------------------------------
# BindingSnapshot — frozen input packet for EnforcementGate.evaluate()
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BindingSnapshot:
    """
    WQ-UNI-515 — Frozen, content-addressable snapshot of all inputs to
    EnforcementGate.evaluate() at a single bind-time point.

    All fields are bound at capture time. No field may be resolved from
    ambient runtime state during gate evaluation. The snapshot is the
    complete frozen input to gate evaluation and to replay_snapshot().

    Fields:
        snapshot_id:             Unique identifier for this snapshot instance.
        captured_at:             ISO8601 timestamp of snapshot capture.
        route_turn:              Turn number from the route() call.
        violation_id:            Identifier for this specific violation instance.
        control_id:              UCL control being violated.
        resolution_type:         The ResolutionType classifying the violation.
        unblocking_conditions:   Ordered tuple of UnblockingCondition objects.
        active_exception:        True if caller confirmed an active authorized exception.
        condition_context:       Optional ConditionContext for condition evaluation.
        rule_evaluation_summary: Summary of rule evaluation outcomes.
        compliance_violations:   Optional list of ControlViolationRecord entries.
        exception_registry_state: Snapshot of exception registry state at bind time.
        trace_id:                Trace identifier for correlation.
        source:                  Source of this snapshot ("gov_rule" | "compliance").
        snapshot_schema_version: Schema version for cross-version compatibility.
    """

    snapshot_id: str
    captured_at: str
    route_turn: int
    violation_id: str
    control_id: str
    resolution_type: str  # ResolutionType.value string for JSON serialization
    unblocking_conditions: Tuple[Any, ...]  # tuple of UnblockingCondition or dict equivalents
    active_exception: bool
    condition_context: Optional[Any] = None  # ConditionContext or None (serialized as dict)
    rule_evaluation_summary: Dict[str, Any] = field(default_factory=dict)
    compliance_violations: List[Any] = field(default_factory=list)
    exception_registry_state: Dict[str, Any] = field(default_factory=dict)
    trace_id: str = ""
    source: str = "gov_rule"
    snapshot_schema_version: str = "1.0"


# ---------------------------------------------------------------------------
# Snapshot replay result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SnapshotReplayResult:
    """
    Result of replay_snapshot().

    Fields:
        matched:           True if replay produced identical decision to original.
        original_decision: EnforcementDecision from the original evaluation.
        replay_decision:   EnforcementDecision from the replay evaluation.
        original_hash:     Hash supplied by caller (original snapshot hash).
        computed_hash:     Hash recomputed from the snapshot.
        hash_verified:     True if original_hash == computed_hash.
        mismatch_reason:   Populated when matched=False.
    """

    matched: bool
    original_decision: Optional[EnforcementDecision]
    replay_decision: Optional[EnforcementDecision]
    original_hash: str
    computed_hash: str
    hash_verified: bool
    mismatch_reason: Optional[str]


# ---------------------------------------------------------------------------
# Serialization — deterministic JSON for content-addressed hashing
# ---------------------------------------------------------------------------


def _serialize_snapshot(snapshot: BindingSnapshot) -> str:
    """
    Produce a deterministic JSON serialization of the snapshot.

    Uses sorted keys and ASCII-safe encoding to ensure stability
    across Python versions and hosts.
    """
    payload = {
        "snapshot_id": snapshot.snapshot_id,
        "snapshot_schema_version": snapshot.snapshot_schema_version,
        "captured_at": snapshot.captured_at,
        "route_turn": snapshot.route_turn,
        "violation_id": snapshot.violation_id,
        "control_id": snapshot.control_id,
        "resolution_type": snapshot.resolution_type,
        "unblocking_conditions": [
            _serialize_condition(c) for c in snapshot.unblocking_conditions
        ],
        "active_exception": snapshot.active_exception,
        "condition_context": (
            _serialize_condition_context(snapshot.condition_context)
            if snapshot.condition_context is not None
            else None
        ),
        "rule_evaluation_summary": snapshot.rule_evaluation_summary,
        "compliance_violations": snapshot.compliance_violations,
        "exception_registry_state": snapshot.exception_registry_state,
        "trace_id": snapshot.trace_id,
        "source": snapshot.source,
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=True, default=str)


def _serialize_condition(cond: Any) -> Dict[str, Any]:
    """Serialize an UnblockingCondition to a JSON-safe dict."""
    if hasattr(cond, "condition_id"):
        return {
            "condition_id": cond.condition_id,
            "condition_type": (
                cond.condition_type.value
                if hasattr(cond.condition_type, "value")
                else str(cond.condition_type)
            ),
            "parameters": cond.parameters if hasattr(cond, "parameters") else {},
            "description": cond.description if hasattr(cond, "description") else "",
        }
    return {"raw": str(cond)}


def _serialize_condition_context(ctx: Any) -> Dict[str, Any]:
    """Serialize a ConditionContext to a JSON-safe dict."""
    result: Dict[str, Any] = {}
    for attr in (
        "trace_id", "turn_number", "sequence", "region", "jurisdiction",
        "topology_resolved", "data_origin",
    ):
        if hasattr(ctx, attr):
            val = getattr(ctx, attr)
            if hasattr(val, "value"):
                val = val.value
            result[attr] = val
    # Handle topology sub-object
    if hasattr(ctx, "topology") and ctx.topology is not None:
        topo = ctx.topology
        topo_dict: Dict[str, Any] = {}
        for attr in (
            "region_code", "jurisdiction_tag", "topology_version",
            "algorithm_ids_in_use", "key_length_in_use",
        ):
            if hasattr(topo, attr):
                val = getattr(topo, attr)
                if hasattr(val, "value"):
                    val = val.value
                topo_dict[attr] = val
        result["topology"] = topo_dict
    return result


# ---------------------------------------------------------------------------
# Hash computation
# ---------------------------------------------------------------------------


def compute_snapshot_hash(snapshot: BindingSnapshot) -> str:
    """
    Compute a content-addressable SHA-256 hash of the snapshot.

    Deterministic across hosts and Python versions.
    Same snapshot -> same hash always.
    """
    serialized = _serialize_snapshot(snapshot)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Snapshot replay
# ---------------------------------------------------------------------------


def replay_snapshot(
    snapshot: BindingSnapshot,
    original_hash: str,
    original_decision: Optional[EnforcementDecision],
    enforcement_gate: EnforcementGate,
) -> SnapshotReplayResult:
    """
    Replay an enforcement gate evaluation from a frozen snapshot.

    Steps:
      1. Recompute the snapshot hash and verify it matches original_hash.
         If the hash differs -> hash_verified=False, matched=False,
         mismatch_reason="hash_mismatch".
      2. Re-evaluate through EnforcementGate with the snapshot's bound inputs.
      3. Compare replay decision to original_decision.
         If they differ -> matched=False, mismatch_reason="decision_divergence".
      4. If hash verified and decisions match -> matched=True.

    Returns a SnapshotReplayResult. Never reads ambient state.
    """
    computed_hash = compute_snapshot_hash(snapshot)
    hash_verified = computed_hash == original_hash

    # Reconstruct arguments for EnforcementGate.evaluate()
    unblocking_conditions = _deserialize_conditions(
        snapshot.unblocking_conditions
    )
    condition_context = (
        snapshot.condition_context if snapshot.condition_context is not None
        else None
    )

    try:
        replay_decision = enforcement_gate.evaluate(
            violation_id=snapshot.violation_id,
            control_id=snapshot.control_id,
            resolution_type=ResolutionType(snapshot.resolution_type),
            unblocking_conditions=unblocking_conditions,
            active_exception=snapshot.active_exception,
            condition_context=condition_context,
        )
    except Exception as e:
        return SnapshotReplayResult(
            matched=False,
            original_decision=original_decision,
            replay_decision=None,
            original_hash=original_hash,
            computed_hash=computed_hash,
            hash_verified=hash_verified,
            mismatch_reason=f"replay_evaluation_error: {e}",
        )

    if not hash_verified:
        return SnapshotReplayResult(
            matched=False,
            original_decision=original_decision,
            replay_decision=replay_decision,
            original_hash=original_hash,
            computed_hash=computed_hash,
            hash_verified=False,
            mismatch_reason="hash_mismatch — snapshot may have been modified",
        )

    if original_decision is not None and replay_decision.enforcement_state != original_decision.enforcement_state:
        return SnapshotReplayResult(
            matched=False,
            original_decision=original_decision,
            replay_decision=replay_decision,
            original_hash=original_hash,
            computed_hash=computed_hash,
            hash_verified=True,
            mismatch_reason=(
                f"decision_divergence — original={original_decision.enforcement_state.value} "
                f"replay={replay_decision.enforcement_state.value}"
            ),
        )

    return SnapshotReplayResult(
        matched=True,
        original_decision=original_decision,
        replay_decision=replay_decision,
        original_hash=original_hash,
        computed_hash=computed_hash,
        hash_verified=True,
        mismatch_reason=None,
    )


def _deserialize_conditions(
    conditions: Tuple[Any, ...],
) -> list:
    """Deserialize unblocking conditions from stored format back to UnblockingCondition objects."""
    result = []
    for c in conditions:
        if isinstance(c, dict) and "condition_id" in c:
            from src.protocols.runtime.compliance.invariant.enforcement_gate import UnblockingCondition
            from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionType

            result.append(
                UnblockingCondition(
                    condition_id=c["condition_id"],
                    condition_type=ConditionType(c.get("condition_type", "unknown")),
                    parameters=c.get("parameters", {}),
                    description=c.get("description", ""),
                )
            )
        elif hasattr(c, "condition_id"):
            # Already an UnblockingCondition object
            result.append(c)
        else:
            # Passthrough for unknown types
            result.append(c)
    return result


# ---------------------------------------------------------------------------
# Snapshotter — capture utility
# ---------------------------------------------------------------------------


class Snapshotter:
    """
    Utility for capturing BindingSnapshot instances and managing snapshot
    lifecycle during enforcement gate evaluation.

    Provides a single capture() method that assembles all gate inputs into
    a BindingSnapshot at a consistent point in time.
    """

    def capture(
        self,
        *,
        route_turn: int,
        violation_id: str,
        control_id: str,
        resolution_type: ResolutionType,
        unblocking_conditions: list,
        active_exception: bool = False,
        condition_context: Optional[ConditionContext] = None,
        rule_evaluation_summary: Optional[Dict[str, Any]] = None,
        compliance_violations: Optional[List[Any]] = None,
        exception_registry_state: Optional[Dict[str, Any]] = None,
        trace_id: str = "",
        source: str = "gov_rule",
    ) -> BindingSnapshot:
        """
        Capture a consistent BindingSnapshot at a single point in time.

        All gate inputs are frozen into the snapshot at this call. The
        snapshot is independent of subsequent state changes.
        """
        captured_at = datetime.now(timezone.utc).isoformat()

        return BindingSnapshot(
            snapshot_id=str(uuid.uuid4()),
            captured_at=captured_at,
            route_turn=route_turn,
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=resolution_type.value,
            unblocking_conditions=tuple(unblocking_conditions),
            active_exception=active_exception,
            condition_context=condition_context,
            rule_evaluation_summary=rule_evaluation_summary or {},
            compliance_violations=compliance_violations or [],
            exception_registry_state=exception_registry_state or {},
            trace_id=trace_id,
            source=source,
            snapshot_schema_version="1.0",
        )


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "BindingSnapshot",
    "SnapshotReplayResult",
    "Snapshotter",
    "compute_snapshot_hash",
    "replay_snapshot",
]
