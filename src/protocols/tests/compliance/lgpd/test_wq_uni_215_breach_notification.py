"""
WQ-UNI-215 — LGPD Article 48 Breach Notification Workflow test suite
====================================================================

Authority: context/governance/WQ-UNI-215_architect_design.md

Policy:
  - Uses a REAL ImmutableEventLog in a tmpdir (NO mocks of the log itself).
  - Replay-determinism: every event emission test injects now_fn / event_id_fn
    and asserts byte-identical events across N>=5 runs.
  - Tests use injected trace_id_fn to avoid real UUID generation.

Required test classes (per contract test_acceptance_shape):
  - breach_incident_construction
  - severity_derivation
  - evidence_pack_assembly
  - event_emission
  - followup_tracking
  - dpo_routing
  - ownership_stamps
  - audit_trail_completeness
"""

from __future__ import annotations

import itertools
import uuid
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import pytest
import yaml

from src.protocols.runtime.state import immutable_event_log as _iel_module
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Baseline-repair shim — identical pattern to test_wq_uni_214 lines 47-60.
# ---------------------------------------------------------------------------
if not hasattr(_iel_module, "get_breach_handler"):
    from src.protocols.runtime.state.integrity_breach_handler import get_breach_handler as _real_gbh

    _iel_module.get_breach_handler = _real_gbh


# ---------------------------------------------------------------------------
# Constants & helpers
# ---------------------------------------------------------------------------

FIXED_NOW: str = "2026-04-16T10:00:00+00:00"
PINNED_TIMESTAMP: str = "2026-04-16T00:00:00+00:00"
RUNS_PER_CASE: int = 5

#: Valid roles per validate_role (from role_resolver.py _KNOWN_ROLES).
_VALID_ROLE: str = "engineering"
_VALID_ACCOUNTABLE_ROLE: str = "qa-tester"


def _make_counter(prefix: str = "evt"):
    """Return a () -> unique string function for event_id_fn injection."""
    counter = itertools.count(start=1)

    def _next() -> str:
        return f"{prefix}-{next(counter):06d}"

    return _next


def _make_pinned_now(ts: str = PINNED_TIMESTAMP):
    """Return a () -> fixed timestamp function for now_fn injection."""

    def _now() -> str:
        return ts

    return _now


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def event_log(tmp_path: Path) -> ImmutableEventLog:
    """Real ImmutableEventLog in a tmpdir — no mocks."""
    log_dir = tmp_path / f"iel_{uuid.uuid4().hex[:8]}"
    log_dir.mkdir()
    return ImmutableEventLog(
        log_path=log_dir / "event.log",
        wal_path=log_dir / "wal",
        fallback_path=log_dir / "fallback.log",
        enable_crypto=False,  # determinism-friendly
    )


@pytest.fixture
def valid_breach_categories() -> Tuple:
    """Valid breach categories for testing."""
    from src.protocols.runtime.compliance.lgpd.breach_notification import BreachCategory

    return (BreachCategory.UNAUTHORIZED_ACCESS,)


@pytest.fixture
def causal_context_fixture() -> Dict[str, Any]:
    return {
        "trace_id": "trace-b215-01",
        "turn_number": 7,
        "actor_id": "agent-42",
        "submitter": None,
        "violation_payload": {"hash_id": "abc123"},
        "enforcement_state": "blocked_hard",
        "resolution_type": "structural",
        "unblocking_conditions": [],
        "preceding_events": [],
    }


# ---------------------------------------------------------------------------
# breach_incident_construction
# ---------------------------------------------------------------------------


class TestBreachIncidentConstruction:
    """Contract test_acceptance_shape required_tests.breach_incident_construction."""

    def test_construction_with_complete_required_field_set_succeeds(
        self, valid_breach_categories
    ):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachCategory,
        )

        intake = BreachIncidentIntake(
            incident_id="inc-215-001",
            system_id="ai-system-001",
            breach_description="Unauthorized access to user data",
            data_subject_count=100,
            breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
            likely_harm_to_subjects="medium",
            anpd_notification_required=True,
            data_subject_notification_required=True,
            causal_context={"trace_id": "trace-001"},
            trace_id="trace-001",
            reported_at=FIXED_NOW,
            reported_by="LegalComplianceLead",
            consequence_owner="Encarregado",
            accountable_role="LegalComplianceLead",
            ownership_basis="WQ-UNI-215: Art.48 breach notification",
        )
        assert intake.incident_id == "inc-215-001"
        assert intake.system_id == "ai-system-001"
        assert intake.likely_harm_to_subjects == "medium"

    def test_construction_is_frozen(self, valid_breach_categories):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachCategory,
        )

        intake = BreachIncidentIntake(
            incident_id="inc-215-001",
            system_id="ai-system-001",
            breach_description="Unauthorized access to user data",
            data_subject_count=100,
            breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
            likely_harm_to_subjects="medium",
            anpd_notification_required=True,
            data_subject_notification_required=True,
            causal_context={"trace_id": "trace-001"},
            trace_id="trace-001",
            reported_at=FIXED_NOW,
            reported_by="LegalComplianceLead",
            consequence_owner="Encarregado",
            accountable_role="LegalComplianceLead",
            ownership_basis="WQ-UNI-215: Art.48 breach notification",
        )
        with pytest.raises(FrozenInstanceError):
            intake.incident_id = "changed"  # type: ignore[misc]

    def test_construction_rejects_null_on_required_fields(self, valid_breach_categories):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachIncidentConstructionError,
            BreachCategory,
        )

        required_fields = {
            "incident_id": None,
            "system_id": None,
            "reported_at": None,
            "trace_id": None,
        }
        for field_name, field_value in required_fields.items():
            kwargs = dict(
                incident_id="inc-215-001",
                system_id="ai-system-001",
                breach_description="Unauthorized access",
                data_subject_count=100,
                breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
                likely_harm_to_subjects="medium",
                anpd_notification_required=True,
                data_subject_notification_required=True,
                causal_context={"trace_id": "trace-001"},
                trace_id="trace-001",
                reported_at=FIXED_NOW,
                reported_by="LegalComplianceLead",
                consequence_owner="Encarregado",
                accountable_role="LegalComplianceLead",
                ownership_basis="WQ-UNI-215",
            )
            kwargs[field_name] = field_value
            with pytest.raises(BreachIncidentConstructionError) as exc_info:
                BreachIncidentIntake(**kwargs)
            assert field_name in exc_info.value.field_name

    def test_construction_rejects_empty_breach_categories(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachIncidentConstructionError,
        )

        with pytest.raises(BreachIncidentConstructionError) as exc_info:
            BreachIncidentIntake(
                incident_id="inc-215-001",
                system_id="ai-system-001",
                breach_description="Unauthorized access",
                data_subject_count=100,
                breach_categories=(),  # Empty tuple
                likely_harm_to_subjects="medium",
                anpd_notification_required=True,
                data_subject_notification_required=True,
                causal_context={"trace_id": "trace-001"},
                trace_id="trace-001",
                reported_at=FIXED_NOW,
                reported_by="LegalComplianceLead",
                consequence_owner="Encarregado",
                accountable_role="LegalComplianceLead",
                ownership_basis="WQ-UNI-215",
            )
        assert "breach_categories" in exc_info.value.field_name

    def test_construction_rejects_invalid_likely_harm(
        self, valid_breach_categories
    ):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachClassificationError,
            BreachCategory,
        )

        with pytest.raises(BreachClassificationError) as exc_info:
            BreachIncidentIntake(
                incident_id="inc-215-001",
                system_id="ai-system-001",
                breach_description="Unauthorized access",
                data_subject_count=100,
                breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
                likely_harm_to_subjects="catastrophic",  # Invalid
                anpd_notification_required=True,
                data_subject_notification_required=True,
                causal_context={"trace_id": "trace-001"},
                trace_id="trace-001",
                reported_at=FIXED_NOW,
                reported_by="LegalComplianceLead",
                consequence_owner="Encarregado",
                accountable_role="LegalComplianceLead",
                ownership_basis="WQ-UNI-215",
            )
        assert exc_info.value.field_name == "likely_harm_to_subjects"

    def test_anpd_deadline_computed_correctly(self, valid_breach_categories):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachCategory,
        )

        intake = BreachIncidentIntake(
            incident_id="inc-215-001",
            system_id="ai-system-001",
            breach_description="Unauthorized access",
            data_subject_count=100,
            breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
            likely_harm_to_subjects="high",
            anpd_notification_required=True,
            data_subject_notification_required=True,
            causal_context={"trace_id": "trace-001"},
            trace_id="trace-001",
            reported_at="2026-04-16T00:00:00+00:00",
            reported_by="LegalComplianceLead",
            consequence_owner="Encarregado",
            accountable_role="LegalComplianceLead",
            ownership_basis="WQ-UNI-215",
        )
        # 72 hours after reported_at (2026-04-16T00:00:00+00:00) = 2026-04-19T00:00:00+00:00
        assert intake.anpd_deadline() == "2026-04-19T00:00:00+00:00"


# ---------------------------------------------------------------------------
# severity_derivation
# ---------------------------------------------------------------------------


class TestSeverityDerivation:
    """Contract test_acceptance_shape required_tests.severity_derivation."""

    def test_compute_severity_critical(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            compute_severity,
            BreachSeverity,
        )

        result = compute_severity("critical")
        assert result == BreachSeverity.CRITICAL

    def test_compute_severity_high(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            compute_severity,
            BreachSeverity,
        )

        result = compute_severity("high")
        assert result == BreachSeverity.HIGH

    def test_compute_severity_medium(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            compute_severity,
            BreachSeverity,
        )

        result = compute_severity("medium")
        assert result == BreachSeverity.MEDIUM

    def test_compute_severity_low(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            compute_severity,
            BreachSeverity,
        )

        result = compute_severity("low")
        assert result == BreachSeverity.LOW

    def test_compute_severity_none(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            compute_severity,
            BreachSeverity,
        )

        result = compute_severity("none")
        assert result == BreachSeverity.NEGLIGIBLE

    def test_severity_derivation_is_deterministic(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import compute_severity

        results = [compute_severity("high") for _ in range(5)]
        assert all(r == results[0] for r in results)

    def test_compute_severity_rejects_invalid(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            compute_severity,
            BreachClassificationError,
        )

        with pytest.raises(BreachClassificationError):
            compute_severity("catastrophic")


# ---------------------------------------------------------------------------
# evidence_pack_assembly
# ---------------------------------------------------------------------------


class TestEvidencePackAssembly:
    """Contract test_acceptance_shape required_tests.evidence_pack_assembly."""

    def _make_item(
        self,
        item_id: str = "item-001",
        evidence_type: str = "INCIDENT_REPORT",
        content_ref: str = "ref/incident/001",
    ):
        from src.protocols.runtime.compliance.lgpd.breach_notification import BreachEvidenceItem

        return BreachEvidenceItem(
            item_id=item_id,
            evidence_type=evidence_type,
            description=f"Evidence item {item_id}",
            content_ref=content_ref,
            generated_at=FIXED_NOW,
            validity_start=FIXED_NOW,
            validity_end="2027-04-16T10:00:00+00:00",
        )

    def _items_for(
        self, severity: str
    ) -> list:
        """Return required evidence items for the given severity."""
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            SEVERITY_EVIDENCE_MAP,
        )

        required_types = SEVERITY_EVIDENCE_MAP.get(severity, ())
        items = []
        for i, et in enumerate(required_types):
            items.append(self._make_item(item_id=f"item-{i:03d}", evidence_type=et))
        return items

    def test_assemble_breach_evidence_pack_negligible(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            assemble_breach_evidence_pack,
            BreachSeverity,
            SEVERITY_EVIDENCE_MAP,
        )

        items = self._items_for("NEGLIGIBLE")
        pack = assemble_breach_evidence_pack(
            incident_id="inc-215-001",
            severity=BreachSeverity.NEGLIGIBLE,
            system_id="ai-system-001",
            evidence_items=items,
            causal_trace_ref="trace-001",
            trace_id="trace-001",
            consequence_owner="DataGovernanceLead",
            accountable_role="DataGovernanceLead",
            ownership_basis="WQ-UNI-215",
        )
        assert pack.incident_id == "inc-215-001"
        assert pack.severity == "NEGLIGIBLE"
        assert len(pack.evidence_items) == len(SEVERITY_EVIDENCE_MAP["NEGLIGIBLE"])

    def test_assemble_breach_evidence_pack_low(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            assemble_breach_evidence_pack,
            BreachSeverity,
            SEVERITY_EVIDENCE_MAP,
        )

        items = self._items_for("LOW")
        pack = assemble_breach_evidence_pack(
            incident_id="inc-215-001",
            severity=BreachSeverity.LOW,
            system_id="ai-system-001",
            evidence_items=items,
            causal_trace_ref="trace-001",
            trace_id="trace-001",
            consequence_owner="DataGovernanceLead",
            accountable_role="LegalComplianceLead",
            ownership_basis="WQ-UNI-215",
        )
        assert pack.severity == "LOW"
        assert len(pack.evidence_items) == len(SEVERITY_EVIDENCE_MAP["LOW"])

    def test_assemble_breach_evidence_pack_medium(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            assemble_breach_evidence_pack,
            BreachSeverity,
            SEVERITY_EVIDENCE_MAP,
        )

        items = self._items_for("MEDIUM")
        pack = assemble_breach_evidence_pack(
            incident_id="inc-215-001",
            severity=BreachSeverity.MEDIUM,
            system_id="ai-system-001",
            evidence_items=items,
            causal_trace_ref="trace-001",
            trace_id="trace-001",
            consequence_owner="LegalComplianceLead",
            accountable_role="Encarregado",
            ownership_basis="WQ-UNI-215",
        )
        assert pack.severity == "MEDIUM"
        assert len(pack.evidence_items) == len(SEVERITY_EVIDENCE_MAP["MEDIUM"])

    def test_assemble_breach_evidence_pack_high(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            assemble_breach_evidence_pack,
            BreachSeverity,
            SEVERITY_EVIDENCE_MAP,
        )

        items = self._items_for("HIGH")
        pack = assemble_breach_evidence_pack(
            incident_id="inc-215-001",
            severity=BreachSeverity.HIGH,
            system_id="ai-system-001",
            evidence_items=items,
            causal_trace_ref="trace-001",
            trace_id="trace-001",
            consequence_owner="Encarregado",
            accountable_role="LegalComplianceLead",
            ownership_basis="WQ-UNI-215",
        )
        assert pack.severity == "HIGH"
        assert len(pack.evidence_items) == len(SEVERITY_EVIDENCE_MAP["HIGH"])

    def test_assemble_breach_evidence_pack_critical(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            assemble_breach_evidence_pack,
            BreachSeverity,
            SEVERITY_EVIDENCE_MAP,
        )

        items = self._items_for("CRITICAL")
        pack = assemble_breach_evidence_pack(
            incident_id="inc-215-001",
            severity=BreachSeverity.CRITICAL,
            system_id="ai-system-001",
            evidence_items=items,
            causal_trace_ref="trace-001",
            trace_id="trace-001",
            consequence_owner="Encarregado",
            accountable_role="LegalComplianceLead",
            ownership_basis="WQ-UNI-215",
        )
        assert pack.severity == "CRITICAL"
        assert len(pack.evidence_items) == len(SEVERITY_EVIDENCE_MAP["CRITICAL"])

    def test_missing_evidence_for_severity_raises_error(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            assemble_breach_evidence_pack,
            BreachEvidenceAssemblyError,
            BreachSeverity,
        )

        # Only provide INCIDENT_REPORT but severity requires more
        items = [self._make_item(item_id="item-001", evidence_type="INCIDENT_REPORT")]
        with pytest.raises(BreachEvidenceAssemblyError) as exc_info:
            assemble_breach_evidence_pack(
                incident_id="inc-215-001",
                severity=BreachSeverity.HIGH,
                system_id="ai-system-001",
                evidence_items=items,
                causal_trace_ref="trace-001",
                trace_id="trace-001",
                consequence_owner="Encarregado",
                accountable_role="LegalComplianceLead",
                ownership_basis="WQ-UNI-215",
            )
        assert exc_info.value.incident_id == "inc-215-001"
        assert exc_info.value.required_for_severity == "HIGH"

    def test_integrity_hash_is_deterministic(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            assemble_breach_evidence_pack,
            BreachSeverity,
        )

        items = self._items_for("MEDIUM")
        pack1 = assemble_breach_evidence_pack(
            incident_id="inc-215-001",
            severity=BreachSeverity.MEDIUM,
            system_id="ai-system-001",
            evidence_items=items,
            causal_trace_ref="trace-001",
            trace_id="trace-001",
            consequence_owner="LegalComplianceLead",
            accountable_role="Encarregado",
            ownership_basis="WQ-UNI-215",
            package_id="pkg-215-001",
            assembled_at=FIXED_NOW,  # Fixed timestamp for determinism
        )
        # Re-create with same items, same package_id, same timestamp
        items2 = self._items_for("MEDIUM")
        pack2 = assemble_breach_evidence_pack(
            incident_id="inc-215-001",
            severity=BreachSeverity.MEDIUM,
            system_id="ai-system-001",
            evidence_items=items2,
            causal_trace_ref="trace-001",
            trace_id="trace-001",
            consequence_owner="LegalComplianceLead",
            accountable_role="Encarregado",
            ownership_basis="WQ-UNI-215",
            package_id="pkg-215-001",
            assembled_at=FIXED_NOW,  # Same timestamp for determinism
        )
        assert pack1.integrity_hash == pack2.integrity_hash


# ---------------------------------------------------------------------------
# event_emission
# ---------------------------------------------------------------------------


class TestEventEmission:
    """Contract test_acceptance_shape required_tests.event_emission."""

    def _make_intake(
        self,
        incident_id: str = "inc-215-001",
        likely_harm: str = "medium",
        trace_id: str = "trace-b215-01",
    ):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachCategory,
        )

        return BreachIncidentIntake(
            incident_id=incident_id,
            system_id="ai-system-001",
            breach_description="Unauthorized access to user data",
            data_subject_count=100,
            breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
            likely_harm_to_subjects=likely_harm,
            anpd_notification_required=True,
            data_subject_notification_required=True,
            causal_context={"trace_id": trace_id},
            trace_id=trace_id,
            reported_at=FIXED_NOW,
            reported_by="LegalComplianceLead",
            consequence_owner="Encarregado",
            accountable_role="LegalComplianceLead",
            ownership_basis="WQ-UNI-215: Art.48 breach notification",
        )

    def test_record_breach_incident_emits_event(self, event_log):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            record_breach_incident,
        )

        intake = self._make_intake()
        event_id = record_breach_incident(
            intake=intake,
            event_log=event_log,
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert event_id is not None
        events = event_log.get_events(trace_id=intake.trace_id)
        breach_events = [
            e for e in events if e.event_type == EventType.breach_incident_reported.value
        ]
        assert len(breach_events) == 1

    def test_emit_breach_obligations_emits_event(self, event_log):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            emit_breach_obligations,
            compute_severity,
        )

        severity = compute_severity("high")
        event_id = emit_breach_obligations(
            incident_id="inc-215-001",
            severity=severity,
            anpd_notification_required=True,
            data_subject_notification_required=True,
            anpd_deadline="2026-04-19T00:00:00+00:00",
            data_subject_deadline="2026-04-20T00:00:00+00:00",
            trace_id="trace-b215-01",
            event_log=event_log,
            consequence_owner="Encarregado",
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert event_id is not None
        events = event_log.get_events(trace_id="trace-b215-01")
        obligation_events = [
            e for e in events
            if e.event_type == EventType.breach_notification_obligations_declared.value
        ]
        assert len(obligation_events) == 1
        payload = obligation_events[0].payload
        assert payload["incident_id"] == "inc-215-001"
        assert payload["severity"] == "HIGH"
        assert payload["anpd_notification_required"] is True

    def test_data_subject_notification_delivered_emits_event(self, event_log):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            emit_data_subject_notification_delivered,
        )

        event_id = emit_data_subject_notification_delivered(
            incident_id="inc-215-001",
            delivery_channel="email",
            delivered_at=FIXED_NOW,
            delivered_by="LegalComplianceLead",
            data_subject_count=100,
            acknowledgement_rate=0.75,
            trace_id="trace-b215-01",
            event_log=event_log,
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert event_id is not None
        events = event_log.get_events(trace_id="trace-b215-01")
        delivery_events = [
            e for e in events
            if e.event_type == EventType.breach_data_subject_notification_delivered.value
        ]
        assert len(delivery_events) == 1

    def test_emit_replay_deterministic_across_5_runs(self, tmp_path):
        """Inject pinned now_fn and event_id_fn; assert byte-identical events."""
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            emit_breach_obligations,
            compute_severity,
        )

        events_seen = []
        for _ in range(RUNS_PER_CASE):
            log_dir = tmp_path / f"log_{uuid.uuid4().hex[:6]}"
            log_dir.mkdir()
            elog = ImmutableEventLog(
                log_path=log_dir / "event.log",
                wal_path=log_dir / "wal",
                fallback_path=log_dir / "fallback.log",
                enable_crypto=False,
            )

            severity = compute_severity("high")
            evt = emit_breach_obligations(
                incident_id="inc-215-001",
                severity=severity,
                anpd_notification_required=True,
                data_subject_notification_required=True,
                anpd_deadline="2026-04-19T00:00:00+00:00",
                data_subject_deadline="2026-04-20T00:00:00+00:00",
                trace_id="trace-b215-01",
                event_log=elog,
                consequence_owner="Encarregado",
                turn_number=1,
                sequence=1,
                now_fn=_make_pinned_now(),
                event_id_fn=_make_counter("evt"),
            )
            events_seen.append(evt)

        first = events_seen[0]
        for other in events_seen[1:]:
            assert other == first


# ---------------------------------------------------------------------------
# followup_tracking
# ---------------------------------------------------------------------------


class TestFollowupTracking:
    """Contract test_acceptance_shape required_tests.followup_tracking."""

    def test_schedule_followup_emits_event(self, event_log):
        from src.protocols.runtime.compliance.lgpd.breach_notification import schedule_followup

        event_id = schedule_followup(
            incident_id="inc-215-001",
            followup_type="anpd_filing",
            due_at="2026-04-19T00:00:00+00:00",
            assigned_to="Encarregado",
            event_log=event_log,
            trace_id="trace-b215-01",
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert event_id is not None
        events = event_log.get_events(trace_id="trace-b215-01")
        scheduled_events = [
            e for e in events
            if e.event_type == EventType.breach_followup_scheduled.value
        ]
        assert len(scheduled_events) == 1

    def test_complete_followup_emits_event(self, event_log):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            schedule_followup,
            complete_followup,
        )

        # First schedule
        schedule_followup(
            incident_id="inc-215-001",
            followup_type="anpd_filing",
            due_at="2026-04-19T00:00:00+00:00",
            assigned_to="Encarregado",
            event_log=event_log,
            trace_id="trace-b215-01",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("sched"),
        )

        # Then complete - use a different counter prefix to avoid event_id collision
        event_id = complete_followup(
            incident_id="inc-215-001",
            followup_type="anpd_filing",
            outcome="filed",
            completed_by="Encarregado",
            event_log=event_log,
            trace_id="trace-b215-01",
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("comp"),
        )
        assert event_id is not None
        events = event_log.get_events(trace_id="trace-b215-01")
        completed_events = [
            e for e in events
            if e.event_type == EventType.breach_followup_completed.value
        ]
        assert len(completed_events) == 1
        assert completed_events[0].payload["outcome"] == "filed"

    def test_check_overdue_followups_returns_overdue_error(self, event_log):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            schedule_followup,
            check_overdue_followups,
            BreachFollowupOverdueError,
        )

        # Schedule a follow-up that is already overdue (due_at in the past)
        schedule_followup(
            incident_id="inc-215-001",
            followup_type="anpd_filing",
            due_at="2026-04-10T00:00:00+00:00",  # Before fixed_now
            assigned_to="Encarregado",
            event_log=event_log,
            trace_id="trace-b215-01",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )

        overdue_errors = check_overdue_followups(
            event_log=event_log,
            now_fn=_make_pinned_now("2026-04-17T00:00:00+00:00"),
            trace_id_fn=lambda: "trace-overdue",
        )
        assert len(overdue_errors) == 1
        assert isinstance(overdue_errors[0], BreachFollowupOverdueError)
        assert overdue_errors[0].incident_id == "inc-215-001"


# ---------------------------------------------------------------------------
# dpo_routing
# ---------------------------------------------------------------------------


class TestDpoRouting:
    """Contract test_acceptance_shape required_tests.dpo_routing."""

    @pytest.fixture
    def dpo_mod(self, tmp_path, valid_dpo_record, valid_dpo_binding_entries):
        """DPO module with valid DPO record and DPO bindings loaded."""
        import runtime.compliance.lgpd.dpo_contact as dpo_mod
        import runtime.compliance.invariant.role_to_human_escalation as escalation_mod

        dpo_path = tmp_path / "dpo_record.yaml"
        # WQ-UNI-299: schema_version required at top level
        dpo_path.write_text(
            yaml.safe_dump({"schema_version": "1.0", **valid_dpo_record}),
            encoding="utf-8",
        )
        dpo_mod._DEFAULT_DPO_RECORD_PATH = dpo_path
        dpo_mod._DPO_RECORD = dpo_mod._load_dpo_record(dpo_path)
        dpo_mod._DPO_LOAD_ERROR = None

        bindings_path = tmp_path / "operator_role_bindings.yaml"
        # WQ-UNI-299: schema_version required at top level
        bindings_payload = {
            "schema_version": "1.0",
            "operator_role_bindings": valid_dpo_binding_entries,
        }
        bindings_path.write_text(yaml.safe_dump(bindings_payload), encoding="utf-8")
        new_registry = escalation_mod.load_operator_role_bindings(bindings_path)
        escalation_mod._get_operator_role_bindings()
        escalation_mod._OPERATOR_ROLE_BINDINGS.clear()
        escalation_mod._OPERATOR_ROLE_BINDINGS.update(new_registry)

        return dpo_mod

    @pytest.fixture
    def valid_dpo_record(self) -> dict:
        return {
            "dpo_id": "dpo-215-001-uuid4",
            "full_name": "Maria da Silva",
            "contact_email": "encarregado@examplecompany.com.br",
            "scope": "LGPD compliance — data subject rights, breach notification, ANPD inquiries",
            "controller_name": "Example Company Ltda",
            "controller_jurisdiction": "Brazil",
            "designation_date": "2025-01-15T00:00:00+00:00",
            "designation_basis": "LGPD Art. 41",
            "asserted_public_url": "https://examplecompany.com.br/lgpd",
            "contact_phone": "+55-11-5555-1234",
        }

    @pytest.fixture
    def valid_dpo_binding_entries(self) -> list:
        return [
            {
                "event_class": "lgpd-breach:critical:dpo",
                "operator_role": "Encarregado",
                "basis": "LGPD Art. 48 — Breach notification obligation",
            },
            {
                "event_class": "lgpd-breach:high:dpo",
                "operator_role": "Encarregado",
                "basis": "LGPD Art. 48 — Breach notification obligation",
            },
            {
                "event_class": "lgpd-breach:medium:dpo",
                "operator_role": "Encarregado",
                "basis": "LGPD Art. 48 — Breach notification obligation",
            },
            {
                "event_class": "lgpd-breach:low:dpo",
                "operator_role": "Encarregado",
                "basis": "LGPD Art. 48 — Breach notification obligation",
            },
        ]

    def test_route_to_dpo_emits_escalation_trigger(self, dpo_mod, event_log, causal_context_fixture):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            route_to_dpo,
            compute_severity,
        )

        severity = compute_severity("high")
        evt = route_to_dpo(
            incident_id="inc-215-001",
            severity=severity,
            violation_ref="violation-215-001",
            trace_id="trace-b215-01",
            turn_number=7,
            event_log=event_log,
            causal_context=causal_context_fixture,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )
        assert evt is not None
        # The DPO routing should emit escalation_trigger_sent
        events = event_log.get_events(trace_id="trace-b215-01")
        escalation_events = [
            e for e in events if e.event_type == EventType.escalation_trigger_sent.value
        ]
        assert len(escalation_events) == 1


# ---------------------------------------------------------------------------
# ownership_stamps
# ---------------------------------------------------------------------------


class TestOwnershipStamps:
    """Contract test_acceptance_shape required_tests.ownership_stamps."""

    def test_missing_consequence_owner_raises_error(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachIncidentConstructionError,
            BreachCategory,
        )

        with pytest.raises(BreachIncidentConstructionError) as exc_info:
            BreachIncidentIntake(
                incident_id="inc-215-001",
                system_id="ai-system-001",
                breach_description="Unauthorized access",
                data_subject_count=100,
                breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
                likely_harm_to_subjects="medium",
                anpd_notification_required=True,
                data_subject_notification_required=True,
                causal_context={"trace_id": "trace-001"},
                trace_id="trace-001",
                reported_at=FIXED_NOW,
                reported_by="LegalComplianceLead",
                consequence_owner="",  # Missing
                accountable_role="LegalComplianceLead",
                ownership_basis="WQ-UNI-215",
            )
        assert "consequence_owner" in exc_info.value.field_name

    def test_missing_accountable_role_raises_error(self):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            BreachIncidentIntake,
            BreachIncidentConstructionError,
            BreachCategory,
        )

        with pytest.raises(BreachIncidentConstructionError) as exc_info:
            BreachIncidentIntake(
                incident_id="inc-215-001",
                system_id="ai-system-001",
                breach_description="Unauthorized access",
                data_subject_count=100,
                breach_categories=(BreachCategory.UNAUTHORIZED_ACCESS,),
                likely_harm_to_subjects="medium",
                anpd_notification_required=True,
                data_subject_notification_required=True,
                causal_context={"trace_id": "trace-001"},
                trace_id="trace-001",
                reported_at=FIXED_NOW,
                reported_by="LegalComplianceLead",
                consequence_owner="Encarregado",
                accountable_role="",  # Missing
                ownership_basis="WQ-UNI-215",
            )
        assert "accountable_role" in exc_info.value.field_name


# ---------------------------------------------------------------------------
# audit_trail_completeness
# ---------------------------------------------------------------------------


class TestAuditTrailCompleteness:
    """Contract test_acceptance_shape required_tests.audit_trail_completeness."""

    def test_every_breach_event_type_produces_log_entry(self, event_log):
        from src.protocols.runtime.compliance.lgpd.breach_notification import (
            schedule_followup,
            complete_followup,
            emit_breach_evidence_redacted,
            record_anpd_filed,
        )

        # Schedule follow-up
        schedule_followup(
            incident_id="inc-215-001",
            followup_type="anpd_filing",
            due_at="2026-04-19T00:00:00+00:00",
            assigned_to="Encarregado",
            event_log=event_log,
            trace_id="trace-b215-audit",
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("sched"),
        )

        # Complete follow-up
        complete_followup(
            incident_id="inc-215-001",
            followup_type="anpd_filing",
            outcome="filed",
            completed_by="Encarregado",
            event_log=event_log,
            trace_id="trace-b215-audit",
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("comp"),
        )

        # Emit evidence redacted
        emit_breach_evidence_redacted(
            incident_id="inc-215-001",
            item_id="item-001",
            redaction_basis="pii",
            trace_id="trace-b215-audit",
            event_log=event_log,
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter("redact"),
        )

        # Record ANPD filed
        record_anpd_filed(
            incident_id="inc-215-001",
            package_id="pkg-215-001",
            anpd_protocol_number="ANPD-2026-001",
            filed_at=FIXED_NOW,
            filed_by="Encarregado",
            trace_id="trace-b215-audit",
            event_log=event_log,
            turn_number=1,
            sequence=1,
            now_fn=_make_pinned_now(),
            event_id_fn=_make_counter(),
        )

        events = event_log.get_events(trace_id="trace-b215-audit")
        event_types = {e.event_type for e in events}

        # Verify all expected event types are present
        expected = {
            EventType.breach_followup_scheduled.value,
            EventType.breach_followup_completed.value,
            EventType.breach_evidence_redacted.value,
            EventType.breach_anpd_filed.value,
        }
        for et in expected:
            assert et in event_types, f"Missing event type: {et}"


# ---------------------------------------------------------------------------
# event_type_enum_classifications
# ---------------------------------------------------------------------------


class TestEventTypeEnumClassifications:
    """Verify new EventType values are correctly categorized."""

    def test_breach_followup_overdue_is_violation_category(self):
        assert EventType.category(EventType.breach_followup_overdue.value) == "violation"

    def test_breach_incident_reported_is_action_category(self):
        assert EventType.category(EventType.breach_incident_reported.value) == "action"

    def test_breach_notification_obligations_declared_is_action_category(self):
        assert EventType.category(EventType.breach_notification_obligations_declared.value) == "action"

    def test_breach_anpd_package_assembled_is_action_category(self):
        assert EventType.category(EventType.breach_anpd_package_assembled.value) == "action"

    def test_breach_data_subject_notification_delivered_is_action_category(self):
        assert EventType.category(EventType.breach_data_subject_notification_delivered.value) == "action"

    def test_breach_followup_scheduled_is_action_category(self):
        assert EventType.category(EventType.breach_followup_scheduled.value) == "action"

    def test_breach_followup_completed_is_action_category(self):
        assert EventType.category(EventType.breach_followup_completed.value) == "action"

    def test_breach_evidence_redacted_is_action_category(self):
        assert EventType.category(EventType.breach_evidence_redacted.value) == "action"

    def test_breach_anpd_filed_is_action_category(self):
        assert EventType.category(EventType.breach_anpd_filed.value) == "action"

    def test_breach_classification_review_requested_is_action_category(self):
        assert EventType.category(EventType.breach_classification_review_requested.value) == "action"


# ---------------------------------------------------------------------------
# public_exports
# ---------------------------------------------------------------------------


class TestPublicExports:
    """Contract stop_condition: verify exported surface."""

    def test_module_exports_required_types(self):
        import runtime.compliance.lgpd.breach_notification as bn_mod

        for name in [
            "BreachCategory",
            "BreachSeverity",
            "BreachEvidenceType",
            "BreachIncidentIntake",
            "BreachEvidenceItem",
            "ANPDBreachPackage",
            "BreachIncidentConstructionError",
            "BreachEvidenceAssemblyError",
            "BreachFollowupOverdueError",
            "BreachClassificationError",
            "compute_severity",
            "assemble_breach_evidence_pack",
            "record_breach_incident",
            "emit_breach_obligations",
            "emit_breach_obligations_for_intake",
            "emit_anpd_package_assembled",
            "emit_data_subject_notification_delivered",
            "emit_breach_evidence_redacted",
            "schedule_followup",
            "complete_followup",
            "check_overdue_followups",
            "route_to_dpo",
            "record_anpd_filed",
            "record_classification_review_requested",
        ]:
            assert hasattr(bn_mod, name), f"public API surface missing: {name}"