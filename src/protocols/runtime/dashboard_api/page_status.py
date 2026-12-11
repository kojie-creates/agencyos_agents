"""Dashboard page-source/status contract — WQ-UNI-3441.

Central registry mapping system-backed dashboard pages to data sources,
freshness signals, monitors, and irregularity documentation paths.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class SourceStatus(str, Enum):
    LIVE = "live"
    STALE = "stale"
    DEGRADED = "degraded"
    DEMO = "demo"
    PLACEHOLDER = "placeholder"
    UNAVAILABLE = "unavailable"


class DocPath(str, Enum):
    RECEIPT = "receipt"
    EVIDENCE_BUNDLE = "evidence_bundle"
    AUDIT_LOG = "audit_log"
    SSE_EVENT = "sse_event"
    RUNTIME_EVENT = "runtime_event"
    NOT_YET_DOCUMENTED = "not_yet_documented"


@dataclass
class PageSource:
    data_source: str
    refresh_mechanism: str
    freshness_expectation: str


@dataclass
class PageStatus:
    route: str
    label: str
    source: PageSource
    status: SourceStatus
    monitors: list[str] = field(default_factory=list)


@dataclass
class IrregularityEntry:
    irregularity_id: str
    page_route: str
    description: str
    doc_path: DocPath
    detected_at: str
    monitor_ref: str


# ── Page Status Registry ──────────────────────────────────────────────
# REQ-3441-002: System-backed pages declared by route path.
# Classification keys:
#   live        — backend wired, actively serving real data
#   stale       — backend wired but serving from cache / polling fallback
#   degraded    — backend wired but partially failing (e.g. manifest errors)
#   demo        — seed_data / DEMO_MODE
#   placeholder — route exists, no backend wired
#   unavailable — backend unreachable

PAGE_STATUS_REGISTRY: dict[str, PageStatus] = {
    # ── Live: DashboardPipeline-backed ─────────────────────────────────
    "/dashboard": PageStatus(
        route="/dashboard",
        label="Admin Dashboard",
        source=PageSource(
            data_source="DashboardPipeline",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.dashboard_api.pipeline"],
    ),
    "/governance": PageStatus(
        route="/governance",
        label="Governance Board",
        source=PageSource(
            data_source="DashboardPipeline + CoverageMapper",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.dashboard_api.pipeline", "runtime.compliance.ai_cbom.coverage_mapper"],
    ),
    "/compliance/live": PageStatus(
        route="/compliance/live",
        label="Compliance Live",
        source=PageSource(
            data_source="SSE /api/events/sse + ComplianceEngine",
            refresh_mechanism="sse_stream",
            freshness_expectation="real_time",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.monitor.policy", "dashboard.server._SSE_CLIENTS"],
    ),
    "/compliance": PageStatus(
        route="/compliance",
        label="Compliance",
        source=PageSource(
            data_source="DashboardPipeline",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.dashboard_api.pipeline"],
    ),
    "/evidence-bundles": PageStatus(
        route="/evidence-bundles",
        label="Evidence Bundles",
        source=PageSource(
            data_source="ManifestEngine + Supabase",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance.evidence_manifest.manifest"],
    ),
    "/trust-receipts": PageStatus(
        route="/trust-receipts",
        label="Trust Receipts",
        source=PageSource(
            data_source="Witness receipts proxy → runtime /v1/witness/receipts",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.witness"],
    ),
    "/approvals": PageStatus(
        route="/approvals",
        label="Approvals",
        source=PageSource(
            data_source="SSE /api/events/sse + OverrideEngine",
            refresh_mechanism="sse_stream",
            freshness_expectation="real_time",
        ),
        status=SourceStatus.LIVE,
        monitors=["dashboard.server._SSE_CLIENTS"],
    ),
    "/admin/audit-logs": PageStatus(
        route="/admin/audit-logs",
        label="Audit Logs",
        source=PageSource(
            data_source="Supabase audit_log table",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=[],
    ),
    "/admin/audit-chain": PageStatus(
        route="/admin/audit-chain",
        label="Audit Chain (Witness)",
        source=PageSource(
            data_source="Witness decision-graph + evidence-by-trace",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.witness"],
    ),
    "/invariant/enforcement": PageStatus(
        route="/invariant/enforcement",
        label="Enforcement Dashboard",
        source=PageSource(
            data_source="ComplianceEngine + EnforcementStore",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance"],
    ),
    "/invariant/exceptions": PageStatus(
        route="/invariant/exceptions",
        label="Exception Registry",
        source=PageSource(
            data_source="ComplianceEngine exceptions",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance"],
    ),
    "/invariant/appeals": PageStatus(
        route="/invariant/appeals",
        label="Appeal Registry",
        source=PageSource(
            data_source="ComplianceEngine appeals",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance"],
    ),
    "/invariant/violations": PageStatus(
        route="/invariant/violations",
        label="Violation Control Map",
        source=PageSource(
            data_source="ComplianceEngine violation-map",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance"],
    ),
    "/admissibility/gates": PageStatus(
        route="/admissibility/gates",
        label="Admissibility Dashboard",
        source=PageSource(
            data_source="AdmissibilityEngine",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.admissibility"],
    ),
    "/metering/usage": PageStatus(
        route="/metering/usage",
        label="Usage Dashboard",
        source=PageSource(
            data_source="UsageMetering",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=[],
    ),
    "/verify": PageStatus(
        route="/verify",
        label="Verification Dashboard",
        source=PageSource(
            data_source="VerificationEngine",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.witness"],
    ),
    "/settings": PageStatus(
        route="/settings",
        label="Settings",
        source=PageSource(
            data_source="Supabase org profile",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=[],
    ),
    "/settings/billing": PageStatus(
        route="/settings/billing",
        label="Billing",
        source=PageSource(
            data_source="Stripe API proxy",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=[],
    ),
    # ── Demo: seed_data backed ─────────────────────────────────────────
    # WQ-UNI-3502 — landing route in the SPA is "/", not "/home".
    "/": PageStatus(
        route="/",
        label="Home",
        source=PageSource(
            data_source="seed_data",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/evf/intake": PageStatus(
        route="/evf/intake",
        label="EVF Intake",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/evf/assessments": PageStatus(
        route="/evf/assessments",
        label="Governance Dashboard",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/evf/prequal": PageStatus(
        route="/evf/prequal",
        label="Prequal",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/submit": PageStatus(
        route="/submit",
        label="Submit",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/docs": PageStatus(
        route="/docs",
        label="Docs",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/governed-actions": PageStatus(
        route="/governed-actions",
        label="Governed Actions",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/scenario-simulator": PageStatus(
        route="/scenario-simulator",
        label="Scenario Simulator",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/onboarding": PageStatus(
        route="/onboarding",
        label="Onboarding",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    "/policy-packs": PageStatus(
        route="/policy-packs",
        label="Policy Packs",
        source=PageSource(
            data_source="seed_data (DEMO_MODE)",
            refresh_mechanism="static",
            freshness_expectation="none",
        ),
        status=SourceStatus.DEMO,
        monitors=[],
    ),
    # ── Placeholder: route exists, no backend wired ────────────────────
    "/regulatory-intelligence": PageStatus(
        route="/regulatory-intelligence",
        label="Regulatory Intelligence",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/bias-monitor": PageStatus(
        route="/bias-monitor",
        label="Bias Monitor",
        source=PageSource(
            data_source="FairnessEngine",
            refresh_mechanism="poll_30s",
            freshness_expectation="30s",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance.nist.ai_rmf_fairness"],
    ),
    "/operator": PageStatus(
        route="/operator",
        label="Operator Surface",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/bypass-telemetry": PageStatus(
        route="/bypass-telemetry",
        label="Bypass Telemetry",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/verify/tetrad": PageStatus(
        route="/verify/tetrad",
        label="Tetrad Explorer",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/verify/attestations": PageStatus(
        route="/verify/attestations",
        label="Attestation Feed",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/verify/signatures": PageStatus(
        route="/verify/signatures",
        label="Signature Verification",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/verify/calibration": PageStatus(
        route="/verify/calibration",
        label="Reviewer Calibration",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/disputed-evidence": PageStatus(
        route="/disputed-evidence",
        label="Disputed Evidence",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/content-review": PageStatus(
        route="/content-review",
        label="Content Review",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/cbom": PageStatus(
        route="/cbom",
        label="CBOM Generator",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/system-integrity": PageStatus(
        route="/system-integrity",
        label="System Integrity",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/jurisdiction": PageStatus(
        route="/jurisdiction",
        label="Jurisdiction Conflicts",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/deployment": PageStatus(
        route="/deployment",
        label="Deployment Config",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/capability-readiness": PageStatus(
        route="/capability-readiness",
        label="Capability Readiness",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/engagement": PageStatus(
        route="/engagement",
        label="Engagement",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/discovery": PageStatus(
        route="/discovery",
        label="Discovery",
        source=PageSource(
            data_source="ShadowAgentScanner",
            refresh_mechanism="on_demand",
            freshness_expectation="on_demand",
        ),
        status=SourceStatus.STALE,
        monitors=["runtime.dashboard_api.shadow_agent_inventory"],
    ),
    "/reflect": PageStatus(
        route="/reflect",
        label="Reflect",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/contestations": PageStatus(
        route="/contestations",
        label="Contestations",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    # ── WQ-UNI-3500: thin-stub routes (31–51 line components, fetch-shell only)
    # Registered as PLACEHOLDER so PageSourceStatusHeader renders the
    # Placeholder pill instead of silent-no-header (anti-overclaim).
    "/invariant/shadow-mode": PageStatus(
        route="/invariant/shadow-mode",
        label="Shadow Mode Configuration",
        source=PageSource(
            data_source="ShadowControlRegistry + ShadowModeConfig (GET /api/compliance/shadow-mode)",
            refresh_mechanism="fetch_on_mount",
            freshness_expectation="on_load",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance.invariant.shadow_control_registry"],
    ),
    "/invariant/criticality-queue": PageStatus(
        route="/invariant/criticality-queue",
        label="Criticality Review Queue",
        source=PageSource(
            data_source="CriticalityReviewQueue",
            refresh_mechanism="poll_30s",
            freshness_expectation="near_real_time",
        ),
        status=SourceStatus.LIVE,
        monitors=["runtime.compliance.invariant.criticality_review_queue"],
    ),
    "/invariant/waves": PageStatus(
        route="/invariant/waves",
        label="Wave Orchestrator",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/invariant/escalations": PageStatus(
        route="/invariant/escalations",
        label="Escalation Contracts",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/denials": PageStatus(
        route="/admissibility/denials",
        label="Denial Aggregation",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/adversarial": PageStatus(
        route="/admissibility/adversarial",
        label="Adversarial Inputs",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/external-actions": PageStatus(
        route="/admissibility/external-actions",
        label="External Action Holds",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/external-actions/inventory": PageStatus(
        route="/admissibility/external-actions/inventory",
        label="External Action Inventory",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/queue": PageStatus(
        route="/admissibility/queue",
        label="Queue Ingestion Gate",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/proofs": PageStatus(
        route="/admissibility/proofs",
        label="Proof Emitter",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/caps": PageStatus(
        route="/admissibility/caps",
        label="Cap Enforcement",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/admissibility/execution-boundary": PageStatus(
        route="/admissibility/execution-boundary",
        label="Execution Boundary Gate",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    "/metering/trends": PageStatus(
        route="/metering/trends",
        label="Usage Trends",
        source=PageSource(
            data_source="none",
            refresh_mechanism="none",
            freshness_expectation="none",
        ),
        status=SourceStatus.PLACEHOLDER,
        monitors=[],
    ),
    # WQ-UNI-3534: ISO/IEC 42001 readiness view (scoped, wired_not_attested).
    # Snapshot of canonical register in runtime/compliance/iso_42001/requirement_matrix.py.
    # Marked DEMO (not LIVE) because the surface reads a checked-in snapshot,
    # not a live runtime query. Anti-overclaim enforced in the UI.
    "/compliance/iso-42001": PageStatus(
        route="/compliance/iso-42001",
        label="ISO/IEC 42001 Readiness (scoped, wired_not_attested)",
        source=PageSource(
            data_source="dashboard/src/data/iso42001_readiness.json (snapshot of runtime/compliance/iso_42001/requirement_matrix.py)",
            refresh_mechanism="manual_regeneration",
            freshness_expectation="on_register_change",
        ),
        status=SourceStatus.DEMO,
        monitors=["runtime.compliance.iso_42001.requirement_matrix"],
    ),
}


# ── WQ-UNI-3558 (REQ-3558-006): routes that serve seed_data fixtures (or
# seed-merged dev-trigger events / seeded SSE streams) when the dashboard
# process runs with DEMO_MODE=1. Audit source: WQ-UNI-3558 design §2 rows
# 5, 15-18, 32-33, 39, 43-53, 62-65, 68. Registry declarations themselves
# stay untouched; get_page_status overrides the *reported* status only
# when the caller supplies demo_mode=True. "/dev/triggers" is listed for
# completeness (demo-only surface) even though it has no registry entry.
DEMO_MODE_SEEDED_ROUTES: frozenset[str] = frozenset({
    "/discovery",
    "/metering/usage",
    "/metering/trends",
    "/admissibility/proofs",
    "/dev/triggers",
    "/admissibility/queue",
    "/admissibility/external-actions",
    "/admissibility/external-actions/inventory",
    "/reflect",
    "/invariant/enforcement",
    "/invariant/shadow-mode",
    "/invariant/criticality-queue",
    "/invariant/waves",
    "/invariant/violations",
    "/admissibility/denials",
    "/admissibility/adversarial",
    "/admissibility/caps",
    "/admissibility/execution-boundary",
    "/governed-actions",
    "/approvals",
    "/invariant/exceptions",
    "/invariant/appeals",
    "/invariant/escalations",
    "/admissibility/gates",
})


def get_page_status(
    org_id: str | None = None,
    sse_clients: dict | None = None,
    demo_mode: bool = False,
) -> dict:
    """Return page status array from registry — REQ-3441-003.

    When *org_id* and *sse_clients* are provided, also computes and includes
    per-route truth state flags (WQ-UNI-3512).

    *demo_mode* is caller-supplied (WQ-UNI-3558 REQ-3558-005; runtime/ must
    not import dashboard modules). When True, entries whose route is in
    DEMO_MODE_SEEDED_ROUTES report status ``demo`` (REQ-3558-006) and the
    response carries top-level ``demo_mode``. Registry rows are never
    mutated — overridden entries are copies.
    """
    from dataclasses import replace

    pages = [
        replace(entry, status=SourceStatus.DEMO)
        if demo_mode and entry.route in DEMO_MODE_SEEDED_ROUTES
        else entry
        for entry in PAGE_STATUS_REGISTRY.values()
    ]
    result: dict = {
        "pages": pages,
        "demo_mode": demo_mode,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }
    if org_id is not None and sse_clients is not None:
        from src.protocols.runtime.dashboard_api.truth_state import compute_truth_state  # noqa: E402
        result["truth"] = compute_truth_state(org_id, sse_clients)
    return result


def get_irregularities() -> dict:
    """Return irregularity summary with documentation paths — REQ-3441-004.

    Aggregates from monitor subsystems. Returns empty list when no
    irregularities are detected (clean state).
    """
    irregularities: list[IrregularityEntry] = []

    # Collect from governance_monitor alert engine if available
    try:
        from src.protocols.runtime.governance_monitor.alert_engine import get_active_alerts
        alerts = get_active_alerts()
        for alert in alerts:
            irregularities.append(IrregularityEntry(
                irregularity_id=f"gov-{alert.get('id', 'unknown')}",
                page_route=alert.get("route", "/governance"),
                description=alert.get("message", "Governance alert"),
                doc_path=DocPath.RUNTIME_EVENT,
                detected_at=alert.get("detected_at", datetime.now(timezone.utc).isoformat()),
                monitor_ref="runtime.governance_monitor.alert_engine",
            ))
    except Exception:
        pass

    return {
        "irregularities": irregularities,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }
