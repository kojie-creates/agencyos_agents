"""
WQ-UNI-006 — Continuous Monitoring & Drift Detection: Unit Tests
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Dict

import pytest

from src.protocols.runtime.compliance.compliance_schema import ComplianceStore, ViolationKind
from src.protocols.runtime.enforcement.drift_monitor import (
    ContinuousDriftMonitor,
    DriftCondition,
    EntityRecord,
    EntitySnapshot,
)


def _make_hash(content: str) -> str:
    """Compute SHA256 hex for a string content."""
    return hashlib.sha256(content.encode()).hexdigest()


def _future_iso(days: int) -> str:
    """Return ISO8601 datetime string N days in the future."""
    future = datetime.now(timezone.utc).replace(microsecond=0) + (
        datetime.now(timezone.utc).replace(microsecond=0) - datetime.now(timezone.utc)
    )
    # Simple: just use a fixed offset calculation
    from datetime import timedelta
    future_dt = datetime.now(timezone.utc) + timedelta(days=days)
    return future_dt.isoformat()


def _past_iso(days: int) -> str:
    """Return ISO8601 datetime string N days in the past."""
    from datetime import timedelta
    past_dt = datetime.now(timezone.utc) - timedelta(days=days)
    return past_dt.isoformat()


class TestContinuousDriftMonitor:
    """Tests for ContinuousDriftMonitor."""

    @staticmethod
    def _make_snapshot(
        entity_id: str,
        entity_type: str,
        content_hash: str,
        valid_until: str | None = None,
    ) -> EntitySnapshot:
        """Create an EntitySnapshot with current timestamp."""
        return EntitySnapshot(
            entity_id=entity_id,
            entity_type=entity_type,
            content_hash=content_hash,
            validated_at=datetime.now(timezone.utc).isoformat(),
            valid_until=valid_until,
        )

    # -------------------------------------------------------------------------
    # 1. test_missing_entity
    # -------------------------------------------------------------------------
    def test_missing_entity(self) -> None:
        """
        Entity in store but not at runtime (no validated snapshot) → DRIFT_DETECTED.
        """
        entity = EntityRecord(
            entity_id="proc_onboarding_v1",
            entity_type="procedure",
            content_hash=_make_hash("onboarding content v1"),
        )
        # No validated snapshot — entity is "missing" from runtime baseline
        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={},  # empty — no baseline
        )

        events = monitor.run()

        assert len(events) == 1
        assert events[0].violation_kind == ViolationKind.DRIFT_DETECTED
        assert events[0].detected_step_id == DriftCondition.MISSING
        assert "proc_onboarding_v1" in events[0].reason

    # -------------------------------------------------------------------------
    # 2. test_expired_entity
    # -------------------------------------------------------------------------
    def test_expired_entity(self) -> None:
        """
        Framework/workflow past valid_until → DRIFT_DETECTED.
        """
        expired_ts = _past_iso(days=30)  # 30 days ago

        entity = EntityRecord(
            entity_id="gdpr_framework_v2",
            entity_type="framework",
            content_hash=_make_hash("gdpr content v2"),
            valid_until=expired_ts,
        )
        snapshot = self._make_snapshot(
            entity_id="gdpr_framework_v2",
            entity_type="framework",
            content_hash=entity.content_hash,
            valid_until=expired_ts,
        )

        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={"framework::gdpr_framework_v2": snapshot},
        )

        events = monitor.run()

        assert len(events) == 1
        assert events[0].violation_kind == ViolationKind.DRIFT_DETECTED
        assert events[0].detected_step_id == DriftCondition.EXPIRED

    # -------------------------------------------------------------------------
    # 3. test_never_set_entity
    # -------------------------------------------------------------------------
    def test_never_set_entity(self) -> None:
        """
        Entity with no expires_at / valid_until → DRIFT_DETECTED.
        Missing/unknown data → failure state (no silent degradation).
        """
        entity = EntityRecord(
            entity_id="legacy_workflow_alpha",
            entity_type="workflow",
            content_hash=_make_hash("legacy workflow content"),
            valid_until=None,  # Never set
        )
        snapshot = self._make_snapshot(
            entity_id="legacy_workflow_alpha",
            entity_type="workflow",
            content_hash=entity.content_hash,
        )

        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={"workflow::legacy_workflow_alpha": snapshot},
        )

        events = monitor.run()

        assert len(events) == 1
        assert events[0].violation_kind == ViolationKind.DRIFT_DETECTED
        assert events[0].detected_step_id == DriftCondition.NEVER_SET

    # -------------------------------------------------------------------------
    # 4. test_modified_entity
    # -------------------------------------------------------------------------
    def test_modified_entity(self) -> None:
        """
        Entity content changed since last validated state → DRIFT_DETECTED.
        """
        entity = EntityRecord(
            entity_id="access_control_rule_42",
            entity_type="rule",
            content_hash=_make_hash("updated rule content - modified!"),
            valid_until=_future_iso(days=90),
        )
        # Snapshot has different hash — content was modified
        snapshot = self._make_snapshot(
            entity_id="access_control_rule_42",
            entity_type="rule",
            content_hash=_make_hash("original rule content"),
            valid_until=_future_iso(days=90),
        )

        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={"rule::access_control_rule_42": snapshot},
        )

        events = monitor.run()

        assert len(events) == 1
        assert events[0].violation_kind == ViolationKind.DRIFT_DETECTED
        assert events[0].detected_step_id == DriftCondition.MODIFIED

    # -------------------------------------------------------------------------
    # 5. test_clean_entity
    # -------------------------------------------------------------------------
    def test_clean_entity(self) -> None:
        """
        Valid, in-window entity → no violation emitted.
        """
        future_ts = _future_iso(days=30)

        entity = EntityRecord(
            entity_id="finance_audit_proc_v1",
            entity_type="procedure",
            content_hash=_make_hash("finance audit content v1"),
            valid_until=future_ts,
        )
        snapshot = self._make_snapshot(
            entity_id="finance_audit_proc_v1",
            entity_type="procedure",
            content_hash=entity.content_hash,
            valid_until=future_ts,
        )

        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={"procedure::finance_audit_proc_v1": snapshot},
        )

        events = monitor.run()

        assert len(events) == 0

    # -------------------------------------------------------------------------
    # 6. test_periodic_invocation_determinism
    # -------------------------------------------------------------------------
    def test_periodic_invocation_determinism(self) -> None:
        """
        run() twice within same TTL window → identical results.
        Determinism: same entity store, same snapshots, same evaluated_at →
        identical events in same order.
        """
        future_ts = _future_iso(days=60)

        entity = EntityRecord(
            entity_id="compliance_rule_x",
            entity_type="rule",
            content_hash=_make_hash("rule x content"),
            valid_until=future_ts,
        )
        snapshot = self._make_snapshot(
            entity_id="compliance_rule_x",
            entity_type="rule",
            content_hash=entity.content_hash,
            valid_until=future_ts,
        )

        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={"rule::compliance_rule_x": snapshot},
            evaluated_at=datetime.now(timezone.utc),
        )

        first_events = monitor.run()
        second_events = monitor.run()

        # Clean entity — no violations emitted on either run
        assert len(first_events) == 0
        assert len(second_events) == 0
        assert first_events == second_events

        # run_count should be 2
        assert monitor.get_run_count() == 2

    def test_periodic_invocation_determinism_with_drift(self) -> None:
        """
        run() twice with a drifting entity → identical drift events both times.
        """
        expired_ts = _past_iso(days=10)

        entity = EntityRecord(
            entity_id="compliance_rule_x",
            entity_type="rule",
            content_hash=_make_hash("rule x content"),
            valid_until=expired_ts,  # Expired — will produce EXPIRED drift
        )
        snapshot = self._make_snapshot(
            entity_id="compliance_rule_x",
            entity_type="rule",
            content_hash=entity.content_hash,
            valid_until=expired_ts,
        )

        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={"rule::compliance_rule_x": snapshot},
            evaluated_at=datetime.now(timezone.utc),
        )

        first_events = monitor.run()
        second_events = monitor.run()

        # Both runs should produce exactly one EXPIRED event
        assert len(first_events) == 1
        assert len(second_events) == 1
        assert first_events[0].violation_kind == second_events[0].violation_kind
        assert first_events[0].detected_step_id == second_events[0].detected_step_id
        assert first_events[0].procedure_id == second_events[0].procedure_id

        # run_count should be 2
        assert monitor.get_run_count() == 2

    # -------------------------------------------------------------------------
    # 7. test_unknown_missing_data
    # -------------------------------------------------------------------------
    def test_unknown_missing_data(self) -> None:
        """
        Missing entity snapshot → failure state, no silent degradation.
        No False negatives — MISSING is always reported as DRIFT_DETECTED.
        """
        # Entity with no snapshot at all
        entity = EntityRecord(
            entity_id="unknown_entity_99",
            entity_type="procedure",
            content_hash=_make_hash("some content"),
        )

        monitor = ContinuousDriftMonitor(
            entity_store=[entity],
            validated_snapshots={},  # no snapshot for this entity
        )

        events = monitor.run()

        assert len(events) == 1
        assert events[0].violation_kind == ViolationKind.DRIFT_DETECTED
        assert events[0].detected_step_id == DriftCondition.MISSING

    # -------------------------------------------------------------------------
    # Additional: test_multiple_entities_mixed_results
    # -------------------------------------------------------------------------
    def test_multiple_entities_mixed_results(self) -> None:
        """
        Multiple entities with mixed drift conditions → only drifting ones emit.
        """
        future_ts = _future_iso(days=30)

        entities = [
            # Clean — no violation
            EntityRecord(
                entity_id="clean_proc",
                entity_type="procedure",
                content_hash=_make_hash("clean content"),
                valid_until=future_ts,
            ),
            # Expired — violation
            EntityRecord(
                entity_id="expired_rule",
                entity_type="rule",
                content_hash=_make_hash("expired content"),
                valid_until=_past_iso(days=10),
            ),
            # Missing snapshot — violation
            EntityRecord(
                entity_id="orphan_workflow",
                entity_type="workflow",
                content_hash=_make_hash("orphan content"),
                valid_until=future_ts,
            ),
        ]

        clean_snapshot = self._make_snapshot(
            entity_id="clean_proc",
            entity_type="procedure",
            content_hash=_make_hash("clean content"),
            valid_until=future_ts,
        )
        # No snapshots for expired_rule or orphan_workflow

        monitor = ContinuousDriftMonitor(
            entity_store=entities,
            validated_snapshots={"procedure::clean_proc": clean_snapshot},
        )

        events = monitor.run()

        assert len(events) == 2
        entity_ids = {e.procedure_id.split("::")[-1] for e in events}
        assert "expired_rule" in entity_ids
        assert "orphan_workflow" in entity_ids

    # -------------------------------------------------------------------------
    # Additional: test_empty_entity_store
    # -------------------------------------------------------------------------
    def test_empty_entity_store(self) -> None:
        """
        Empty entity store → no violations emitted.
        """
        monitor = ContinuousDriftMonitor(
            entity_store=[],
            validated_snapshots={},
        )

        events = monitor.run()
        assert len(events) == 0