"""
WQ-UNI-3084 -- CCPA Regulatory Surface.

Unified query surface and applicability detection for CCPA compliance.

CCPA thresholds (1798.140(c)(1)) — any one triggers applicability:
   A. Annual gross revenue > $25M
   B. Buys/receives/sells personal information of 100,000+ consumers/households
   C. Derives 50%+ annual revenue from sale of personal information
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.ccpa.schema import CCPARight


# ---------------------------------------------------------------------------
# CCPA Applicability Check
# ---------------------------------------------------------------------------


class CCPAApplicabilityCheck:
    """
    Statutory applicability triage per 1798.140(c)(1).

    Thresholds (any one triggers CCPA):
        A. Annual gross revenue > $25M
        B. Buys/receives/sells personal information of 100,000+ consumers/households
        C. Derives 50%+ annual revenue from sale of personal information

    Returns: ("in_scope" | "out_of_scope", rationale)
    """

    @staticmethod
    def check(
        *,
        annual_revenue_over_25m: bool = False,
        controls_data_of_100k_plus_consumers: bool = False,
        derives_50pct_revenue_from_sale_of_pi: bool = False,
    ) -> Tuple[str, str]:
        """
        Determine whether an entity is subject to CCPA.

        Args:
            annual_revenue_over_25m: True if annual gross revenue > $25M.
            controls_data_of_100k_plus_consumers: True if PI of 100K+
                consumers or households is controlled.
            derives_50pct_revenue_from_sale_of_pi: True if 50%+ of annual
                revenue derives from sale of PI.

        Returns:
            Tuple of ("in_scope" | "out_of_scope", rationale string).
        """
        reasons: List[str] = []

        if annual_revenue_over_25m:
            reasons.append("Annual gross revenue exceeds $25M (threshold A)")

        if controls_data_of_100k_plus_consumers:
            reasons.append("Controls PI of 100,000+ consumers/households (threshold B)")

        if derives_50pct_revenue_from_sale_of_pi:
            reasons.append("Derives 50%+ of annual revenue from sale of PI (threshold C)")

        if reasons:
            return ("in_scope", "; ".join(reasons))

        return (
            "out_of_scope",
            "All three CCPA thresholds are below applicability limits: "
            "revenue <= $25M, data volume < 100K consumers, "
            "and < 50% revenue from PI sales.",
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def query_ccpa_regulatory_surface(
    entity_id: str,
    *,
    processes_ca_residents_data: bool = False,
    trace_id: str = "",
    **kwargs,
) -> dict:
    """
    Unified CCPA regulatory surface query.

    Args:
        entity_id: Entity identifier.
        processes_ca_residents_data: True if entity processes CA residents' data.
        trace_id: Trace identifier for event log.
        **kwargs: Additional query parameters (ignored for forward compatibility).

    Returns:
        Dictionary with CCPA applicability and rights status.
    """
    from src.protocols.runtime.compliance.ccpa import CCPAComplianceEngine

    assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    engine = CCPAComplianceEngine()

    # Determine applicability
    applicability = CCPAApplicabilityCheck.check(
        annual_revenue_over_25m=kwargs.get("annual_revenue_over_25m", processes_ca_residents_data),
        controls_data_of_100k_plus_consumers=kwargs.get("controls_data_of_100k_plus_consumers", processes_ca_residents_data),
        derives_50pct_revenue_from_sale_of_pi=kwargs.get("derives_50pct_revenue_from_sale_of_pi", False),
    )

    result: dict = {
        "entity_id": entity_id,
        "applicability_status": applicability[0],
        "applicability_rationale": applicability[1],
        "ccpa_in_scope": applicability[0] == "in_scope",
        "rights_assessment": {},
        "queried_at": assessed_at,
    }

    if applicability[0] == "in_scope":
        assessment = engine.assess_entity(entity_id)
        for record in assessment.rights:
            result["rights_assessment"][record.right.value] = {
                "status": record.status.value,
                "evidence_ref": record.evidence_ref,
                "gdpr_cross_ref": record.gdpr_cross_ref,
            }

    # Emit access event if trace_id provided
    if trace_id:
        _emit_surface_access_event(result, trace_id=trace_id)

    return result


def get_applicable_ccpa_frameworks(
    *,
    processes_ca_residents_data: bool = False,
    annual_revenue_over_25m: bool = False,
    controls_data_of_100k_plus_consumers: bool = False,
    derives_50pct_revenue_from_sale_of_pi: bool = False,
) -> Tuple[str, ...]:
    """
    Determine CCPA applicability per 1798.140(c)(1).

    Args:
        processes_ca_residents_data: True if entity processes CA residents' data.
        annual_revenue_over_25m: True if annual gross revenue > $25M.
        controls_data_of_100k_plus_consumers: True if PI of 100K+ consumers
            or households is controlled.
        derives_50pct_revenue_from_sale_of_pi: True if 50%+ of annual revenue
            derives from sale of PI.

    Returns:
        Tuple of applicable framework identifiers. Returns ("ccpa",) if
        thresholds are met, empty tuple otherwise.
    """
    status, _ = CCPAApplicabilityCheck.check(
        annual_revenue_over_25m=annual_revenue_over_25m,
        controls_data_of_100k_plus_consumers=controls_data_of_100k_plus_consumers,
        derives_50pct_revenue_from_sale_of_pi=derives_50pct_revenue_from_sale_of_pi,
    )

    if status == "in_scope" and processes_ca_residents_data:
        return ("ccpa",)

    if status == "in_scope":
        return ("ccpa",)

    return ()


# ---------------------------------------------------------------------------
# Module-level control writer configuration
# ---------------------------------------------------------------------------

_control_writer = None


def configure_ccpa_control_writer(writer: object) -> None:
    """
    Configure the ControlViolationWriter for the CCPA module.

    This is called by the regulatory surface factory.

    Args:
        writer: A ControlViolationWriter instance.
    """
    global _control_writer
    _control_writer = writer


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_surface_access_event(result: dict, trace_id: str) -> None:
    """Emit ccpa_regulatory_surface_accessed to ImmutableEventLog."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        event_log = _get_event_log()
        if event_log is None:
            return

        event_type = "ccpa_regulatory_surface_accessed"
        payload = {
            "entity_id": result.get("entity_id", ""),
            "applicability_status": result.get("applicability_status", ""),
            "ccpa_in_scope": result.get("ccpa_in_scope", False),
            "accessed_at": result.get("queried_at", ""),
        }

        event_log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=0,
            event_type=event_type,
            payload=payload,
            region="US",
            jurisdiction="US-CA",
            ai_system_id="obexgate",
        )
    except Exception:  # pragma: no cover
        pass  # Emission failure must not crash the surface query


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None
