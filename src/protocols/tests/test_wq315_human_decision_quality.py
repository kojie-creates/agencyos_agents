"""
WQ-315 — Human Decision Quality & Reliability Monitoring — QA tests.

Validates:
- Override frequency and approval patterns are tracked per actor
- Rubber-stamping detection fires when approval rate is high and reasons are brief
- Human reliability score degrades on poor justifications
- Low-quality decisions are flagged
- generate_report() returns measurable quality state
"""
from __future__ import annotations

import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.governance.human_decision_quality import (
    HumanDecisionQualityMonitor,
    QualityFlag,
    ActorQualityProfile,
    QualityReport,
    _MIN_REASON_LENGTH,
    _RUBBER_STAMP_MIN_DECISIONS,
    _RUBBER_STAMP_APPROVAL_RATE,
)
from src.protocols.runtime.governance.override_request import (
    ApproverAuthorityContext,
    OverrideClassification,
    OverrideRequest,
    OverrideStatus,
)
from src.protocols.runtime.governance.override_store import OverrideStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_approver_ctx(actor_id: str = "actor-001") -> ApproverAuthorityContext:
    return ApproverAuthorityContext(
        actor_id=actor_id,
        state_id="state-001",
        authority_basis="granted",
        provenance_chain=("root",),
        context_scope="test",
        issued_at="2026-01-01T00:00:00+00:00",
        expires_at=None,
        continuity_rule="perpetual",
        revocation_status="active",
        supersession_status="current",
    )


def _make_override(
    actor_id: str = "actor-001",
    reason: str = "This is a sufficiently long justification for the override",
    status: OverrideStatus = OverrideStatus.APPROVED,
    classification: OverrideClassification = OverrideClassification.MANUAL_CORRECTION,
    decided_at: str | None = None,
) -> OverrideRequest:
    override = OverrideRequest(
        requesting_actor_id=actor_id,
        reason=reason,
        target_trace_id="trace-001",
        target_workflow_id="workflow-001",
        target_state_id="state-001",
        expires_at="2030-01-01T00:00:00+00:00",
        original_decision_id="gdec-001",
        status=status,
        approver_context=_make_approver_ctx(actor_id),
        classification=classification,
    )
    if decided_at:
        override.decided_at = decided_at
    return override


def _store_with_overrides(overrides: list) -> OverrideStore:
    store = OverrideStore()
    for o in overrides:
        # Bypass validation by injecting directly (status already set)
        store._store[o.override_id] = o
    return store


# ---------------------------------------------------------------------------
# Basic ingestion
# ---------------------------------------------------------------------------

class TestIngestion:
    def test_ingest_approved_override_creates_profile(self):
        override = _make_override()
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        ingested = monitor.ingest_all()

        assert len(ingested) == 1
        profile = monitor.get_actor_profile("actor-001")
        assert profile is not None
        assert profile.total_decisions == 1
        assert profile.approvals == 1
        assert profile.rejections == 0

    def test_ingest_rejected_override_counts_rejection(self):
        override = _make_override(status=OverrideStatus.REJECTED)
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert profile.rejections == 1
        assert profile.approvals == 0

    def test_ingest_applied_override_counts_as_approval(self):
        override = _make_override(status=OverrideStatus.APPLIED)
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert profile.approvals == 1

    def test_pending_override_not_ingested(self):
        override = _make_override(status=OverrideStatus.PENDING)
        override.approver_context = None  # pending has no approver yet
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        ingested = monitor.ingest_all()

        assert len(ingested) == 0
        assert monitor.get_actor_profile("actor-001") is None

    def test_duplicate_ingest_is_idempotent(self):
        override = _make_override()
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()
        monitor.ingest_all()  # second pass — same store

        profile = monitor.get_actor_profile("actor-001")
        assert profile.total_decisions == 1

    def test_multiple_actors_tracked_separately(self):
        o1 = _make_override(actor_id="actor-001")
        o2 = _make_override(actor_id="actor-002")
        store = _store_with_overrides([o1, o2])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        assert monitor.get_actor_profile("actor-001") is not None
        assert monitor.get_actor_profile("actor-002") is not None
        assert len(monitor.get_all_profiles()) == 2


# ---------------------------------------------------------------------------
# Reliability scoring
# ---------------------------------------------------------------------------

class TestReliabilityScore:
    def test_initial_score_is_full(self):
        override = _make_override()
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        # Good reason — no penalty
        assert profile.reliability_score == 1.0

    def test_brief_reason_reduces_reliability_score(self):
        override = _make_override(reason="short")  # < 20 chars
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert profile.reliability_score < 1.0
        assert profile.brief_reason_count == 1

    def test_score_floor_is_zero(self):
        # 11 brief-reason overrides with 0.1 penalty each — should floor at 0
        overrides = [
            _make_override(reason="x" * 5)  # very short
            for _ in range(11)
        ]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert profile.reliability_score == 0.0

    def test_good_reasons_preserve_full_score(self):
        overrides = [
            _make_override(reason="a" * _MIN_REASON_LENGTH)
            for _ in range(5)
        ]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert profile.reliability_score == 1.0


# ---------------------------------------------------------------------------
# Rubber-stamping detection
# ---------------------------------------------------------------------------

class TestRubberStampingDetection:
    def _make_rubber_stamp_overrides(
        self, count: int = _RUBBER_STAMP_MIN_DECISIONS
    ) -> list:
        """All approvals with brief reasons — classic rubber-stamping."""
        return [
            _make_override(reason="ok", status=OverrideStatus.APPROVED)
            for _ in range(count)
        ]

    def test_rubber_stamping_flagged_when_threshold_met(self):
        overrides = self._make_rubber_stamp_overrides(_RUBBER_STAMP_MIN_DECISIONS)
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert QualityFlag.RUBBER_STAMPING in profile.flags

    def test_rubber_stamping_not_flagged_below_min_decisions(self):
        # Only 3 decisions — below minimum for rate check
        overrides = self._make_rubber_stamp_overrides(3)
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert QualityFlag.RUBBER_STAMPING not in profile.flags

    def test_rubber_stamping_not_flagged_with_good_reasons(self):
        overrides = [
            _make_override(
                reason="This is a proper justification for the override action",
                status=OverrideStatus.APPROVED,
            )
            for _ in range(_RUBBER_STAMP_MIN_DECISIONS)
        ]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert QualityFlag.RUBBER_STAMPING not in profile.flags

    def test_rubber_stamping_not_flagged_when_rejections_exist(self):
        # Mix of approvals and rejections — approval rate below threshold
        overrides = [
            _make_override(reason="ok", status=OverrideStatus.APPROVED)
            for _ in range(3)
        ] + [
            _make_override(reason="no", status=OverrideStatus.REJECTED)
            for _ in range(3)
        ]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert QualityFlag.RUBBER_STAMPING not in profile.flags


# ---------------------------------------------------------------------------
# Brief-reason flag
# ---------------------------------------------------------------------------

class TestBriefReasonFlag:
    def test_brief_reason_flag_fires_when_majority_brief(self):
        overrides = [
            _make_override(reason="x"),   # brief
            _make_override(reason="x"),   # brief
            _make_override(reason="x"),   # brief
        ]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert QualityFlag.BRIEF_REASON in profile.flags

    def test_brief_reason_flag_absent_when_minority_brief(self):
        overrides = [
            _make_override(reason="a" * 30),  # good
            _make_override(reason="a" * 30),  # good
            _make_override(reason="x"),        # brief
        ]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert QualityFlag.BRIEF_REASON not in profile.flags


# ---------------------------------------------------------------------------
# Query API
# ---------------------------------------------------------------------------

class TestQueryAPI:
    def test_get_flagged_actors_returns_flagged_only(self):
        bad = [_make_override(reason="x") for _ in range(_RUBBER_STAMP_MIN_DECISIONS)]
        good = [
            _make_override(
                actor_id="actor-good",
                reason="a" * 30,
            )
        ]
        store = _store_with_overrides(bad + good)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        flagged = monitor.get_flagged_actors()
        flagged_ids = {p.actor_id for p in flagged}
        assert "actor-001" in flagged_ids
        assert "actor-good" not in flagged_ids

    def test_get_low_reliability_actors_uses_threshold(self):
        # 6 brief reasons → score = 1.0 - (6 * 0.1) = 0.4 (below 0.5)
        overrides = [_make_override(reason="x") for _ in range(6)]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        low = monitor.get_low_reliability_actors(threshold=0.5)
        assert any(p.actor_id == "actor-001" for p in low)

    def test_generate_report_structure(self):
        override = _make_override()
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        report = monitor.generate_report()
        assert isinstance(report, QualityReport)
        d = report.to_dict()
        assert "generated_at" in d
        assert "total_actors" in d
        assert "flagged_actors" in d
        assert "low_reliability_actors" in d
        assert "actor_profiles" in d
        assert d["total_actors"] == 1

    def test_generate_report_flags_low_quality_actors(self):
        # 6 brief-reason approvals → score below 0.5
        overrides = [_make_override(reason="x") for _ in range(6)]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        report = monitor.generate_report()
        assert "actor-001" in report.low_reliability_actors

    def test_actor_profile_to_dict_shape(self):
        override = _make_override()
        store = _store_with_overrides([override])
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        d = profile.to_dict()
        assert d["actor_id"] == "actor-001"
        assert "total_decisions" in d
        assert "approvals" in d
        assert "rejections" in d
        assert "approval_rate" in d
        assert "reliability_score" in d
        assert "flags" in d
        assert isinstance(d["flags"], list)

    def test_approval_rate_computed_correctly(self):
        overrides = [
            _make_override(status=OverrideStatus.APPROVED, reason="a" * 30),
            _make_override(status=OverrideStatus.APPROVED, reason="a" * 30),
            _make_override(status=OverrideStatus.REJECTED, reason="a" * 30),
        ]
        store = _store_with_overrides(overrides)
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-001")
        assert abs(profile.approval_rate - (2 / 3)) < 0.0001
