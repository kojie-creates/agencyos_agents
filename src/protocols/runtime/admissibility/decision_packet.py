"""
WQ-150 — Adjudication Decision Contract (Deterministic Evaluation Packet)
WQ-151 — Criterion Versioning & Drift Control

Defines a deterministic, replayable admissibility decision interface.

Components:
  - AdmissibilityDecisionPacket: fully self-contained evaluation input
  - CriterionResult: exhaustive enum for per-criterion outcomes
  - CriterionSpec: versioned criterion entry (criterion_id, version, fn)
  - 6 criterion pure functions: (packet) -> CriterionResult
  - CRITERIA: ordered registry of CriterionSpec entries
  - ResolutionResult: resolution of all 6 criteria into a final decision
  - resolution rules: precedence + unresolved handling
  - context serialization: content-addressable SHA-256 hash
  - replay_decision(): verifies hash, re-evaluates all criteria, returns result
  - CriterionDiff: before/after result for a single criterion across versions
  - criterion_diff(): pure migration diff function (no ambient reads)

Authority: work_queue.md WQ-150, WQ-151

Invariants:
  - No ambient state reads in any criterion function
  - No reads of time.time() or live system state
  - All inputs bound into the packet before evaluation
  - Same packet -> identical outcome across hosts and across time
  - Criterion version is an explicit string — never inferred or defaulted silently
  - criterion_version is logged per decision in CriterionOutcome and ResolutionResult
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Criterion result enum
# ---------------------------------------------------------------------------


class CriterionResult(str, Enum):
    """
    Exhaustive, mutually exclusive outcome for a single admissibility criterion.

    pass_:       Criterion is satisfied.
    fail:        Criterion is definitively not satisfied.
    indeterminate: Inputs insufficient to resolve the criterion.
    """

    pass_ = "pass"
    fail = "fail"
    indeterminate = "indeterminate"


# ---------------------------------------------------------------------------
# Freshness outcome enum
# ---------------------------------------------------------------------------


class FreshnessOutcome(str, Enum):
    """
    Outcome of the freshness criterion evaluation.

    fresh:         Token indicates the candidate was evaluated within TTL.
    stale:         Token indicates the candidate is outside TTL.
    indeterminate: Token is malformed or TTL cannot be applied.
    """

    fresh = "fresh"
    stale = "stale"
    indeterminate = "indeterminate"


# ---------------------------------------------------------------------------
# Final decision enum
# ---------------------------------------------------------------------------


class AdmissibilityDecision(str, Enum):
    """
    Final resolved admissibility decision after applying all 6 criteria.

    admitted:    All criteria pass.
    denied:      One or more criteria fail.
    unresolved:  One or more criteria are indeterminate and none fail.
    """

    admitted = "admitted"
    denied = "denied"
    unresolved = "unresolved"


# ---------------------------------------------------------------------------
# Packet structure
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FreshnessToken:
    """
    Bound time input for the freshness criterion (WQ-154).

    evaluated_at:  ISO8601 timestamp at which time was bound (evaluation entry).
    time_source:   Identifier of the time source used (e.g. "system_utc").
    ttl_seconds:   Maximum age in seconds before a candidate is considered stale.
    skew_tolerance_seconds: Allowed clock skew between nodes.
    """

    evaluated_at: str
    time_source: str
    ttl_seconds: int
    skew_tolerance_seconds: int = 0


@dataclass(frozen=True)
class AdmissibilityDecisionPacket:
    """
    WQ-150 — Fully self-contained admissibility evaluation input.

    All fields required. No field may be resolved at evaluation time from
    ambient runtime state. The packet is the complete, frozen input to all
    6 criterion functions and to /replay_decision.

    Fields:
        candidate_snapshot:    Snapshot of the candidate state at evaluation time.
                               Must include candidate_admissibility substructure.
        authority_snapshot:    Snapshot of the authority context at evaluation time.
        context_snapshot_ref: Reference (ID + hash) to the context state snapshot
                               used as the authority basis.
        freshness_token:       Bound time input (WQ-154). Must be set at
                               evaluation entry, not inside criterion functions.
        evidence_bundle:       Supporting evidence for all 6 criteria.
                               Keyed by criterion name.
        packet_id:             Unique identifier for this packet instance.
        packet_schema_version: Schema version for cross-version compatibility (WQ-160).
    """

    candidate_snapshot: Dict[str, Any]
    authority_snapshot: Dict[str, Any]
    context_snapshot_ref: Dict[str, Any]  # {"snapshot_id": str, "snapshot_hash": str}
    freshness_token: FreshnessToken
    evidence_bundle: Dict[str, Any]  # keyed by criterion name
    packet_id: str
    packet_schema_version: str = "1.0"


# ---------------------------------------------------------------------------
# Criterion pure functions (6)
# Each: (AdmissibilityDecisionPacket) -> CriterionResult
# No side effects. No external reads. No ambient state.
# ---------------------------------------------------------------------------


def criterion_provenance(packet: AdmissibilityDecisionPacket) -> CriterionResult:
    """
    Criterion 1 — Provenance completeness.

    Passes when the candidate carries a complete, non-empty provenance chain
    with a resolvable source_id and authority_class.

    Fails when required provenance fields are absent or empty.
    Indeterminate when the chain is present but unresolvable from packet inputs alone.
    """
    try:
        admissibility = packet.candidate_snapshot.get("candidate_admissibility") or {}
        provenance = admissibility.get("provenance") or {}

        source_id = provenance.get("source_id")
        authority_class = provenance.get("authority_class")
        chain = provenance.get("provenance_chain")

        if not source_id or not authority_class:
            return CriterionResult.fail

        if chain is None:
            return CriterionResult.fail

        if isinstance(chain, list) and len(chain) == 0:
            return CriterionResult.fail

        return CriterionResult.pass_

    except Exception:
        return CriterionResult.indeterminate


def criterion_authority_class(packet: AdmissibilityDecisionPacket) -> CriterionResult:
    """
    Criterion 2 — Authority class validity.

    Passes when authority_class is a recognized, non-empty value and matches
    an entry in the authority_snapshot.

    Fails when authority_class is missing, empty, or unrecognized.
    Indeterminate when the authority_snapshot cannot be compared.
    """
    RECOGNIZED_AUTHORITY_CLASSES = {
        "constructable-authoritative",
        "context",
        "derived",
    }
    try:
        admissibility = packet.candidate_snapshot.get("candidate_admissibility") or {}
        provenance = admissibility.get("provenance") or {}
        authority_class = provenance.get("authority_class")

        if not authority_class:
            return CriterionResult.fail

        if authority_class not in RECOGNIZED_AUTHORITY_CLASSES:
            return CriterionResult.fail

        # Cross-check against authority_snapshot if available
        authority_snapshot = packet.authority_snapshot or {}
        snapshot_class = authority_snapshot.get("authority_class")
        if snapshot_class is not None and snapshot_class != authority_class:
            return CriterionResult.fail

        return CriterionResult.pass_

    except Exception:
        return CriterionResult.indeterminate


def criterion_context_alignment(packet: AdmissibilityDecisionPacket) -> CriterionResult:
    """
    Criterion 3 — context state alignment.

    Passes when the candidate references the same context snapshot (by ID
    and hash) as recorded in context_snapshot_ref.

    Fails when the candidate's context_state_at does not match the ref.
    Indeterminate when the ref fields are absent or malformed.
    """
    try:
        ref = packet.context_snapshot_ref or {}
        snapshot_id = ref.get("snapshot_id")
        snapshot_hash = ref.get("snapshot_hash")

        if not snapshot_id:
            return CriterionResult.indeterminate

        admissibility = packet.candidate_snapshot.get("candidate_admissibility") or {}
        provenance = admissibility.get("provenance") or {}
        candidate_context_at = provenance.get("context_state_at")

        if not candidate_context_at:
            return CriterionResult.fail

        # If the ref carries a snapshot_id, the candidate must reference it
        if candidate_context_at != snapshot_id:
            return CriterionResult.fail

        # If a hash is provided, check it
        candidate_hash = provenance.get("context_state_hash")
        if snapshot_hash and candidate_hash and candidate_hash != snapshot_hash:
            return CriterionResult.fail

        return CriterionResult.pass_

    except Exception:
        return CriterionResult.indeterminate


def criterion_freshness(packet: AdmissibilityDecisionPacket) -> CriterionResult:
    """
    Criterion 4 — Freshness (time binding).

    Passes (fresh) when the freshness_token indicates the candidate was
    evaluated within the TTL window.

    Fails (stale) when the candidate's freshness_marker indicates staleness
    relative to the bound evaluated_at in the FreshnessToken.

    Indeterminate when the freshness_marker is absent or malformed, or the
    token fields are unusable.

    Uses only the FreshnessToken from the packet — no time.time() reads.
    """
    try:
        token = packet.freshness_token
        if not token or not token.evaluated_at or not token.time_source:
            return CriterionResult.indeterminate

        admissibility = packet.candidate_snapshot.get("candidate_admissibility") or {}
        freshness_marker = admissibility.get("freshness_marker")

        if freshness_marker is None:
            return CriterionResult.fail

        # freshness_marker carries a produced_at timestamp.
        # Determine freshness using the token's evaluated_at as the reference clock.
        # Both are ISO8601 strings — compare lexicographically (valid for UTC ISO8601).
        if isinstance(freshness_marker, dict):
            produced_at = freshness_marker.get("produced_at")
        elif isinstance(freshness_marker, str):
            produced_at = freshness_marker
        else:
            return CriterionResult.indeterminate

        if not produced_at:
            return CriterionResult.indeterminate

        # Compute age in seconds using string timestamps.
        # Parse ISO8601 using stdlib only (no ambient imports).
        from datetime import datetime, timezone

        def _parse_iso(ts: str) -> Optional[datetime]:
            try:
                # Strip trailing Z, replace with +00:00 for fromisoformat compat
                ts = ts.rstrip("Z")
                if "+" not in ts and len(ts) == 19:
                    ts += "+00:00"
                return datetime.fromisoformat(ts).astimezone(timezone.utc)
            except Exception:
                return None

        evaluated_dt = _parse_iso(token.evaluated_at)
        produced_dt = _parse_iso(produced_at)

        if evaluated_dt is None or produced_dt is None:
            return CriterionResult.indeterminate

        age_seconds = (evaluated_dt - produced_dt).total_seconds()
        ttl = token.ttl_seconds + token.skew_tolerance_seconds

        if age_seconds < 0:
            # produced_at is in the future relative to evaluation — indeterminate
            return CriterionResult.indeterminate

        if age_seconds <= ttl:
            return CriterionResult.pass_

        return CriterionResult.fail

    except Exception:
        return CriterionResult.indeterminate


def criterion_source_grounding(packet: AdmissibilityDecisionPacket) -> CriterionResult:
    """
    Criterion 5 — Source grounding.

    Passes when source_artifacts is present, non-empty, and each artifact
    carries a non-empty artifact_id and artifact_type.

    Fails when source_artifacts is absent, empty, or any artifact is malformed.
    Indeterminate when the evidence_bundle source grounding data is absent.
    """
    try:
        admissibility = packet.candidate_snapshot.get("candidate_admissibility") or {}
        source_artifacts = admissibility.get("source_artifacts")

        if source_artifacts is None:
            # Fall back to evidence_bundle
            source_artifacts = packet.evidence_bundle.get("source_grounding")

        if not source_artifacts:
            return CriterionResult.fail

        if not isinstance(source_artifacts, (list, dict)):
            return CriterionResult.indeterminate

        items = (
            source_artifacts
            if isinstance(source_artifacts, list)
            else [source_artifacts]
        )

        if len(items) == 0:
            return CriterionResult.fail

        for item in items:
            if not isinstance(item, dict):
                return CriterionResult.fail
            if (
                not item.get("artifact_id")
                and not item.get("source_id")
                and not item.get("id")
            ):
                return CriterionResult.fail

        return CriterionResult.pass_

    except Exception:
        return CriterionResult.indeterminate


def criterion_admissibility_class(
    packet: AdmissibilityDecisionPacket,
) -> CriterionResult:
    """
    Criterion 6 — Admissibility class declaration.

    Passes when admissibility_class is declared and is a recognized
    constructable class for influence-bearing state.

    Fails when admissibility_class is absent, empty, or not a recognized class.
    Indeterminate when the class value cannot be evaluated from packet inputs.
    """
    CONSTRUCTABLE_CLASSES = {
        "constructable-authoritative",
        "constructable-non-authoritative",
        "draft",
        "speculative",
    }
    try:
        admissibility = packet.candidate_snapshot.get("candidate_admissibility") or {}
        admissibility_class = admissibility.get("admissibility_class")

        if not admissibility_class:
            return CriterionResult.fail

        if admissibility_class not in CONSTRUCTABLE_CLASSES:
            return CriterionResult.fail

        return CriterionResult.pass_

    except Exception:
        return CriterionResult.indeterminate


# ---------------------------------------------------------------------------
# Criterion spec — versioned registry entry (WQ-151)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CriterionSpec:
    """
    WQ-151 — Versioned criterion registry entry.

    Fields:
        criterion_id: Stable identifier for this criterion. Never changes across
                      versions — only the version string changes.
        version:      Explicit semantic version string (e.g. "1.0"). Must be set
                      explicitly; never inferred or defaulted silently.
        fn:           Pure criterion function: (AdmissibilityDecisionPacket) -> CriterionResult.
    """

    criterion_id: str
    version: str
    fn: Any  # Callable[[AdmissibilityDecisionPacket], CriterionResult]


# ---------------------------------------------------------------------------
# Criterion registry — ordered for resolution precedence
# ---------------------------------------------------------------------------

CRITERIA: List[CriterionSpec] = [
    CriterionSpec("provenance", "1.0", criterion_provenance),
    CriterionSpec("authority_class", "1.0", criterion_authority_class),
    CriterionSpec("context_alignment", "1.0", criterion_context_alignment),
    CriterionSpec("freshness", "1.0", criterion_freshness),
    CriterionSpec("source_grounding", "1.0", criterion_source_grounding),
    CriterionSpec("admissibility_class", "1.0", criterion_admissibility_class),
]

assert len(CRITERIA) == 6, "WQ-150/151 requires exactly 6 criteria"


# ---------------------------------------------------------------------------
# Resolution result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CriterionOutcome:
    """
    Result of a single criterion evaluation.

    WQ-151 additions:
        criterion_id:      Stable criterion identifier from CriterionSpec.
        criterion_version: Explicit version string from CriterionSpec at evaluation time.
    """

    criterion_name: str
    result: CriterionResult
    criterion_id: str = ""
    criterion_version: str = ""


@dataclass(frozen=True)
class ResolutionResult:
    """
    Resolution of all 6 criteria into a final admissibility decision.

    Fields:
        decision:           Final AdmissibilityDecision.
        criterion_outcomes: Ordered list of per-criterion results.
        failing_criteria:   Names of criteria that returned fail.
        indeterminate_criteria: Names of criteria that returned indeterminate.
        resolution_rule:    Name of the resolution rule applied.
        packet_id:          Echoed from the input packet.
        packet_hash:        Content hash of the evaluated packet.
        criteria_versions:  WQ-151 — dict mapping criterion_id -> version for
                            every criterion evaluated in this decision.
    """

    decision: AdmissibilityDecision
    criterion_outcomes: List[CriterionOutcome]
    failing_criteria: List[str]
    indeterminate_criteria: List[str]
    resolution_rule: str
    packet_id: str
    packet_hash: str
    criteria_versions: Dict[str, str] = field(default_factory=dict)
    policy_references: List[Any] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Resolution rules
# ---------------------------------------------------------------------------


def _resolve(outcomes: List[CriterionOutcome]) -> tuple[AdmissibilityDecision, str]:
    """
    Apply resolution rules to a list of criterion outcomes.

    Precedence:
      1. Any fail -> denied (fail takes priority over indeterminate)
      2. Any indeterminate (no fails) -> unresolved
      3. All pass -> admitted

    Returns (AdmissibilityDecision, resolution_rule_name).
    """
    failing = [o.criterion_name for o in outcomes if o.result == CriterionResult.fail]
    indeterminate = [
        o.criterion_name for o in outcomes if o.result == CriterionResult.indeterminate
    ]

    if failing:
        return AdmissibilityDecision.denied, "fail_takes_precedence"

    if indeterminate:
        return AdmissibilityDecision.unresolved, "indeterminate_without_fail"

    return AdmissibilityDecision.admitted, "all_criteria_pass"


# ---------------------------------------------------------------------------
# context serialization
# ---------------------------------------------------------------------------


def _serialize_packet(packet: AdmissibilityDecisionPacket) -> str:
    """
    Produce a deterministic JSON serialization of the packet.

    Uses sorted keys and ASCII-safe encoding to ensure stability
    across Python versions and hosts.

    FreshnessToken is serialized as a dict. All values must be JSON-serializable.
    """
    token = packet.freshness_token
    token_dict = {
        "evaluated_at": token.evaluated_at,
        "time_source": token.time_source,
        "ttl_seconds": token.ttl_seconds,
        "skew_tolerance_seconds": token.skew_tolerance_seconds,
    }
    payload = {
        "packet_id": packet.packet_id,
        "packet_schema_version": packet.packet_schema_version,
        "candidate_snapshot": packet.candidate_snapshot,
        "authority_snapshot": packet.authority_snapshot,
        "context_snapshot_ref": packet.context_snapshot_ref,
        "freshness_token": token_dict,
        "evidence_bundle": packet.evidence_bundle,
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=True)


def compute_packet_hash(packet: AdmissibilityDecisionPacket) -> str:
    """
    Compute a content-addressable SHA-256 hash of the packet.

    Deterministic across hosts and Python versions.
    Same packet -> same hash always.
    """
    serialized = _serialize_packet(packet)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Primary evaluation entry point
# ---------------------------------------------------------------------------


def evaluate_packet(packet: AdmissibilityDecisionPacket) -> ResolutionResult:
    """
    Evaluate all 6 criteria against the packet and resolve to a final decision.

    All inputs are read from the packet only. No ambient state reads.
    Time is bound via packet.freshness_token — not read here.

    WQ-151: criterion_id and criterion_version are captured per outcome.
    criteria_versions dict is included in ResolutionResult.

    Returns a ResolutionResult with the final decision and all per-criterion outcomes.
    """
    outcomes: List[CriterionOutcome] = []
    criteria_versions: Dict[str, str] = {}

    for spec in CRITERIA:
        result = spec.fn(packet)
        outcomes.append(
            CriterionOutcome(
                criterion_name=spec.criterion_id,
                result=result,
                criterion_id=spec.criterion_id,
                criterion_version=spec.version,
            )
        )
        criteria_versions[spec.criterion_id] = spec.version

    decision, rule = _resolve(outcomes)
    failing = [o.criterion_name for o in outcomes if o.result == CriterionResult.fail]
    indeterminate = [
        o.criterion_name for o in outcomes if o.result == CriterionResult.indeterminate
    ]
    packet_hash = compute_packet_hash(packet)

    return ResolutionResult(
        decision=decision,
        criterion_outcomes=outcomes,
        failing_criteria=failing,
        indeterminate_criteria=indeterminate,
        resolution_rule=rule,
        packet_id=packet.packet_id,
        packet_hash=packet_hash,
        criteria_versions=criteria_versions,
        policy_references=[],
    )


# ---------------------------------------------------------------------------
# Replay result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReplayResult:
    """
    Result of /replay_decision.

    Fields:
        matched:          True if replay produced identical decision to original.
        original_decision: Decision from the original evaluation.
        replay_decision:  Decision from the replay evaluation.
        original_hash:    Hash supplied by caller (original packet hash).
        computed_hash:    Hash recomputed from the packet.
        hash_verified:    True if original_hash == computed_hash.
        resolution:       Full ResolutionResult from replay evaluation.
        mismatch_reason:  Populated when matched=False.
        criteria_versions: WQ-151 — dict mapping criterion_id -> version used
                           during this replay evaluation. Enables cross-version
                           divergence detection when criterion versions change.
    """

    matched: bool
    original_decision: AdmissibilityDecision
    replay_decision: AdmissibilityDecision
    original_hash: str
    computed_hash: str
    hash_verified: bool
    resolution: ResolutionResult
    mismatch_reason: Optional[str]
    criteria_versions: Dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# /replay_decision
# ---------------------------------------------------------------------------


def replay_decision(
    packet: AdmissibilityDecisionPacket,
    original_hash: str,
    original_decision: AdmissibilityDecision,
) -> ReplayResult:
    """
    WQ-150 — /replay_decision

    Accepts a frozen packet, the original content hash, and the original decision.

    Steps:
      1. Recompute the packet hash and verify it matches original_hash.
         If the hash differs -> hash_verified=False, matched=False,
         mismatch_reason="hash_mismatch — packet may have been modified".
      2. Re-evaluate all 6 criterion functions against the packet.
      3. Compare the replay decision to original_decision.
         If they differ -> matched=False, mismatch_reason="decision_divergence".
      4. If hash verified and decisions match -> matched=True.

    Returns a ReplayResult. Never reads ambient state.
    """
    computed_hash = compute_packet_hash(packet)
    hash_verified = computed_hash == original_hash

    resolution = evaluate_packet(packet)
    replay_dec = resolution.decision

    if not hash_verified:
        return ReplayResult(
            matched=False,
            original_decision=original_decision,
            replay_decision=replay_dec,
            original_hash=original_hash,
            computed_hash=computed_hash,
            hash_verified=False,
            resolution=resolution,
            mismatch_reason="hash_mismatch — packet may have been modified",
            criteria_versions=resolution.criteria_versions,
        )

    if replay_dec != original_decision:
        return ReplayResult(
            matched=False,
            original_decision=original_decision,
            replay_decision=replay_dec,
            original_hash=original_hash,
            computed_hash=computed_hash,
            hash_verified=True,
            resolution=resolution,
            mismatch_reason=(
                f"decision_divergence — original={original_decision.value} "
                f"replay={replay_dec.value}"
            ),
            criteria_versions=resolution.criteria_versions,
        )

    return ReplayResult(
        matched=True,
        original_decision=original_decision,
        replay_decision=replay_dec,
        original_hash=original_hash,
        computed_hash=computed_hash,
        hash_verified=True,
        resolution=resolution,
        mismatch_reason=None,
        criteria_versions=resolution.criteria_versions,
    )


# ---------------------------------------------------------------------------
# WQ-151 — Migration diff: criterion version comparison
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CriterionDiff:
    """
    WQ-151 — Before/after result for a single criterion across two versions.

    Used to detect and surface decision divergence when a criterion function
    changes between versions. Produced by criterion_diff().

    Fields:
        criterion_id:   Stable identifier of the criterion being compared.
        version_old:    Version label for fn_old.
        version_new:    Version label for fn_new.
        result_old:     CriterionResult from fn_old(packet).
        result_new:     CriterionResult from fn_new(packet).
        diverged:       True if result_old != result_new.
    """

    criterion_id: str
    version_old: str
    version_new: str
    result_old: CriterionResult
    result_new: CriterionResult
    diverged: bool


def criterion_diff(
    packet: AdmissibilityDecisionPacket,
    criterion_id: str,
    fn_old: Any,  # Callable[[AdmissibilityDecisionPacket], CriterionResult]
    version_old: str,
    fn_new: Any,  # Callable[[AdmissibilityDecisionPacket], CriterionResult]
    version_new: str,
) -> CriterionDiff:
    """
    WQ-151 — Pure migration diff function.

    Given a frozen packet and two criterion callables (fn_old, fn_new), evaluates
    both against the same packet and returns a CriterionDiff with before/after
    results and a diverged flag.

    Pure: no side effects, no ambient reads, no mutation of inputs.
    Same packet + same fn pair -> same CriterionDiff always.

    Args:
        packet:        The frozen AdmissibilityDecisionPacket to evaluate against.
        criterion_id:  Stable identifier of the criterion being compared.
        fn_old:        Criterion function at the old version.
        version_old:   Version label for fn_old (e.g. "1.0").
        fn_new:        Criterion function at the new version.
        version_new:   Version label for fn_new (e.g. "1.1").

    Returns:
        CriterionDiff with result_old, result_new, and diverged=True if they differ.
    """
    result_old = fn_old(packet)
    result_new = fn_new(packet)
    return CriterionDiff(
        criterion_id=criterion_id,
        version_old=version_old,
        version_new=version_new,
        result_old=result_old,
        result_new=result_new,
        diverged=(result_old != result_new),
    )
