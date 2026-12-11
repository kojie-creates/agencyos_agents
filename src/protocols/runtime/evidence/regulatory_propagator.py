"""
Regulatory attention propagation — WQ-UNI-3326.

Tracks Regulatory Discovery Gate advisory state and propagates
regulatory_attention flags through cross-layer evidence sync.

Discovery advisory is advisory-only. Never enforcement.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class DiscoveryState(str, Enum):
    """Regulatory Discovery Gate result states (contract Sec 6)."""

    no_regulated_signal = "no_regulated_signal"
    needs_clarification = "needs_clarification"
    regulated_attention = "regulated_attention"
    policy_pack_required = "policy_pack_required"
    enterprise_review_required = "enterprise_review_required"
    unknown = "unknown"


class DiscoveryUnreachableClassification(str, Enum):
    """Discovery-unreachable fallback classifications (design doc Sec 6.3)."""

    cached = "cached"
    unavailable = "unavailable"
    self_assessed = "self_assessed"
    enterprise_override = "enterprise_override"


# ---------------------------------------------------------------------------
# Advisory record
# ---------------------------------------------------------------------------


@dataclass
class DiscoveryAdvisory:
    """Regulatory Discovery Gate advisory output record.

    Maps to contract Sec 5 advisory output schema.
    advisory_only is always True — Discovery never enforces.
    """

    discovery_id: str
    triggered_domains: tuple[str, ...] = ()
    suspected_regulations: tuple[str, ...] = ()
    confidence: str = "low"                     # low | medium | high
    required_policy_packs: tuple[str, ...] = ()
    required_human_review: bool = False
    data_classes: tuple[str, ...] = ()
    jurisdiction_scope: tuple[str, ...] = ()
    advisory_only: bool = True                  # invariant
    checkpoint: str = "product_intent"          # product_intent | data_action_classification | runtime_deployment

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe dict for layer_payload embedding."""
        return {
            "discovery_id": self.discovery_id,
            "triggered_domains": list(self.triggered_domains),
            "suspected_regulations": list(self.suspected_regulations),
            "confidence": self.confidence,
            "required_policy_packs": list(self.required_policy_packs),
            "required_human_review": self.required_human_review,
            "data_classes": list(self.data_classes),
            "jurisdiction_scope": list(self.jurisdiction_scope),
            "advisory_only": self.advisory_only,
            "checkpoint": self.checkpoint,
        }


# ---------------------------------------------------------------------------
# Regulatory attention propagator
# ---------------------------------------------------------------------------


class RegulatoryAttentionPropagator:
    """Track Discovery advisory state and propagate to evidence envelopes.

    Responsibilities:
    - Accept Discovery advisory records and track current state.
    - Apply regulatory_attention + regulatory_domains + jurisdiction to
      evidence envelopes per current Discovery state.
    - Handle Discovery-unreachable fallback classifications.
    - Stamp advisory_only / regulatory_classification in layer_payload.

    This propagator does NOT enforce, does NOT claim compliance,
    and does NOT replace Enterprise canonical posture.
    """

    def __init__(self) -> None:
        self._discovery_state: DiscoveryState | None = None
        self._unreachable_classification: DiscoveryUnreachableClassification | None = None
        self._last_advisory: DiscoveryAdvisory | None = None
        self._last_updated: str = ""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def discovery_state(self) -> DiscoveryState | None:
        """Current Discovery state (None = no advisory ingested yet)."""
        return self._discovery_state

    @property
    def unreachable_classification(self) -> DiscoveryUnreachableClassification | None:
        """Current unreachable fallback classification (None if Discovery reachable)."""
        return self._unreachable_classification

    @property
    def last_advisory(self) -> DiscoveryAdvisory | None:
        """Most recent Discovery advisory record."""
        return self._last_advisory

    @property
    def last_updated(self) -> str:
        """ISO timestamp of last state change."""
        return self._last_updated

    def ingest_advisory(self, advisory: DiscoveryAdvisory) -> None:
        """Ingest a Discovery advisory and update state.

        Sets regulatory_attention-relevant state from advisory result.
        Clears any previous unreachable classification.
        """
        self._last_advisory = advisory
        self._unreachable_classification = None

        # Map Discovery boundary result state from advisory content.
        # advisory_only is always True for Discovery.
        if not advisory.triggered_domains:
            self._discovery_state = DiscoveryState.no_regulated_signal
        elif advisory.advisory_only:
            # regulated_attention is the base state for any triggered domain.
            # policy_pack_required and enterprise_review_required are
            # stricter sub-states set explicitly via dedicated methods.
            self._discovery_state = DiscoveryState.regulated_attention
        else:
            self._discovery_state = DiscoveryState.unknown

        self._last_updated = _now_iso()

    def require_policy_pack(self) -> None:
        """Elevate state to policy_pack_required.

        Only valid when current state is regulated_attention or higher.
        No-op if current state is unknown or None.
        """
        if self._discovery_state in (
            DiscoveryState.regulated_attention,
            DiscoveryState.policy_pack_required,
            DiscoveryState.enterprise_review_required,
        ):
            self._discovery_state = DiscoveryState.policy_pack_required
            self._last_updated = _now_iso()

    def require_enterprise_review(self) -> None:
        """Elevate state to enterprise_review_required.

        Only valid when current state is regulated_attention or higher.
        No-op if current state is unknown or None.
        """
        if self._discovery_state in (
            DiscoveryState.regulated_attention,
            DiscoveryState.policy_pack_required,
            DiscoveryState.enterprise_review_required,
        ):
            self._discovery_state = DiscoveryState.enterprise_review_required
            self._last_updated = _now_iso()

    def mark_unknown(self) -> None:
        """Mark Discovery state as unknown (evaluation could not complete)."""
        self._discovery_state = DiscoveryState.unknown
        self._unreachable_classification = None
        self._last_updated = _now_iso()

    def mark_unreachable(
        self,
        classification: DiscoveryUnreachableClassification,
    ) -> None:
        """Mark Discovery as unreachable with a fallback classification.

        Preserves last advisory for cached fallback. Sets unreachable
        classification for downstream provenance.
        """
        self._unreachable_classification = classification

        # Keep existing discovery_state — unreachable is orthogonal.
        # If we had no prior state, set to unknown.
        if self._discovery_state is None:
            self._discovery_state = DiscoveryState.unknown

        self._last_updated = _now_iso()

    def current_regulatory_attention(self) -> bool | None:
        """Return the regulatory_attention value to stamp on evidence.

        True if Discovery has flagged regulated attention.
        None/False if no regulated signal or unknown.
        """
        if self._discovery_state in (
            DiscoveryState.regulated_attention,
            DiscoveryState.policy_pack_required,
            DiscoveryState.enterprise_review_required,
        ):
            return True
        return None

    def current_regulatory_classification(self) -> str | None:
        """Return the regulatory_classification for layer_payload.

        Returns None when Discovery is reachable and has a clear state
        (no unreachable fallback needed).
        """
        if self._unreachable_classification is not None:
            return self._unreachable_classification.value
        if self._discovery_state == DiscoveryState.unknown:
            return "unknown"
        return None

    def apply_to_envelope(
        self,
        envelope: SharedEvidenceEnvelope,
    ) -> SharedEvidenceEnvelope:
        """Return a new envelope with regulatory fields stamped from current state.

        Does not mutate the original envelope (frozen dataclass).

        Stamped fields:
        - regulatory_attention: bool | None
        - regulatory_domains: tuple[str, ...]
        - jurisdiction: tuple[str, ...]
        - layer_payload: advisory_only, regulatory_classification,
          triggered_domains, required_policy_packs, required_human_review,
          discovery_id, confidence, checkpoint
        """
        # Collect layer_payload Discovery metadata
        lp: dict[str, Any] = dict(envelope.layer_payload or {})

        # Advisory-only invariant
        lp["advisory_only"] = True

        # Regulatory classification for unreachable/unknown states
        reg_class = self.current_regulatory_classification()
        if reg_class is not None:
            lp["regulatory_classification"] = reg_class

        # State-specific stamps
        attention = self.current_regulatory_attention()

        domains: tuple[str, ...] = ()
        jurisdiction: tuple[str, ...] = ()

        if (
            attention
            and self._last_advisory is not None
        ):
            domains = self._last_advisory.triggered_domains
            jurisdiction = self._last_advisory.jurisdiction_scope

            lp["discovery_id"] = self._last_advisory.discovery_id
            lp["triggered_domains"] = list(self._last_advisory.triggered_domains)
            lp["confidence"] = self._last_advisory.confidence
            lp["checkpoint"] = self._last_advisory.checkpoint

            if self._last_advisory.required_policy_packs:
                lp["required_policy_packs"] = list(
                    self._last_advisory.required_policy_packs
                )

            if self._last_advisory.required_human_review:
                lp["required_human_review"] = True

            if self._discovery_state == DiscoveryState.policy_pack_required:
                lp["policy_pack_required"] = True

            if self._discovery_state == DiscoveryState.enterprise_review_required:
                lp["enterprise_review_required"] = True

        # Build new envelope with stamped fields
        return SharedEvidenceEnvelope(
            evidence_id=envelope.evidence_id,
            receipt_id=envelope.receipt_id,
            layer_id=envelope.layer_id,
            sequence_number=envelope.sequence_number,
            timestamp=envelope.timestamp,
            tenant_id=envelope.tenant_id,
            org_id=envelope.org_id,
            clock_skew_estimate_ms=envelope.clock_skew_estimate_ms,
            reference_time_source=envelope.reference_time_source,
            evidence_origin=envelope.evidence_origin,
            evidence_type=envelope.evidence_type,
            action_hash=envelope.action_hash,
            policy_version=envelope.policy_version,
            policy_hash=envelope.policy_hash,
            regulatory_attention=attention,
            regulatory_domains=domains,
            data_class=envelope.data_class,
            jurisdiction=jurisdiction,
            sync_status=envelope.sync_status,
            integrity_hash=envelope.integrity_hash,
            previous_evidence_hash=envelope.previous_evidence_hash,
            signature=envelope.signature,
            layer_payload=lp if lp else None,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return propagator state summary (for debug/diagnostics)."""
        return {
            "discovery_state": (
                self._discovery_state.value
                if self._discovery_state
                else None
            ),
            "unreachable_classification": (
                self._unreachable_classification.value
                if self._unreachable_classification
                else None
            ),
            "last_updated": self._last_updated,
            "has_advisory": self._last_advisory is not None,
        }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 nanosecond format."""
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ"
    )
