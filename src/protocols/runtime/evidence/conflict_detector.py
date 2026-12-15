"""
Enterprise conflict detection engine — WQ-UNI-3325.

Detects and preserves disagreements across Local, LAN, Enterprise, and
Regulatory Discovery evidence streams. Never flattens into single green state.

Integrates with existing shared envelope, gap detection, and idempotency
structures. Produces conflict reports as evidence events with lifecycle.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ConflictDimension(str, Enum):
    """Dimension of cross-layer disagreement."""

    decision_mismatch = "decision_mismatch"
    policy_version_drift = "policy_version_drift"
    timestamp_dispute = "timestamp_dispute"
    evidence_origin_dispute = "evidence_origin_dispute"
    jurisdiction_conflict = "jurisdiction_conflict"
    data_class_mismatch = "data_class_mismatch"
    hash_mismatch = "hash_mismatch"
    layer_posture_disagreement = "layer_posture_disagreement"
    regulatory_classification_disagreement = "regulatory_classification_disagreement"


class ConflictResolutionStatus(str, Enum):
    """Lifecycle state of a conflict report."""

    detected = "detected"
    unresolved = "unresolved"
    enterprise_resolved = "enterprise_resolved"
    escalated_to_compliance = "escalated_to_compliance"


class ConflictCoverageImpact(str, Enum):
    """Effect of an unresolved conflict on coverage mode."""

    none_ = "none"
    degraded = "degraded"
    blocked = "blocked"


# ---------------------------------------------------------------------------
# Position — one side of a conflict
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConflictPosition:
    """One side of a cross-layer disagreement."""

    layer_id: str
    evidence_id: str
    receipt_id: str
    claim: str                                         # What this layer asserted

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer_id": self.layer_id,
            "evidence_id": self.evidence_id,
            "receipt_id": self.receipt_id,
            "claim": self.claim,
        }


# ---------------------------------------------------------------------------
# Conflict report
# ---------------------------------------------------------------------------


@dataclass
class ConflictReport:
    """Record of a single cross-layer conflict.

    Preserves both conflicting positions, all affected dimensions,
    lifecycle status, and impact assessment.
    """

    conflict_id: str
    detection_layer: str
    detection_time: str                                # RFC 3339 nanosecond
    position_a: ConflictPosition
    position_b: ConflictPosition
    conflict_dimensions: frozenset[ConflictDimension] = frozenset()
    affected_actions: tuple[str, ...] = ()

    # Lifecycle
    resolution_status: ConflictResolutionStatus = ConflictResolutionStatus.detected
    resolution_decision: str = ""
    resolving_entity: str = ""
    resolved_at: str | None = None

    # Impact
    coverage_impact: ConflictCoverageImpact = ConflictCoverageImpact.degraded

    # Reference tracking
    evidence_ids_involved: tuple[str, ...] = ()
    receipt_ids_involved: tuple[str, ...] = ()
    layer_ids_involved: tuple[str, ...] = ()
    sequence_numbers: tuple[int, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-safe dict."""
        return {
            "conflict_id": self.conflict_id,
            "detection_layer": self.detection_layer,
            "detection_time": self.detection_time,
            "position_a": self.position_a.to_dict(),
            "position_b": self.position_b.to_dict(),
            "conflict_dimensions": sorted(d.value for d in self.conflict_dimensions),
            "affected_actions": list(self.affected_actions),
            "resolution_status": self.resolution_status.value,
            "resolution_decision": self.resolution_decision,
            "resolving_entity": self.resolving_entity,
            "resolved_at": self.resolved_at,
            "coverage_impact": self.coverage_impact.value,
            "evidence_ids_involved": list(self.evidence_ids_involved),
            "receipt_ids_involved": list(self.receipt_ids_involved),
            "layer_ids_involved": list(self.layer_ids_involved),
            "sequence_numbers": list(self.sequence_numbers),
        }

    def to_envelope_dict(self) -> dict[str, Any]:
        """Return a SharedEvidenceEnvelope-compatible dict with
        evidence_type=conflict_report and conflict details in layer_payload."""
        return {
            "evidence_id": _new_evidence_id(),
            "receipt_id": "",
            "layer_id": self.detection_layer,
            "sequence_number": 0,
            "timestamp": _now_iso(),
            "reference_time_source": "enterprise_anchor",
            "evidence_origin": "system_observed",
            "evidence_type": "conflict_report",
            "action_hash": "",
            "sync_status": "enterprise_received",
            "integrity_hash": "",
            "previous_evidence_hash": "",
            "layer_payload": self.to_dict(),
        }


# ---------------------------------------------------------------------------
# Conflict detector
# ---------------------------------------------------------------------------


class ConflictDetector:
    """Stateful enterprise conflict detection engine.

    Ingests evidence envelopes from all layers, detects cross-layer
    disagreements across 9 dimensions, and produces ConflictReport records
    with full lifecycle management.
    """

    def __init__(self, detection_layer: str = "enterprise:tenant-1") -> None:
        self._detection_layer = detection_layer

        # Evidence index — per action_hash and receipt_id
        self._evidence_by_action: dict[str, list[dict[str, Any]]] = {}
        self._evidence_by_receipt: dict[str, list[dict[str, Any]]] = {}
        self._all_evidence: dict[str, dict[str, Any]] = {}

        # Conflict storage
        self._conflicts: dict[str, ConflictReport] = {}
        self._resolved_conflicts: dict[str, ConflictReport] = {}

        # Dedup — avoid re-detecting same (evidence_a, evidence_b) pair
        self._compared_pairs: set[tuple[str, str]] = set()

    # ------------------------------------------------------------------
    # Public API — feed evidence
    # ------------------------------------------------------------------

    def observe_evidence(self, envelope: dict[str, Any]) -> list[ConflictReport]:
        """Ingest one evidence envelope and detect new conflicts.

        Returns list of newly created ConflictReport objects.
        Duplicate evidence_ids are silently skipped.
        Returns empty list when no conflicts found.
        """
        eid = envelope.get("evidence_id", "")
        if not eid or eid in self._all_evidence:
            return []
        self._all_evidence[eid] = envelope

        # Index by action_hash
        action_hash = envelope.get("action_hash", "")
        if action_hash:
            self._evidence_by_action.setdefault(action_hash, []).append(envelope)

        # Index by receipt_id
        receipt_id = envelope.get("receipt_id", "")
        if receipt_id:
            self._evidence_by_receipt.setdefault(receipt_id, []).append(envelope)

        # Compare against matching evidence from other layers
        new_conflicts: list[ConflictReport] = []
        seen_keys: set[str] = set()

        # Compare by action_hash match
        if action_hash:
            for other in self._evidence_by_action.get(action_hash, []):
                other_eid = other.get("evidence_id", "")
                if other_eid == eid:
                    continue
                pair_key = _pair_key(eid, other_eid)
                if pair_key in self._compared_pairs:
                    continue
                self._compared_pairs.add(pair_key)
                report = self._compare_envelopes(envelope, other, action_hash)
                if report is not None:
                    self._conflicts[report.conflict_id] = report
                    new_conflicts.append(report)

        # Compare by receipt_id match (may catch receipt-level conflicts
        # not visible at action level)
        if receipt_id:
            for other in self._evidence_by_receipt.get(receipt_id, []):
                other_eid = other.get("evidence_id", "")
                if other_eid == eid:
                    continue
                pair_key = _pair_key(eid, other_eid)
                if pair_key in self._compared_pairs:
                    continue
                self._compared_pairs.add(pair_key)

                # Only create report if not already caught by action_hash match
                # and dimensions not already covered
                if new_conflicts:
                    already_reported = any(
                        other_eid in c.evidence_ids_involved
                        for c in new_conflicts
                    )
                    if already_reported:
                        continue

                report = self._compare_envelopes(
                    envelope, other,
                    envelope.get("action_hash", ""),
                )
                if report is not None:
                    self._conflicts[report.conflict_id] = report
                    new_conflicts.append(report)

        return new_conflicts

    # ------------------------------------------------------------------
    # Conflict queries
    # ------------------------------------------------------------------

    def get_conflict(self, conflict_id: str) -> ConflictReport | None:
        """Return active conflict by ID."""
        return self._conflicts.get(conflict_id)

    def get_all_conflicts(self) -> list[ConflictReport]:
        """Return all active (non-resolved) conflicts."""
        return list(self._conflicts.values())

    def get_conflicts_by_status(
        self, status: ConflictResolutionStatus,
    ) -> list[ConflictReport]:
        """Return conflicts matching *status*."""
        return [
            c for c in self._conflicts.values()
            if c.resolution_status == status
        ]

    def get_conflicts_by_layer(self, layer_id: str) -> list[ConflictReport]:
        """Return conflicts involving *layer_id*."""
        return [
            c for c in self._conflicts.values()
            if layer_id in c.layer_ids_involved
        ]

    def get_conflicts_by_dimension(
        self, dimension: ConflictDimension,
    ) -> list[ConflictReport]:
        """Return conflicts flagged with *dimension*."""
        return [
            c for c in self._conflicts.values()
            if dimension in c.conflict_dimensions
        ]

    def get_all_resolved_conflicts(self) -> list[ConflictReport]:
        """Return all resolved or escalated conflicts."""
        return list(self._resolved_conflicts.values())

    # ------------------------------------------------------------------
    # Conflict lifecycle
    # ------------------------------------------------------------------

    def resolve_conflict(
        self,
        conflict_id: str,
        resolution_decision: str = "",
        resolving_entity: str = "",
    ) -> ConflictReport | None:
        """Resolve a conflict at Enterprise level.

        Moves from detected/unresolved to enterprise_resolved.
        Returns None if conflict_id unknown.
        """
        report = self._conflicts.get(conflict_id)
        if report is None:
            return None

        object.__setattr__(report, "resolution_status",
                           ConflictResolutionStatus.enterprise_resolved)
        object.__setattr__(report, "resolution_decision", resolution_decision)
        object.__setattr__(report, "resolving_entity",
                           resolving_entity or self._detection_layer)
        object.__setattr__(report, "resolved_at", _now_iso())

        # Move to resolved store
        self._resolved_conflicts[conflict_id] = report
        del self._conflicts[conflict_id]
        return report

    def escalate_conflict(
        self,
        conflict_id: str,
        reason: str = "",
        resolving_entity: str = "",
    ) -> ConflictReport | None:
        """Escalate a conflict to compliance officer.

        Moves to escalated_to_compliance. Blocks coverage.
        Returns None if conflict_id unknown.
        """
        report = self._conflicts.get(conflict_id)
        if report is None:
            return None

        object.__setattr__(report, "resolution_status",
                           ConflictResolutionStatus.escalated_to_compliance)
        object.__setattr__(report, "resolution_decision", reason or "Escalated to compliance officer")
        object.__setattr__(report, "resolving_entity",
                           resolving_entity or self._detection_layer)
        object.__setattr__(report, "resolved_at", _now_iso())
        object.__setattr__(report, "coverage_impact",
                           ConflictCoverageImpact.blocked)

        self._resolved_conflicts[conflict_id] = report
        del self._conflicts[conflict_id]
        return report

    def mark_unresolved(self, conflict_id: str) -> ConflictReport | None:
        """Mark a detected conflict as unresolved (confirmed, pending action)."""
        report = self._conflicts.get(conflict_id)
        if report is None:
            return None
        if report.resolution_status == ConflictResolutionStatus.detected:
            object.__setattr__(report, "resolution_status",
                               ConflictResolutionStatus.unresolved)
        return report

    # ------------------------------------------------------------------
    # Internal — envelope comparison
    # ------------------------------------------------------------------

    def _compare_envelopes(
        self,
        env_a: dict[str, Any],
        env_b: dict[str, Any],
        match_key: str,
    ) -> ConflictReport | None:
        """Compare two evidence envelopes across all conflict dimensions.

        Returns ConflictReport if any dimension disagrees, else None.
        """
        dimensions: set[ConflictDimension] = set()

        # 1. Decision mismatch
        dims = self._detect_decision_mismatch(env_a, env_b)
        dimensions.update(dims)

        # 2. Policy version drift
        dims = self._detect_policy_drift(env_a, env_b)
        dimensions.update(dims)

        # 3. Timestamp dispute
        dims = self._detect_timestamp_dispute(env_a, env_b)
        dimensions.update(dims)

        # 4. Evidence origin dispute
        dims = self._detect_evidence_origin_dispute(env_a, env_b)
        dimensions.update(dims)

        # 5. Jurisdiction conflict
        dims = self._detect_jurisdiction_conflict(env_a, env_b)
        dimensions.update(dims)

        # 6. Data class mismatch
        dims = self._detect_data_class_mismatch(env_a, env_b)
        dimensions.update(dims)

        # 7. Hash mismatch
        dims = self._detect_hash_mismatch(env_a, env_b)
        dimensions.update(dims)

        # 8. Layer posture disagreement
        dims = self._detect_layer_posture_disagreement(env_a, env_b)
        dimensions.update(dims)

        # 9. Regulatory classification disagreement
        dims = self._detect_regulatory_classification_disagreement(env_a, env_b)
        dimensions.update(dims)

        if not dimensions:
            return None

        # Build conflict report
        layer_a = env_a.get("layer_id", "unknown")
        layer_b = env_b.get("layer_id", "unknown")
        eid_a = env_a.get("evidence_id", "")
        eid_b = env_b.get("evidence_id", "")
        rcpt_a = env_a.get("receipt_id", "")
        rcpt_b = env_b.get("receipt_id", "")

        claim_a = self._build_claim(env_a, dimensions)
        claim_b = self._build_claim(env_b, dimensions)

        seq_a = env_a.get("sequence_number")
        seq_b = env_b.get("sequence_number")
        seqs: tuple[int, ...] = ()
        if isinstance(seq_a, int):
            seqs = seqs + (seq_a,)
        if isinstance(seq_b, int):
            seqs = seqs + (seq_b,)

        action_hashes: set[str] = set()
        ah_a = env_a.get("action_hash", "")
        ah_b = env_b.get("action_hash", "")
        if ah_a:
            action_hashes.add(ah_a)
        if ah_b:
            action_hashes.add(ah_b)

        coverage = ConflictCoverageImpact.blocked if (
            ConflictDimension.layer_posture_disagreement in dimensions
            or ConflictDimension.hash_mismatch in dimensions
        ) else ConflictCoverageImpact.degraded

        report = ConflictReport(
            conflict_id=_new_conflict_id(),
            detection_layer=self._detection_layer,
            detection_time=_now_iso(),
            position_a=ConflictPosition(
                layer_id=layer_a,
                evidence_id=eid_a,
                receipt_id=rcpt_a,
                claim=claim_a,
            ),
            position_b=ConflictPosition(
                layer_id=layer_b,
                evidence_id=eid_b,
                receipt_id=rcpt_b,
                claim=claim_b,
            ),
            conflict_dimensions=frozenset(dimensions),
            affected_actions=tuple(sorted(action_hashes)),
            evidence_ids_involved=(eid_a, eid_b),
            receipt_ids_involved=_deduped_tuple([rcpt_a, rcpt_b]),
            layer_ids_involved=(layer_a, layer_b),
            sequence_numbers=seqs,
            coverage_impact=coverage,
        )

        return report

    # ------------------------------------------------------------------
    # Per-dimension detectors
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_decision_mismatch(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for same action, different decision/status."""
        if env_a.get("action_hash") != env_b.get("action_hash"):
            return set()

        if not env_a.get("action_hash"):
            return set()

        # Compare layer-level decisions embedded in layer_payload
        pa = env_a.get("layer_payload", {}) or {}
        pb = env_b.get("layer_payload", {}) or {}

        a_decision = pa.get("local_decision") or pa.get("site_decision") or \
                     pa.get("canonical_decision") or ""
        b_decision = pb.get("local_decision") or pb.get("site_decision") or \
                     pb.get("canonical_decision") or ""

        # Also compare sync_status as a surrogate when layer_payload
        # decisions are not available
        if not a_decision and not b_decision:
            a_status = env_a.get("sync_status", "")
            b_status = env_b.get("sync_status", "")
            if a_status != b_status and a_status and b_status:
                return {ConflictDimension.decision_mismatch}
            return set()

        if a_decision != b_decision and a_decision and b_decision:
            return {ConflictDimension.decision_mismatch}

        return set()

    @staticmethod
    def _detect_policy_drift(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for different policy versions or hashes for same rule."""
        a_pv = env_a.get("policy_version")
        b_pv = env_b.get("policy_version")
        a_ph = env_a.get("policy_hash")
        b_ph = env_b.get("policy_hash")

        # Compare policy_version when both present
        if a_pv and b_pv and a_pv != b_pv:
            return {ConflictDimension.policy_version_drift}

        # Compare policy_hash when both present (and no version to compare)
        if not a_pv and not b_pv:
            if a_ph and b_ph and a_ph != b_ph:
                return {ConflictDimension.policy_version_drift}

        # One side has version, other has hash mismatch
        if a_pv and not b_pv and b_ph:
            return {ConflictDimension.policy_version_drift}
        if b_pv and not a_pv and a_ph:
            return {ConflictDimension.policy_version_drift}

        return set()

    @staticmethod
    def _detect_timestamp_dispute(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for unreconcilable timestamps or time-source disputes."""
        ts_a = env_a.get("timestamp", "")
        ts_b = env_b.get("timestamp", "")
        src_a = env_a.get("reference_time_source", "")
        src_b = env_b.get("reference_time_source", "")

        # Different time sources for same action is a dispute
        if env_a.get("action_hash") and env_b.get("action_hash") and \
           env_a["action_hash"] == env_b["action_hash"]:
            if src_a and src_b and src_a != src_b:
                return {ConflictDimension.timestamp_dispute}

        # Same receipt, significantly different timestamps
        if env_a.get("receipt_id") and env_b.get("receipt_id") and \
           env_a["receipt_id"] == env_b["receipt_id"]:
            if ts_a and ts_b and ts_a != ts_b and src_a and src_b:
                if src_a != src_b:
                    return {ConflictDimension.timestamp_dispute}

        return set()

    @staticmethod
    def _detect_evidence_origin_dispute(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for origin classification disagreement across layers."""
        orig_a = env_a.get("evidence_origin", "")
        orig_b = env_b.get("evidence_origin", "")

        if not orig_a or not orig_b:
            return set()

        # Same receipt, different origin classification
        if env_a.get("receipt_id") and env_b.get("receipt_id") and \
           env_a["receipt_id"] == env_b["receipt_id"]:
            if orig_a != orig_b:
                return {ConflictDimension.evidence_origin_dispute}

        # Same action, different origin
        if env_a.get("action_hash") and env_b.get("action_hash") and \
           env_a["action_hash"] == env_b["action_hash"]:
            if orig_a != orig_b:
                return {ConflictDimension.evidence_origin_dispute}

        return set()

    @staticmethod
    def _detect_jurisdiction_conflict(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for different jurisdiction applied to same evidence."""
        jur_a = env_a.get("jurisdiction")
        jur_b = env_b.get("jurisdiction")

        if jur_a is None or jur_b is None:
            return set()

        # Convert to sets for comparison (tuples/lists)
        set_a = set(jur_a) if isinstance(jur_a, (list, tuple)) else {jur_a} if jur_a else set()
        set_b = set(jur_b) if isinstance(jur_b, (list, tuple)) else {jur_b} if jur_b else set()

        if set_a and set_b and set_a != set_b:
            return {ConflictDimension.jurisdiction_conflict}

        return set()

    @staticmethod
    def _detect_data_class_mismatch(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for different data classification for same evidence."""
        dc_a = env_a.get("data_class")
        dc_b = env_b.get("data_class")

        if dc_a is None or dc_b is None:
            return set()

        set_a = set(dc_a) if isinstance(dc_a, (list, tuple)) else set()
        set_b = set(dc_b) if isinstance(dc_b, (list, tuple)) else set()

        if set_a and set_b and set_a != set_b:
            return {ConflictDimension.data_class_mismatch}

        return set()

    @staticmethod
    def _detect_hash_mismatch(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for same receipt, different integrity_hash."""
        if env_a.get("receipt_id") and env_b.get("receipt_id") and \
           env_a["receipt_id"] == env_b["receipt_id"]:
            ih_a = env_a.get("integrity_hash", "")
            ih_b = env_b.get("integrity_hash", "")
            if ih_a and ih_b and ih_a != ih_b:
                return {ConflictDimension.hash_mismatch}
        return set()

    @staticmethod
    def _detect_layer_posture_disagreement(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for conflicting layer posture declarations."""
        pa = env_a.get("layer_payload", {}) or {}
        pb = env_b.get("layer_payload", {}) or {}

        # Compare reconciliation_status for enterprise-level evidence
        rs_a = pa.get("reconciliation_status")
        rs_b = pb.get("reconciliation_status")

        # Check for conflicting canonical status
        if rs_a and rs_b and rs_a != rs_b:
            if "canonical" in (rs_a, rs_b) and "conflicted" in (rs_a, rs_b):
                return {ConflictDimension.layer_posture_disagreement}
            if "superseded" in (rs_a, rs_b) and "canonical" in (rs_a, rs_b):
                return {ConflictDimension.layer_posture_disagreement}

        # Compare sync_status as layer posture signal
        ss_a = env_a.get("sync_status", "")
        ss_b = env_b.get("sync_status", "")
        if ss_a and ss_b:
            if "enterprise_reconciled" in (ss_a, ss_b) and \
               "permanent_failure" in (ss_a, ss_b):
                return {ConflictDimension.layer_posture_disagreement}

        return set()

    @staticmethod
    def _detect_regulatory_classification_disagreement(
        env_a: dict[str, Any],
        env_b: dict[str, Any],
    ) -> set[ConflictDimension]:
        """Check for regulatory domain or attention flag disagreement."""
        ra_a = env_a.get("regulatory_attention")
        ra_b = env_b.get("regulatory_attention")

        if ra_a is not None and ra_b is not None and ra_a != ra_b:
            return {ConflictDimension.regulatory_classification_disagreement}

        # Compare regulatory_domains
        rd_a = env_a.get("regulatory_domains")
        rd_b = env_b.get("regulatory_domains")
        if rd_a is not None and rd_b is not None:
            set_a = set(rd_a) if isinstance(rd_a, (list, tuple)) else set()
            set_b = set(rd_b) if isinstance(rd_b, (list, tuple)) else set()
            if set_a and set_b and set_a != set_b:
                return {ConflictDimension.regulatory_classification_disagreement}

        return set()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_claim(
        env: dict[str, Any],
        dimensions: set[ConflictDimension],
    ) -> str:
        """Build a human-readable claim string for one side of a conflict."""
        parts: list[str] = []
        pay = env.get("layer_payload", {}) or {}

        if ConflictDimension.decision_mismatch in dimensions:
            decision = (
                pay.get("local_decision")
                or pay.get("site_decision")
                or pay.get("canonical_decision")
                or env.get("sync_status", "unknown")
            )
            parts.append(f"decision={decision}")

        if ConflictDimension.timestamp_dispute in dimensions:
            ts = env.get("timestamp", "none")
            src = env.get("reference_time_source", "none")
            parts.append(f"ts={ts}")
            parts.append(f"src={src}")

        if ConflictDimension.evidence_origin_dispute in dimensions:
            parts.append(f"origin={env.get('evidence_origin', 'unknown')}")

        if ConflictDimension.policy_version_drift in dimensions:
            pv = env.get("policy_version", "none")
            ph = env.get("policy_hash", "none")
            parts.append(f"policy_v={pv}")
            parts.append(f"policy_h={ph}")

        if ConflictDimension.jurisdiction_conflict in dimensions:
            jur = env.get("jurisdiction", [])
            parts.append(f"jurisdiction={jur}")

        if ConflictDimension.data_class_mismatch in dimensions:
            dc = env.get("data_class", [])
            parts.append(f"data_class={dc}")

        if ConflictDimension.hash_mismatch in dimensions:
            parts.append(f"integrity_hash={env.get('integrity_hash', '')[:16]}...")

        if ConflictDimension.layer_posture_disagreement in dimensions:
            rs = pay.get("reconciliation_status") or env.get("sync_status", "unknown")
            parts.append(f"posture={rs}")

        if ConflictDimension.regulatory_classification_disagreement in dimensions:
            ra = env.get("regulatory_attention", "none")
            rd = env.get("regulatory_domains", [])
            parts.append(f"reg_attention={ra}")
            parts.append(f"reg_domains={rd}")

        return "; ".join(parts) if parts else "no details"

    # ------------------------------------------------------------------
    # Test helpers
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Clear all internal state. For testing only."""
        self._evidence_by_action.clear()
        self._evidence_by_receipt.clear()
        self._all_evidence.clear()
        self._conflicts.clear()
        self._resolved_conflicts.clear()
        self._compared_pairs.clear()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _new_conflict_id() -> str:
    """Generate a unique conflict ID."""
    return f"conflict-{uuid.uuid4().hex[:12]}"


def _new_evidence_id() -> str:
    """Generate a UUID4 evidence ID string."""
    return str(uuid.uuid4())


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 nanosecond format."""
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ"
    )


def _pair_key(eid_a: str, eid_b: str) -> str:
    """Deterministic pair key for dedup (sorted)."""
    return f"{min(eid_a, eid_b)}:{max(eid_a, eid_b)}"


def _deduped_tuple(items: tuple[str, ...]) -> tuple[str, ...]:
    """Remove duplicates preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return tuple(result)
