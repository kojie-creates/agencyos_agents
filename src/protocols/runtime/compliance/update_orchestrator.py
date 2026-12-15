"""
Regulatory Update Ingestion & Response Orchestrator — WQ-389.

Composes existing compliance primitives into a unified regulatory update
response workflow:
  1. Ingest a new or updated framework record.
  2. Detect impacted rules.
  3. Emit a compliance notification.
  4. Create a PolicyReviewRequest with a deadline for policy review.
  5. Track overdue review requests (timeline enforcement).

Also supports drift-scanning: detect all stale frameworks and run the full
pipeline for each one.

Architecture constraints:
  - Constructor injection only. No module-level singletons.
  - Does NOT modify any existing runtime/ module.
  - All dataclasses are frozen and JSON-serializable.
  - PolicyReviewStore persists to runtime/data/policy_review_requests.json.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from .impact_detector import ImpactedRule, detect_impacted_rules
from .notification import ComplianceNotification, NotificationService
from .regulatory_drift import StaleFramework, get_stale_frameworks
from .regulatory_framework import RegulatoryFramework, RegulatoryFrameworkStore

_DEFAULT_REVIEW_STORE_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "policy_review_requests.json"
)


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PolicyReviewRequest:
    """
    A request for human policy review triggered by a regulatory framework update.

    Fields:
        review_id         — UUID string, unique identifier.
        framework_id      — The regulatory framework that triggered this review.
        framework_version — Version of the framework at time of trigger.
        impacted_rule_ids — Rule IDs identified as impacted by the update.
        triggered_at      — ISO8601 datetime when the review was created.
        deadline          — ISO8601 date by which review must be completed.
        status            — One of: "pending", "in_review", "resolved".
        notification_id   — Links to the ComplianceNotification emitted for this event.
    """

    review_id: str
    framework_id: str
    framework_version: str
    impacted_rule_ids: list[str]
    triggered_at: str
    deadline: str
    status: str  # "pending" | "in_review" | "resolved"
    notification_id: str


@dataclass(frozen=True)
class RegulatoryUpdateReport:
    """
    Full report for a single regulatory update processing run.

    Returned by process_framework_update() and scan_for_drift().
    """

    framework_id: str
    stale_reason: str  # "never_set" | "expired" | "new_version" | "ingest"
    impacted_rule_count: int
    review_request: PolicyReviewRequest
    notification: ComplianceNotification
    processed_at: str


# ---------------------------------------------------------------------------
# PolicyReviewStore
# ---------------------------------------------------------------------------


class PolicyReviewStore:
    """
    Persistent store for PolicyReviewRequest records.

    Persists to runtime/data/policy_review_requests.json.
    Thread-safety: not guaranteed — single-process use only.
    """

    def __init__(self, data_path: Path = _DEFAULT_REVIEW_STORE_PATH) -> None:
        self._path = data_path
        self._records: dict[str, dict[str, Any]] = {}
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def put(self, request: PolicyReviewRequest) -> None:
        """Persist a new or updated PolicyReviewRequest."""
        self._records[request.review_id] = asdict(request)
        self._save()

    def get(self, review_id: str) -> PolicyReviewRequest | None:
        """Return the request for review_id, or None if not found."""
        raw = self._records.get(review_id)
        if raw is None:
            return None
        return PolicyReviewRequest(**raw)

    def list_pending(self) -> list[PolicyReviewRequest]:
        """Return all requests with status 'pending' or 'in_review', oldest first."""
        results = [
            PolicyReviewRequest(**r)
            for r in self._records.values()
            if r.get("status") in ("pending", "in_review")
        ]
        return sorted(results, key=lambda r: r.triggered_at)

    def list_all(self) -> list[PolicyReviewRequest]:
        """Return all requests in triggered_at order."""
        results = [PolicyReviewRequest(**r) for r in self._records.values()]
        return sorted(results, key=lambda r: r.triggered_at)

    def update_status(self, review_id: str, status: str) -> PolicyReviewRequest:
        """
        Update the status of a PolicyReviewRequest.

        Args:
            review_id: ID of the request to update.
            status:    New status string ("pending", "in_review", or "resolved").

        Returns:
            Updated PolicyReviewRequest.

        Raises:
            KeyError: if review_id is not found.
        """
        existing = self._records.get(review_id)
        if existing is None:
            raise KeyError(f"review_id not found: {review_id!r}")
        updated_dict = dict(existing)
        updated_dict["status"] = status
        updated = PolicyReviewRequest(**updated_dict)
        self._records[review_id] = asdict(updated)
        self._save()
        return updated

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._records = raw.get("reviews", {})
        except (json.JSONDecodeError, KeyError):
            pass

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"reviews": self._records}
        self._path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )


# ---------------------------------------------------------------------------
# RegulatoryUpdateOrchestrator
# ---------------------------------------------------------------------------


class RegulatoryUpdateOrchestrator:
    """
    Orchestrates the full regulatory update response pipeline.

    Composes:
      - RegulatoryFrameworkStore  (ingestion and current-state queries)
      - get_stale_frameworks      (drift detection)
      - detect_impacted_rules     (impact analysis)
      - NotificationService       (compliance notifications)
      - PolicyReviewStore         (review request lifecycle)

    Does NOT call ApprovalWorkflow directly — it creates PolicyReviewRequests
    that inform human reviewers which rules require a new DRAFT version.
    Rule lifecycle transitions (DRAFT → APPROVED → ACTIVE) remain the
    responsibility of the ApprovalWorkflow and are initiated outside this module.

    Constructor args:
        framework_store:      RegulatoryFrameworkStore instance.
        rules_registry:       dict[str, Rule] — e.g. GAP_TAXONOMY_RULES.
        notification_service: NotificationService instance.
        review_store:         PolicyReviewStore instance.
        review_window_days:   Days from triggered_at until the review deadline.
                              Default: 30.
    """

    def __init__(
        self,
        framework_store: RegulatoryFrameworkStore,
        rules_registry: dict[str, Any],
        notification_service: NotificationService,
        review_store: PolicyReviewStore,
        review_window_days: int = 30,
    ) -> None:
        self._framework_store = framework_store
        self._rules_registry = rules_registry
        self._notification_service = notification_service
        self._review_store = review_store
        self._review_window_days = review_window_days

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def process_framework_update(
        self,
        framework: RegulatoryFramework,
        stale_reason: str = "new_version",
    ) -> RegulatoryUpdateReport:
        """
        Run the full regulatory update response pipeline for a single framework.

        Steps:
          1. Ingest the framework record into the framework store.
          2. Detect all rules impacted by this framework.
          3. Emit a compliance notification.
          4. Create and persist a PolicyReviewRequest with a review deadline.
          5. Return a RegulatoryUpdateReport.

        Args:
            framework:    The regulatory framework to ingest and process.
            stale_reason: Reason label for the report. Default: "new_version".
                          Set to "never_set" or "expired" when called from
                          scan_for_drift().

        Returns:
            RegulatoryUpdateReport summarising the full processing run.
        """
        # Step 1: ingest
        self._framework_store.ingest(framework)

        # Step 2: impact detection
        impacted: list[ImpactedRule] = detect_impacted_rules(
            framework.framework_id,
            self._framework_store,
            self._rules_registry,
        )

        # Step 3: notification
        notification: ComplianceNotification = self._notification_service.notify(
            framework_id=framework.framework_id,
            version=framework.version,
            impacted_rules=impacted,
        )

        # Step 4: policy review request
        now = datetime.now(timezone.utc)
        triggered_at = now.isoformat()
        deadline = (now.date() + timedelta(days=self._review_window_days)).isoformat()

        review_request = PolicyReviewRequest(
            review_id=str(uuid.uuid4()),
            framework_id=framework.framework_id,
            framework_version=framework.version,
            impacted_rule_ids=[r.rule_id for r in impacted],
            triggered_at=triggered_at,
            deadline=deadline,
            status="pending",
            notification_id=notification.notification_id,
        )
        self._review_store.put(review_request)

        # Step 5: report
        return RegulatoryUpdateReport(
            framework_id=framework.framework_id,
            stale_reason=stale_reason,
            impacted_rule_count=len(impacted),
            review_request=review_request,
            notification=notification,
            processed_at=triggered_at,
        )

    def scan_for_drift(
        self,
        now: Optional[datetime] = None,
    ) -> list[RegulatoryUpdateReport]:
        """
        Detect all stale frameworks and run the full update pipeline for each.

        A framework is stale when its expires_at has passed or was never set.
        For each stale framework, process_framework_update() is called with
        the framework's current record and the stale reason from drift detection.

        Args:
            now: Reference datetime (UTC). Defaults to datetime.now(UTC).

        Returns:
            List of RegulatoryUpdateReport, one per stale framework.
        """
        stale_list: list[StaleFramework] = get_stale_frameworks(
            self._framework_store, now=now
        )
        reports: list[RegulatoryUpdateReport] = []

        for stale in stale_list:
            current = self._framework_store.get_current(stale.framework_id)
            if current is None:
                continue
            report = self.process_framework_update(
                framework=current,
                stale_reason=stale.reason,
            )
            reports.append(report)

        return reports

    def get_overdue_reviews(
        self,
        now: Optional[datetime] = None,
    ) -> list[PolicyReviewRequest]:
        """
        Return all pending/in-review requests whose deadline has passed.

        Args:
            now: Reference datetime (UTC). Defaults to datetime.now(UTC).

        Returns:
            List of overdue PolicyReviewRequests sorted by deadline (earliest first).
        """
        if now is None:
            now = datetime.now(timezone.utc)
        today = now.date()

        overdue = [
            r
            for r in self._review_store.list_pending()
            if _parse_date(r.deadline) < today
        ]
        return sorted(overdue, key=lambda r: r.deadline)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_date(date_str: str):
    """Parse an ISO8601 date string (YYYY-MM-DD) to a date object."""
    from datetime import date
    return date.fromisoformat(date_str[:10])
