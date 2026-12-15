"""
WQ-UNI-3325 — Enterprise conflict detection engine tests.

Tests:
  - Local/LAN decision disagreement
  - Local/Enterprise decision disagreement
  - Timestamp dispute
  - Regulatory classification dispute
  - Same receipt, different integrity_hash
  - Evidence origin disagreement
  - Policy version drift
  - Jurisdiction conflict
  - Data class mismatch
  - Layer posture disagreement
  - Conflict lifecycle transitions
  - Conflict report serialization
  - All conflicting layer views preserved
"""

from __future__ import annotations

from typing import Any

import pytest

from src.protocols.runtime.evidence.conflict_detector import (
    ConflictCoverageImpact,
    ConflictDetector,
    ConflictDimension,
    ConflictPosition,
    ConflictReport,
    ConflictResolutionStatus,
)


# ---------------------------------------------------------------------------
# Test constants
# ---------------------------------------------------------------------------

_TS_1 = "2026-05-10T12:00:00.123456789Z"
_TS_2 = "2026-05-10T12:05:00.123456789Z"

_EID_A1 = "00000000-0000-4000-8000-0000000000a1"
_EID_A2 = "00000000-0000-4000-8000-0000000000a2"
_EID_B1 = "00000000-0000-4000-8000-0000000000b1"
_EID_B2 = "00000000-0000-4000-8000-0000000000b2"
_EID_C1 = "00000000-0000-4000-8000-0000000000c1"
_EID_C2 = "00000000-0000-4000-8000-0000000000c2"
_EID_D1 = "00000000-0000-4000-8000-0000000000d1"

_RCPT_1 = "10000000-0000-4000-8000-000000000001"
_RCPT_2 = "10000000-0000-4000-8000-000000000002"
_RCPT_3 = "10000000-0000-4000-8000-000000000003"

_ACTION_H = "ab" * 32
_ACTION_H2 = "cd" * 32

_LOCAL = "local:device-abc"
_LAN = "lan:site-xyz"
_ENTERPRISE = "enterprise:tenant-1"


def _make_envelope(
    evidence_id: str = _EID_A1,
    receipt_id: str = _RCPT_1,
    layer_id: str = _LOCAL,
    sequence_number: int = 1,
    timestamp: str = _TS_1,
    reference_time_source: str = "ntp",
    evidence_origin: str = "system_observed",
    evidence_type: str = "decision",
    action_hash: str = _ACTION_H,
    policy_version: str | None = "v2.1.0",
    policy_hash: str | None = "ef" * 32,
    regulatory_attention: bool | None = None,
    regulatory_domains: list[str] | None = None,
    data_class: list[str] | None = None,
    jurisdiction: list[str] | None = None,
    sync_status: str = "local",
    integrity_hash: str = "cd" * 32,
    previous_evidence_hash: str = "",
    clock_skew_estimate_ms: int | None = None,
    layer_payload: dict[str, Any] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Build a shared evidence envelope dict."""
    base: dict[str, Any] = {
        "evidence_id": evidence_id,
        "receipt_id": receipt_id,
        "layer_id": layer_id,
        "tenant_id": None,
        "org_id": None,
        "sequence_number": sequence_number,
        "timestamp": timestamp,
        "clock_skew_estimate_ms": clock_skew_estimate_ms,
        "reference_time_source": reference_time_source,
        "evidence_origin": evidence_origin,
        "evidence_type": evidence_type,
        "action_hash": action_hash,
        "policy_version": policy_version,
        "policy_hash": policy_hash,
        "regulatory_attention": regulatory_attention,
        "regulatory_domains": regulatory_domains or [],
        "data_class": data_class or [],
        "jurisdiction": jurisdiction or [],
        "sync_status": sync_status,
        "integrity_hash": integrity_hash,
        "previous_evidence_hash": previous_evidence_hash,
        "signature": None,
    }
    if layer_payload is not None:
        base["layer_payload"] = layer_payload
    base.update(overrides)
    return base


# ===========================================================================
# 1. Decision mismatch — Local/LAN disagreement
# ===========================================================================


class TestLocalLanDecisionMismatch:
    """Same action, Local says allow / LAN says deny."""

    def test_local_lan_decision_mismatch(self):
        """Local allow vs LAN deny for same action_hash triggers conflict."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)

        assert len(reports) == 1
        r = reports[0]
        assert ConflictDimension.decision_mismatch in r.conflict_dimensions
        assert _LOCAL in r.layer_ids_involved
        assert _LAN in r.layer_ids_involved
        assert _ACTION_H in r.affected_actions

    def test_local_lan_same_decision_no_conflict(self):
        """Same decision across layers produces no conflict."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "allow"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)
        assert len(reports) == 0

    def test_different_action_no_conflict(self):
        """Different action_hash produces no conflict."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H2,
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)
        assert len(reports) == 0


# ===========================================================================
# 2. Local/Enterprise disagreement
# ===========================================================================


class TestLocalEnterpriseDecisionMismatch:
    """Local provisional vs Enterprise canonical disagreement."""

    def test_local_enterprise_decision_mismatch(self):
        """Local allow vs Enterprise canonical_decision deny triggers conflict."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_B1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        ent = _make_envelope(
            evidence_id=_EID_B2,
            layer_id=_ENTERPRISE,
            action_hash=_ACTION_H,
            layer_payload={"canonical_decision": "deny"},
            sync_status="enterprise_reconciled",
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(ent)

        assert len(reports) == 1
        r = reports[0]
        assert ConflictDimension.decision_mismatch in r.conflict_dimensions
        assert _ENTERPRISE in r.layer_ids_involved


# ===========================================================================
# 3. Timestamp dispute
# ===========================================================================


class TestTimestampDispute:
    """Different time sources for same action trigger dispute."""

    def test_different_time_sources_same_action(self):
        """NTP vs frozen_estimate for same action is a dispute."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            timestamp=_TS_1,
            reference_time_source="ntp",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            timestamp=_TS_2,
            reference_time_source="frozen_estimate",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) == 1
        r = reports[0]
        assert ConflictDimension.timestamp_dispute in r.conflict_dimensions

    def test_same_time_source_no_dispute(self):
        """Same time source for same action is not a dispute."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            reference_time_source="ntp",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            reference_time_source="ntp",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)
        assert len(reports) == 0

    def test_different_time_sources_same_receipt(self):
        """Same receipt, different time sources triggers dispute."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            action_hash=_ACTION_H,
            timestamp=_TS_1,
            reference_time_source="ntp",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            action_hash=_ACTION_H,
            timestamp=_TS_2,
            reference_time_source="signed_attestation",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) == 1
        assert ConflictDimension.timestamp_dispute in reports[0].conflict_dimensions


# ===========================================================================
# 4. Regulatory classification dispute
# ===========================================================================


class TestRegulatoryClassificationDispute:
    """Regulatory attention flag or domain disagreement."""

    def test_regulatory_attention_mismatch(self):
        """One layer flags regulatory, other doesn't."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            regulatory_attention=True,
            regulatory_domains=["HIPAA"],
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            regulatory_attention=False,
            regulatory_domains=[],
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        dims = reports[0].conflict_dimensions
        assert ConflictDimension.regulatory_classification_disagreement in dims

    def test_regulatory_domains_mismatch(self):
        """Different regulatory domains for same receipt."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            regulatory_attention=True,
            regulatory_domains=["HIPAA", "GDPR"],
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            regulatory_attention=True,
            regulatory_domains=["PCI-DSS"],
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        dims = reports[0].conflict_dimensions
        assert ConflictDimension.regulatory_classification_disagreement in dims


# ===========================================================================
# 5. Same receipt, different integrity_hash
# ===========================================================================


class TestHashMismatch:
    """Same receipt_id but different integrity_hash across layers."""

    def test_same_receipt_different_hash(self):
        """Same receipt, conflicting integrity hashes."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            integrity_hash="aa" * 32,
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            integrity_hash="bb" * 32,
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.hash_mismatch in reports[0].conflict_dimensions

    def test_same_receipt_same_hash_no_conflict(self):
        """Same receipt with matching hash produces no conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            integrity_hash="aa" * 32,
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            integrity_hash="aa" * 32,
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)
        assert len(reports) == 0


# ===========================================================================
# 6. Evidence origin disagreement
# ===========================================================================


class TestEvidenceOriginDispute:
    """Same receipt, different evidence_origin across layers."""

    def test_origin_mismatch_same_receipt(self):
        """human_attested vs system_observed for same receipt."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            evidence_origin="human_attested",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            evidence_origin="system_observed",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.evidence_origin_dispute in reports[0].conflict_dimensions

    def test_origin_mismatch_same_action(self):
        """Different origin for same action_hash triggers dispute."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            evidence_origin="human_attested",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            evidence_origin="model_derived",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.evidence_origin_dispute in reports[0].conflict_dimensions

    def test_matching_origin_no_conflict(self):
        """Same origin across layers produces no conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            evidence_origin="system_observed",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            evidence_origin="system_observed",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)
        assert len(reports) == 0


# ===========================================================================
# 7. Policy version drift
# ===========================================================================


class TestPolicyVersionDrift:
    """Different policy versions for same context."""

    def test_policy_version_mismatch(self):
        """Different policy_version across layers triggers conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            policy_version="v2.1.0",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            policy_version="v1.9.0",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.policy_version_drift in reports[0].conflict_dimensions

    def test_policy_hash_mismatch_no_version(self):
        """Different policy_hash without version field triggers conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            policy_version=None,
            policy_hash="aa" * 32,
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            policy_version=None,
            policy_hash="bb" * 32,
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.policy_version_drift in reports[0].conflict_dimensions

    def test_matching_policy_no_conflict(self):
        """Same policy across layers produces no conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            policy_version="v2.1.0",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            policy_version="v2.1.0",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)
        assert len(reports) == 0


# ===========================================================================
# 8. Jurisdiction conflict
# ===========================================================================


class TestJurisdictionConflict:
    """Different jurisdiction applied to same evidence."""

    def test_different_jurisdictions(self):
        """Different jurisdiction lists trigger conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            jurisdiction=["US"],
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            jurisdiction=["EU"],
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.jurisdiction_conflict in reports[0].conflict_dimensions

    def test_same_jurisdiction_no_conflict(self):
        """Same jurisdiction produces no conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            jurisdiction=["US"],
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            jurisdiction=["US"],
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)
        assert len(reports) == 0


# ===========================================================================
# 9. Data class mismatch
# ===========================================================================


class TestDataClassMismatch:
    """Different data classification for same evidence."""

    def test_different_data_class(self):
        """Different data_class lists trigger conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            data_class=["PII"],
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            data_class=["PHI"],
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.data_class_mismatch in reports[0].conflict_dimensions

    def test_same_data_class_no_conflict(self):
        """Same data_class produces no conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            data_class=["PII"],
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            data_class=["PII"],
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)
        assert len(reports) == 0


# ===========================================================================
# 10. Layer posture disagreement
# ===========================================================================


class TestLayerPostureDisagreement:
    """Conflicting layer posture declarations."""

    def test_canonical_vs_conflicted(self):
        """Enterprise says canonical, other says conflicted."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_ENTERPRISE,
            receipt_id=_RCPT_1,
            sync_status="enterprise_reconciled",
            layer_payload={"reconciliation_status": "canonical"},
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            sync_status="relayed_to_enterprise",
            layer_payload={"reconciliation_status": "conflicted"},
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        dims = reports[0].conflict_dimensions
        assert ConflictDimension.layer_posture_disagreement in dims

    def test_reconciled_vs_permanent_failure(self):
        """Reconciled vs permanent_failure sync status conflict."""
        d = ConflictDetector()
        env_a = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_ENTERPRISE,
            receipt_id=_RCPT_1,
            sync_status="enterprise_reconciled",
        )
        env_b = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            sync_status="permanent_failure",
        )

        d.observe_evidence(env_a)
        reports = d.observe_evidence(env_b)

        assert len(reports) >= 1
        assert ConflictDimension.layer_posture_disagreement in reports[0].conflict_dimensions


# ===========================================================================
# 11. Conflict lifecycle
# ===========================================================================


class TestConflictLifecycle:
    """Conflict lifecycle transitions."""

    def test_default_status_is_detected(self):
        """Fresh conflict has resolution_status=detected."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)
        assert reports[0].resolution_status == ConflictResolutionStatus.detected

    def test_mark_unresolved(self):
        """detected -> unresolved transition."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)
        cid = reports[0].conflict_id

        result = d.mark_unresolved(cid)
        assert result is not None
        assert result.resolution_status == ConflictResolutionStatus.unresolved

    def test_resolve_conflict(self):
        """detected -> enterprise_resolved transition."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)
        cid = reports[0].conflict_id

        result = d.resolve_conflict(cid, "Enterprise overrides Local", "enterprise:tenant-1")
        assert result is not None
        assert result.resolution_status == ConflictResolutionStatus.enterprise_resolved
        assert result.resolution_decision == "Enterprise overrides Local"
        assert result.resolving_entity == "enterprise:tenant-1"
        assert result.resolved_at is not None

        # Conflict moved to resolved store
        assert d.get_conflict(cid) is None
        assert len(d.get_all_resolved_conflicts()) == 1

    def test_escalate_conflict(self):
        """detected -> escalated_to_compliance transition."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)
        cid = reports[0].conflict_id

        result = d.escalate_conflict(cid, "Requires human review")
        assert result is not None
        assert result.resolution_status == ConflictResolutionStatus.escalated_to_compliance
        assert result.coverage_impact == ConflictCoverageImpact.blocked
        assert result.resolved_at is not None

        # Moved to resolved store
        assert d.get_conflict(cid) is None

    def test_resolve_unknown_conflict_returns_none(self):
        """Resolving unknown conflict_id returns None."""
        d = ConflictDetector()
        assert d.resolve_conflict("nonexistent") is None
        assert d.escalate_conflict("nonexistent") is None
        assert d.mark_unresolved("nonexistent") is None


# ===========================================================================
# 12. Conflict report serialization
# ===========================================================================


class TestConflictReportSerialization:
    """ConflictReport to_dict and to_envelope_dict."""

    def test_to_dict_includes_all_fields(self):
        """to_dict returns all required fields."""
        report = ConflictReport(
            conflict_id="conflict-test123",
            detection_layer="enterprise:tenant-1",
            detection_time=_TS_1,
            position_a=ConflictPosition(
                layer_id=_LOCAL, evidence_id=_EID_A1,
                receipt_id=_RCPT_1, claim="decision=allow",
            ),
            position_b=ConflictPosition(
                layer_id=_LAN, evidence_id=_EID_A2,
                receipt_id=_RCPT_1, claim="decision=deny",
            ),
            conflict_dimensions=frozenset({ConflictDimension.decision_mismatch}),
            affected_actions=(_ACTION_H,),
            evidence_ids_involved=(_EID_A1, _EID_A2),
            receipt_ids_involved=(_RCPT_1,),
            layer_ids_involved=(_LOCAL, _LAN),
            sequence_numbers=(1, 2),
        )

        d = report.to_dict()
        assert d["conflict_id"] == "conflict-test123"
        assert d["detection_layer"] == "enterprise:tenant-1"
        assert d["position_a"]["layer_id"] == _LOCAL
        assert d["position_b"]["layer_id"] == _LAN
        assert "decision_mismatch" in d["conflict_dimensions"]
        assert d["resolution_status"] == "detected"
        assert d["coverage_impact"] == "degraded"
        assert _EID_A1 in d["evidence_ids_involved"]
        assert _ACTION_H in d["affected_actions"]

    def test_to_envelope_dict(self):
        """to_envelope_dict returns compatible evidence envelope with conflict_report type."""
        report = ConflictReport(
            conflict_id="conflict-test456",
            detection_layer="enterprise:tenant-1",
            detection_time=_TS_1,
            position_a=ConflictPosition(
                layer_id=_LOCAL, evidence_id=_EID_A1,
                receipt_id=_RCPT_1, claim="decision=allow",
            ),
            position_b=ConflictPosition(
                layer_id=_LAN, evidence_id=_EID_A2,
                receipt_id=_RCPT_1, claim="decision=deny",
            ),
            conflict_dimensions=frozenset({ConflictDimension.decision_mismatch}),
        )

        env = report.to_envelope_dict()
        assert env["evidence_type"] == "conflict_report"
        assert env["layer_payload"]["conflict_id"] == "conflict-test456"
        assert env["layer_payload"]["resolution_status"] == "detected"

    def test_report_str_representation(self):
        """Report includes both positions and dimensions."""
        report = ConflictReport(
            conflict_id="conflict-abc",
            detection_layer="enterprise:tenant-1",
            detection_time=_TS_1,
            position_a=ConflictPosition(
                layer_id=_LOCAL, evidence_id=_EID_A1,
                receipt_id=_RCPT_1, claim="decision=allow",
            ),
            position_b=ConflictPosition(
                layer_id=_LAN, evidence_id=_EID_A2,
                receipt_id=_RCPT_1, claim="decision=deny",
            ),
            conflict_dimensions=frozenset({
                ConflictDimension.decision_mismatch,
                ConflictDimension.policy_version_drift,
            }),
        )

        assert len(report.position_a.claim) > 0
        assert len(report.conflict_dimensions) == 2
        assert ConflictDimension.decision_mismatch in report.conflict_dimensions
        assert ConflictDimension.policy_version_drift in report.conflict_dimensions


# ===========================================================================
# 13. All conflicting layer views preserved
# ===========================================================================


class TestLayerViewsPreserved:
    """Both sides of conflict preserved — never flattened."""

    def test_both_positions_preserved(self):
        """Conflict report contains both position_a and position_b."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)

        assert len(reports) == 1
        r = reports[0]
        # Incoming (lan) becomes position_a, stored (local) becomes position_b
        assert r.position_a.layer_id == _LAN
        assert r.position_a.evidence_id == _EID_A2
        assert r.position_b.layer_id == _LOCAL
        assert r.position_b.evidence_id == _EID_A1

    def test_no_silent_resolution(self):
        """Conflict never auto-resolves into green state."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)

        assert reports[0].resolution_status != ConflictResolutionStatus.enterprise_resolved
        assert reports[0].resolution_status != ConflictResolutionStatus.escalated_to_compliance

    def test_detection_layer_set(self):
        """Detection layer recorded in conflict report."""
        d = ConflictDetector(detection_layer="enterprise:tenant-42")
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)

        assert reports[0].detection_layer == "enterprise:tenant-42"

    def test_evidence_ids_and_receipts_involved(self):
        """Conflict report tracks all involved evidence and receipt IDs."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            action_hash=_ACTION_H,
            integrity_hash="aa" * 32,
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            action_hash=_ACTION_H,
            integrity_hash="bb" * 32,
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)

        assert len(reports) >= 1
        r = reports[0]
        assert _EID_A1 in r.evidence_ids_involved
        assert _EID_A2 in r.evidence_ids_involved
        assert _RCPT_1 in r.receipt_ids_involved


# ===========================================================================
# 14. Multi-dimension conflict
# ===========================================================================


class TestMultiDimensionConflict:
    """Single conflict can span multiple dimensions."""

    def test_decision_and_origin_conflict(self):
        """Same evidence pair can have decision + origin conflict."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            receipt_id=_RCPT_1,
            action_hash=_ACTION_H,
            evidence_origin="human_attested",
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            receipt_id=_RCPT_1,
            action_hash=_ACTION_H,
            evidence_origin="system_observed",
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        reports = d.observe_evidence(lan)

        assert len(reports) >= 1
        dims = reports[0].conflict_dimensions
        assert ConflictDimension.decision_mismatch in dims
        assert ConflictDimension.evidence_origin_dispute in dims


# ===========================================================================
# 15. Conflict queries
# ===========================================================================


class TestConflictQueries:
    """Query methods for filtering conflicts."""

    def test_get_all_conflicts(self):
        """get_all_conflicts returns active conflicts."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        d.observe_evidence(lan)
        assert len(d.get_all_conflicts()) == 1

    def test_get_conflicts_by_status(self):
        """Filter conflicts by resolution_status."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        d.observe_evidence(lan)
        assert len(d.get_conflicts_by_status(ConflictResolutionStatus.detected)) == 1
        assert len(d.get_conflicts_by_status(ConflictResolutionStatus.unresolved)) == 0

    def test_get_conflicts_by_layer(self):
        """Filter conflicts involving specific layer."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        d.observe_evidence(lan)
        assert len(d.get_conflicts_by_layer(_LOCAL)) == 1
        assert len(d.get_conflicts_by_layer(_ENTERPRISE)) == 0

    def test_get_conflicts_by_dimension(self):
        """Filter conflicts by conflict dimension."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        d.observe_evidence(lan)
        result = d.get_conflicts_by_dimension(ConflictDimension.decision_mismatch)
        assert len(result) == 1
        assert len(d.get_conflicts_by_dimension(ConflictDimension.timestamp_dispute)) == 0


# ===========================================================================
# 16. Reset and edge cases
# ===========================================================================


class TestEdgeCases:
    """Edge cases and defensive handling."""

    def test_reset_clears_all_state(self):
        """reset() clears all conflicts and evidence."""
        d = ConflictDetector()
        local = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
            layer_payload={"local_decision": "allow"},
        )
        lan = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LAN,
            action_hash=_ACTION_H,
            layer_payload={"site_decision": "deny"},
        )

        d.observe_evidence(local)
        d.observe_evidence(lan)
        assert len(d.get_all_conflicts()) == 1

        d.reset()
        assert len(d.get_all_conflicts()) == 0
        assert len(d.get_all_resolved_conflicts()) == 0

    def test_duplicate_evidence_skipped(self):
        """Same evidence_id fed twice is silently skipped."""
        d = ConflictDetector()
        env = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
        )
        d.observe_evidence(env)
        reports = d.observe_evidence(env)  # same dict, same evidence_id
        assert len(reports) == 0

    def test_unknown_missing_states_preserved(self):
        """Fields with None/null are preserved, not upgraded."""
        env = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            policy_version=None,
            policy_hash=None,
            regulatory_attention=None,
        )
        # Should not crash — None fields are valid
        d = ConflictDetector()
        reports = d.observe_evidence(env)
        assert reports == []

    def test_no_conflict_single_layer_evidence(self):
        """Evidence from same layer does not self-conflict."""
        d = ConflictDetector()
        env1 = _make_envelope(
            evidence_id=_EID_A1,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
        )
        env2 = _make_envelope(
            evidence_id=_EID_A2,
            layer_id=_LOCAL,
            action_hash=_ACTION_H,
        )

        d.observe_evidence(env1)
        reports = d.observe_evidence(env2)
        assert len(reports) == 0
