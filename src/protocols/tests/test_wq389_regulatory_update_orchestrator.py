"""
Tests for WQ-389 — Regulatory Update Ingestion & Response System.

Success criteria:
  1. System adapts to regulatory changes proactively.
  2. Compliance drift is minimized.

Covers:
  - process_framework_update: full pipeline (ingest, impact detect, notify,
    policy review request creation).
  - scan_for_drift: stale frameworks are processed automatically.
  - get_overdue_reviews: deadline tracking surfaces overdue policy reviews.
  - update_status: review lifecycle (pending → in_review → resolved).
"""
from __future__ import annotations

import json
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.regulatory_framework import (
    RegulatoryFramework,
    RegulatoryFrameworkStore,
)
from src.protocols.runtime.compliance.notification import NotificationService
from src.protocols.runtime.compliance.update_orchestrator import (
    PolicyReviewRequest,
    PolicyReviewStore,
    RegulatoryUpdateOrchestrator,
    RegulatoryUpdateReport,
)


# ---------------------------------------------------------------------------
# Fixtures & helpers
# ---------------------------------------------------------------------------


def _make_framework_store(tmp_path: Path, frameworks: list[dict] | None = None) -> RegulatoryFrameworkStore:
    data_file = tmp_path / "regulatory_frameworks.json"
    raw = {"current": {}, "history": {}}
    if frameworks:
        for f in frameworks:
            raw["current"][f["framework_id"]] = f
    data_file.write_text(json.dumps(raw), encoding="utf-8")
    return RegulatoryFrameworkStore(data_path=data_file)


def _make_notification_service(tmp_path: Path) -> NotificationService:
    return NotificationService(data_path=tmp_path / "notifications.json")


def _make_review_store(tmp_path: Path) -> PolicyReviewStore:
    return PolicyReviewStore(data_path=tmp_path / "policy_review_requests.json")


def _make_framework(
    framework_id: str = "fw-test",
    version: str = "2.0",
    expires_at: str | None = None,
) -> RegulatoryFramework:
    return RegulatoryFramework(
        framework_id=framework_id,
        name=f"Test Framework {framework_id}",
        version=version,
        effective_date="2026-01-01",
        ingested_at="2026-04-13T00:00:00+00:00",
        expires_at=expires_at,
    )


def _make_orchestrator(
    tmp_path: Path,
    rules_registry: dict | None = None,
    review_window_days: int = 30,
    frameworks: list[dict] | None = None,
):
    fw_store = _make_framework_store(tmp_path, frameworks)
    notif_service = _make_notification_service(tmp_path)
    review_store = _make_review_store(tmp_path)
    return (
        RegulatoryUpdateOrchestrator(
            framework_store=fw_store,
            rules_registry=rules_registry or {},
            notification_service=notif_service,
            review_store=review_store,
            review_window_days=review_window_days,
        ),
        fw_store,
        review_store,
        notif_service,
    )


# ---------------------------------------------------------------------------
# process_framework_update
# ---------------------------------------------------------------------------


def test_process_framework_update_returns_report(tmp_path):
    """process_framework_update returns a RegulatoryUpdateReport."""
    orchestrator, _, _, _ = _make_orchestrator(tmp_path)
    fw = _make_framework()
    report = orchestrator.process_framework_update(fw)
    assert isinstance(report, RegulatoryUpdateReport)
    assert report.framework_id == "fw-test"
    assert report.stale_reason == "new_version"


def test_process_framework_update_ingests_framework(tmp_path):
    """process_framework_update persists the framework to the store."""
    orchestrator, fw_store, _, _ = _make_orchestrator(tmp_path)
    fw = _make_framework(framework_id="fw-ingest")
    orchestrator.process_framework_update(fw)
    stored = fw_store.get_current("fw-ingest")
    assert stored is not None
    assert stored.framework_id == "fw-ingest"
    assert stored.version == "2.0"


def test_process_framework_update_creates_notification(tmp_path):
    """process_framework_update emits a ComplianceNotification."""
    orchestrator, _, _, notif_service = _make_orchestrator(tmp_path)
    fw = _make_framework()
    orchestrator.process_framework_update(fw)
    notifications = notif_service.get_pending()
    assert len(notifications) == 1
    assert notifications[0].framework_id == "fw-test"


def test_process_framework_update_creates_review_request(tmp_path):
    """process_framework_update creates a PolicyReviewRequest with status=pending."""
    orchestrator, _, review_store, _ = _make_orchestrator(tmp_path)
    fw = _make_framework()
    report = orchestrator.process_framework_update(fw)
    review = review_store.get(report.review_request.review_id)
    assert review is not None
    assert review.status == "pending"
    assert review.framework_id == "fw-test"
    assert review.framework_version == "2.0"


def test_process_framework_update_deadline_set(tmp_path):
    """PolicyReviewRequest deadline is set to triggered_at + review_window_days."""
    orchestrator, _, review_store, _ = _make_orchestrator(tmp_path, review_window_days=14)
    fw = _make_framework()
    report = orchestrator.process_framework_update(fw)
    review = review_store.get(report.review_request.review_id)
    # deadline should be 14 days after triggered_at
    from datetime import date, timedelta
    triggered_date = date.fromisoformat(review.triggered_at[:10])
    expected_deadline = (triggered_date + timedelta(days=14)).isoformat()
    assert review.deadline == expected_deadline


def test_process_framework_update_notification_linkage(tmp_path):
    """review_request.notification_id matches the emitted notification."""
    orchestrator, _, review_store, notif_service = _make_orchestrator(tmp_path)
    fw = _make_framework()
    report = orchestrator.process_framework_update(fw)
    review = review_store.get(report.review_request.review_id)
    notifications = notif_service.get_pending()
    assert review.notification_id == notifications[0].notification_id


def test_process_framework_update_with_impacted_rules(tmp_path):
    """Impacted rules are recorded in the review request and notification."""
    from src.protocols.runtime.rule_engine.evaluation import Rule, RuleCondition
    # A rule whose source_governance references our framework
    rule = Rule(
        rule_id="GOV-R-TEST",
        rule_version="1.0.0",
        rule_name="Test Rule",
        definition="Test",
        condition=RuleCondition(field="x", operator="equals", value="y"),
        source_governance="fw-with-rules",
        created_date="2026-01-01T00:00:00Z",
        updated_date="2026-01-01T00:00:00Z",
    )
    registry = {"GOV-R-TEST": rule}
    orchestrator, _, review_store, notif_service = _make_orchestrator(
        tmp_path, rules_registry=registry
    )
    fw = _make_framework(framework_id="fw-with-rules")
    report = orchestrator.process_framework_update(fw)
    assert report.impacted_rule_count == 1
    review = review_store.get(report.review_request.review_id)
    assert "GOV-R-TEST" in review.impacted_rule_ids
    notifications = notif_service.get_pending()
    assert "GOV-R-TEST" in notifications[0].impacted_rule_ids


# ---------------------------------------------------------------------------
# scan_for_drift
# ---------------------------------------------------------------------------


def test_scan_for_drift_processes_stale_frameworks(tmp_path):
    """scan_for_drift detects and processes stale frameworks automatically."""
    stale_fw_dict = {
        "framework_id": "fw-stale",
        "name": "Stale Framework",
        "version": "1.0",
        "effective_date": "2024-01-01",
        "ingested_at": "2024-01-01T00:00:00+00:00",
        "source_url": None,
        "expires_at": None,           # never_set → stale
        "last_validated_at": None,
        "dispute_id": None,
        "revalidation_triggered_at": None,
    }
    orchestrator, _, review_store, _ = _make_orchestrator(
        tmp_path, frameworks=[stale_fw_dict]
    )
    now = datetime(2026, 4, 13, tzinfo=timezone.utc)
    reports = orchestrator.scan_for_drift(now=now)
    assert len(reports) == 1
    assert reports[0].framework_id == "fw-stale"
    assert reports[0].stale_reason == "never_set"
    # Review request must have been created
    pending = review_store.list_pending()
    assert len(pending) == 1
    assert pending[0].framework_id == "fw-stale"


def test_scan_for_drift_skips_valid_frameworks(tmp_path):
    """scan_for_drift does not process frameworks with a future expiry."""
    valid_fw_dict = {
        "framework_id": "fw-valid",
        "name": "Valid Framework",
        "version": "1.0",
        "effective_date": "2024-01-01",
        "ingested_at": "2024-01-01T00:00:00+00:00",
        "source_url": None,
        "expires_at": "2027-01-01",   # future — not stale
        "last_validated_at": None,
        "dispute_id": None,
        "revalidation_triggered_at": None,
    }
    orchestrator, _, review_store, _ = _make_orchestrator(
        tmp_path, frameworks=[valid_fw_dict]
    )
    now = datetime(2026, 4, 13, tzinfo=timezone.utc)
    reports = orchestrator.scan_for_drift(now=now)
    assert reports == []
    assert review_store.list_pending() == []


def test_scan_for_drift_multiple_stale(tmp_path):
    """scan_for_drift returns one report per stale framework."""
    stale1 = {
        "framework_id": "fw-a", "name": "A", "version": "1.0",
        "effective_date": "2024-01-01", "ingested_at": "2024-01-01T00:00:00+00:00",
        "source_url": None, "expires_at": None, "last_validated_at": None,
        "dispute_id": None, "revalidation_triggered_at": None,
    }
    stale2 = {
        "framework_id": "fw-b", "name": "B", "version": "1.0",
        "effective_date": "2024-01-01", "ingested_at": "2024-01-01T00:00:00+00:00",
        "source_url": None, "expires_at": "2025-01-01", "last_validated_at": None,
        "dispute_id": None, "revalidation_triggered_at": None,
    }
    orchestrator, _, review_store, _ = _make_orchestrator(
        tmp_path, frameworks=[stale1, stale2]
    )
    now = datetime(2026, 4, 13, tzinfo=timezone.utc)
    reports = orchestrator.scan_for_drift(now=now)
    assert len(reports) == 2
    ids = {r.framework_id for r in reports}
    assert ids == {"fw-a", "fw-b"}


# ---------------------------------------------------------------------------
# get_overdue_reviews
# ---------------------------------------------------------------------------


def test_get_overdue_reviews_returns_past_deadline(tmp_path):
    """get_overdue_reviews returns requests whose deadline has passed."""
    orchestrator, _, review_store, _ = _make_orchestrator(tmp_path, review_window_days=1)
    fw = _make_framework()
    orchestrator.process_framework_update(fw)
    # Advance reference time well past the 1-day window
    future = datetime(2027, 1, 1, tzinfo=timezone.utc)
    overdue = orchestrator.get_overdue_reviews(now=future)
    assert len(overdue) == 1
    assert overdue[0].framework_id == "fw-test"


def test_get_overdue_reviews_excludes_future_deadline(tmp_path):
    """get_overdue_reviews does not include requests with future deadlines."""
    orchestrator, _, _, _ = _make_orchestrator(tmp_path, review_window_days=30)
    fw = _make_framework()
    orchestrator.process_framework_update(fw)
    # Reference time is same as triggered_at — deadline is 30 days away
    now = datetime(2026, 4, 13, tzinfo=timezone.utc)
    overdue = orchestrator.get_overdue_reviews(now=now)
    assert overdue == []


def test_get_overdue_reviews_excludes_resolved(tmp_path):
    """Resolved reviews are not returned as overdue even if past deadline."""
    orchestrator, _, review_store, _ = _make_orchestrator(tmp_path, review_window_days=1)
    fw = _make_framework()
    report = orchestrator.process_framework_update(fw)
    review_store.update_status(report.review_request.review_id, "resolved")
    future = datetime(2027, 1, 1, tzinfo=timezone.utc)
    overdue = orchestrator.get_overdue_reviews(now=future)
    assert overdue == []


# ---------------------------------------------------------------------------
# PolicyReviewStore — status lifecycle
# ---------------------------------------------------------------------------


def test_update_status_pending_to_in_review(tmp_path):
    """Status can be advanced from pending to in_review."""
    review_store = _make_review_store(tmp_path)
    review = PolicyReviewRequest(
        review_id=str(uuid.uuid4()),
        framework_id="fw-x",
        framework_version="1.0",
        impacted_rule_ids=[],
        triggered_at="2026-04-13T00:00:00+00:00",
        deadline="2026-05-13",
        status="pending",
        notification_id=str(uuid.uuid4()),
    )
    review_store.put(review)
    updated = review_store.update_status(review.review_id, "in_review")
    assert updated.status == "in_review"
    assert review_store.get(review.review_id).status == "in_review"


def test_update_status_to_resolved(tmp_path):
    """Status can be advanced to resolved; resolved items leave list_pending."""
    review_store = _make_review_store(tmp_path)
    review = PolicyReviewRequest(
        review_id=str(uuid.uuid4()),
        framework_id="fw-y",
        framework_version="1.0",
        impacted_rule_ids=[],
        triggered_at="2026-04-13T00:00:00+00:00",
        deadline="2026-05-13",
        status="pending",
        notification_id=str(uuid.uuid4()),
    )
    review_store.put(review)
    review_store.update_status(review.review_id, "resolved")
    assert review_store.list_pending() == []
    assert review_store.list_all()[0].status == "resolved"


def test_update_status_unknown_id_raises(tmp_path):
    """update_status raises KeyError for unknown review_id."""
    review_store = _make_review_store(tmp_path)
    with pytest.raises(KeyError):
        review_store.update_status("does-not-exist", "resolved")


# ---------------------------------------------------------------------------
# Persistence round-trip
# ---------------------------------------------------------------------------


def test_policy_review_store_persistence(tmp_path):
    """PolicyReviewStore persists and reloads records correctly."""
    data_file = tmp_path / "reviews.json"
    store1 = PolicyReviewStore(data_path=data_file)
    review = PolicyReviewRequest(
        review_id="rev-001",
        framework_id="fw-z",
        framework_version="3.0",
        impacted_rule_ids=["GOV-R001"],
        triggered_at="2026-04-13T00:00:00+00:00",
        deadline="2026-05-13",
        status="pending",
        notification_id="notif-001",
    )
    store1.put(review)

    # Re-open from same file
    store2 = PolicyReviewStore(data_path=data_file)
    loaded = store2.get("rev-001")
    assert loaded is not None
    assert loaded.framework_id == "fw-z"
    assert loaded.impacted_rule_ids == ["GOV-R001"]
    assert loaded.status == "pending"
