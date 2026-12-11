"""
Executive Summary Scheduler — WQ-UNI-224
=========================================
Governed artifact — do not modify without architectural review.

Independent scheduler for standalone mode executive summary generation.
Uses the same aggregation pipeline as WQ-UNI-222 but runs a separate
generation cycle with its own cadence configuration.

Authority: WQ-UNI-224 §4.3
"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from src.protocols.runtime.reporting.schemas import (
    CadenceType,
    ReportCadence,
    ReportDeliveryConfig,
    DeliveryMechanism,
    TenantReportScope,
)
from src.protocols.runtime.reporting.cadence import should_fire_now, get_window
from src.protocols.runtime.reporting.aggregator import ReportAggregator
from src.protocols.runtime.reporting.executive_summary import (
    ExecutiveSummaryGenerator,
    ExecutiveSummaryHTMLRenderer,
    ExecutiveSummaryPDFRenderer,
    compute_content_hash,
)
from src.protocols.runtime.reporting.event_emitter import ExecutiveSummaryEventEmitter
from src.protocols.runtime.reporting.delivery_dispatcher import DeliveryDispatcher
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Registry file path
_DEFAULT_REGISTRY_PATH: Path = (
    Path(__file__).resolve().parents[3]
    / "runtime_state"
    / "executive_summary_registry.yaml"
)

_REGISTRY_TOP_KEY: str = "executive_summaries"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class ExecutiveSummarySchedulerError(RuntimeError):
    """Raised when the scheduler encounters an error."""


# ---------------------------------------------------------------------------
# Standalone subscription dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExecutiveSummarySubscription:
    """
    A standalone executive summary subscription.

    Attributes:
        subscription_id:    UUID v4
        org_id:            tenant identifier
        cadence:           ReportCadence spec
        delivery:          ReportDeliveryConfig spec
        enabled:           whether the subscription is active
        basis:             non-speculative grounding
        created_at:        ISO8601 UTC
    """
    subscription_id: str
    org_id: str
    cadence: ReportCadence
    delivery: ReportDeliveryConfig
    enabled: bool = True
    basis: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


# ---------------------------------------------------------------------------
# Registry loader/saver
# ---------------------------------------------------------------------------

def load_executive_summary_registry(
    path: Optional[Path] = None,
) -> List[ExecutiveSummarySubscription]:
    """Load executive summary subscriptions from yaml registry."""
    target = path if path is not None else _DEFAULT_REGISTRY_PATH

    if not target.exists():
        return []

    try:
        with open(target, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise ExecutiveSummarySchedulerError(f"Malformed yaml: {exc}") from exc

    if data is None:
        return []

    entries = data.get(_REGISTRY_TOP_KEY, [])
    if not isinstance(entries, list):
        raise ExecutiveSummarySchedulerError(f"{_REGISTRY_TOP_KEY} must be a list")

    subscriptions: List[ExecutiveSummarySubscription] = []
    for idx, entry in enumerate(entries):
        sub = _validate_subscription_entry(entry, idx)
        subscriptions.append(sub)

    return subscriptions


def _validate_subscription_entry(
    entry: Dict[str, Any],
    index: int,
) -> ExecutiveSummarySubscription:
    """Validate and construct ExecutiveSummarySubscription."""
    required = ("subscription_id", "org_id", "cadence", "delivery")
    for field_name in required:
        if field_name not in entry:
            raise ExecutiveSummarySchedulerError(
                f"executive_summary_registry[{index}] missing required field {field_name!r}"
            )

    # Parse cadence
    cadence_raw = entry.get("cadence", {})
    try:
        cadence = ReportCadence(
            cadence_type=cadence_raw.get("cadence_type", "monthly"),
            hour_utc=cadence_raw.get("hour_utc", 2),
            day_of_week=cadence_raw.get("day_of_week"),
            day_of_month=cadence_raw.get("day_of_month"),
            timezone=cadence_raw.get("timezone", "UTC"),
        )
    except (ValueError, TypeError) as exc:
        raise ExecutiveSummarySchedulerError(f"Invalid cadence: {exc}") from exc

    # Parse delivery
    delivery_raw = entry.get("delivery", {})
    try:
        delivery = ReportDeliveryConfig(
            mechanism=delivery_raw.get("mechanism", "email"),
            transport_id=delivery_raw.get("transport_id"),
            endpoint=delivery_raw.get("endpoint", ""),
            include_attachment=delivery_raw.get("include_attachment", False),
            retry_count=delivery_raw.get("retry_count", 2),
            retry_interval_seconds=delivery_raw.get("retry_interval_seconds", 300),
        )
    except (ValueError, TypeError) as exc:
        raise ExecutiveSummarySchedulerError(f"Invalid delivery: {exc}") from exc

    return ExecutiveSummarySubscription(
        subscription_id=entry["subscription_id"],
        org_id=entry["org_id"],
        cadence=cadence,
        delivery=delivery,
        enabled=entry.get("enabled", True),
        basis=entry.get("basis", ""),
        created_at=entry.get("created_at", datetime.now(timezone.utc).isoformat()),
    )


# ---------------------------------------------------------------------------
# ExecutiveSummaryScheduler
# ---------------------------------------------------------------------------

class ExecutiveSummaryScheduler:
    """
    Standalone scheduler for executive summary reports.

    Operates independently of WQ-UNI-222 scheduler. Fires subscriptions
    whose cadence matches the current instant.

    Orchestration per cycle:
      1. Load registry
      2. For each enabled subscription due to fire:
         a. Emit executive_summary_scheduled
         b. Aggregate via ReportAggregator (same as WQ-UNI-222)
         c. Format via ExecutiveSummaryGenerator
         d. Render HTML and PDF
         e. Dispatch via DeliveryDispatcher
         f. Emit executive_summary_delivered | executive_summary_delivery_failed

    Authority: WQ-UNI-224 §4.3
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        delivery_dispatcher: DeliveryDispatcher,
        *,
        registry_path: Optional[Path] = None,
        now_fn=None,
        event_id_fn=None,
    ) -> None:
        self._event_log = event_log
        self._dispatcher = delivery_dispatcher
        self._registry_path = registry_path or _DEFAULT_REGISTRY_PATH
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._event_id_fn = event_id_fn or (lambda: str(uuid.uuid4()))

    def tick(self) -> List[Dict[str, Any]]:
        """
        Fire all due executive summary subscriptions.

        Returns a list of dispatch results for observability.
        """
        subscriptions = load_executive_summary_registry(self._registry_path)

        results: List[Dict[str, Any]] = []

        for sub in subscriptions:
            if not sub.enabled:
                continue

            if not should_fire_now(sub.cadence, now_fn=self._now_fn):
                continue

            result = self._run_subscription(sub)
            results.append(result)

        return results

    def _run_subscription(
        self,
        sub: ExecutiveSummarySubscription,
    ) -> Dict[str, Any]:
        """Run a single executive summary subscription end-to-end."""
        trace_id = str(self._event_id_fn())
        turn_number = 0  # Background process

        # Build scope with region/jurisdiction
        # TODO: Wire to wq_uni_192:// resolver shim
        region = ""
        jurisdiction = ""

        try:
            scope = TenantReportScope(
                org_id=sub.org_id,
                region=region,
                jurisdiction=jurisdiction,
            )
        except ValueError as exc:
            return {
                "subscription_id": sub.subscription_id,
                "org_id": sub.org_id,
                "success": False,
                "error_detail": f"Jurisdiction binding failed: {exc}",
            }

        emitter = ExecutiveSummaryEventEmitter(
            event_log=self._event_log,
            trace_id=trace_id,
            turn_number=turn_number,
        )

        window_start, window_end = get_window(sub.cadence, now_fn=self._now_fn)
        scheduled_for = self._now_fn()

        # 1. Emit executive_summary_scheduled
        try:
            emitter.emit_executive_summary_scheduled(
                report_id=sub.subscription_id,
                org_id=sub.org_id,
                region=scope.region,
                jurisdiction=scope.jurisdiction,
                mode="standalone",
                cadence_dict={
                    "cadence_type": sub.cadence.cadence_type,
                    "hour_utc": sub.cadence.hour_utc,
                    "day_of_week": sub.cadence.day_of_week,
                    "day_of_month": sub.cadence.day_of_month,
                    "timezone": sub.cadence.timezone,
                },
                delivery_dict={
                    "mechanism": sub.delivery.mechanism,
                    "transport_id": sub.delivery.transport_id,
                    "endpoint": sub.delivery.endpoint,
                    "include_attachment": sub.delivery.include_attachment,
                    "retry_count": sub.delivery.retry_count,
                    "retry_interval_seconds": sub.delivery.retry_interval_seconds,
                },
                scheduled_for=scheduled_for,
            )
        except Exception as exc:
            return {
                "subscription_id": sub.subscription_id,
                "org_id": sub.org_id,
                "success": False,
                "error_detail": f"executive_summary_scheduled failed: {exc}",
            }

        # 2. Aggregate via ReportAggregator (same pipeline as WQ-UNI-222)
        t0 = time.perf_counter()
        aggregator = ReportAggregator(self._event_log, scope)

        try:
            compliance_posture = aggregator.build_compliance_posture_report(
                sub.cadence, sub.delivery
            )
            violation_summary = aggregator.build_violation_summary_report(
                sub.cadence, sub.delivery
            )
            exception_activity = aggregator.build_exception_activity_report(
                sub.cadence, sub.delivery
            )
            ownership_coverage = aggregator.build_ownership_coverage_report(
                sub.cadence, sub.delivery
            )
        except Exception as exc:
            return {
                "subscription_id": sub.subscription_id,
                "org_id": sub.org_id,
                "success": False,
                "error_detail": f"ReportAggregator failed: {exc}",
            }

        generation_time_ms = int((time.perf_counter() - t0) * 1000)

        # 3. Format via ExecutiveSummaryGenerator
        generator = ExecutiveSummaryGenerator(scope=scope, report_id=sub.subscription_id)

        try:
            exec_report = generator.format_report(
                compliance_posture=compliance_posture,
                violation_summary=violation_summary,
                exception_activity=exception_activity,
                ownership_coverage=ownership_coverage,
            )
        except Exception as exc:
            return {
                "subscription_id": sub.subscription_id,
                "org_id": sub.org_id,
                "success": False,
                "error_detail": f"ExecutiveSummaryGenerator failed: {exc}",
            }

        content_hash = compute_content_hash(exec_report)

        # 4. Emit executive_summary_generated
        try:
            emitter.emit_executive_summary_generated(
                report_id=exec_report.report_id,
                org_id=exec_report.org_id,
                region=exec_report.region,
                jurisdiction=exec_report.jurisdiction,
                mode="standalone",
                window_start=exec_report.window_start,
                window_end=exec_report.window_end,
                posture_score=exec_report.posture_score,
                risk_trend=exec_report.risk_trend,
                top_violation_count=len(exec_report.top_violations),
                regulatory_coverage_percent=exec_report.regulatory_coverage_percent,
                generation_time_ms=generation_time_ms,
                content_hash=content_hash,
            )
        except Exception as exc:
            return {
                "subscription_id": sub.subscription_id,
                "org_id": sub.org_id,
                "success": False,
                "error_detail": f"executive_summary_generated failed: {exc}",
            }

        # 5. Render HTML and PDF
        html_renderer = ExecutiveSummaryHTMLRenderer()
        pdf_renderer = ExecutiveSummaryPDFRenderer(html_renderer=html_renderer)

        html_content = html_renderer.render(exec_report)
        pdf_content, html_fallback = pdf_renderer.render(exec_report)

        # Emit render fallback event if PDF failed
        if html_fallback:
            try:
                emitter.emit_executive_summary_render_fallback(
                    report_id=exec_report.report_id,
                    org_id=exec_report.org_id,
                    render_error="PDF rendering unavailable",
                    delivered_format="html",
                )
            except Exception:
                pass  # Non-fatal

        # 6. Dispatch via DeliveryDispatcher
        # For now, dispatch the HTML version (PDF delivery would be added)
        delivery_payload = {
            "report": asdict(exec_report),
            "html": html_content,
            "html_fallback": html_fallback,
        }

        try:
            success, error_detail = self._dispatcher.dispatch_report(
                report_type="executive_summary",
                report_id=exec_report.report_id,
                redacted_payload=delivery_payload,
                delivery=sub.delivery,
                scope=scope,
                trace_id=trace_id,
                turn_number=turn_number,
                window_start=window_start,
                window_end=window_end,
            )
        except Exception as exc:
            success = False
            error_detail = str(exc)

        # 7. Emit executive_summary_delivered | executive_summary_delivery_failed
        delivered_at = self._now_fn()
        try:
            emitter.emit_executive_summary_delivered(
                report_id=exec_report.report_id,
                org_id=exec_report.org_id,
                region=exec_report.region,
                jurisdiction=exec_report.jurisdiction,
                delivery_mechanism=sub.delivery.mechanism,
                delivered_at=delivered_at,
                attempt_count=1,
                failed=not success,
            )
        except Exception as exc:
            error_detail = f"{error_detail or ''}; event emit failed: {exc}"

        return {
            "subscription_id": sub.subscription_id,
            "org_id": sub.org_id,
            "success": success,
            "error_detail": error_detail,
        }