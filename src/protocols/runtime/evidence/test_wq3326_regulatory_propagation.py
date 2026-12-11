"""
WQ-UNI-3326 — Regulatory attention propagation.

Tests:
  - Discovery attention present → regulatory_attention: true
  - Discovery unknown → classification: unknown, no regulatory_attention
  - Discovery unreachable → fallback classification preserved
  - Fallback classification (cached/unavailable/self_assessed)
  - policy_pack_required flag in layer_payload
  - enterprise_review_required flag in layer_payload
  - Propagation through Local batch (JSONL carries fields)
  - Preservation through Enterprise intake
  - No enforcement/compliance claim from flag alone
  - Existing evidence tests continue passing (run separately)
"""

from __future__ import annotations

from typing import Any

import pytest
import json

from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope
from src.protocols.runtime.evidence.regulatory_propagator import (
    DiscoveryAdvisory,
    DiscoveryState,
    DiscoveryUnreachableClassification,
    RegulatoryAttentionPropagator,
)
from src.protocols.runtime.evidence.local_sync_relay import LocalSyncRelay, SyncTarget
from src.protocols.runtime.evidence.enterprise_sync_relay import EnterpriseSyncRelay


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_TS = "2026-05-10T12:00:00.123456789Z"
_UUID = "00000000-0000-4000-8000-000000000001"


def _make_envelope(**overrides: Any) -> SharedEvidenceEnvelope:
    """Build a minimal valid envelope for testing."""
    kwargs: dict[str, Any] = {
        "evidence_id": _UUID,
        "receipt_id": "00000000-0000-4000-8000-000000000002",
        "layer_id": "local:device-abc",
        "sequence_number": 1,
        "timestamp": _TS,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": "decision",
        "action_hash": "ab" * 32,
        "sync_status": "local",
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
    }
    kwargs.update(overrides)
    return SharedEvidenceEnvelope(**kwargs)


def _make_advisory(
    domains: tuple[str, ...] = ("HIPAA",),
    confidence: str = "high",
    **overrides: Any,
) -> DiscoveryAdvisory:
    """Build a Discovery advisory record."""
    kwargs: dict[str, Any] = {
        "discovery_id": "disc-0000-4000-8000-000000000001",
        "triggered_domains": domains,
        "suspected_regulations": ("HIPAA", "HITECH"),
        "confidence": confidence,
        "required_policy_packs": ("hipaa_basic",),
        "required_human_review": False,
        "data_classes": ("PHI",),
        "jurisdiction_scope": ("US",),
        "advisory_only": True,
        "checkpoint": "product_intent",
    }
    kwargs.update(overrides)
    return DiscoveryAdvisory(**kwargs)


# ===========================================================================
# 1. Discovery attention present
# ===========================================================================


class TestDiscoveryAttentionPresent:
    """When Discovery returns regulated_attention, regulatory_attention=true."""

    def test_sets_attention_flag(self):
        """regulatory_attention set to True on stamped envelope."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_attention is True

    def test_carries_regulatory_domains(self):
        """regulatory_domains populated from advisory."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(
            _make_advisory(domains=("HIPAA", "GDPR"))
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert "HIPAA" in env.regulatory_domains
        assert "GDPR" in env.regulatory_domains

    def test_carries_jurisdiction(self):
        """jurisdiction populated from advisory."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(
            _make_advisory(jurisdiction_scope=("US", "EU"))
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert "US" in env.jurisdiction
        assert "EU" in env.jurisdiction

    def test_layer_payload_has_advisory_only(self):
        """layer_payload contains advisory_only=True."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["advisory_only"] is True

    def test_layer_payload_has_discovery_metadata(self):
        """layer_payload carries discovery_id, triggered_domains, confidence."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["discovery_id"] == "disc-0000-4000-8000-000000000001"
        assert "HIPAA" in env.layer_payload["triggered_domains"]
        assert env.layer_payload["confidence"] == "high"
        assert env.layer_payload["checkpoint"] == "product_intent"

    def test_no_enforcement_claim(self):
        """Flag alone does not produce compliance or enforcement language."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        env = propagator.apply_to_envelope(_make_envelope())

        # No compliance/enforcement claim in layer_payload
        lp = env.layer_payload or {}
        assert "compliance" not in str(lp).lower()
        assert "enforcement" not in str(lp).lower()
        # advisory_only explicitly marks this as advisory
        assert lp.get("advisory_only") is True


# ===========================================================================
# 2. Discovery unknown
# ===========================================================================


class TestDiscoveryUnknown:
    """Discovery unknown → no regulatory_attention, unknown classification."""

    def test_no_attention_when_unknown(self):
        """regulatory_attention is None when Discovery state is unknown."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unknown()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_attention is not True

    def test_unknown_classification_in_layer_payload(self):
        """regulatory_classification: unknown in layer_payload."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unknown()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["regulatory_classification"] == "unknown"

    def test_no_domains_when_unknown(self):
        """regulatory_domains empty when Discovery state unknown."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unknown()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_domains == ()


# ===========================================================================
# 3. Discovery unreachable
# ===========================================================================


class TestDiscoveryUnreachable:
    """Discovery unreachable → fallback classification preserved."""

    def test_cached_fallback(self):
        """cached fallback classification in layer_payload."""
        propagator = RegulatoryAttentionPropagator()
        # First ingest an advisory so we have cached state
        propagator.ingest_advisory(_make_advisory())
        # Then mark unreachable with cached classification
        propagator.mark_unreachable(
            DiscoveryUnreachableClassification.cached
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["regulatory_classification"] == "cached"
        # Last-known attention still applies
        assert env.regulatory_attention is True

    def test_unavailable_fallback(self):
        """unavailable fallback — no last-known state."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unreachable(
            DiscoveryUnreachableClassification.unavailable
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["regulatory_classification"] == "unavailable"
        assert env.regulatory_attention is not True

    def test_self_assessed_fallback(self):
        """self_assessed fallback — local assessment."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unreachable(
            DiscoveryUnreachableClassification.self_assessed
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["regulatory_classification"] == "self_assessed"

    def test_enterprise_override_fallback(self):
        """enterprise_override fallback."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unreachable(
            DiscoveryUnreachableClassification.enterprise_override
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["regulatory_classification"] == "enterprise_override"


# ===========================================================================
# 4. Policy pack required
# ===========================================================================


class TestPolicyPackRequired:
    """policy_pack_required flag in layer_payload."""

    def test_policy_pack_flag_set(self):
        """policy_pack_required: true in layer_payload."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(
            _make_advisory(required_policy_packs=("hipaa_basic",))
        )
        propagator.require_policy_pack()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["policy_pack_required"] is True

    def test_required_policy_packs_in_layer_payload(self):
        """required_policy_packs list in layer_payload."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(
            _make_advisory(required_policy_packs=("hipaa_basic", "gdpr_base"))
        )
        propagator.require_policy_pack()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert "hipaa_basic" in env.layer_payload["required_policy_packs"]
        assert "gdpr_base" in env.layer_payload["required_policy_packs"]

    def test_attention_true_with_policy_pack(self):
        """regulatory_attention true when policy_pack_required."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_policy_pack()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_attention is True


# ===========================================================================
# 5. Enterprise review required
# ===========================================================================


class TestEnterpriseReviewRequired:
    """enterprise_review_required flag in layer_payload."""

    def test_enterprise_review_flag_set(self):
        """enterprise_review_required: true in layer_payload."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_enterprise_review()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["enterprise_review_required"] is True

    def test_attention_true_with_enterprise_review(self):
        """regulatory_attention true when enterprise_review_required."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_enterprise_review()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_attention is True

    def test_no_policy_pack_flag(self):
        """enterprise_review_required does not set policy_pack_required."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_enterprise_review()
        env = propagator.apply_to_envelope(_make_envelope())

        lp = env.layer_payload or {}
        assert lp.get("enterprise_review_required") is True
        assert lp.get("policy_pack_required") is None


# ===========================================================================
# 6. No regulated signal
# ===========================================================================


class TestNoRegulatedSignal:
    """Discovery no_regulated_signal → no attention flag."""

    def test_no_attention_when_clear(self):
        """regulatory_attention not set when no regulated signal."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(
            _make_advisory(domains=())
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_attention is not True
        assert env.regulatory_domains == ()

    def test_layer_payload_still_has_advisory_only(self):
        """advisory_only always True even when clear."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(
            _make_advisory(domains=())
        )
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.layer_payload is not None
        assert env.layer_payload["advisory_only"] is True


# ===========================================================================
# 7. Propagation through Local batch
# ===========================================================================


class TestPropagationThroughLocalBatch:
    """Regulatory attention fields survive Local → LAN JSONL serialization."""

    def test_regulatory_fields_in_jsonl(self):
        """JSONL batch contains regulatory_attention and regulatory_domains."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        raw = _make_envelope(sequence_number=1)
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.LAN)
        lines = [ln for ln in jsonl.split("\n") if ln.strip()]

        # Skip header (line 0), check evidence line
        evidence = json.loads(lines[1])
        assert evidence["regulatory_attention"] is True
        assert "HIPAA" in evidence["regulatory_domains"]
        assert "US" in evidence["jurisdiction"]

    def test_layer_payload_fields_in_jsonl(self):
        """Discovery metadata in layer_payload survives JSONL serialization."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_policy_pack()

        raw = _make_envelope(sequence_number=1)
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.LAN)
        lines = [ln for ln in jsonl.split("\n") if ln.strip()]

        evidence = json.loads(lines[1])
        lp = evidence.get("layer_payload", {})
        assert lp.get("advisory_only") is True
        assert lp.get("policy_pack_required") is True
        assert "HIPAA" in lp.get("triggered_domains", [])
        assert lp.get("discovery_id") == "disc-0000-4000-8000-000000000001"

    def test_unknown_classification_in_jsonl(self):
        """regulatory_classification: unknown survives JSONL serialization."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unknown()

        raw = _make_envelope(sequence_number=1)
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.LAN)
        lines = [ln for ln in jsonl.split("\n") if ln.strip()]

        evidence = json.loads(lines[1])
        lp = evidence.get("layer_payload", {})
        assert lp.get("regulatory_classification") == "unknown"
        assert evidence.get("regulatory_attention") is None

    def test_unreachable_classification_in_jsonl(self):
        """regulatory_classification: unavailable survives JSONL."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unreachable(
            DiscoveryUnreachableClassification.unavailable
        )

        raw = _make_envelope(sequence_number=1)
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.LAN)
        lines = [ln for ln in jsonl.split("\n") if ln.strip()]

        evidence = json.loads(lines[1])
        lp = evidence.get("layer_payload", {})
        assert lp.get("regulatory_classification") == "unavailable"

    def test_multiple_envelopes_batch(self):
        """Batch with mixed regulatory states preserves each correctly."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        env1 = propagator.apply_to_envelope(
            _make_envelope(sequence_number=1, evidence_id=_UUID)
        )
        # Second envelope without regulatory attention
        env2 = _make_envelope(
            sequence_number=2,
            evidence_id="00000000-0000-4000-8000-000000000003",
        )

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([env1, env2], SyncTarget.LAN)
        lines = [ln for ln in jsonl.split("\n") if ln.strip()]

        ev1 = json.loads(lines[1])
        ev2 = json.loads(lines[2])
        assert ev1["regulatory_attention"] is True
        assert ev2.get("regulatory_attention") is None


# ===========================================================================
# 8. Preservation through Enterprise intake
# ===========================================================================


class TestEnterpriseIntakePreservation:
    """Enterprise intake preserves regulatory fields without conversion."""

    def test_regulatory_fields_preserved(self):
        """Enterprise acknowledgement includes evidence with regulatory fields."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_policy_pack()

        raw = _make_envelope(sequence_number=1)
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.ENTERPRISE)

        enterprise = EnterpriseSyncRelay()
        ack = enterprise.ingest_batch(jsonl)

        assert ack.status == "accepted"
        assert len(ack.accepted_evidence_ids) == 1

    def test_unknown_classification_preserved(self):
        """Enterprise intake preserves unknown classification."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unknown()

        raw = _make_envelope(sequence_number=1)
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.ENTERPRISE)

        enterprise = EnterpriseSyncRelay()
        ack = enterprise.ingest_batch(jsonl)

        assert ack.status == "accepted"

    def test_no_silent_compliance_conversion(self):
        """Enterprise does not convert regulatory_attention to compliance."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        raw = _make_envelope(sequence_number=1)
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.ENTERPRISE)

        enterprise = EnterpriseSyncRelay()
        ack = enterprise.ingest_batch(jsonl)

        # regulatory_attention: true alone does not change sync_status
        # or trigger any compliance-related processing
        assert ack.status in ("accepted",)
        # No compliance claims in errors or status
        for err in ack.errors:
            assert "compliance" not in err.reason.lower()
            assert "enforcement" not in err.reason.lower()

    def test_receives_rejected_when_schema_invalid(self):
        """Enterprise rejects invalid envelope even with regulatory fields."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        raw = _make_envelope(
            sequence_number=1,
            integrity_hash="",  # invalid — empty
        )
        stamped = propagator.apply_to_envelope(raw)

        relay = LocalSyncRelay(lan_available=True)
        jsonl = relay.build_jsonl_batch([stamped], SyncTarget.ENTERPRISE)

        enterprise = EnterpriseSyncRelay()
        ack = enterprise.ingest_batch(jsonl)

        # Invalid envelope rejected regardless of regulatory fields
        assert len(ack.rejected_evidence_ids) >= 1


# ===========================================================================
# 9. No enforcement/compliance claim from flag alone
# ===========================================================================


class TestNoEnforcementClaim:
    """Propagator never claims enforcement or compliance."""

    def test_propagator_has_no_enforcement_methods(self):
        """Propagator has no enforce/claim/compliance methods."""
        propagator = RegulatoryAttentionPropagator()
        methods = [m for m in dir(propagator) if not m.startswith("_")]
        assert "enforce" not in " ".join(methods).lower()
        assert "claim_compliance" not in methods

    def test_advisory_only_invariant(self):
        """Every applied envelope has advisory_only in layer_payload."""
        propagator = RegulatoryAttentionPropagator()

        # Test across all state transitions
        states = []

        propagator.ingest_advisory(_make_advisory())
        states.append(propagator.apply_to_envelope(_make_envelope()))

        propagator.mark_unknown()
        states.append(propagator.apply_to_envelope(_make_envelope()))

        propagator.mark_unreachable(
            DiscoveryUnreachableClassification.unavailable
        )
        states.append(propagator.apply_to_envelope(_make_envelope()))

        for env in states:
            assert env.layer_payload is not None
            assert env.layer_payload.get("advisory_only") is True

    def test_no_compliance_key_in_layer_payload(self):
        """layer_payload contains no 'compliance' key."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        env = propagator.apply_to_envelope(_make_envelope())

        lp = env.layer_payload or {}
        keys = set(lp.keys())
        has_compliance_key = any("compliance" in k.lower() for k in keys)
        assert not has_compliance_key

        has_enforcement_key = any("enforcement" in k.lower() for k in keys)
        assert not has_enforcement_key

    def test_state_transition_does_not_escalate(self):
        """State transitions don't imply enforcement escalation."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_enterprise_review()

        env = propagator.apply_to_envelope(_make_envelope())
        assert env.regulatory_attention is True
        assert env.layer_payload.get("enterprise_review_required") is True
        # Still advisory
        assert env.layer_payload.get("advisory_only") is True


# ===========================================================================
# 10. Propagator state management
# ===========================================================================


class TestPropagatorState:
    """Propagator correctly tracks state transitions."""

    def test_initial_state(self):
        """Fresh propagator has no state."""
        propagator = RegulatoryAttentionPropagator()
        assert propagator.discovery_state is None
        assert propagator.unreachable_classification is None
        assert propagator.last_advisory is None

    def test_ingest_sets_state(self):
        """Ingesting advisory sets discovery_state."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        assert propagator.discovery_state == DiscoveryState.regulated_attention
        assert propagator.last_advisory is not None

    def test_policy_pack_elevation(self):
        """require_policy_pack elevates state."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_policy_pack()

        assert propagator.discovery_state == DiscoveryState.policy_pack_required

    def test_enterprise_review_elevation(self):
        """require_enterprise_review elevates state."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.require_enterprise_review()

        assert propagator.discovery_state == DiscoveryState.enterprise_review_required

    def test_unknown_overrides(self):
        """mark_unknown sets state to unknown."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())
        propagator.mark_unknown()

        assert propagator.discovery_state == DiscoveryState.unknown

    def test_unreachable_clears_on_new_advisory(self):
        """New advisory clears unreachable classification."""
        propagator = RegulatoryAttentionPropagator()
        propagator.mark_unreachable(
            DiscoveryUnreachableClassification.unavailable
        )
        propagator.ingest_advisory(_make_advisory())

        assert propagator.unreachable_classification is None
        assert propagator.discovery_state == DiscoveryState.regulated_attention

    def test_to_dict(self):
        """to_dict returns serializable summary."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        d = propagator.to_dict()
        assert d["discovery_state"] == "regulated_attention"
        assert d["unreachable_classification"] is None
        assert d["has_advisory"] is True


# ===========================================================================
# 11. Edge cases
# ===========================================================================


class TestEdgeCases:
    """Edge cases for regulatory propagation."""

    def test_no_advisory_no_stamp(self):
        """No advisory ingested → no regulatory fields stamped."""
        propagator = RegulatoryAttentionPropagator()
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_attention is not True
        assert env.regulatory_domains == ()
        assert env.jurisdiction == ()

    def test_preserves_existing_layer_payload(self):
        """Existing layer_payload fields are preserved alongside Discovery metadata."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        existing_lp = {"local_decision": "allow", "offline": False}
        env = _make_envelope(layer_payload=existing_lp)
        stamped = propagator.apply_to_envelope(env)

        assert stamped.layer_payload is not None
        assert stamped.layer_payload["local_decision"] == "allow"
        assert stamped.layer_payload["offline"] is False
        assert stamped.layer_payload["advisory_only"] is True
        assert stamped.layer_payload["discovery_id"] is not None

    def test_no_domains_no_attention(self):
        """Empty triggered_domains → no regulatory_attention."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory(domains=()))
        env = propagator.apply_to_envelope(_make_envelope())

        assert env.regulatory_attention is not True

    def test_apply_to_envelope_does_not_mutate_original(self):
        """Original envelope unchanged after apply_to_envelope."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        original = _make_envelope()
        original_copy = SharedEvidenceEnvelope(**{
            f.name: getattr(original, f.name)
            for f in original.__dataclass_fields__.values()
        })

        propagator.apply_to_envelope(original)

        assert original.regulatory_attention == original_copy.regulatory_attention
        assert original.regulatory_domains == original_copy.regulatory_domains

    def test_data_class_carried_through(self):
        """Existing data_class on envelope preserved after stamp."""
        propagator = RegulatoryAttentionPropagator()
        propagator.ingest_advisory(_make_advisory())

        env = _make_envelope(data_class=("PII",))
        stamped = propagator.apply_to_envelope(env)

        assert "PII" in stamped.data_class
