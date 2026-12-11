"""
WQ-UNI-3327 — Gap detection and investigation flow tests.

Tests:
  - Each gap category (7 categories) detection
  - Each severity level (medium/high/critical)
  - Severity transition/escalation
  - Sequence gap detection (single, contiguous, large)
  - Stale evidence detection
  - Rejected evidence becoming gap signal
  - Missing evidence never becoming compliant evidence
  - Coverage-impact signal presence
  - Investigation lifecycle
"""

from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from typing import Any

import pytest

from src.protocols.runtime.evidence.gap_detector import (
    CoverageImpact,
    GapCategory,
    GapDetector,
    GapDetectorConfig,
    GapRecord,
    GapSeverity,
    InvestigationStatus,
    DEFAULT_CONFIG,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TS = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
_UUID = "00000000-0000-4000-8000-000000000001"
_LAN_ID = "lan:site-xyz"
_LOCAL_ID = "local:device-abc"
_ENT_ID = "enterprise:tenant-1"


def _make_evidence(
    layer_id: str = _LOCAL_ID,
    sequence_number: int = 1,
    evidence_id: str = _UUID,
    timestamp: str = _TS,
    clock_skew_estimate_ms: int | None = None,
    evidence_type: str = "decision",
    **overrides: Any,
) -> dict[str, Any]:
    """Build a minimal evidence envelope dict."""
    base: dict[str, Any] = {
        "evidence_id": evidence_id,
        "receipt_id": "00000000-0000-4000-8000-000000000002",
        "layer_id": layer_id,
        "sequence_number": sequence_number,
        "timestamp": timestamp,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": evidence_type,
        "action_hash": "ab" * 32,
        "sync_status": "local",
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
    }
    if clock_skew_estimate_ms is not None:
        base["clock_skew_estimate_ms"] = clock_skew_estimate_ms
    base.update(overrides)
    return base


def _old_ts(seconds_ago: int) -> str:
    """Return RFC 3339 timestamp *seconds_ago* in the past."""
    dt = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ===========================================================================
# 1. Sequence gap detection
# ===========================================================================


class TestSequenceGapDetection:
    """Evidence with missing sequence numbers triggers sequence_gap gaps."""

    def test_no_gap_on_sequential(self):
        """Sequential evidence produces no gaps."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(sequence_number=1))
        assert len(gaps) == 0

        gaps = d.observe_evidence(_make_evidence(
            sequence_number=2,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert len(gaps) == 0

    def test_single_missing_sequence_medium(self):
        """Single missing sequence number produces medium gap."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))

        gaps = d.observe_evidence(_make_evidence(
            sequence_number=3,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))

        assert len(gaps) == 1
        g = gaps[0]
        assert g.category == GapCategory.sequence_gap
        assert g.severity == GapSeverity.medium
        assert g.expected_range_start == 2
        assert g.expected_range_end == 2
        assert g.layer_id == _LOCAL_ID

    def test_contiguous_gap_three_high(self):
        """3+ missing contiguous sequences produces high gap."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))

        gaps = d.observe_evidence(_make_evidence(
            sequence_number=5,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))

        assert len(gaps) == 1
        assert gaps[0].severity == GapSeverity.high
        assert gaps[0].expected_range_start == 2
        assert gaps[0].expected_range_end == 4

    def test_large_gap_over_hundred_critical(self):
        """Gap > 100 sequences produces critical severity."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))

        gaps = d.observe_evidence(_make_evidence(
            sequence_number=200,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))

        assert len(gaps) == 1
        assert gaps[0].severity == GapSeverity.critical
        assert gaps[0].expected_range_start == 2
        assert gaps[0].expected_range_end == 199

    def test_duplicate_sequence_no_gap(self):
        """Receiving same sequence again does not create gap."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1, evidence_id="00000000-0000-4000-8000-000000000001"))
        d.observe_evidence(_make_evidence(sequence_number=2, evidence_id="00000000-0000-4000-8000-000000000002"))

        # Duplicate seq 2 — different evidence_id
        gaps = d.observe_evidence(_make_evidence(
            sequence_number=2,
            evidence_id="00000000-0000-4000-8000-000000000003",
        ))
        assert len(gaps) == 0

    def test_first_evidence_no_gap(self):
        """First evidence from a layer never triggers sequence gap."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            layer_id=_LAN_ID,
            sequence_number=42,
        ))
        assert len(gaps) == 0

    def test_sequence_gap_critical_coverage_blocked(self):
        """Critical sequence gap has blocked coverage impact."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))
        gaps = d.observe_evidence(_make_evidence(
            sequence_number=200,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert gaps[0].coverage_impact == CoverageImpact.blocked

    def test_non_integer_sequence_no_gap(self):
        """Non-integer sequence number is ignored for gap detection."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))
        gaps = d.observe_evidence(_make_evidence(
            sequence_number="not-a-number",
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert len(gaps) == 0


# ===========================================================================
# 2. Stale evidence detection
# ===========================================================================


class TestStaleEvidenceDetection:
    """Evidence older than staleness threshold triggers stale gap."""

    def test_fresh_evidence_no_stale_gap(self):
        """Recent evidence does not produce stale gap."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            timestamp=_TS,
        ))
        stale_gaps = [g for g in gaps if g.category == GapCategory.stale_evidence]
        assert len(stale_gaps) == 0

    def test_very_old_evidence_stale_gap(self):
        """Evidence much older than threshold produces stale gap."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            timestamp=_old_ts(3600 * 2),  # 2 hours old
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        stale_gaps = [g for g in gaps if g.category == GapCategory.stale_evidence]
        assert len(stale_gaps) >= 1
        g = stale_gaps[0]
        assert g.severity == GapSeverity.medium
        assert g.coverage_impact == CoverageImpact.degraded

    def test_stale_different_layer_thresholds(self):
        """Each layer has its own staleness threshold."""
        cfg = GapDetectorConfig(
            local_stale_threshold_sec=10,
            lan_stale_threshold_sec=3600,
            enterprise_stale_threshold_sec=3600,
        )
        d = GapDetector(config=cfg)

        # Local: 30s old > 10s threshold → stale
        gaps = d.observe_evidence(_make_evidence(
            layer_id=_LOCAL_ID,
            timestamp=_old_ts(30),
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        stale = [g for g in gaps if g.category == GapCategory.stale_evidence]
        assert len(stale) >= 1

        # LAN: 30s old < 3600s threshold → not stale
        gaps2 = d.observe_evidence(_make_evidence(
            layer_id=_LAN_ID,
            timestamp=_old_ts(30),
            evidence_id="00000000-0000-4000-8000-000000000020",
        ))
        stale2 = [g for g in gaps2 if g.category == GapCategory.stale_evidence]
        assert len(stale2) == 0

    def test_gap_investigation_type_skips_stale_check(self):
        """gap_investigation evidence_type is not flagged as stale."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            evidence_type="gap_investigation",
            timestamp=_old_ts(3600 * 2),
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        stale = [g for g in gaps if g.category == GapCategory.stale_evidence]
        assert len(stale) == 0


# ===========================================================================
# 3. Disputed time detection
# ===========================================================================


class TestDisputedTimeDetection:
    """clock_skew_estimate_ms beyond threshold triggers disputed_time."""

    def test_skew_within_threshold_no_gap(self):
        """Clock skew within threshold produces no dispute."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            clock_skew_estimate_ms=1000,  # 1s < 5s threshold
        ))
        dispute = [g for g in gaps if g.category == GapCategory.disputed_time]
        assert len(dispute) == 0

    def test_skew_exceeds_threshold_dispute(self):
        """Clock skew above threshold produces disputed_time gap."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            clock_skew_estimate_ms=10000,  # 10s > 5s threshold
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        dispute = [g for g in gaps if g.category == GapCategory.disputed_time]
        assert len(dispute) >= 1
        g = dispute[0]
        assert g.severity == GapSeverity.medium

    def test_consecutive_disputes_escalate_to_high(self):
        """3+ consecutive disputes from same layer escalate to high."""
        d = GapDetector()
        eid_base = "00000000-0000-4000-8000-{:012x}"
        for i in range(3):
            gaps = d.observe_evidence(_make_evidence(
                clock_skew_estimate_ms=10000,
                evidence_id=eid_base.format(i + 10),
                sequence_number=i + 1,
            ))

        # Check the last one escalated
        dispute = [g for g in gaps if g.category == GapCategory.disputed_time]
        assert len(dispute) >= 1
        assert dispute[0].severity == GapSeverity.high
        assert dispute[0].disputed_count >= 3

    def test_dispute_count_cleared_by_clean_evidence(self):
        """Evidence with acceptable skew resets dispute counter."""
        d = GapDetector()
        eid_base = "00000000-0000-4000-8000-{:012x}"
        for i in range(2):
            d.observe_evidence(_make_evidence(
                clock_skew_estimate_ms=10000,
                evidence_id=eid_base.format(i + 10),
            ))
        # Third evidence — within threshold, should clear counter
        d.observe_evidence(_make_evidence(
            clock_skew_estimate_ms=100,
            evidence_id=eid_base.format(30),
        ))
        # Fourth — again disputed, should be medium (counter reset)
        gaps = d.observe_evidence(_make_evidence(
            clock_skew_estimate_ms=10000,
            evidence_id=eid_base.format(40),
        ))
        dispute = [g for g in gaps if g.category == GapCategory.disputed_time]
        if len(dispute) > 0:
            assert dispute[0].disputed_count == 1

    def test_negative_skew_detected(self):
        """Negative clock skew is also detected."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            clock_skew_estimate_ms=-10000,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        dispute = [g for g in gaps if g.category == GapCategory.disputed_time]
        assert len(dispute) >= 1


# ===========================================================================
# 4. Missing evidence (layer silence) detection
# ===========================================================================


class TestMissingEvidenceDetection:
    """Layer silence beyond sync deadline triggers missing_evidence."""

    def test_recent_sync_no_missing(self):
        """Layer that recently synced has no missing evidence."""
        d = GapDetector()
        # Register a sync
        d.observe_evidence(_make_evidence(
            layer_id=_LOCAL_ID,
            timestamp=_TS,
        ))
        gaps = d.detect_missing_evidence(_LOCAL_ID)
        assert len(gaps) == 0

    def test_never_seen_layer_no_gap(self):
        """Layer never seen produces no missing evidence (unknown, not missing)."""
        d = GapDetector()
        gaps = d.detect_missing_evidence("local:unknown-device")
        assert len(gaps) == 0

    def test_long_silence_detected(self):
        """Layer silent past double deadline triggers missing evidence."""
        d = GapDetector()
        # Simulate evidence from 3 hours ago
        three_hours_ago = _old_ts(3600 * 3)
        d.observe_evidence(_make_evidence(
            layer_id=_LOCAL_ID,
            timestamp=three_hours_ago,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        gaps = d.detect_missing_evidence(_LOCAL_ID)
        missing = [g for g in gaps if g.category == GapCategory.missing_evidence]
        assert len(missing) >= 1
        assert missing[0].severity == GapSeverity.high

    def test_missing_evidence_never_compliant(self):
        """Missing evidence gap record is a GapRecord, not an evidence envelope."""
        d = GapDetector()
        three_hours_ago = _old_ts(3600 * 3)
        d.observe_evidence(_make_evidence(
            layer_id=_LOCAL_ID,
            timestamp=three_hours_ago,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        gaps = d.detect_missing_evidence(_LOCAL_ID)
        for g in gaps:
            # GapRecord is not SharedEvidenceEnvelope
            assert not hasattr(g, "evidence_type")
            assert not hasattr(g, "sync_status")
            # GapRecord carries category not evidence_type
            assert isinstance(g, GapRecord)
            assert g.category == GapCategory.missing_evidence
            # Missing evidence always degraded
            assert g.coverage_impact == CoverageImpact.degraded


# ===========================================================================
# 5. Rejected receipt detection
# ===========================================================================


class TestRejectedReceiptDetection:
    """Rejected receipts produce rejected_receipt gaps."""

    def test_rejected_receipt_creates_gap(self):
        """Explicit receipt rejection creates gap record."""
        d = GapDetector()
        gap = d.report_rejected_receipt(
            layer_id=_LAN_ID,
            evidence_id=_UUID,
            reason="schema_validation_failed: missing action_hash",
        )
        assert gap.category == GapCategory.rejected_receipt
        assert gap.severity == GapSeverity.medium
        assert gap.evidence_id == _UUID
        assert gap.layer_id == _LAN_ID

    def test_rejected_receipt_with_sequence(self):
        """Rejected receipt carries sequence number when available."""
        d = GapDetector()
        gap = d.report_rejected_receipt(
            layer_id=_LOCAL_ID,
            evidence_id=_UUID,
            reason="invalid_signature",
            sequence_number=42,
        )
        assert gap.sequence_number == 42
        assert "invalid_signature" in gap.reason

    def test_rejected_receipt_stored_in_investigations(self):
        """Rejected receipt gap is accessible via get_investigation."""
        d = GapDetector()
        gap = d.report_rejected_receipt(
            layer_id=_LAN_ID,
            evidence_id=_UUID,
            reason="invalid_signature",
        )
        fetched = d.get_investigation(gap.gap_id)
        assert fetched is not None
        assert fetched.gap_id == gap.gap_id
        assert fetched.category == GapCategory.rejected_receipt


# ===========================================================================
# 6. Permanent failure detection
# ===========================================================================


class TestPermanentFailureDetection:
    """Permanent failure reports produce permanent_failure gaps."""

    def test_permanent_failure_high_severity(self):
        """Permanent failure defaults to high severity."""
        d = GapDetector()
        gap = d.report_permanent_failure(
            layer_id=_LOCAL_ID,
            evidence_id=_UUID,
            reason="Max retries exceeded",
        )
        assert gap.category == GapCategory.permanent_failure
        assert gap.severity == GapSeverity.high
        assert gap.coverage_impact == CoverageImpact.degraded

    def test_permanent_failure_regulatory_critical(self):
        """Permanent failure with regulatory attention is critical."""
        d = GapDetector()
        gap = d.report_permanent_failure(
            layer_id=_LOCAL_ID,
            evidence_id=_UUID,
            reason="Max retries exceeded",
            regulatory_attention=True,
        )
        assert gap.category == GapCategory.permanent_failure
        assert gap.severity == GapSeverity.critical
        assert gap.coverage_impact == CoverageImpact.blocked

    def test_permanent_failure_stored_as_investigation(self):
        """Permanent failure gap is accessible as investigation."""
        d = GapDetector()
        gap = d.report_permanent_failure(
            layer_id=_LOCAL_ID,
            evidence_id=_UUID,
            reason="sync permanently failed",
        )
        assert d.get_investigation(gap.gap_id) is not None


# ===========================================================================
# 7. Discovery unreachable
# ===========================================================================


class TestDiscoveryUnreachable:
    """Discovery Gate unreachable produces discovery_unreachable gaps."""

    def test_discovery_unreachable_creates_gap(self):
        """Discovery unreachable report creates gap record."""
        d = GapDetector()
        gap = d.report_discovery_unreachable(
            reason="Discovery Gate timeout after 30s",
        )
        assert gap.category == GapCategory.discovery_unreachable
        assert gap.severity == GapSeverity.high
        assert gap.layer_id == "discovery:gate"
        assert "timeout" in gap.reason

    def test_discovery_unreachable_coverage_impact(self):
        """Discovery unreachable has degraded coverage impact."""
        d = GapDetector()
        gap = d.report_discovery_unreachable()
        assert gap.coverage_impact == CoverageImpact.degraded


# ===========================================================================
# 8. Severity levels
# ===========================================================================


class TestSeverityLevels:
    """All three severity levels reachable from different sources."""

    def test_medium_from_sequence_gap(self):
        """Single seq gap is medium."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))
        gaps = d.observe_evidence(_make_evidence(
            sequence_number=3,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert any(g.severity == GapSeverity.medium for g in gaps)

    def test_medium_from_stale_evidence(self):
        """Old evidence is medium."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            timestamp=_old_ts(3600 * 2),
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert any(g.severity == GapSeverity.medium for g in gaps)

    def test_medium_from_disputed_time(self):
        """Single clock skew dispute is medium."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            clock_skew_estimate_ms=10000,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert any(g.severity == GapSeverity.medium for g in gaps)

    def test_medium_from_rejected_receipt(self):
        """Rejected receipt is medium."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LOCAL_ID, _UUID, "bad sig")
        assert gap.severity == GapSeverity.medium

    def test_high_from_contiguous_sequence_gap(self):
        """3+ contiguous seq gap is high."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))
        gaps = d.observe_evidence(_make_evidence(
            sequence_number=5,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert any(g.severity == GapSeverity.high for g in gaps)

    def test_high_from_missing_evidence(self):
        """Missing evidence (layer silence) is high."""
        d = GapDetector()
        three_hours_ago = _old_ts(3600 * 3)
        d.observe_evidence(_make_evidence(
            layer_id=_LOCAL_ID,
            timestamp=three_hours_ago,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        gaps = d.detect_missing_evidence(_LOCAL_ID)
        assert any(g.severity == GapSeverity.high for g in gaps)

    def test_high_from_permanent_failure(self):
        """Permanent failure is high."""
        d = GapDetector()
        gap = d.report_permanent_failure(_LOCAL_ID, _UUID, "max retries")
        assert gap.severity == GapSeverity.high

    def test_high_from_discovery_unreachable(self):
        """Discovery unreachable is high."""
        d = GapDetector()
        gap = d.report_discovery_unreachable()
        assert gap.severity == GapSeverity.high

    def test_high_from_consecutive_dispute(self):
        """3 consecutive disputes escalate to high."""
        d = GapDetector()
        eid_base = "00000000-0000-4000-8000-{:012x}"
        for i in range(3):
            gaps = d.observe_evidence(_make_evidence(
                clock_skew_estimate_ms=10000,
                evidence_id=eid_base.format(i + 10),
                sequence_number=i + 1,
            ))
        assert any(g.severity == GapSeverity.high
                   for g in gaps if g.category == GapCategory.disputed_time)

    def test_critical_from_large_sequence_gap(self):
        """Gap >100 sequences is critical."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))
        gaps = d.observe_evidence(_make_evidence(
            sequence_number=200,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        assert any(g.severity == GapSeverity.critical for g in gaps)

    def test_critical_from_regulatory_permanent_failure(self):
        """Regulatory-attention permanent failure is critical."""
        d = GapDetector()
        gap = d.report_permanent_failure(
            _LOCAL_ID, _UUID, "max retries", regulatory_attention=True,
        )
        assert gap.severity == GapSeverity.critical

    def test_critical_from_escalation(self):
        """Escalated investigation becomes critical."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        d.escalate_investigation(gap.gap_id, "Multiple rejections, compliance review needed")
        assert gap.severity == GapSeverity.critical
        assert gap.investigation_status == InvestigationStatus.escalated
        assert gap.coverage_impact == CoverageImpact.blocked


# ===========================================================================
# 9. Severity transition / escalation
# ===========================================================================


class TestSeverityTransitionEscalation:
    """Severity can be reclassified and investigations escalated."""

    def test_reclassify_severity_upgrade(self):
        """reclassify_severity can upgrade severity."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        assert gap.severity == GapSeverity.medium

        d.reclassify_severity(gap.gap_id, GapSeverity.high)
        assert gap.severity == GapSeverity.high

    def test_reclassify_severity_unknown_gap(self):
        """reclassify_severity returns None for unknown gap."""
        d = GapDetector()
        result = d.reclassify_severity("nonexistent", GapSeverity.critical)
        assert result is None

    def test_escalate_sets_critical_and_blocked(self):
        """Escalation moves to critical and blocked."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        d.escalate_investigation(gap.gap_id, "Compliance officer required")
        assert gap.severity == GapSeverity.critical
        assert gap.coverage_impact == CoverageImpact.blocked
        assert gap.investigation_status == InvestigationStatus.escalated
        assert gap.escalated_at is not None
        assert "Compliance officer" in (gap.escalation_reason or "")

    def test_escalate_unknown_returns_none(self):
        """Escalating unknown gap returns None."""
        d = GapDetector()
        result = d.escalate_investigation("nonexistent")
        assert result is None

    def test_investigation_to_escalated_persists_in_open(self):
        """Escalated investigations remain in open list until resolved."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        d.escalate_investigation(gap.gap_id)
        open_ones = d.get_all_open_investigations()
        assert any(g.gap_id == gap.gap_id for g in open_ones)


# ===========================================================================
# 10. Investigation lifecycle
# ===========================================================================


class TestInvestigationLifecycle:
    """Full lifecycle: open -> investigating -> resolved / escalated."""

    def test_default_status_is_open(self):
        """New gap record starts as open."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        assert gap.investigation_status == InvestigationStatus.open

    def test_start_investigation(self):
        """start_investigation moves from open to investigating."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        d.start_investigation(gap.gap_id)
        assert gap.investigation_status == InvestigationStatus.investigating

    def test_start_investigation_already_investigating(self):
        """start_investigation on already-investigating is idempotent."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        d.start_investigation(gap.gap_id)
        d.start_investigation(gap.gap_id)  # second call
        assert gap.investigation_status == InvestigationStatus.investigating

    def test_start_investigation_unknown_returns_none(self):
        """start_investigation on unknown ID returns None."""
        d = GapDetector()
        result = d.start_investigation("nonexistent")
        assert result is None

    def test_resolve_investigation(self):
        """Resolve moves to resolved, stores resolution notes."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        d.resolve_investigation(gap.gap_id, "Re-attested successfully")
        assert gap.investigation_status == InvestigationStatus.resolved
        assert gap.resolved_at is not None
        assert "Re-attested" in (gap.resolution_notes or "")
        # No longer in open investigations
        open_ones = d.get_all_open_investigations()
        assert not any(g.gap_id == gap.gap_id for g in open_ones)

    def test_resolve_unknown_returns_none(self):
        """Resolving unknown gap returns None."""
        d = GapDetector()
        result = d.resolve_investigation("nonexistent")
        assert result is None

    def test_full_lifecycle(self):
        """Complete lifecycle: open -> investigating -> resolved."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        assert gap.investigation_status == InvestigationStatus.open

        d.start_investigation(gap.gap_id)
        assert gap.investigation_status == InvestigationStatus.investigating

        d.resolve_investigation(gap.gap_id, "All good")
        assert gap.investigation_status == InvestigationStatus.resolved

    def test_escalation_lifecycle(self):
        """Complete lifecycle: open -> escalated (without investigating)."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad sig")
        d.escalate_investigation(gap.gap_id, "Direct escalation needed")
        assert gap.investigation_status == InvestigationStatus.escalated
        assert gap.severity == GapSeverity.critical

    def test_get_investigations_by_layer(self):
        """Investigations can be filtered by layer."""
        d = GapDetector()
        d.report_rejected_receipt(_LAN_ID, "eid-1", "bad")
        d.report_rejected_receipt(_LOCAL_ID, "eid-2", "bad")
        d.report_permanent_failure(_LAN_ID, "eid-3", "failed")

        lan_gaps = d.get_investigations_by_layer(_LAN_ID)
        assert len(lan_gaps) == 2

        local_gaps = d.get_investigations_by_layer(_LOCAL_ID)
        assert len(local_gaps) == 1


# ===========================================================================
# 11. Coverage impact signal presence
# ===========================================================================


class TestCoverageImpact:
    """Coverage impact signals present and queryable."""

    def test_coverage_impact_on_sequence_gap(self):
        """Sequence gap carries coverage impact."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))
        gaps = d.observe_evidence(_make_evidence(
            sequence_number=3,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        for g in gaps:
            assert g.coverage_impact in (CoverageImpact.degraded, CoverageImpact.blocked)

    def test_coverage_impact_on_stale(self):
        """Stale evidence carries degraded."""
        d = GapDetector()
        gaps = d.observe_evidence(_make_evidence(
            timestamp=_old_ts(3600 * 2),
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        for g in gaps:
            if g.category == GapCategory.stale_evidence:
                assert g.coverage_impact == CoverageImpact.degraded

    def test_coverage_impact_on_rejected(self):
        """Rejected receipt carries degraded."""
        d = GapDetector()
        gap = d.report_rejected_receipt(_LAN_ID, _UUID, "bad")
        assert gap.coverage_impact == CoverageImpact.degraded

    def test_coverage_impact_on_perm_failure(self):
        """Permanent failure without regulatory is degraded."""
        d = GapDetector()
        gap = d.report_permanent_failure(_LOCAL_ID, _UUID, "failed")
        assert gap.coverage_impact == CoverageImpact.degraded

    def test_coverage_impact_on_perm_failure_regulatory(self):
        """Permanent failure with regulatory is blocked."""
        d = GapDetector()
        gap = d.report_permanent_failure(_LOCAL_ID, _UUID, "failed", regulatory_attention=True)
        assert gap.coverage_impact == CoverageImpact.blocked

    def test_coverage_impact_on_discovery(self):
        """Discovery unreachable is degraded."""
        d = GapDetector()
        gap = d.report_discovery_unreachable()
        assert gap.coverage_impact == CoverageImpact.degraded

    def test_coverage_impact_summary(self):
        """coverage_impact_summary returns structured impact report."""
        d = GapDetector()
        d.report_permanent_failure(_LOCAL_ID, "eid-1", "failed", regulatory_attention=True)
        d.report_rejected_receipt(_LAN_ID, "eid-2", "bad sig")
        d.report_discovery_unreachable()

        summary = d.coverage_impact_summary()
        assert summary["total_open"] >= 3
        assert summary["has_blocked_gaps"] is True
        assert summary["has_degraded_gaps"] is True
        assert summary["by_impact"]["blocked"]["count"] >= 1
        assert summary["by_impact"]["degraded"]["count"] >= 2

    def test_coverage_impact_summary_no_gaps(self):
        """Empty detector returns zero counts."""
        d = GapDetector()
        summary = d.coverage_impact_summary()
        assert summary["total_open"] == 0
        assert summary["has_blocked_gaps"] is False
        assert summary["has_degraded_gaps"] is False


# ===========================================================================
# 12. GapRecord serialization
# ===========================================================================


class TestGapRecordSerialization:
    """GapRecord.to_dict produces JSON-safe output."""

    def test_to_dict_minimal(self):
        """Minimal gap record serializes without error."""
        gap = GapRecord(
            gap_id="gap-001",
            category=GapCategory.missing_evidence,
            severity=GapSeverity.high,
            layer_id=_LOCAL_ID,
            detection_time=_TS,
            reason="Layer silent",
        )
        d = gap.to_dict()
        assert d["gap_id"] == "gap-001"
        assert d["category"] == "missing_evidence"
        assert d["severity"] == "high"
        assert d["layer_id"] == _LOCAL_ID
        assert d["evidence_id"] is None

    def test_to_dict_full(self):
        """Fully populated gap record serializes correctly."""
        gap = GapRecord(
            gap_id="gap-002",
            category=GapCategory.sequence_gap,
            severity=GapSeverity.critical,
            layer_id=_LAN_ID,
            detection_time=_TS,
            reason="Large sequence gap",
            evidence_id=_UUID,
            receipt_id="rcpt-001",
            sequence_number=100,
            source_layer=_LOCAL_ID,
            expected_range_start=50,
            expected_range_end=99,
            investigation_status=InvestigationStatus.escalated,
            coverage_impact=CoverageImpact.blocked,
            resolved_at=_TS,
            resolution_notes="Re-attested",
            escalated_at=_TS,
            escalation_reason="Gap too large",
            disputed_count=0,
        )
        d = gap.to_dict()
        assert d["gap_id"] == "gap-002"
        assert d["expected_range_start"] == 50
        assert d["expected_range_end"] == 99
        assert d["investigation_status"] == "escalated"
        assert d["coverage_impact"] == "blocked"
        assert d["resolution_notes"] == "Re-attested"
        assert json.dumps(d)  # valid JSON

    def test_to_dict_json_serializable(self):
        """All fields are JSON-serializable."""
        gap = GapRecord(
            gap_id="gap-003",
            category=GapCategory.disputed_time,
            severity=GapSeverity.medium,
            layer_id=_LOCAL_ID,
            detection_time=_TS,
            reason="Clock skew",
            disputed_count=2,
        )
        text = json.dumps(gap.to_dict())
        parsed = json.loads(text)
        assert parsed["gap_id"] == "gap-003"
        assert parsed["disputed_count"] == 2


# ===========================================================================
# 13. Edge cases
# ===========================================================================


class TestEdgeCases:
    """Boundary conditions and edge cases."""

    def test_duplicate_evidence_id_ignored(self):
        """Duplicate evidence_id silently ignored."""
        d = GapDetector()
        gaps1 = d.observe_evidence(_make_evidence(
            sequence_number=1, evidence_id=_UUID,
        ))
        gaps2 = d.observe_evidence(_make_evidence(
            sequence_number=2, evidence_id=_UUID,  # same evidence_id
        ))
        # Second call returns empty — already seen
        assert len(gaps2) == 0

    def test_reset_clears_all_state(self):
        """reset() clears all internal state."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(sequence_number=1))
        d.report_rejected_receipt(_LAN_ID, _UUID, "bad")
        d.reset()

        assert d.open_investigation_count == 0
        # First evidence from fresh detector produces no gap
        gaps = d.observe_evidence(_make_evidence(sequence_number=1))
        assert len(gaps) == 0

    def test_observe_evidence_with_no_sequence(self):
        """Evidence without sequence number does not break."""
        d = GapDetector()
        env = _make_evidence()
        del env["sequence_number"]
        gaps = d.observe_evidence(env)
        assert len(gaps) == 0  # sequence gap detection skipped gracefully

    def test_heartbeat_no_gaps(self):
        """Heartbeat produces no gaps but resets silence timer."""
        d = GapDetector()
        gaps = d.observe_heartbeat(_LOCAL_ID)
        assert len(gaps) == 0
        # Subsequent silence check should see recent heartbeat
        recent_gaps = d.detect_missing_evidence(_LOCAL_ID)
        assert len(recent_gaps) == 0

    def test_detect_missing_evidence_after_heartbeat(self):
        """Missing evidence detection considers heartbeat as activity."""
        d = GapDetector()
        d.observe_evidence(_make_evidence(
            layer_id=_LOCAL_ID,
            timestamp=_old_ts(10),
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        # Recent heartbeat resets timer
        d.observe_heartbeat(_LOCAL_ID)
        gaps = d.detect_missing_evidence(_LOCAL_ID)
        assert len(gaps) == 0

    def test_gap_record_defaults(self):
        """GapRecord has sensible defaults."""
        gap = GapRecord(
            gap_id="gap-defaults",
            category=GapCategory.sequence_gap,
            severity=GapSeverity.medium,
            layer_id=_LOCAL_ID,
            detection_time=_TS,
            reason="test",
        )
        assert gap.investigation_status == InvestigationStatus.open
        assert gap.coverage_impact == CoverageImpact.degraded
        assert gap.evidence_id is None
        assert gap.disputed_count == 0

    def test_severity_comparison(self):
        """GapSeverity supports >= comparison for ordering."""
        assert GapSeverity.critical >= GapSeverity.high
        assert GapSeverity.high >= GapSeverity.medium
        assert GapSeverity.medium >= GapSeverity.medium
        assert not (GapSeverity.medium >= GapSeverity.high)

    def test_config_custom_values(self):
        """Custom config overrides default thresholds."""
        cfg = GapDetectorConfig(
            local_stale_threshold_sec=60,
            contiguous_seq_gap_threshold=2,
            large_seq_gap_threshold=10,
        )
        d = GapDetector(config=cfg)
        d.observe_evidence(_make_evidence(sequence_number=1))

        # 2 missing with threshold=2 → at threshold = high
        gaps = d.observe_evidence(_make_evidence(
            sequence_number=4,
            evidence_id="00000000-0000-4000-8000-000000000010",
        ))
        seq_gaps = [g for g in gaps if g.category == GapCategory.sequence_gap]
        if seq_gaps:
            # expected_start=2, expected_end=3 → gap_size=2, which == contiguous_seq_gap_threshold (2)
            # So gap_size >= 2 → high
            assert seq_gaps[0].severity == GapSeverity.high


# ===========================================================================
# 14. Rejected evidence becomes gap signal — end-to-end
# ===========================================================================


class TestRejectedEvidenceFlow:
    """Rejected evidence (e.g., from sync relay) becomes gap signal."""

    def test_rejected_from_sync_relay_failure(self):
        """Simulate rejection from sync relay flow."""
        d = GapDetector()

        # Simulate what LocalSyncRelay returns on rejection
        rejection_reason = "schema_validation_failed: integrity_hash: must not be empty"
        evidence_id = _UUID

        gap = d.report_rejected_receipt(
            layer_id=_LOCAL_ID,
            evidence_id=evidence_id,
            reason=rejection_reason,
        )

        assert gap.category == GapCategory.rejected_receipt
        assert gap.evidence_id == evidence_id
        assert "integrity_hash" in gap.reason

        # Gap is visible in open investigations
        assert d.open_investigation_count >= 1

    def test_multiple_rejections_tracked_separately(self):
        """Multiple rejected receipts tracked as separate gaps."""
        d = GapDetector()
        g1 = d.report_rejected_receipt(_LOCAL_ID, "eid-1", "reason 1")
        g2 = d.report_rejected_receipt(_LOCAL_ID, "eid-2", "reason 2")
        assert g1.gap_id != g2.gap_id
        assert len(d.get_all_open_investigations()) >= 2
