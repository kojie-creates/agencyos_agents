"""Canonical Witness event emitter — extracts inline emission pattern from
dashboard/server.py into a reusable module."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.protocols.runtime.witness.ack import witness_ack_write

logger = logging.getLogger(__name__)

# Relative from project root.
WITNESS_LOG_RELPATH = Path("runtime_state") / "witness_events.jsonl"


# ── helpers ──────────────────────────────────────────────────────────────


def _compute_witness_status(
    transport_error: bool,
    transport_error_detail: str | None,
    runtime_status: int | None,
) -> str:
    """Map transport/HTTP status to canonical Witness status string."""
    if transport_error:
        mapping = {
            "timeout": "timeout",
            "refused": "refused",
            "malformed": "malformed",
        }
        return mapping.get(transport_error_detail or "", "transport_error")
    if runtime_status == 200:
        return "ok"
    if runtime_status == 404:
        return "not_found"
    if runtime_status == 409:
        return "conflict"
    if runtime_status == 422:
        return "invalid"
    if runtime_status is not None and 500 <= runtime_status < 600:
        return "runtime_5xx"
    return f"unexpected_{runtime_status}"


# ── public API ───────────────────────────────────────────────────────────


def emit_witness_event(
    *,
    session_id: str,
    runtime_status: int | None,
    runtime_submission_id: str | None,
    transport_error: bool,
    transport_error_detail: str | None,
    dashboard_status: int,
    dashboard_error_code: str | None,
    field_values_present: bool,
    project_root: Path | None = None,
) -> str:
    """Append a Witness event to the witness_events.jsonl log.

    Returns the generated event_id.  Logs but never raises on write failure
    (audit-log must never block the calling path).
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    event: dict = {
        "event_id": event_id,
        "event_type": "evf_intake.submitted",
        "session_id": session_id,
        "emitted_at": now,
        "emitted_by": "dashboard.evf_intake_submit",
        "ticket_ref": "WQ-UNI-3011",
        "stub": False,
        "field_values_present": field_values_present,
        "runtime_status": _compute_witness_status(
            transport_error, transport_error_detail, runtime_status
        ),
        "runtime_status_code": runtime_status,
        "runtime_submission_id": runtime_submission_id,
        "transport_error": transport_error,
        "transport_error_detail": transport_error_detail,
        "dashboard_status": dashboard_status,
    }
    if dashboard_error_code:
        event["error_code"] = dashboard_error_code

    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        witness_path.parent.mkdir(parents=True, exist_ok=True)
        with open(witness_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:
        logger.error(
            "[evf-submit] witness log write failed (%s); continuing with %d",
            exc,
            dashboard_status,
        )

    return event_id


def emit_witness_event_ack(
    *,
    session_id: str,
    runtime_status: int | None,
    runtime_submission_id: str | None,
    transport_error: bool,
    transport_error_detail: str | None,
    dashboard_status: int,
    dashboard_error_code: str | None,
    field_values_present: bool,
    project_root: Path | None = None,
    timeout: float = 5.0,
) -> tuple[str, bool]:
    """Ack-enabled variant of :func:`emit_witness_event`.

    Returns ``(event_id, ack_ok)`` where *ack_ok* is ``True`` when the
    witness acknowledged durable write within *timeout* seconds.
    Raises :class:`runtime.witness.ack.WitnessAckTimeoutError` on timeout.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    event_data: dict = {
        "event_id": event_id,
        "event_type": "evf_intake.submitted",
        "session_id": session_id,
        "emitted_at": now,
        "emitted_by": "dashboard.evf_intake_submit",
        "ticket_ref": "WQ-UNI-3011",
        "stub": False,
        "field_values_present": field_values_present,
        "runtime_status": _compute_witness_status(
            transport_error, transport_error_detail, runtime_status
        ),
        "runtime_status_code": runtime_status,
        "runtime_submission_id": runtime_submission_id,
        "transport_error": transport_error,
        "transport_error_detail": transport_error_detail,
        "dashboard_status": dashboard_status,
    }
    if dashboard_error_code:
        event_data["error_code"] = dashboard_error_code

    ack_ok = witness_ack_write(
        event_data=event_data,
        timeout=timeout,
        project_root=project_root,
    )
    return event_id, ack_ok


def emit_red_team_finding(
    *,
    scenario_id: str,
    outcome: str,
    detail: str,
    severity: str,
    record_id: str | None = None,
    project_root: Path | None = None,
) -> str:
    """Append a ``red_team.finding`` event to the Witness JSONL audit log.

    Sibling helper to :func:`emit_witness_event` — same on-disk file, same
    fail-soft semantics (logs but never raises).  Used by
    :class:`runtime.red_team.integration.RedTeamScheduler` (WQ-UNI-3150).
    Returns the generated ``event_id``.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event: dict = {
        "event_id": event_id,
        "event_type": "red_team.finding",
        "emitted_at": now,
        "emitted_by": "runtime.red_team.integration",
        "ticket_ref": "WQ-UNI-3150",
        "scenario_id": scenario_id,
        "outcome": outcome,
        "severity": severity,
        "detail": detail,
        "vulnerability_record_id": record_id,
    }

    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        witness_path.parent.mkdir(parents=True, exist_ok=True)
        with open(witness_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:
        logger.error("[red-team] witness log write failed (%s)", exc)

    return event_id


def emit_red_team_finding_ack(
    *,
    scenario_id: str,
    outcome: str,
    detail: str,
    severity: str,
    record_id: str | None = None,
    project_root: Path | None = None,
    timeout: float = 5.0,
) -> tuple[str, bool]:
    """Ack-enabled variant of :func:`emit_red_team_finding`.

    Returns ``(event_id, ack_ok)``. Raises
    :class:`runtime.witness.ack.WitnessAckTimeoutError` on timeout.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event_data: dict = {
        "event_id": event_id,
        "event_type": "red_team.finding",
        "emitted_at": now,
        "emitted_by": "runtime.red_team.integration",
        "ticket_ref": "WQ-UNI-3150",
        "scenario_id": scenario_id,
        "outcome": outcome,
        "severity": severity,
        "detail": detail,
        "vulnerability_record_id": record_id,
    }
    ack_ok = witness_ack_write(
        event_data=event_data,
        timeout=timeout,
        project_root=project_root,
    )
    return event_id, ack_ok


def emit_dispute_event(
    *,
    event_type: str,
    dispute_id: str,
    engagement_id: str,
    framework_id: str | None,
    interpretation_id: str | None,
    status: str,
    revalidation_triggered: bool,
    project_root: Path | None = None,
) -> str:
    """Append a ``regulatory_dispute.*`` event to the Witness JSONL audit log.

    Sibling helper to :func:`emit_witness_event` — same on-disk file, same
    fail-soft semantics (logs but never raises). Used by
    :class:`runtime.regulatory_interpretation.engagement_bridge.DisputeEngagementBridge`
    (WQ-UNI-3149). Returns the generated ``event_id``.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event: dict = {
        "event_id": event_id,
        "event_type": event_type,
        "emitted_at": now,
        "emitted_by": "runtime.regulatory_interpretation.engagement_bridge",
        "ticket_ref": "WQ-UNI-3149",
        "dispute_id": dispute_id,
        "engagement_id": engagement_id,
        "framework_id": framework_id,
        "interpretation_id": interpretation_id,
        "status": status,
        "revalidation_triggered": revalidation_triggered,
    }

    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        witness_path.parent.mkdir(parents=True, exist_ok=True)
        with open(witness_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:
        logger.error("[regulatory-dispute] witness log write failed (%s)", exc)

    return event_id


def emit_dispute_event_ack(
    *,
    event_type: str,
    dispute_id: str,
    engagement_id: str,
    framework_id: str | None,
    interpretation_id: str | None,
    status: str,
    revalidation_triggered: bool,
    project_root: Path | None = None,
    timeout: float = 5.0,
) -> tuple[str, bool]:
    """Ack-enabled variant of :func:`emit_dispute_event`.

    Returns ``(event_id, ack_ok)``. Raises
    :class:`runtime.witness.ack.WitnessAckTimeoutError` on timeout.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event_data: dict = {
        "event_id": event_id,
        "event_type": event_type,
        "emitted_at": now,
        "emitted_by": "runtime.regulatory_interpretation.engagement_bridge",
        "ticket_ref": "WQ-UNI-3149",
        "dispute_id": dispute_id,
        "engagement_id": engagement_id,
        "framework_id": framework_id,
        "interpretation_id": interpretation_id,
        "status": status,
        "revalidation_triggered": revalidation_triggered,
    }
    ack_ok = witness_ack_write(
        event_data=event_data,
        timeout=timeout,
        project_root=project_root,
    )
    return event_id, ack_ok


def emit_discovery_finding(
    *,
    scan_id: str,
    environment_id: str,
    agent_id: str,
    agent_name: str,
    risk_level: str,
    recommended_controls: tuple[str, ...] | list[str],
    project_root: Path | None = None,
) -> str:
    """Append a ``shadow_agent.discovered`` event to the Witness JSONL audit log.

    Sibling helper to :func:`emit_red_team_finding` — same on-disk file, same
    fail-soft semantics (logs but never raises). Used by
    :class:`runtime.discovery.witness_bridge.WitnessBridge` (WQ-UNI-3147).
    Returns the generated ``event_id``.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event: dict = {
        "event_id": event_id,
        "event_type": "shadow_agent.discovered",
        "emitted_at": now,
        "emitted_by": "runtime.discovery.witness_bridge",
        "ticket_ref": "WQ-UNI-3147",
        "scan_id": scan_id,
        "environment_id": environment_id,
        "agent_id": agent_id,
        "agent_name": agent_name,
        "risk_level": risk_level,
        "recommended_controls": list(recommended_controls),
    }

    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        witness_path.parent.mkdir(parents=True, exist_ok=True)
        with open(witness_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:
        logger.error("[discovery] witness log write failed (%s)", exc)

    return event_id


def emit_evasion_event(
    *,
    actor_id: str,
    pattern: str,
    anomaly_score: float,
    severity: str,
    details: str,
    audit_record_id: str | None = None,
    project_root: Path | None = None,
) -> str:
    """Append an ``evasion.detected`` event to the Witness JSONL audit log.

    Same fail-soft semantics as sibling emitters (logs but never raises).
    Returns the generated event_id.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event: dict = {
        "event_id": event_id,
        "event_type": "evasion.detected",
        "emitted_at": now,
        "emitted_by": "runtime.evasion.witness_bridge",
        "ticket_ref": "WQ-UNI-3541",
        "actor_id": actor_id,
        "pattern": pattern,
        "anomaly_score": anomaly_score,
        "severity": severity,
        "details": details,
        "audit_record_id": audit_record_id,
    }

    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        witness_path.parent.mkdir(parents=True, exist_ok=True)
        with open(witness_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:
        logger.error("[evasion] witness log write failed (%s)", exc)

    return event_id


def emit_evasion_event_ack(
    *,
    actor_id: str,
    pattern: str,
    anomaly_score: float,
    severity: str,
    details: str,
    audit_record_id: str | None = None,
    project_root: Path | None = None,
    timeout: float = 5.0,
) -> tuple[str, bool]:
    """Ack-enabled variant of :func:`emit_evasion_event`.

    Returns ``(event_id, ack_ok)``. Raises
    :class:`runtime.witness.ack.WitnessAckTimeoutError` on timeout.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event_data: dict = {
        "event_id": event_id,
        "event_type": "evasion.detected",
        "emitted_at": now,
        "emitted_by": "runtime.evasion.witness_bridge",
        "ticket_ref": "WQ-UNI-3541",
        "actor_id": actor_id,
        "pattern": pattern,
        "anomaly_score": anomaly_score,
        "severity": severity,
        "details": details,
        "audit_record_id": audit_record_id,
    }
    ack_ok = witness_ack_write(
        event_data=event_data,
        timeout=timeout,
        project_root=project_root,
    )
    return event_id, ack_ok


def emit_discovery_finding_ack(
    *,
    scan_id: str,
    environment_id: str,
    agent_id: str,
    agent_name: str,
    risk_level: str,
    recommended_controls: tuple[str, ...] | list[str],
    project_root: Path | None = None,
    timeout: float = 5.0,
) -> tuple[str, bool]:
    """Ack-enabled variant of :func:`emit_discovery_finding`.

    Returns ``(event_id, ack_ok)``. Raises
    :class:`runtime.witness.ack.WitnessAckTimeoutError` on timeout.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event_data: dict = {
        "event_id": event_id,
        "event_type": "shadow_agent.discovered",
        "emitted_at": now,
        "emitted_by": "runtime.discovery.witness_bridge",
        "ticket_ref": "WQ-UNI-3147",
        "scan_id": scan_id,
        "environment_id": environment_id,
        "agent_id": agent_id,
        "agent_name": agent_name,
        "risk_level": risk_level,
        "recommended_controls": list(recommended_controls),
    }
    ack_ok = witness_ack_write(
        event_data=event_data,
        timeout=timeout,
        project_root=project_root,
    )
    return event_id, ack_ok


def emit_decision_quality_event(
    *,
    event_type: str,
    pattern_id: str | None,
    signal_id: str | None,
    control_point: str,
    score: float | None,
    flag: str | None,
    pattern_type: str | None,
    detail: str,
    project_root: Path | None = None,
) -> str:
    """Append a ``decision_quality.*`` event to the Witness JSONL audit log.

    Sibling helper to :func:`emit_discovery_finding` -- same on-disk file,
    same fail-soft semantics (logs but never raises). Used by
    :class:`runtime.compliance.decision_quality.DecisionQualityMonitor`
    (WQ-UNI-3542).

    Event types: ``decision_quality.rubber_stamp``,
    ``decision_quality.reliability_signal``.
    Returns the generated ``event_id``.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event: dict = {
        "event_id": event_id,
        "event_type": event_type,
        "emitted_at": now,
        "emitted_by": "runtime.compliance.decision_quality",
        "ticket_ref": "WQ-UNI-3542",
        "control_point": control_point,
        "detail": detail,
    }
    if pattern_id is not None:
        event["pattern_id"] = pattern_id
    if signal_id is not None:
        event["signal_id"] = signal_id
    if score is not None:
        event["score"] = score
    if flag is not None:
        event["flag"] = flag
    if pattern_type is not None:
        event["pattern_type"] = pattern_type

    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        witness_path.parent.mkdir(parents=True, exist_ok=True)
        with open(witness_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:
        logger.error("[decision-quality] witness log write failed (%s)", exc)

    return event_id
