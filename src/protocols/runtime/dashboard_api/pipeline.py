"""Dashboard data pipeline — MOCK-BR-003.

Aggregates data from ControlInventoryStore, CoverageMapper, and ManifestEngine
into dashboard-friendly dicts with optional in-memory caching.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.compliance.ai_cbom.coverage_mapper import CoverageMapper
from src.protocols.runtime.compliance.control_inventory import ControlInventoryStore
from src.protocols.runtime.compliance.evidence_manifest.frameworks import FRAMEWORK_REGISTRY
from src.protocols.runtime.compliance.evidence_manifest.manifest import ManifestEngine
from src.protocols.runtime.risk import (
    DriftDetector,
    RegulatoryLandscapeMonitor,
    ResidualRiskCalculator,
    RiskLevel,
)


def _framework_name(framework_id: str) -> str:
    """Derive a human-readable framework name from its identifier.

    Converts e.g. ``SOC2_TSC`` -> ``SOC 2 TSC``.
    """
    return framework_id.replace("_", " ")


class DashboardPipeline:
    """Aggregates compliance data into board-governance dashboard views.

    All public methods return plain dicts or lists (not domain objects).

    Constructor args:
        store:             ControlInventoryStore instance.
        mapper:            CoverageMapper instance.
        manifest_engine:   ManifestEngine instance.
        cache_ttl_seconds: In-memory cache TTL (default 300).
    """

    def __init__(
        self,
        store: ControlInventoryStore,
        mapper: CoverageMapper,
        manifest_engine: ManifestEngine,
        cache_ttl_seconds: int = 300,
        risk_calculator: Any | None = None,
        drift_detector: Any | None = None,
        regulatory_monitor: Any | None = None,
        regulatory_event_store: Any | None = None,
    ) -> None:
        self._store = store
        self._mapper = mapper
        self._manifest_engine = manifest_engine
        self._cache_ttl = cache_ttl_seconds

        # Risk module components (optional, injected from outside)
        self._risk_calculator = risk_calculator
        self._drift_detector = drift_detector
        self._regulatory_monitor = regulatory_monitor
        self._regulatory_event_store = regulatory_event_store

        # In-memory cache: key -> (value, expiry_monotonic)
        self._cache: dict[str, tuple[Any, float]] = {}

        # Drift-detection snapshot
        self._last_gap_snapshot: list[dict[str, Any]] | None = None

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------

    def _get_cache(self, key: str) -> Any | None:
        """Return cached value for *key* if still fresh, else None."""
        entry = self._cache.get(key)
        if entry is None:
            return None
        value, expiry = entry
        if time.monotonic() < expiry:
            return value
        # Expired — remove and return None
        self._cache.pop(key, None)
        return None

    def _set_cache(self, key: str, value: Any) -> None:
        """Store *value* under *key* with the pipeline's cache TTL."""
        self._cache[key] = (value, time.monotonic() + self._cache_ttl)

    def invalidate_cache(self) -> None:
        """Clear the entire in-memory cache."""
        self._cache.clear()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_overview(self) -> dict[str, Any]:
        """Executive summary of compliance posture.

        Returns:
            dict with keys: total_controls, gap_count, coverage_pct,
            attestation_status, last_updated.
        """
        cached = self._get_cache("get_overview")
        if cached is not None:
            return cached  # type: ignore[return-value]

        total_controls = len(self._store.list_all())
        gap_count = len(self._mapper.get_gap_analysis())

        # Average coverage_pct across all frameworks
        coverage_data = self._mapper.map_coverage()
        coverage_values = [
            v["coverage_pct"]
            for v in coverage_data.values()
            if isinstance(v, dict) and "coverage_pct" in v
        ]
        coverage_pct = (
            sum(coverage_values) / len(coverage_values)
            if coverage_values
            else 0.0
        )

        # Simple heuristic: no gaps + any controls => "active"
        attestation_status = (
            "active" if total_controls > 0 and gap_count == 0 else "none"
        )

        result: dict[str, Any] = {
            "total_controls": total_controls,
            "gap_count": gap_count,
            "coverage_pct": round(coverage_pct, 1),
            "attestation_status": attestation_status,
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
        self._set_cache("get_overview", result)
        return result

    def get_coverage(self) -> dict[str, Any]:
        """Per-framework coverage map.

        Returns the raw output of ``CoverageMapper.map_coverage()``.
        """
        cached = self._get_cache("get_coverage")
        if cached is not None:
            return cached  # type: ignore[return-value]

        result = self._mapper.map_coverage()
        self._set_cache("get_coverage", result)
        return result

    def get_coverage_detail(self, framework_id: str) -> dict[str, Any]:
        """Per-framework coverage detail with requirement-level breakdown.

        Args:
            framework_id: A registered framework identifier (e.g. ``SOC2_TSC``).

        Returns:
            dict with framework_id, total_requirements, total_controls,
            controls, coverage_pct, and a list of requirements.

        Raises:
            ValueError: If *framework_id* is not in the framework registry.
        """
        if framework_id not in FRAMEWORK_REGISTRY:
            raise ValueError(
                f"Unknown framework '{framework_id}'. "
                f"Available: {sorted(FRAMEWORK_REGISTRY)}"
            )

        cached = self._get_cache(f"get_coverage_detail:{framework_id}")
        if cached is not None:
            return cached  # type: ignore[return-value]

        # Pull framework-level coverage from mapper
        coverage_data = self._mapper.map_coverage()
        fw_entry = coverage_data.get(framework_id, {})
        total_requirements = fw_entry.get("total_requirements", 0)
        total_controls = fw_entry.get("total_controls", 0)
        controls = fw_entry.get("controls", [])
        coverage_pct = fw_entry.get("coverage_pct", 0.0)

        # Per-requirement breakdown from the manifest engine
        requirements: list[dict[str, Any]] = []
        try:
            manifest = self._manifest_engine.generate(framework_id)
            for req in manifest.requirements:
                requirements.append({
                    "req_id": req.req_id,
                    "title": req.title,
                    "status": req.status,
                    "artifact_count": len(req.artifacts),
                })
        except Exception:
            # Manifest engine unavailable (e.g. Supabase unreachable).
            # Fall back to framework registry so page still shows requirement
            # structure instead of completely empty.
            for req in FRAMEWORK_REGISTRY.get(framework_id, []):
                requirements.append({
                    "req_id": req.req_id,
                    "title": req.title,
                    "status": "unknown",
                    "artifact_count": 0,
                })

        result: dict[str, Any] = {
            "framework_id": framework_id,
            "total_requirements": total_requirements,
            "total_controls": total_controls,
            "controls": controls,
            "coverage_pct": coverage_pct,
            "requirements": requirements,
        }
        self._set_cache(f"get_coverage_detail:{framework_id}", result)
        return result

    def get_gaps(self) -> list[dict[str, Any]]:
        """Gap analysis enriched with human-readable framework names.

        Returns:
            list of dicts, each with: framework_id, requirement_ids,
            total_requirements, gap_type, framework_name.
        """
        cached = self._get_cache("get_gaps")
        if cached is not None:
            return cached  # type: ignore[return-value]

        gaps = self._mapper.get_gap_analysis()
        enriched: list[dict[str, Any]] = []
        for gap in gaps:
            fw_id = gap["framework_id"]
            enriched.append({
                "framework_id": fw_id,
                "requirement_ids": gap["requirement_ids"],
                "total_requirements": gap["total_requirements"],
                "gap_type": gap["gap_type"],
                "framework_name": _framework_name(fw_id),
            })

        self._set_cache("get_gaps", enriched)
        return enriched

    def get_alerts(self) -> list[dict[str, Any]]:
        """Drift detection: detect new or resolved gaps since last call.

        Compares the current gap analysis against an internal snapshot.
        The first call returns an empty list (no baseline to diff against).

        Returns:
            list of alert dicts with: alert_id, type (new_gap | gap_resolved),
            framework_id, message, severity (high | info), detected_at.
        """
        current_gaps = self._mapper.get_gap_analysis()
        current_ids = {g["framework_id"] for g in current_gaps}

        alerts: list[dict[str, Any]] = []

        if self._last_gap_snapshot is not None:
            previous_ids = {g["framework_id"] for g in self._last_gap_snapshot}

            # New gaps
            for fw_id in current_ids - previous_ids:
                gap = next(g for g in current_gaps if g["framework_id"] == fw_id)
                alerts.append({
                    "alert_id": str(uuid.uuid4()),
                    "type": "new_gap",
                    "framework_id": fw_id,
                    "message": (
                        f"New coverage gap detected for {_framework_name(fw_id)}: "
                        f"{len(gap['requirement_ids'])} requirements uncovered"
                    ),
                    "severity": "high",
                    "detected_at": datetime.now(timezone.utc).isoformat(),
                })

            # Resolved gaps
            for fw_id in previous_ids - current_ids:
                alerts.append({
                    "alert_id": str(uuid.uuid4()),
                    "type": "gap_resolved",
                    "framework_id": fw_id,
                    "message": (
                        f"Coverage gap resolved for {_framework_name(fw_id)}"
                    ),
                    "severity": "info",
                    "detected_at": datetime.now(timezone.utc).isoformat(),
                })

        # Update snapshot
        self._last_gap_snapshot = current_gaps

        return alerts

    def get_evidence_summary(self) -> dict[str, Any]:
        """Aggregated evidence summary across all supported frameworks.

        Iterates all frameworks, calling ``ManifestEngine.generate()`` for
        each. Per-framework exceptions are caught for graceful degradation.

        Returns:
            dict with total_requirements, satisfied, missing, stale, and
            a per_framework breakdown list.
        """
        cached = self._get_cache("get_evidence_summary")
        if cached is not None:
            return cached  # type: ignore[return-value]

        frameworks = self._manifest_engine.supported_frameworks()

        total_requirements = 0
        total_satisfied = 0
        total_missing = 0
        total_stale = 0
        per_framework: list[dict[str, Any]] = []

        for fw_id in frameworks:
            try:
                manifest = self._manifest_engine.generate(fw_id)
                fw_total = len(manifest.requirements)
                total_requirements += fw_total
                total_satisfied += manifest.satisfied_count
                total_missing += manifest.missing_count
                total_stale += manifest.stale_count

                per_framework.append({
                    "framework_id": fw_id,
                    "framework_name": _framework_name(fw_id),
                    "total": fw_total,
                    "satisfied": manifest.satisfied_count,
                    "missing": manifest.missing_count,
                    "stale": manifest.stale_count,
                })
            except Exception:
                # Graceful degradation — skip this framework
                per_framework.append({
                    "framework_id": fw_id,
                    "framework_name": _framework_name(fw_id),
                    "total": 0,
                    "satisfied": 0,
                    "missing": 0,
                    "stale": 0,
                    "error": "manifest_generation_failed",
                })

        result: dict[str, Any] = {
            "total_requirements": total_requirements,
            "satisfied": total_satisfied,
            "missing": total_missing,
            "stale": total_stale,
            "per_framework": per_framework,
        }

        self._set_cache("get_evidence_summary", result)
        return result

    # ------------------------------------------------------------------
    # Risk overview (MOCK-BR-004)
    # ------------------------------------------------------------------

    def get_risk_overview(self) -> dict[str, Any]:
        """Aggregate risk by framework: count of controls per RiskLevel.

        Returns a dict with ``frameworks`` (mapping each framework_id to a
        per-level control count), ``total_scores``, and ``computed_at``.

        Returns ``{"error": "risk_calculator not configured"}`` if no
        calculator was injected at construction time.
        """
        cached = self._get_cache("get_risk_overview")
        if cached is not None:
            return cached  # type: ignore[return-value]

        if self._risk_calculator is None:
            return {"error": "risk_calculator not configured"}

        scores = self._risk_calculator.compute_all()
        frameworks: dict[str, dict[str, int]] = {}
        for score in scores:
            fw = score.framework_id
            if fw not in frameworks:
                frameworks[fw] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
            level_key = score.risk_level.value.upper()
            frameworks[fw][level_key] += 1

        result: dict[str, Any] = {
            "frameworks": frameworks,
            "total_scores": len(scores),
            "computed_at": datetime.now(timezone.utc).isoformat(),
        }
        self._set_cache("get_risk_overview", result)
        return result

    def get_risk_detail(self, framework_id: str) -> list[dict[str, Any]]:
        """Per-control risk scores for a specific framework.

        Requires ``risk_calculator`` to have been injected.  Returns an
        empty list if no calculator is configured or the framework is
        unknown.
        """
        cached = self._get_cache(f"get_risk_detail:{framework_id}")
        if cached is not None:
            return cached  # type: ignore[return-value]

        if self._risk_calculator is None:
            return []

        try:
            scores = self._risk_calculator.compute_by_framework(framework_id)
        except Exception:
            return []

        result = [s.to_dict() for s in scores]
        self._set_cache(f"get_risk_detail:{framework_id}", result)
        return result

    def get_drift_alerts(self) -> list[dict[str, Any]]:
        """Recent drift alerts from the DriftDetector.

        Requires ``drift_detector`` to have been injected.  Returns an
        empty list if no detector is configured.
        """
        cached = self._get_cache("get_drift_alerts")
        if cached is not None:
            return cached  # type: ignore[return-value]

        if self._drift_detector is None:
            return []

        alerts = self._drift_detector.detect()
        result = [a.to_dict() for a in alerts]
        self._set_cache("get_drift_alerts", result)
        return result

    def get_regulatory_changes(self) -> list[dict[str, Any]]:
        """Recent regulatory landscape changes + external regulatory events.

        Merges external regulatory events (from ``RegulatoryEventStore``) with
        internal landscape changes (from ``RegulatoryLandscapeMonitor``).

        Requires either ``regulatory_monitor`` or ``regulatory_event_store``
        to have been injected.  Returns an empty list if neither is configured.
        """
        cached = self._get_cache("get_regulatory_changes")
        if cached is not None:
            return cached  # type: ignore[return-value]

        if self._regulatory_event_store is not None:
            from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_event_feed import (
                get_regulatory_event_feed,
            )
            result = get_regulatory_event_feed(
                event_store=self._regulatory_event_store,
                landscape_monitor=self._regulatory_monitor,
            )
            self._set_cache("get_regulatory_changes", result)
            return result

        if self._regulatory_monitor is None:
            return []

        try:
            changes = self._regulatory_monitor.check_for_changes()
        except Exception:
            return []

        result = [c.to_dict() for c in changes]
        self._set_cache("get_regulatory_changes", result)
        return result

    def get_governance_intelligence(
        self,
        org_id: str | None = None,
        *,
        assessment_store: Any | None = None,
        resilience_store: Any | None = None,
    ) -> dict[str, Any]:
        """WQ-INTEL-B1: curated, read-only governance-intelligence view for a tenant.
        Surfaces anomalies + conflicts + pending policy-refinement proposals to a human
        authority. NEVER approves/applies a proposal or touches the enforcement floor."""
        from src.protocols.runtime.dashboard_api.governance_intelligence import build_governance_intelligence
        from src.protocols.runtime.governance.intelligence.store import AssessmentStore
        from src.protocols.runtime.governance.resilience.store import ResilienceStore
        astore = assessment_store if assessment_store is not None else AssessmentStore()
        rstore = resilience_store if resilience_store is not None else ResilienceStore()
        return build_governance_intelligence(astore, rstore, org_id)

    def ratify_proposal(
        self,
        proposal_id: str,
        *,
        decision: str,
        actor_id: str,
        reason: str,
        proposed_policy_delta: dict[str, Any],
        resilience_store: Any | None = None,
    ) -> dict[str, Any]:
        """WQ-INTEL-B2: human accept/reject of a pending policy-refinement proposal.
        Transitions the learning ledger only (proposal→approved/rejected); never applies to
        or mutates the enforcement floor."""
        from src.protocols.runtime.dashboard_api.governance_intelligence import ratify_proposal
        from src.protocols.runtime.governance.resilience.store import ResilienceStore
        rstore = resilience_store if resilience_store is not None else ResilienceStore()
        return ratify_proposal(rstore, proposal_id, decision=decision, actor_id=actor_id,
                               reason=reason, proposed_policy_delta=proposed_policy_delta)


# ---------------------------------------------------------------------------
# Module-level singleton (following evidence_api.py pattern)
# ---------------------------------------------------------------------------

_pipeline: DashboardPipeline | None = None


def get_pipeline(
    risk_calculator: ResidualRiskCalculator | None = None,
    drift_detector: DriftDetector | None = None,
    regulatory_monitor: RegulatoryLandscapeMonitor | None = None,
) -> DashboardPipeline:
    """Return the module-level DashboardPipeline singleton.

    Creates a default instance on first call (lazy init).
    Optional risk component kwargs are forwarded to the constructor.
    """
    global _pipeline
    if _pipeline is None:
        store = ControlInventoryStore()
        _pipeline = DashboardPipeline(
            store=store,
            mapper=CoverageMapper(store=store),
            manifest_engine=ManifestEngine(),
            risk_calculator=risk_calculator,
            drift_detector=drift_detector,
            regulatory_monitor=regulatory_monitor,
        )
    return _pipeline


def configure_pipeline(pipeline: DashboardPipeline) -> None:
    """Set the module-level DashboardPipeline (dependency injection)."""
    global _pipeline
    _pipeline = pipeline
