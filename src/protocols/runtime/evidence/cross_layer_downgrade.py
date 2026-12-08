"""WQ-UNI-3348: Cross-Layer Evidence Downgrade Rules.

Enterprise reconciliation can downgrade weaker or misclassified evidence from
Local/LAN layers but must never silently upgrade claims without independent
evidence. All downgrades produce auditable gap/conflict records.

Design:
  - Stateless rule engine: every call is fully independent.
  - Downgrade rules are directional: Enterprise can downgrade, never upgrade.
  - Emits downgrade records linked to evidence IDs for audit trail.

Usage::

    engine = CrossLayerDowngradeEngine()
    result = engine.reconcile_origin(
        local_origin="model_derived",
        enterprise_origin="human_attested",
        evidence_id="evt-001",
    )
    # result.action == "downgrade" | "upgrade_rejected" | "no_change"
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Origin strength hierarchy
# ---------------------------------------------------------------------------

# Strongest → weakest. Lower index = stronger.
_ORIGIN_STRENGTH: dict[str, int] = {
    "external_signed": 0,
    "human_attested": 1,
    "system_observed": 2,
    "model_derived": 3,
    "disputed": 4,
    "unknown": 5,
}

# Origins that cannot be used to upgrade other origins without new evidence.
_NON_UPGRADEABLE_ORIGINS: frozenset[str] = frozenset({
    "model_derived", "unknown", "disputed",
})


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class DowngradeAction(str, Enum):
    """Result of a downgrade reconciliation."""

    no_change = "no_change"            # Origins are equal or compatible
    downgrade = "downgrade"            # Stronger origin replaced weaker
    upgrade_rejected = "upgrade_rejected"  # Weak origin cannot upgrade strong
    upgrade_no_evidence = "upgrade_no_evidence"  # Upgrade attempted without evidence


class DowngradeDimension(str, Enum):
    """Dimension of evidence being downgraded."""

    origin = "origin"
    consent = "consent"
    authority = "authority"
    coverage = "coverage"
    proof_status = "proof_status"


# ---------------------------------------------------------------------------
# Downgrade record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DowngradeRecord:
    """Auditable record of a single downgrade event.

    Attributes:
        downgrade_id:    Unique identifier.
        dimension:       Which dimension was downgraded.
        action:          What action was taken.
        layer_id:        Layer where downgrade occurred.
        evidence_id:     Evidence identifier.
        previous_value:  Value before downgrade.
        new_value:       Value after downgrade or None if rejected.
        reason:          Why the downgrade was applied.
        detected_at:     ISO8601 UTC detection timestamp.
    """

    downgrade_id: str
    dimension: DowngradeDimension
    action: DowngradeAction
    layer_id: str
    evidence_id: str
    previous_value: str | None = None
    new_value: str | None = None
    reason: str = ""
    detected_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "downgrade_id": self.downgrade_id,
            "dimension": self.dimension.value,
            "action": self.action.value,
            "layer_id": self.layer_id,
            "evidence_id": self.evidence_id,
            "previous_value": self.previous_value,
            "new_value": self.new_value,
            "reason": self.reason,
            "detected_at": self.detected_at,
        }

    def to_conflict_envelope(self) -> dict[str, Any]:
        """Return a SharedEvidenceEnvelope-compatible dict for conflict tracking."""
        return {
            "evidence_id": self.evidence_id,
            "layer_id": self.layer_id,
            "evidence_type": "conflict_report",
            "evidence_origin": "system_observed",
            "sync_status": "enterprise_reconciled",
            "timestamp": self.detected_at or _now_iso(),
            "layer_payload": {
                "downgrade_id": self.downgrade_id,
                "dimension": self.dimension.value,
                "action": self.action.value,
                "previous_value": self.previous_value,
                "new_value": self.new_value,
                "reason": self.reason,
            },
        }


# ---------------------------------------------------------------------------
# Cross-Layer Downgrade Engine
# ---------------------------------------------------------------------------


class CrossLayerDowngradeEngine:
    """Enterprise reconciliation downgrade engine.

    Ensures Enterprise can downgrade weaker or misclassified evidence but can
    never silently upgrade claims from lower layers without independent evidence.
    """

    def reconcile_origin(
        self,
        local_origin: str,
        enterprise_origin: str | None,
        evidence_id: str,
        layer_id: str = "enterprise:reconciliation",
    ) -> DowngradeRecord:
        """Reconcile evidence origin between Local and Enterprise layers.

        Rules:
          1. If enterprise_origin is None → mark as unknown (no enterprise data).
          2. If local_origin is weaker than enterprise_origin → use enterprise (downgrade).
          3. If local_origin is stronger than enterprise_origin and
             enterprise_origin is in NON_UPGRADEABLE_ORIGINS → reject upgrade.
          4. If local_origin is stronger than enterprise_origin and
             enterprise_origin is NOT in NON_UPGRADEABLE_ORIGINS → no change
             (preserve stronger value).

        Parameters:
            local_origin:      Origin claimed by Local/LAN layer.
            enterprise_origin: Origin determined by Enterprise, or None.
            evidence_id:       Evidence identifier for audit trail.
            layer_id:          Layer performing the reconciliation.

        Returns:
            DowngradeRecord with action and values.
        """
        local_strength = _ORIGIN_STRENGTH.get(local_origin, 99)

        # Rule 1: No enterprise data → downgrade to unknown
        if enterprise_origin is None:
            return DowngradeRecord(
                downgrade_id=_new_downgrade_id(),
                dimension=DowngradeDimension.origin,
                action=DowngradeAction.downgrade,
                layer_id=layer_id,
                evidence_id=evidence_id,
                previous_value=local_origin,
                new_value="unknown",
                reason="Enterprise has no data for this evidence; origin downgraded to unknown.",
                detected_at=_now_iso(),
            )

        enterprise_strength = _ORIGIN_STRENGTH.get(enterprise_origin, 99)

        # Rule 2: Enterprise is stronger than Local → downgrade
        if enterprise_strength < local_strength:
            return DowngradeRecord(
                downgrade_id=_new_downgrade_id(),
                dimension=DowngradeDimension.origin,
                action=DowngradeAction.downgrade,
                layer_id=layer_id,
                evidence_id=evidence_id,
                previous_value=local_origin,
                new_value=enterprise_origin,
                reason=(
                    f"Enterprise origin '{enterprise_origin}' is more authoritative "
                    f"than local origin '{local_origin}'. Evidence origin downgraded."
                ),
                detected_at=_now_iso(),
            )

        # Rule 3: Local is stronger, enterprise is non-upgradeable → reject
        if local_strength < enterprise_strength:
            if enterprise_origin in _NON_UPGRADEABLE_ORIGINS:
                return DowngradeRecord(
                    downgrade_id=_new_downgrade_id(),
                    dimension=DowngradeDimension.origin,
                    action=DowngradeAction.upgrade_rejected,
                    layer_id=layer_id,
                    evidence_id=evidence_id,
                    previous_value=local_origin,
                    new_value=enterprise_origin,
                    reason=(
                        f"Enterprise origin '{enterprise_origin}' cannot upgrade "
                        f"local origin '{local_origin}'. "
                        "Non-upgradeable origin without independent evidence."
                    ),
                    detected_at=_now_iso(),
                )

            # Rule 4: Enterprise has stronger or equal origin → no change needed
            return DowngradeRecord(
                downgrade_id=_new_downgrade_id(),
                dimension=DowngradeDimension.origin,
                action=DowngradeAction.no_change,
                layer_id=layer_id,
                evidence_id=evidence_id,
                previous_value=local_origin,
                new_value=local_origin,
                reason=(
                    f"Enterprise origin '{enterprise_origin}' is not upgradeable. "
                    f"Preserving local origin '{local_origin}'."
                ),
                detected_at=_now_iso(),
            )

        # Equal strength → no change
        return DowngradeRecord(
            downgrade_id=_new_downgrade_id(),
            dimension=DowngradeDimension.origin,
            action=DowngradeAction.no_change,
            layer_id=layer_id,
            evidence_id=evidence_id,
            previous_value=local_origin,
            new_value=local_origin,
            reason="Local and Enterprise origins match.",
            detected_at=_now_iso(),
        )

    def reconcile_origin_batch(
        self,
        local_evidence: list[dict[str, Any]],
        enterprise_evidence: dict[str, dict[str, Any]],
        layer_id: str = "enterprise:reconciliation",
    ) -> list[DowngradeRecord]:
        """Reconcile a batch of evidence envelopes.

        Parameters:
            local_evidence:      List of evidence envelopes from Local/LAN.
            enterprise_evidence: Dict mapping evidence_id to enterprise envelope.
            layer_id:            Layer performing the reconciliation.

        Returns:
            List of DowngradeRecord objects for all downgrades and rejected upgrades.
        """
        records: list[DowngradeRecord] = []

        for envelope in local_evidence:
            eid = envelope.get("evidence_id", "")
            if not eid:
                continue

            local_origin = envelope.get("evidence_origin", "unknown")
            enterprise_env = enterprise_evidence.get(eid)
            enterprise_origin = (
                enterprise_env.get("evidence_origin")
                if enterprise_env
                else None
            )

            record = self.reconcile_origin(
                local_origin=local_origin,
                enterprise_origin=enterprise_origin,
                evidence_id=eid,
                layer_id=layer_id,
            )

            if record.action != DowngradeAction.no_change:
                records.append(record)

        return records


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _new_downgrade_id() -> str:
    """Generate a unique downgrade record ID."""
    return f"downgrade-{uuid.uuid4().hex[:12]}"


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()
