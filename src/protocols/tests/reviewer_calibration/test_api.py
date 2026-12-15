"""WQ-UNI-3375 — calibration API tests (REQ-3375-5)."""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.rbac.permissions import RuntimeActionPermissions
from src.protocols.runtime.compliance.rbac.resolver import SharedCanonicalRoleResolver
from src.protocols.runtime.evf.reviewer_calibration.api import (
    CalibrationAuthorizationError,
    CalibrationLedgerAPI,
)
from src.protocols.runtime.evf.reviewer_calibration.engine import CalibrationEngine
from src.protocols.runtime.evf.reviewer_calibration.schema import (
    CalibrationState,
    EvidenceKind,
)
from src.protocols.runtime.evf.reviewer_calibration.store import ReviewerCalibrationStore


@pytest.fixture
def api():
    store = ReviewerCalibrationStore()
    perms = RuntimeActionPermissions(SharedCanonicalRoleResolver())
    engine = CalibrationEngine(store=store, stale_after_seconds=1000)
    return CalibrationLedgerAPI(store=store, permissions=perms, engine=engine)


def test_ingest_requires_write_permission(api):
    with pytest.raises(CalibrationAuthorizationError):
        api.ingest(
            actor_role="qa-tester",  # not in WRITE_REVIEWER_CALIBRATION
            reviewer_id="r1",
            decision_class="evf.admission",
            calibration_state=CalibrationState.CALIBRATED,
            evidence_kind=EvidenceKind.TRAINING,
            evidence_ref="ref",
        )


def test_ingest_then_evaluate_visible(api):
    entry = api.ingest(
        actor_role="architect",
        reviewer_id="r1",
        decision_class="evf.admission",
        calibration_state=CalibrationState.CALIBRATED,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref://t",
        notes="initial",
    )
    assert entry.recorded_by == "architect"
    eval_result = api.evaluate(
        actor_role="engineering",
        reviewer_id="r1",
        decision_class="evf.admission",
    )
    assert eval_result.state is CalibrationState.CALIBRATED


def test_ingest_with_explicit_recorded_at(api):
    ts = "2026-01-01T00:00:00+00:00"
    entry = api.ingest(
        actor_role="architect",
        reviewer_id="r1",
        decision_class="dc",
        calibration_state=CalibrationState.CALIBRATED,
        evidence_kind=EvidenceKind.PEER_REVIEW,
        evidence_ref="ref",
        recorded_at=ts,
        expires_at="2027-01-01T00:00:00+00:00",
    )
    assert entry.recorded_at == ts
    assert entry.expires_at == "2027-01-01T00:00:00+00:00"


def test_evaluate_requires_read_permission(api):
    # An invalid/unknown role resolves to nothing
    with pytest.raises(CalibrationAuthorizationError):
        api.evaluate(
            actor_role="nobody",
            reviewer_id="r1",
            decision_class="dc",
        )


def test_latest_returns_none_when_empty(api):
    result = api.latest(
        actor_role="engineering",
        reviewer_id="r1",
        decision_class="dc",
    )
    assert result is None


def test_latest_requires_read_permission(api):
    with pytest.raises(CalibrationAuthorizationError):
        api.latest(actor_role="nobody", reviewer_id="r1", decision_class="dc")


def test_latest_returns_appended_entry(api):
    api.ingest(
        actor_role="architect",
        reviewer_id="r1",
        decision_class="dc",
        calibration_state=CalibrationState.CALIBRATED,
        evidence_kind=EvidenceKind.TRAINING,
        evidence_ref="ref",
    )
    latest = api.latest(
        actor_role="engineering",
        reviewer_id="r1",
        decision_class="dc",
    )
    assert latest is not None
    assert latest.reviewer_id == "r1"


def test_default_engine_constructed_when_omitted():
    store = ReviewerCalibrationStore()
    perms = RuntimeActionPermissions(SharedCanonicalRoleResolver())
    api = CalibrationLedgerAPI(store=store, permissions=perms)
    result = api.evaluate(
        actor_role="engineering",
        reviewer_id="r1",
        decision_class="dc",
    )
    assert result.state is CalibrationState.UNTESTED
