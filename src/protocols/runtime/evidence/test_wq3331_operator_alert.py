"""
WQ-UNI-3331 — Permanent failure operator alert tests.

Tests:
  - Retry exhaustion creates alert
  - Permanent failure creates coverage impact signal
  - Affected batch/evidence metadata preserved
  - Permanent failure not hidden as normal backlog
  - Alert is JSON serializable
  - Repeated alert behavior is deterministic
  - Regulatory permanent failure marked higher impact
  - Integration with LocalSyncRelay retry state
  - Existing 3320/3321/3323/3324/3325/3326/3327 tests continue passing
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.protocols.runtime.evidence.operator_alert import (
    AlertSeverity,
    AlertStatus,
    CoverageImpact,
    PermanentFailureAlert,
    PermanentFailureMonitor,
)
from src.protocols.runtime.evidence.local_sync_relay import (
    LocalSyncRelay,
    MAX_RETRIES,
    SyncTarget,
)
from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_TS = "2026-05-10T12:00:00.123456789Z"
_EVIDENCE_ID = "00000000-0000-4000-8000-000000000001"
_LAYER_ID = "local:device-abc"
_BATCH_ID = "batch-00000000-0000-4000-8000-0000000000aa"
_RECEIPT_ID = "00000000-0000-4000-8000-0000000000bb"


# ===========================================================================
# 1. Retry exhaustion creates alert
# ===========================================================================


class TestRetryExhaustionCreatesAlert:
    """When retry count exceeds MAX_RETRIES, alert is created."""

    def test_retry_exhaustion_report_failure(self):
        """report_failure with retry_count > MAX_RETRIES stores alert."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="Sync failed after max retries",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert is not None
        assert alert.alert_id.startswith("alert-")
        assert alert.evidence_id == _EVIDENCE_ID
        assert alert.layer_id == _LAYER_ID
        assert alert.retry_count == MAX_RETRIES + 1
        assert alert.status == AlertStatus.open
        assert monitor.alert_count == 1

    def test_retry_exhaustion_convenience_method(self):
        """report_retry_exhaustion creates alert with default reason."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_retry_exhaustion(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            retry_count=MAX_RETRIES + 1,
        )
        assert alert is not None
        assert "Retry exhaustion" in alert.failure_reason
        assert monitor.alert_count == 1

    def test_alert_open_by_default(self):
        """New alert has status=open."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.status == AlertStatus.open

    def test_open_alert_count_increments(self):
        """open_alert_count reflects new alerts."""
        monitor = PermanentFailureMonitor()
        assert monitor.open_alert_count == 0
        monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert monitor.open_alert_count == 1

    def test_alert_id_unique_per_invocation(self):
        """Each alert gets a unique alert_id."""
        monitor = PermanentFailureMonitor()
        a1 = monitor.report_failure(
            evidence_id="evidence-1",
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        a2 = monitor.report_failure(
            evidence_id="evidence-2",
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert a1.alert_id != a2.alert_id

    def test_check_retry_state_exceeded(self):
        """check_retry_state detects retry > MAX_RETRIES and creates alert."""
        monitor = PermanentFailureMonitor()
        alert = monitor.check_retry_state(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            retry_count=MAX_RETRIES + 1,
        )
        assert alert is not None
        assert monitor.alert_count == 1

    def test_check_retry_state_not_exceeded(self):
        """check_retry_state with retry <= MAX_RETRIES returns None."""
        monitor = PermanentFailureMonitor()
        alert = monitor.check_retry_state(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            retry_count=MAX_RETRIES,
        )
        assert alert is None
        assert monitor.alert_count == 0

    def test_check_retry_state_zero_retries(self):
        """check_retry_state with zero retries returns None."""
        monitor = PermanentFailureMonitor()
        alert = monitor.check_retry_state(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            retry_count=0,
        )
        assert alert is None
        assert monitor.alert_count == 0


# ===========================================================================
# 2. Permanent failure creates coverage impact signal
# ===========================================================================


class TestCoverageImpactSignal:
    """Permanent failure generates coverage impact signal."""

    def test_coverage_impact_default(self):
        """Default coverage impact is degraded."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.coverage_impact in (
            CoverageImpact.degraded, CoverageImpact.blocked,
        )

    def test_coverage_impact_summary_has_open_alerts(self):
        """coverage_impact_summary reflects open alerts."""
        monitor = PermanentFailureMonitor()
        monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        summary = monitor.coverage_impact_summary()
        assert summary["total_open_alerts"] >= 1
        assert summary["has_degraded_alerts"] or summary["has_blocked_alerts"]

    def test_coverage_impact_summary_empty_no_alerts(self):
        """coverage_impact_summary with no alerts shows zero."""
        monitor = PermanentFailureMonitor()
        summary = monitor.coverage_impact_summary()
        assert summary["total_open_alerts"] == 0
        assert not summary["has_degraded_alerts"]
        assert not summary["has_blocked_alerts"]

    def test_resolved_alert_excluded_from_coverage(self):
        """Resolved alert excluded from coverage_impact_summary."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        monitor.resolve_alert(alert.alert_id, notes="Fixed")
        summary = monitor.coverage_impact_summary()
        assert summary["total_open_alerts"] == 0

    def test_acknowledged_alert_still_in_coverage(self):
        """Acknowledged but unresolved alert still affects coverage."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        monitor.acknowledge_alert(alert.alert_id)
        summary = monitor.coverage_impact_summary()
        assert summary["total_open_alerts"] == 1

    def test_coverage_impact_summary_structure(self):
        """coverage_impact_summary matches expected structure."""
        monitor = PermanentFailureMonitor()
        summary = monitor.coverage_impact_summary()
        assert "total_open_alerts" in summary
        assert "by_impact" in summary
        assert "has_blocked_alerts" in summary
        assert "has_degraded_alerts" in summary
        for key in ("blocked", "degraded", "none"):
            assert key in summary["by_impact"]
            assert "count" in summary["by_impact"][key]
            assert "alerts" in summary["by_impact"][key]


# ===========================================================================
# 3. Affected batch/evidence metadata preserved
# ===========================================================================


class TestMetadataPreservation:
    """Alert carries full metadata about the failed evidence."""

    def test_evidence_id_preserved(self):
        """Alert stores evidence_id."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.evidence_id == _EVIDENCE_ID

    def test_layer_id_preserved(self):
        """Alert stores layer_id."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id="lan:site-xyz",
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.layer_id == "lan:site-xyz"

    def test_batch_id_preserved(self):
        """Alert stores batch_id when provided."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            batch_id=_BATCH_ID,
        )
        assert alert.batch_id == _BATCH_ID

    def test_batch_id_optional(self):
        """Alert batch_id is None when not provided."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.batch_id is None

    def test_receipt_id_preserved(self):
        """Alert stores receipt_id when provided."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            receipt_id=_RECEIPT_ID,
        )
        assert alert.receipt_id == _RECEIPT_ID

    def test_sequence_number_preserved(self):
        """Alert stores sequence_number when provided."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            sequence_number=42,
        )
        assert alert.sequence_number == 42

    def test_tenant_and_org_preserved(self):
        """Alert stores tenant_id and org_id when provided."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            tenant_id="tenant-1",
            org_id="org-42",
        )
        assert alert.tenant_id == "tenant-1"
        assert alert.org_id == "org-42"

    def test_retry_count_preserved(self):
        """Alert stores retry_count."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=7,
        )
        assert alert.retry_count == 7

    def test_timestamp_set_on_creation(self):
        """Alert has non-empty last_failure_timestamp."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.last_failure_timestamp != ""
        assert "T" in alert.last_failure_timestamp

    def test_failure_reason_preserved(self):
        """Alert stores failure reason."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="Schema validation failed: missing integrity_hash",
            retry_count=MAX_RETRIES + 1,
        )
        assert "Schema validation failed" in alert.failure_reason

    def test_get_alerts_by_layer(self):
        """get_alerts_by_layer returns alerts for specific layer."""
        monitor = PermanentFailureMonitor()
        monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        monitor.report_failure(
            evidence_id="evidence-2",
            layer_id="lan:site-xyz",
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        local_alerts = monitor.get_alerts_by_layer(_LAYER_ID)
        assert len(local_alerts) == 1
        assert local_alerts[0].evidence_id == _EVIDENCE_ID
        assert len(monitor.get_alerts_by_layer("lan:site-xyz")) == 1
        assert len(monitor.get_alerts_by_layer("enterprise:main")) == 0

    def test_get_alert_by_evidence_id(self):
        """get_alert_by_evidence_id returns matching alert."""
        monitor = PermanentFailureMonitor()
        created = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        found = monitor.get_alert_by_evidence_id(_EVIDENCE_ID)
        assert found is not None
        assert found.alert_id == created.alert_id

    def test_get_alert_by_unknown_evidence_id(self):
        """get_alert_by_evidence_id returns None for unknown ID."""
        monitor = PermanentFailureMonitor()
        assert monitor.get_alert_by_evidence_id("nonexistent") is None

    def test_get_alert_returns_alert(self):
        """get_alert returns alert by alert_id."""
        monitor = PermanentFailureMonitor()
        created = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        found = monitor.get_alert(created.alert_id)
        assert found is not None
        assert found.evidence_id == _EVIDENCE_ID

    def test_get_alert_unknown(self):
        """get_alert returns None for unknown alert_id."""
        monitor = PermanentFailureMonitor()
        assert monitor.get_alert("nonexistent") is None


# ===========================================================================
# 4. Permanent failure not hidden as normal backlog
# ===========================================================================


class TestNotHiddenAsBacklog:
    """Permanent failure alerts are distinct from normal backlog/retry."""

    def test_alert_separate_from_retry_state(self):
        """Alert store is separate from LocalSyncRelay retry state."""
        monitor = PermanentFailureMonitor()
        relay = LocalSyncRelay(lan_available=True)

        # Simulate retry exhaustion in relay
        relay.sync_batch([
            SharedEvidenceEnvelope(
                evidence_id=_EVIDENCE_ID,
                receipt_id=_RECEIPT_ID,
                layer_id=_LAYER_ID,
                sequence_number=1,
                timestamp=_TS,
                action_hash="ab" * 32,
                integrity_hash="cd" * 32,
                layer_payload={"provisional": True},
            )
        ])
        for _ in range(MAX_RETRIES + 1):
            relay.record_retry(_EVIDENCE_ID)

        # Relay sees permanent failure
        assert relay.get_retry_record(_EVIDENCE_ID).permanent_failure
        # Monitor has no alert until explicitly reported
        assert monitor.alert_count == 0

        # Report to monitor
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="Retry exhaustion",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert is not None
        assert monitor.alert_count == 1

    def test_alert_distinct_from_gap_investigation(self):
        """Alert is not a GapDetector investigation record."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        # Alert has operator-oriented fields, not gap-investigation fields
        assert hasattr(alert, "alert_id")
        assert hasattr(alert, "severity")
        assert hasattr(alert, "recommended_action")
        # GapRecord fields that should not be on alert
        assert not hasattr(alert, "gap_id")
        assert not hasattr(alert, "investigation_status")

    def test_has_pending_retries_independent(self):
        """LocalSyncRelay has_pending_retries is independent of alerts."""
        monitor = PermanentFailureMonitor()
        relay = LocalSyncRelay(lan_available=True)

        # Permanent failure alert does not affect relay retry state
        monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert not relay.has_pending_retries()

    def test_open_alerts_exclude_resolved(self):
        """Resolved alerts excluded from open_alerts and backlog."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert len(monitor.get_open_alerts()) == 1
        monitor.resolve_alert(alert.alert_id, "Fixed")
        assert len(monitor.get_open_alerts()) == 0

    def test_alert_has_recommended_action(self):
        """Alert includes operator-facing recommended action."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.recommended_action != ""
        assert "Investigate" in alert.recommended_action

    def test_all_alerts_includes_resolved(self):
        """get_all_alerts returns all alerts including resolved."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        monitor.resolve_alert(alert.alert_id, "Fixed")
        assert len(monitor.get_all_alerts()) == 1


# ===========================================================================
# 5. Alert is JSON serializable
# ===========================================================================


class TestJSONSerializable:
    """PermanentFailureAlert is JSON serializable via to_json/to_dict."""

    def test_to_dict_returns_dict(self):
        """to_dict returns a plain dict."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        d = alert.to_dict()
        assert isinstance(d, dict)
        assert d["evidence_id"] == _EVIDENCE_ID
        assert d["alert_id"] == alert.alert_id

    def test_to_json_valid_json(self):
        """to_json returns valid JSON string."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        json_str = alert.to_json()
        parsed = json.loads(json_str)
        assert parsed["evidence_id"] == _EVIDENCE_ID
        assert parsed["alert_id"] == alert.alert_id

    def test_json_contains_all_fields(self):
        """JSON output contains all required fields."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            batch_id=_BATCH_ID,
            receipt_id=_RECEIPT_ID,
            sequence_number=42,
            tenant_id="tenant-1",
            org_id="org-42",
            regulatory_attention=True,
        )
        d = alert.to_dict()
        for field in (
            "alert_id", "evidence_id", "layer_id", "failure_reason",
            "retry_count", "last_failure_timestamp", "coverage_impact",
            "severity", "status", "batch_id", "receipt_id",
            "sequence_number", "tenant_id", "org_id",
            "regulatory_attention", "recommended_action",
        ):
            assert field in d, f"Missing field: {field}"

    def test_json_with_all_optional_fields(self):
        """JSON round-trips with all optional fields set."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            batch_id=_BATCH_ID,
            receipt_id=_RECEIPT_ID,
            sequence_number=42,
            tenant_id="tenant-1",
            org_id="org-42",
            regulatory_attention=True,
        )
        alert2 = PermanentFailureAlert(**json.loads(alert.to_json()))
        assert alert2.evidence_id == alert.evidence_id
        assert alert2.retry_count == alert.retry_count
        assert alert2.batch_id == alert.batch_id
        assert alert2.regulatory_attention == alert.regulatory_attention

    def test_json_with_minimal_fields(self):
        """JSON round-trips with only required fields."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        alert2 = PermanentFailureAlert(**json.loads(alert.to_json()))
        assert alert2.evidence_id == alert.evidence_id
        assert alert2.batch_id is None

    def test_monitor_to_dict(self):
        """Monitor.to_dict returns serializable state."""
        monitor = PermanentFailureMonitor()
        monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        d = monitor.to_dict()
        assert "alerts" in d
        assert "summary" in d
        assert d["summary"]["total"] == 1
        # Verify serializable
        json.dumps(d)

    def test_enum_values_serialize_as_strings(self):
        """Enum values serialize as strings in JSON."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        d = alert.to_dict()
        assert isinstance(d["coverage_impact"], str)
        assert isinstance(d["severity"], str)
        assert isinstance(d["status"], str)


# ===========================================================================
# 6. Repeated alert behavior is deterministic
# ===========================================================================


class TestDeterministicBehavior:
    """Repeated permanent failure reports are deterministic."""

    def test_duplicate_evidence_id_returns_same_alert(self):
        """Same evidence_id returns existing alert, no duplicate."""
        monitor = PermanentFailureMonitor()
        a1 = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        a2 = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert a1.alert_id == a2.alert_id
        assert monitor.alert_count == 1

    def test_duplicate_does_not_overwrite(self):
        """Duplicate report preserves original alert metadata."""
        monitor = PermanentFailureMonitor()
        a1 = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="original failure",
            retry_count=6,
        )
        a2 = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="different reason",
            retry_count=99,
        )
        # Original preserved
        assert a2.failure_reason == "original failure"
        assert a2.retry_count == 6

    def test_different_evidence_ids_create_separate_alerts(self):
        """Different evidence_ids create separate alerts."""
        monitor = PermanentFailureMonitor()
        a1 = monitor.report_failure(
            evidence_id="evidence-1",
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        a2 = monitor.report_failure(
            evidence_id="evidence-2",
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert a1.alert_id != a2.alert_id
        assert monitor.alert_count == 2

    def test_reset_clears_state(self):
        """reset returns monitor to empty state."""
        monitor = PermanentFailureMonitor()
        monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert monitor.alert_count == 1
        monitor.reset()
        assert monitor.alert_count == 0
        assert monitor.open_alert_count == 0

    def test_reset_allows_new_alerts(self):
        """After reset, same evidence_id creates new alert."""
        monitor = PermanentFailureMonitor()
        a1 = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        monitor.reset()
        a2 = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert a1.alert_id != a2.alert_id
        assert monitor.alert_count == 1

    def test_acknowledge_alert_idempotent(self):
        """Multiple acknowledge calls on same alert OK."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        monitor.acknowledge_alert(alert.alert_id)
        monitor.acknowledge_alert(alert.alert_id)  # second call
        assert monitor.get_alert(alert.alert_id).status == AlertStatus.acknowledged

    def test_resolve_unknown_alert_returns_none(self):
        """resolve_alert with unknown alert_id returns None."""
        monitor = PermanentFailureMonitor()
        assert monitor.resolve_alert("nonexistent") is None

    def test_acknowledge_unknown_alert_returns_none(self):
        """acknowledge_alert with unknown alert_id returns None."""
        monitor = PermanentFailureMonitor()
        assert monitor.acknowledge_alert("nonexistent") is None


# ===========================================================================
# 7. Regulatory permanent failure marked higher impact
# ===========================================================================


class TestRegulatoryHigherImpact:
    """Regulatory-attention failures get higher severity and impact."""

    def test_regulatory_failure_high_severity(self):
        """Regulatory-attention failure gets high severity."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=3,
            regulatory_attention=True,
        )
        assert alert.severity == AlertSeverity.high

    def test_non_regulatory_failure_medium_severity(self):
        """Non-regulatory failure with low retries gets medium severity."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=3,
            regulatory_attention=False,
        )
        assert alert.severity == AlertSeverity.medium

    def test_regulatory_with_high_retries_critical(self):
        """Regulatory + 5+ retries gives critical severity."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=6,
            regulatory_attention=True,
        )
        assert alert.severity == AlertSeverity.critical

    def test_high_retries_without_regulatory_high_severity(self):
        """5+ retries without regulatory gives high severity."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=6,
            regulatory_attention=False,
        )
        assert alert.severity == AlertSeverity.high

    def test_regulatory_failure_blocked_coverage(self):
        """Regulatory-attention failure gets blocked coverage impact."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES,
            regulatory_attention=True,
        )
        assert alert.coverage_impact == CoverageImpact.blocked

    def test_non_regulatory_failure_degraded_coverage(self):
        """Non-regulatory failure with medium severity gets degraded."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES,
            regulatory_attention=False,
        )
        assert alert.coverage_impact == CoverageImpact.degraded

    def test_regulatory_flag_in_summary(self):
        """Regulatory attention flag appears in coverage impact summary."""
        monitor = PermanentFailureMonitor()
        monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            regulatory_attention=True,
        )
        summary = monitor.coverage_impact_summary()
        # Should be in blocked alerts due to regulatory attention
        blocked = summary["by_impact"]["blocked"]["alerts"]
        assert any(a["regulatory_attention"] for a in blocked)
        assert summary["has_blocked_alerts"]

    def test_regulatory_flag_preserved_in_alert(self):
        """regulatory_attention flag stored on alert."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
            regulatory_attention=True,
        )
        assert alert.regulatory_attention is True

    def test_non_regulatory_flag_false(self):
        """regulatory_attention is False by default."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.regulatory_attention is False


# ===========================================================================
# 8. Alert lifecycle
# ===========================================================================


class TestAlertLifecycle:
    """Alert goes through open -> acknowledged -> resolved lifecycle."""

    def test_acknowledge_changes_status(self):
        """Acknowledge sets status to acknowledged."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        monitor.acknowledge_alert(alert.alert_id)
        updated = monitor.get_alert(alert.alert_id)
        assert updated is not None
        assert updated.status == AlertStatus.acknowledged
        assert updated.acknowledged_at is not None

    def test_resolve_changes_status(self):
        """Resolve sets status to resolved with timestamp."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        notes = "Re-synced evidence with corrected schema"
        monitor.resolve_alert(alert.alert_id, notes=notes)
        updated = monitor.get_alert(alert.alert_id)
        assert updated is not None
        assert updated.status == AlertStatus.resolved
        assert updated.resolved_at is not None
        assert updated.resolution_notes == notes


# ===========================================================================
# 9. Integration with LocalSyncRelay retry state
# ===========================================================================


class TestLocalSyncRelayIntegration:
    """Integration with LocalSyncRelay retry exhaustion detection."""

    def test_retry_exhaustion_via_relay_creates_alert(self):
        """Simulate relay retry exhaustion + monitor alert creation."""
        monitor = PermanentFailureMonitor()
        relay = LocalSyncRelay(lan_available=True)

        evidence_id = "evidence-retry-exhaust"
        relay.sync_batch([
            SharedEvidenceEnvelope(
                evidence_id=evidence_id,
                receipt_id=_RECEIPT_ID,
                layer_id=_LAYER_ID,
                sequence_number=1,
                timestamp=_TS,
                action_hash="ab" * 32,
                integrity_hash="cd" * 32,
                layer_payload={"provisional": True},
            )
        ])

        # Exhaust retries
        for _ in range(MAX_RETRIES + 1):
            relay.record_retry(evidence_id)

        assert relay.get_retry_record(evidence_id).permanent_failure

        # Create alert via check_retry_state
        alert = monitor.check_retry_state(
            evidence_id=evidence_id,
            layer_id=_LAYER_ID,
            retry_count=MAX_RETRIES + 1,
            batch_id=_BATCH_ID,
        )
        assert alert is not None
        assert alert.evidence_id == evidence_id
        assert alert.retry_count == MAX_RETRIES + 1
        assert monitor.alert_count == 1

    def test_relay_not_permanent_failure_no_alert(self):
        """Relay retries within limit do not trigger alert."""
        monitor = PermanentFailureMonitor()
        relay = LocalSyncRelay(lan_available=True)

        evidence_id = "evidence-ok"
        relay.sync_batch([
            SharedEvidenceEnvelope(
                evidence_id=evidence_id,
                receipt_id=_RECEIPT_ID,
                layer_id=_LAYER_ID,
                sequence_number=1,
                timestamp=_TS,
                action_hash="ab" * 32,
                integrity_hash="cd" * 32,
                layer_payload={"provisional": True},
            )
        ])

        # Retry within limit
        for _ in range(MAX_RETRIES):
            relay.record_retry(evidence_id)

        assert not relay.get_retry_record(evidence_id).permanent_failure

        alert = monitor.check_retry_state(
            evidence_id=evidence_id,
            layer_id=_LAYER_ID,
            retry_count=MAX_RETRIES,
        )
        assert alert is None
        assert monitor.alert_count == 0


# ===========================================================================
# 10. Edge cases
# ===========================================================================


class TestEdgeCases:
    """Boundary conditions and edge cases."""

    def test_empty_monitor(self):
        """Fresh monitor has zero alerts and empty summary."""
        monitor = PermanentFailureMonitor()
        assert monitor.alert_count == 0
        assert monitor.open_alert_count == 0
        assert monitor.get_open_alerts() == []
        assert monitor.get_all_alerts() == []
        summary = monitor.coverage_impact_summary()
        assert summary["total_open_alerts"] == 0

    def test_single_evidence_single_alert(self):
        """Single evidence creates single alert."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert monitor.alert_count == 1
        assert len(monitor.get_all_alerts()) == 1
        assert alert.alert_id.startswith("alert-")

    def test_alert_id_format(self):
        """Alert ID starts with 'alert-' prefix."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert alert.alert_id.startswith("alert-")
        assert len(alert.alert_id) > 6  # prefix + hex

    def test_severity_comparison(self):
        """AlertSeverity supports >= comparison."""
        assert AlertSeverity.critical >= AlertSeverity.high
        assert AlertSeverity.high >= AlertSeverity.medium
        assert AlertSeverity.medium >= AlertSeverity.low
        assert not (AlertSeverity.low >= AlertSeverity.medium)

    def test_recommended_action_default(self):
        """Default recommended action is meaningful."""
        monitor = PermanentFailureMonitor()
        alert = monitor.report_failure(
            evidence_id=_EVIDENCE_ID,
            layer_id=_LAYER_ID,
            reason="failure",
            retry_count=MAX_RETRIES + 1,
        )
        assert len(alert.recommended_action) > 20
