"""
Report Scheduler — WQ-UNI-222
=============================
Governed artifact — do not modify without architectural review.

Crontab-style scheduler that fires scheduled report subscriptions at their
configured intervals. For each due subscription it orchestrates:
  1. emit report_scheduled event
  2. aggregate raw report data
  3. apply redaction pipeline (WQ-UNI-194)
  4. dispatch via DeliveryDispatcher
  5. emit report_delivered | report_delivery_failed event

Authority: WQ-UNI-222 §9
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from src.protocols.runtime.reporting.schemas import (
    ReportType,
    ReportCadence,
    ReportDeliveryConfig,
    ScheduledReportSubscription,
    TenantReportScope,
    DeliveryMechanism,
)
from src.protocols.runtime.reporting.cadence import should_fire_now, get_window
from src.protocols.runtime.reporting.aggregator import ReportAggregator
from src.protocols.runtime.reporting.redaction_pipeline import RedactionPipeline
from src.protocols.runtime.reporting.delivery_dispatcher import DeliveryDispatcher
from src.protocols.runtime.reporting.event_emitter import (
    ReportEventEmitter,
    ExecutiveSummaryEventEmitter,
)
from src.protocols.runtime.reporting.executive_summary import (
    ExecutiveSummaryGenerator,
    ExecutiveSummaryHTMLRenderer,
    ExecutiveSummaryPDFRenderer,
    ExecutiveSummaryGenerationError,
    compute_content_hash,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, ImmutableLogError


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Registry file path per WQ-UNI-222 §9.2
_DEFAULT_REGISTRY_PATH: Path = (
    Path(__file__).resolve().parents[3]
    / "runtime_state"
    / "scheduled_report_registry.yaml"
)

_REGISTRY_TOP_KEY: str = "scheduled_reports"

# Required subscription fields
_REQUIRED_SUBSCRIPTION_FIELDS: Tuple[str, ...] = (
    "report_id",
    "org_id",
    "report_type",
    "cadence",
    "delivery",
    "enabled",
    "basis",
)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class SchedulerError(RuntimeError):
    """Raised when the scheduler encounters an error."""


class RegistryLoadError(SchedulerError):
    """Raised when the registry file cannot be loaded."""


# ---------------------------------------------------------------------------
# Registry loader
# ---------------------------------------------------------------------------

def _is_speculative(value: str) -> bool:
    """Return True when value contains speculative-language markers."""
    if not value:
        return True
    lowered = value.lower()
    patterns = (
        "derived from", "inferred", "assumed", "likely",
        "presumed", "probably", "default owner", "fallback", "submitter"
    )
    return any(p in lowered for p in patterns)


def _validate_subscription(entry: Dict[str, Any], index: int) -> ScheduledReportSubscription:
    """Validate and construct a ScheduledReportSubscription from a registry entry."""
    for required in _REQUIRED_SUBSCRIPTION_FIELDS:
        if required not in entry:
            raise RegistryLoadError(
                f"scheduled_report_registry[{index}] missing required field {required!r}"
            )

    report_id = entry["report_id"]
    org_id = entry["org_id"]
    report_type = entry["report_type"]
    enabled = entry["enabled"]
    basis = entry["basis"]

    if not isinstance(report_id, str) or not report_id.strip():
        raise RegistryLoadError(f"report_id must be non-empty string; got {report_id!r}")
    if not isinstance(org_id, str) or not org_id.strip():
        raise RegistryLoadError(f"org_id must be non-empty string; got {org_id!r}")
    if report_type not in (t.value for t in ReportType):
        raise RegistryLoadError(f"report_type {report_type!r} not in ReportType")
    if not isinstance(enabled, bool):
        raise RegistryLoadError(f"enabled must be bool; got {type(enabled).__name__}")
    if not isinstance(basis, str) or not basis.strip():
        raise RegistryLoadError(f"basis must be non-empty string; got {basis!r}")
    if _is_speculative(basis):
        raise RegistryLoadError(
            f"basis contains speculative language: {basis!r}"
        )

    # Parse cadence
    cadence_raw = entry.get("cadence", {})
    try:
        cadence = ReportCadence(
            cadence_type=cadence_raw.get("cadence_type", "daily"),
            hour_utc=cadence_raw.get("hour_utc", 2),
            day_of_week=cadence_raw.get("day_of_week"),
            day_of_month=cadence_raw.get("day_of_month"),
            timezone=cadence_raw.get("timezone", "UTC"),
        )
    except (ValueError, TypeError) as exc:
        raise RegistryLoadError(f"Invalid cadence in registry[{index}]: {exc}") from exc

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
        raise RegistryLoadError(f"Invalid delivery in registry[{index}]: {exc}") from exc

    # region/jurisdiction must come from somewhere — read from customer config
    # via the wq_uni_192:// resolver shim. We require them in the entry or
    # look them up from the customer bindings.
    region = entry.get("region", "") or _resolve_customer_region(org_id)
    jurisdiction = entry.get("jurisdiction", "") or _resolve_customer_jurisdiction(org_id)

    if not region or not jurisdiction:
        raise RegistryLoadError(
            f"org_id {org_id!r} has no region/jurisdiction binding; "
            f"WQ-UNI-204 requires these for every scheduled report. "
            f"region={region!r}, jurisdiction={jurisdiction!r}"
        )

    return ScheduledReportSubscription(
        report_id=report_id,
        org_id=org_id,
        report_type=report_type,
        cadence=cadence,
        delivery=delivery,
        enabled=enabled,
        basis=basis,
        created_at=entry.get("created_at", datetime.now(timezone.utc).isoformat()),
    )


def _resolve_customer_region(org_id: str) -> str:
    """
    Resolve a tenant's region from customer bindings.

    Placeholder — delegates to wq_uni_192:// resolver shim.
    Returns empty string if unresolved.

    TODO (WQ-UNI-192): Wire to wq_uni_192:// resolver shim once that ticket
    is implemented. Until then, callers must handle empty-string returns.
    """
    return ""


def _resolve_customer_jurisdiction(org_id: str) -> str:
    """
    Resolve a tenant's jurisdiction from customer bindings.

    Placeholder — delegates to wq_uni_192:// resolver shim.
    Returns empty string if unresolved.

    TODO (WQ-UNI-192): Wire to wq_uni_192:// resolver shim once that ticket
    is implemented. Until then, callers must handle empty-string returns.
    """
    return ""


def load_scheduled_report_registry(
    path: Optional[Path] = None,
) -> List[ScheduledReportSubscription]:
    """
    Load the scheduled report registry from yaml.

    Returns a list of validated ScheduledReportSubscription objects.

    Raises RegistryLoadError on missing file, malformed yaml, missing fields,
    speculative basis language, or missing region/jurisdiction binding.
    """
    target = path if path is not None else _DEFAULT_REGISTRY_PATH

    if not target.exists():
        # Empty registry is a valid template state
        return []

    try:
        with open(target, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise RegistryLoadError(f"Malformed yaml in registry file: {exc}") from exc

    if data is None:
        return []

    if not isinstance(data, dict):
        raise RegistryLoadError("Registry file must contain a mapping at top level")

    entries_raw = data.get(_REGISTRY_TOP_KEY, [])
    if not isinstance(entries_raw, list):
        raise RegistryLoadError(f"{_REGISTRY_TOP_KEY} must be a list")

    subscriptions: List[ScheduledReportSubscription] = []
    for idx, entry in enumerate(entries_raw):
        sub = _validate_subscription(entry, idx)
        subscriptions.append(sub)

    return subscriptions


def save_scheduled_report_registry(
    subscriptions: List[ScheduledReportSubscription],
    path: Optional[Path] = None,
) -> None:
    """
    Save the scheduled report registry to yaml.

    Serializes all subscriptions to the registry file.
    Used for registry updates (add/remove/enable/disable subscriptions).
    """
    target = path if path is not None else _DEFAULT_REGISTRY_PATH

    entries: List[Dict[str, Any]] = []
    for sub in subscriptions:
        entry: Dict[str, Any] = {
            "report_id": sub.report_id,
            "org_id": sub.org_id,
            "report_type": sub.report_type,
            "enabled": sub.enabled,
            "basis": sub.basis,
            "created_at": sub.created_at,
            "cadence": {
                "cadence_type": sub.cadence.cadence_type,
                "hour_utc": sub.cadence.hour_utc,
                "day_of_week": sub.cadence.day_of_week,
                "day_of_month": sub.cadence.day_of_month,
                "timezone": sub.cadence.timezone,
            },
            "delivery": {
                "mechanism": sub.delivery.mechanism,
                "transport_id": sub.delivery.transport_id,
                "endpoint": sub.delivery.endpoint,
                "include_attachment": sub.delivery.include_attachment,
                "retry_count": sub.delivery.retry_count,
                "retry_interval_seconds": sub.delivery.retry_interval_seconds,
            },
        }
        entries.append(entry)

    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        yaml.safe_dump({_REGISTRY_TOP_KEY: entries}, fh, indent=2, sort_keys=False)


# ---------------------------------------------------------------------------
# ReportScheduler
# ---------------------------------------------------------------------------

class ReportScheduler:
    """
    Crontab-style scheduler for scheduled compliance reports.

    Processes all enabled subscriptions from the registry and fires those
    whose cadence matches the current instant.

    Orchestration per cycle:
      1. Load registry
      2. For each enabled subscription due to fire:
         a. Emit report_scheduled event
         b. Build raw report via ReportAggregator
         c. Apply RedactionPipeline (WQ-UNI-194)
         d. Dispatch via DeliveryDispatcher
         e. Emit report_delivered | report_delivery_failed event

    All audit events carry region + jurisdiction binding per WQ-UNI-204.
    No unspecific jurisdiction bucket.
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
        Fire all due scheduled reports.

        Called by the scheduler loop on each tick. Returns a list of
        dispatch results for observability.

        Returns
        -------
        List[Dict[str, Any]]
            Each dict contains: report_id, org_id, report_type, success, error_detail
        """
        subscriptions = load_scheduled_report_registry(self._registry_path)

        results: List[Dict[str, Any]] = []

        for sub in subscriptions:
            if not sub.enabled:
                continue

            if not should_fire_now(sub.cadence, now_fn=self._now_fn):
                continue

            result = self._run_subscription(sub)
            results.append(result)

        return results

    def _run_subscription(self, sub: ScheduledReportSubscription) -> Dict[str, Any]:
        """
        Run a single scheduled report subscription end-to-end.

        Returns a result dict for observability.
        """
        trace_id = str(self._event_id_fn())
        turn_number = 0  # Scheduler is a background process; turn_number=0

        region = sub.delivery.endpoint  # placeholder — will come from scope
        jurisdiction = ""  # resolved at scope creation

        # Resolve region/jurisdiction for this org.
        # TODO: Wire to wq_uni_192:// resolver shim (see WQ-UNI-192).
        #       Until then, fail-closed — empty region/jurisdiction raises
        #       ImmutableLogError per design contract §8 ("fail closed").
        region = ""
        jurisdiction = ""
        try:
            scope = TenantReportScope(
                org_id=sub.org_id,
                region=region,
                jurisdiction=jurisdiction,
            )
        except ValueError as exc:
            # Per WQ-UNI-222: fail closed — raise ImmutableLogError so the
            # scheduler halts with an audited fatal event, not a silent skip.
            raise ImmutableLogError(
                f"WQ-UNI-204 jurisdiction boundary violation: "
                f"region={region!r} jurisdiction={jurisdiction!r} required for "
                f"scheduled report for org_id {sub.org_id!r}. "
                f"TenantReportScope rejected: {exc}"
            ) from exc

        emitter = ReportEventEmitter(
            event_log=self._event_log,
            trace_id=trace_id,
            turn_number=turn_number,
        )

        window_start, window_end = get_window(sub.cadence, now_fn=self._now_fn)
        scheduled_for = self._now_fn()

        # 1. Emit report_scheduled
        try:
            emitter.emit_report_scheduled(
                report_id=sub.report_id,
                org_id=sub.org_id,
                region=scope.region,
                jurisdiction=scope.jurisdiction,
                report_type=sub.report_type,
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
                "report_id": sub.report_id,
                "org_id": sub.org_id,
                "report_type": sub.report_type,
                "success": False,
                "error_detail": f"report_scheduled event failed: {exc}",
            }

        # 2. Aggregate raw report
        import time
        t0 = time.perf_counter()

        aggregator = ReportAggregator(self._event_log, scope)

        try:
            if sub.report_type == ReportType.COMPLIANCE_POSTURE.value:
                raw_report = aggregator.build_compliance_posture_report(
                    sub.cadence, sub.delivery
                )
            elif sub.report_type == ReportType.VIOLATION_SUMMARY.value:
                raw_report = aggregator.build_violation_summary_report(
                    sub.cadence, sub.delivery
                )
            elif sub.report_type == ReportType.EXCEPTION_ACTIVITY.value:
                raw_report = aggregator.build_exception_activity_report(
                    sub.cadence, sub.delivery
                )
            elif sub.report_type == ReportType.OWNERSHIP_COVERAGE.value:
                raw_report = aggregator.build_ownership_coverage_report(
                    sub.cadence, sub.delivery
                )
            else:
                raise SchedulerError(f"Unknown report_type: {sub.report_type}")
        except Exception as exc:
            return {
                "report_id": sub.report_id,
                "org_id": sub.org_id,
                "report_type": sub.report_type,
                "success": False,
                "error_detail": f"report aggregation failed: {exc}",
            }

        generation_time_ms = int((time.perf_counter() - t0) * 1000)

        # Serialize raw report for redaction pipeline
        raw_payload: Dict[str, Any] = asdict(raw_report)

        # 3. Emit report_generated (with pre-redaction content_hash)
        try:
            emitter.emit_report_generated(
                report_id=sub.report_id,
                org_id=sub.org_id,
                region=scope.region,
                jurisdiction=scope.jurisdiction,
                report_type=sub.report_type,
                window_start=window_start,
                window_end=window_end,
                generation_time_ms=generation_time_ms,
                raw_payload=raw_payload,
            )
        except Exception as exc:
            return {
                "report_id": sub.report_id,
                "org_id": sub.org_id,
                "report_type": sub.report_type,
                "success": False,
                "error_detail": f"report_generated event failed: {exc}",
            }

        # 4. Apply redaction pipeline (WQ-UNI-194)
        redacted_payload, redaction_meta = RedactionPipeline.redact_report(raw_payload)

        # Attach redaction metadata to the report for delivery
        redacted_payload["redaction_metadata"] = {
            "correlation_hash": redaction_meta.correlation_hash,
            "hashed_count": redaction_meta.hashed_count,
            "dropped_count": redaction_meta.dropped_count,
            "retained_count": redaction_meta.retained_count,
        }

        # 5. Dispatch via DeliveryDispatcher
        try:
            success, error_detail = self._dispatcher.dispatch_report(
                report_type=sub.report_type,
                report_id=sub.report_id,
                redacted_payload=redacted_payload,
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

        # 6. Emit report_delivered | report_delivery_failed
        delivered_at = self._now_fn()
        try:
            emitter.emit_report_delivered(
                report_id=sub.report_id,
                org_id=sub.org_id,
                region=scope.region,
                jurisdiction=scope.jurisdiction,
                report_type=sub.report_type,
                delivery_mechanism=sub.delivery.mechanism,
                attempt_count=1,
                delivered_at=delivered_at,
                error_detail=error_detail,
                failed=not success,
            )
        except Exception as exc:
            error_detail = f"{error_detail or ''}; report_delivered event failed: {exc}"

        return {
            "report_id": sub.report_id,
            "org_id": sub.org_id,
            "report_type": sub.report_type,
            "success": success,
            "error_detail": error_detail,
        }

    # ---------------------------------------------------------------------------
    # WQ-UNI-224: Piggyback integration
    # ---------------------------------------------------------------------------

    def run_executive_summary_piggyback(
        self,
        subscription: ScheduledReportSubscription,
        aggregated_reports: Dict[str, Any],
        *,
        trace_id: Optional[str] = None,
        now_fn=None,
    ) -> Dict[str, Any]:
        """
        Run executive summary generation in piggyback mode.

        Called after the WQ-UNI-222 aggregation completes for a subscription.
        Receives the same aggregated data that WQ-UNI-222 uses and formats
        the executive summary from that data.

        Parameters
        ----------
        subscription:
            The ScheduledReportSubscription that triggered the WQ-UNI-222 report.
        aggregated_reports:
            Dict with keys: compliance_posture, violation_summary,
            exception_activity, ownership_coverage (raw report objects).
        trace_id:
            Optional trace_id to use (defaults to new UUID).
        now_fn:
            Optional () -> str timestamp seam for deterministic testing.

        Returns
        -------
        Dict[str, Any]
            Result dict with success, error_detail, report_id.
        """
        if now_fn is None:
            now_fn = lambda: datetime.now(timezone.utc)
        if trace_id is None:
            trace_id = str(uuid.uuid4())
        turn_number = 0

        report_id = str(uuid.uuid4())
        window_start, window_end = get_window(subscription.cadence, now_fn=now_fn)

        # Build scope
        try:
            scope = TenantReportScope(
                org_id=subscription.org_id,
                region="",
                jurisdiction="",
            )
        except ValueError as exc:
            return {
                "report_id": report_id,
                "org_id": subscription.org_id,
                "success": False,
                "error_detail": f"Scope creation failed: {exc}",
            }

        emitter = ExecutiveSummaryEventEmitter(
            event_log=self._event_log,
            trace_id=trace_id,
            turn_number=turn_number,
        )

        scheduled_for = now_fn()

        # 1. Emit executive_summary_scheduled
        try:
            emitter.emit_executive_summary_scheduled(
                report_id=report_id,
                org_id=subscription.org_id,
                region=scope.region,
                jurisdiction=scope.jurisdiction,
                mode="piggyback",
                cadence_dict={
                    "cadence_type": subscription.cadence.cadence_type,
                    "hour_utc": subscription.cadence.hour_utc,
                    "day_of_week": subscription.cadence.day_of_week,
                    "day_of_month": subscription.cadence.day_of_month,
                    "timezone": subscription.cadence.timezone,
                },
                delivery_dict={
                    "mechanism": subscription.delivery.mechanism,
                    "transport_id": subscription.delivery.transport_id,
                    "endpoint": subscription.delivery.endpoint,
                    "include_attachment": subscription.delivery.include_attachment,
                    "retry_count": subscription.delivery.retry_count,
                    "retry_interval_seconds": subscription.delivery.retry_interval_seconds,
                },
                scheduled_for=scheduled_for,
            )
        except Exception as exc:
            return {
                "report_id": report_id,
                "org_id": subscription.org_id,
                "success": False,
                "error_detail": f"executive_summary_scheduled failed: {exc}",
            }

        # 2. Format executive summary from aggregated data
        import time
        t0 = time.perf_counter()

        generator = ExecutiveSummaryGenerator(scope=scope, report_id=report_id)

        try:
            compliance_posture = aggregated_reports.get("compliance_posture")
            violation_summary = aggregated_reports.get("violation_summary")
            exception_activity = aggregated_reports.get("exception_activity")
            ownership_coverage = aggregated_reports.get("ownership_coverage")

            if not all([compliance_posture, violation_summary, exception_activity, ownership_coverage]):
                raise ExecutiveSummaryGenerationError(
                    "Piggyback requires all four aggregated report types"
                )

            exec_report = generator.format_report(
                compliance_posture=compliance_posture,
                violation_summary=violation_summary,
                exception_activity=exception_activity,
                ownership_coverage=ownership_coverage,
            )
        except Exception as exc:
            return {
                "report_id": report_id,
                "org_id": subscription.org_id,
                "success": False,
                "error_detail": f"ExecutiveSummaryGenerator failed: {exc}",
            }

        generation_time_ms = int((time.perf_counter() - t0) * 1000)
        content_hash = compute_content_hash(exec_report)

        # 3. Emit executive_summary_generated
        try:
            emitter.emit_executive_summary_generated(
                report_id=exec_report.report_id,
                org_id=exec_report.org_id,
                region=exec_report.region,
                jurisdiction=exec_report.jurisdiction,
                mode="piggyback",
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
                "report_id": exec_report.report_id,
                "org_id": exec_report.org_id,
                "success": False,
                "error_detail": f"executive_summary_generated failed: {exc}",
            }

        # 4. Render HTML and PDF
        html_renderer = ExecutiveSummaryHTMLRenderer()
        pdf_renderer = ExecutiveSummaryPDFRenderer(html_renderer=html_renderer)

        html_content = html_renderer.render(exec_report)
        pdf_content, html_fallback = pdf_renderer.render(exec_report)

        # Emit render fallback if PDF failed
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

        # 5. Dispatch via DeliveryDispatcher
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
                delivery=subscription.delivery,
                scope=scope,
                trace_id=trace_id,
                turn_number=turn_number,
                window_start=window_start,
                window_end=window_end,
            )
        except Exception as exc:
            success = False
            error_detail = str(exc)

        # 6. Emit executive_summary_delivered | executive_summary_delivery_failed
        delivered_at = now_fn()
        try:
            emitter.emit_executive_summary_delivered(
                report_id=exec_report.report_id,
                org_id=exec_report.org_id,
                region=exec_report.region,
                jurisdiction=exec_report.jurisdiction,
                delivery_mechanism=subscription.delivery.mechanism,
                delivered_at=delivered_at,
                attempt_count=1,
                failed=not success,
            )
        except Exception as exc:
            error_detail = f"{error_detail or ''}; event emit failed: {exc}"

        return {
            "report_id": exec_report.report_id,
            "org_id": exec_report.org_id,
            "success": success,
            "error_detail": error_detail,
        }
