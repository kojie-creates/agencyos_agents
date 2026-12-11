"""
Tests for WQ-391 — Outcome vs Impact Monitoring Layer.

Validates that HarmOutcomeMonitor:
  - Detects harmful outcomes despite governance-compliant decisions.
  - Monitors impact beyond the compliance boundary.
  - Is idempotent on duplicate harm signals.
  - Fires notification callbacks on discrepancy emission.
  - Correctly classifies compliant-harm vs ambiguous-harm discrepancies.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.enforcement.outcome_store import OutcomeStore
from src.protocols.runtime.enforcement.verification_schema import (
    ExecutionOutcomeRecord,
    VerificationStatus,
)
from src.protocols.runtime.outcome_monitor import (
    DiscrepancyRecord,
    HarmOutcomeMonitor,
    HarmSeverity,
    HarmSignal,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_signal(
    decision_id: str,
    severity: HarmSeverity = HarmSeverity.high,
    source: str = "test-adapter",
) -> HarmSignal:
    return HarmSignal(
        signal_id=str(uuid.uuid4()),
        decision_id=decision_id,
        harm_description="Adverse real-world outcome detected",
        severity=severity,
        detected_at=_utc_now(),
        source=source,
    )


def _make_confirmed_outcome(decision_id: str) -> ExecutionOutcomeRecord:
    """Return an ExecutionOutcomeRecord with confirmed verification status."""
    return ExecutionOutcomeRecord(
        outcome_id=str(uuid.uuid4()),
        decision_id=decision_id,
        expected_action="allow",
        actual_outcome="allowed",
        verification_status=VerificationStatus.confirmed,
        received_at=_utc_now(),
        source="test-enforcement",
        consequence_owner="engineering",
        accountable_role="architect",
        ownership_basis="test harness binding",
    )


def _make_mismatch_outcome(decision_id: str) -> ExecutionOutcomeRecord:
    """Return an ExecutionOutcomeRecord with mismatch verification status."""
    return ExecutionOutcomeRecord(
        outcome_id=str(uuid.uuid4()),
        decision_id=decision_id,
        expected_action="allow",
        actual_outcome="denied",
        verification_status=VerificationStatus.mismatch,
        received_at=_utc_now(),
        source="test-enforcement",
        consequence_owner="engineering",
        accountable_role="architect",
        ownership_basis="test harness binding",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestHarmSignalSchema:
    """Validate HarmSignal and DiscrepancyRecord schema."""

    def test_harm_signal_to_dict_contains_all_fields(self):
        signal = _make_signal("gdec_1")
        d = signal.to_dict()
        assert d["signal_id"] == signal.signal_id
        assert d["decision_id"] == "gdec_1"
        assert d["severity"] == "high"
        assert "harm_description" in d
        assert "detected_at" in d
        assert "source" in d

    def test_harm_severity_values(self):
        assert HarmSeverity.low.value == "low"
        assert HarmSeverity.moderate.value == "moderate"
        assert HarmSeverity.high.value == "high"
        assert HarmSeverity.critical.value == "critical"

    def test_discrepancy_record_to_dict_is_json_safe(self):
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_99"))
        monitor = HarmOutcomeMonitor(outcome_store=store)
        signal = _make_signal("gdec_99")
        record = monitor.ingest_harm_signal(signal)
        assert record is not None
        d = record.to_dict()
        assert d["decision_id"] == "gdec_99"
        assert d["decision_was_compliant"] is True
        assert isinstance(d["harm_signal"], dict)
        assert d["harm_signal"]["decision_id"] == "gdec_99"


class TestHarmOutcomeMonitor:
    """Core behaviour tests for HarmOutcomeMonitor."""

    def test_compliant_decision_harm_flagged(self):
        """
        WQ-391 success criterion 1: system detects harmful outcomes despite
        compliance. A confirmed-compliant decision + harm signal must produce
        a DiscrepancyRecord with decision_was_compliant=True.
        """
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_10"))

        monitor = HarmOutcomeMonitor(outcome_store=store)
        signal = _make_signal("gdec_10")
        record = monitor.ingest_harm_signal(signal)

        assert record is not None
        assert isinstance(record, DiscrepancyRecord)
        assert record.decision_id == "gdec_10"
        assert record.decision_was_compliant is True
        assert record.harm_signal.signal_id == signal.signal_id

    def test_unconfirmed_decision_harm_flagged(self):
        """
        WQ-391 success criterion 2: impact monitored beyond compliance.
        A harm signal for a decision with no confirmed outcome is still
        flagged, with decision_was_compliant=False.
        """
        store = OutcomeStore()
        # No confirmed outcome — only a mismatch record exists
        store.put(_make_mismatch_outcome("gdec_20"))

        monitor = HarmOutcomeMonitor(outcome_store=store)
        signal = _make_signal("gdec_20")
        record = monitor.ingest_harm_signal(signal)

        assert record is not None
        assert record.decision_was_compliant is False

    def test_unknown_decision_id_harm_flagged(self):
        """Harm signal for a decision not in OutcomeStore at all is still flagged."""
        store = OutcomeStore()
        monitor = HarmOutcomeMonitor(outcome_store=store)
        signal = _make_signal("gdec_unknown")
        record = monitor.ingest_harm_signal(signal)

        assert record is not None
        assert record.decision_was_compliant is False

    def test_duplicate_signal_is_idempotent(self):
        """A signal_id already processed must not produce a second record."""
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_30"))
        monitor = HarmOutcomeMonitor(outcome_store=store)

        signal = _make_signal("gdec_30")
        first = monitor.ingest_harm_signal(signal)
        second = monitor.ingest_harm_signal(signal)  # same signal_id

        assert first is not None
        assert second is None
        assert len(monitor.list_discrepancies()) == 1

    def test_list_discrepancies_returns_all_records(self):
        """list_discrepancies() returns all emitted records."""
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_40"))
        store.put(_make_confirmed_outcome("gdec_41"))
        monitor = HarmOutcomeMonitor(outcome_store=store)

        monitor.ingest_harm_signal(_make_signal("gdec_40"))
        monitor.ingest_harm_signal(_make_signal("gdec_41"))

        records = monitor.list_discrepancies()
        assert len(records) == 2
        ids = {r.decision_id for r in records}
        assert ids == {"gdec_40", "gdec_41"}

    def test_detect_discrepancies_alias(self):
        """detect_discrepancies() and list_discrepancies() return the same data."""
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_50"))
        monitor = HarmOutcomeMonitor(outcome_store=store)
        monitor.ingest_harm_signal(_make_signal("gdec_50"))

        assert monitor.detect_discrepancies() == monitor.list_discrepancies()

    def test_list_compliant_harm_discrepancies_filters_correctly(self):
        """
        list_compliant_harm_discrepancies() returns only records where
        decision_was_compliant=True — the primary governance gap signal.
        """
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_60"))
        # gdec_61 has no confirmed outcome → decision_was_compliant=False

        monitor = HarmOutcomeMonitor(outcome_store=store)
        monitor.ingest_harm_signal(_make_signal("gdec_60"))
        monitor.ingest_harm_signal(_make_signal("gdec_61"))

        compliant_harm = monitor.list_compliant_harm_discrepancies()
        assert len(compliant_harm) == 1
        assert compliant_harm[0].decision_id == "gdec_60"
        assert compliant_harm[0].decision_was_compliant is True

    def test_notification_callback_invoked(self):
        """notification_callback is called once per unique harm signal ingested."""
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_70"))

        received: list[DiscrepancyRecord] = []
        monitor = HarmOutcomeMonitor(
            outcome_store=store,
            notification_callback=received.append,
        )

        signal = _make_signal("gdec_70")
        monitor.ingest_harm_signal(signal)

        assert len(received) == 1
        assert received[0].decision_id == "gdec_70"

    def test_notification_callback_not_invoked_on_duplicate(self):
        """Callback must not fire for a duplicate signal_id."""
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_80"))

        received: list[DiscrepancyRecord] = []
        monitor = HarmOutcomeMonitor(
            outcome_store=store,
            notification_callback=received.append,
        )

        signal = _make_signal("gdec_80")
        monitor.ingest_harm_signal(signal)
        monitor.ingest_harm_signal(signal)  # duplicate

        assert len(received) == 1

    def test_empty_store_returns_empty_discrepancies(self):
        """No discrepancies before any harm signals are ingested."""
        store = OutcomeStore()
        monitor = HarmOutcomeMonitor(outcome_store=store)
        assert monitor.list_discrepancies() == []
        assert monitor.list_compliant_harm_discrepancies() == []

    def test_multiple_outcomes_per_decision_confirms_if_any_confirmed(self):
        """
        If a decision has both a mismatch and a confirmed outcome, the decision
        is treated as compliant (confirmed outcome is present).
        """
        store = OutcomeStore()
        store.put(_make_mismatch_outcome("gdec_90"))
        store.put(_make_confirmed_outcome("gdec_90"))

        monitor = HarmOutcomeMonitor(outcome_store=store)
        record = monitor.ingest_harm_signal(_make_signal("gdec_90"))

        assert record is not None
        assert record.decision_was_compliant is True

    def test_harm_severity_critical_propagates(self):
        """HarmSeverity.critical is preserved through the full pipeline."""
        store = OutcomeStore()
        store.put(_make_confirmed_outcome("gdec_100"))
        monitor = HarmOutcomeMonitor(outcome_store=store)

        signal = _make_signal("gdec_100", severity=HarmSeverity.critical)
        record = monitor.ingest_harm_signal(signal)

        assert record is not None
        assert record.harm_signal.severity == HarmSeverity.critical
