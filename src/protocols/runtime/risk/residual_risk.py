"""ResidualRiskCalculator — composite risk scoring for OBEXGATE.

WQ-UNI-3237 (MOCK-BR-004). REQ IDs: 001, 002, 003, 004, 022

Computes residual risk per control per framework from four dimensions:

  - effectiveness_score    (weight 0.35) — inverted from ControlEntry.gap_score
  - coverage_gap_risk      (weight 0.30) — derived from CoverageMapper gap analysis
  - violation_severity     (weight 0.20) — derived from ComplianceMonitor violations
  - attestation_freshness  (weight 0.15) — derived from ManifestEngine requirement status

Composite formula:
    risk = (1 - effectiveness) * 0.35 + coverage_gap * 0.30
         + violation_severity * 0.20 + (1 - attestation_freshness) * 0.15

Lower composite = better compliance posture.  RiskLevel thresholds:

    0.0  .. 0.25 -> LOW
    0.25 .. 0.50 -> MEDIUM
    0.50 .. 0.75 -> HIGH
    0.75 .. 1.0  -> CRITICAL

Every score carries an ``explanation`` field that traces each input to its
source — Witness tetrad compatible (each dimension is an independently
attestable fact).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.risk import RiskLevel, RiskScore

# Weighting constants
W_EFFECTIVENESS = 0.35
W_COVERAGE_GAP = 0.30
W_VIOLATION_SEVERITY = 0.20
W_ATTESTATION_FRESHNESS = 0.15


class ResidualRiskCalculator:
    """Computes residual risk from existing compliance data sources.

    Reads from ``ControlInventoryStore``, ``CoverageMapper``,
    ``ComplianceMonitor``, and ``ManifestEngine``.  Optionally reads
    per-control shadow mode from ``ShadowControlRegistry``.

    **Thread safety:** this class is **not** thread-safe by itself.  Each
    caller should either own its own instance or serialise access at a
    higher level.

    Parameters
    ----------
    store:
        ControlInventoryStore instance.
    compliance_monitor:
        ComplianceMonitor instance.
    manifest_engine:
        ManifestEngine instance.
    shadow_registry:
        Optional ShadowControlRegistry instance.  When provided, per-control
        shadow mode is read via ``get_mode(control_id)``.
    """

    def __init__(
        self,
        store: Any,
        compliance_monitor: Any,
        manifest_engine: Any,
        shadow_registry: Any | None = None,
    ) -> None:
        self._store = store
        self._compliance_monitor = compliance_monitor
        self._manifest_engine = manifest_engine
        self._shadow_registry = shadow_registry

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def compute(self, control_id: str, framework_id: str) -> RiskScore:
        """Compute residual risk for a single control within a framework.

        Parameters
        ----------
        control_id:
            Unique control identifier (e.g. "CTRL-001").
        framework_id:
            Compliance framework identifier (e.g. "SOC2_TSC").

        Returns
        -------
        RiskScore
            Fully populated risk score with explainable attribution.

        Raises
        ------
        ValueError
            If *control_id* is not found in the control inventory.
        """
        explanation_parts: list[str] = []
        now = datetime.now(timezone.utc).isoformat()

        # --- Effectiveness score (from gap_score) ---
        entry = self._store.get(control_id)
        if entry is None:
            raise ValueError(
                f"Control '{control_id}' not found in inventory"
            )
        gap_score = entry.gap_score if entry.gap_score is not None else 0.5
        # Invert: gap_score 0.0 (no gap) -> effectiveness 1.0 (fully effective)
        effectiveness = 1.0 - gap_score
        explanation_parts.append(
            f"effectiveness={effectiveness:.4f} from gap_score={gap_score}, inverted"
        )

        # --- Coverage gap risk (from CoverageMapper) ---
        coverage_gap_risk = self._compute_coverage_gap(control_id, framework_id)
        explanation_parts.append(
            f"coverage_gap_risk={coverage_gap_risk:.4f}"
        )

        # --- Violation severity (from ComplianceMonitor) ---
        violations = self._compliance_monitor.get_violations()
        control_violations = [v for v in violations if getattr(v, "procedure_id", "") == control_id]
        violation_severity = self._compute_violation_severity(control_violations)
        explanation_parts.append(
            f"violation_severity={violation_severity:.4f} from "
            f"{len(control_violations)} violation(s)"
        )

        # --- Attestation freshness (from ManifestEngine) ---
        attestation_freshness = self._compute_attestation_freshness(framework_id)
        explanation_parts.append(
            f"attestation_freshness={attestation_freshness:.4f}"
        )

        # --- Composite ---
        composite = (
            (1.0 - effectiveness) * W_EFFECTIVENESS
            + coverage_gap_risk * W_COVERAGE_GAP
            + violation_severity * W_VIOLATION_SEVERITY
            + (1.0 - attestation_freshness) * W_ATTESTATION_FRESHNESS
        )
        # Clamp to [0.0, 1.0]
        composite = max(0.0, min(1.0, composite))
        risk_level = RiskLevel.from_composite(composite)
        explanation_parts.append(
            f"composite={composite:.4f} = (1-{effectiveness:.4f})*{W_EFFECTIVENESS} + "
            f"{coverage_gap_risk:.4f}*{W_COVERAGE_GAP} + "
            f"{violation_severity:.4f}*{W_VIOLATION_SEVERITY} + "
            f"(1-{attestation_freshness:.4f})*{W_ATTESTATION_FRESHNESS} -> {risk_level.value}"
        )

        # --- Shadow mode ---
        shadow_mode = self._check_shadow_mode(control_id)
        if shadow_mode:
            explanation_parts.append("shadow_mode=True (informational only)")

        return RiskScore(
            control_id=control_id,
            framework_id=framework_id,
            effectiveness_score=effectiveness,
            coverage_gap_risk=coverage_gap_risk,
            violation_severity=violation_severity,
            attestation_freshness=attestation_freshness,
            composite_risk=composite,
            risk_level=risk_level,
            computed_at=now,
            shadow_mode=shadow_mode,
            explanation="; ".join(explanation_parts),
        )

    def compute_all(self) -> list[RiskScore]:
        """Compute residual risk across all controls and all frameworks.

        Iterates every control in the inventory and every framework in the
        registry.  A single control mapped to multiple frameworks produces
        one ``RiskScore`` per framework mapping.

        Returns
        -------
        list[RiskScore]
            One score per control-framework pair.
        """
        from src.protocols.runtime.compliance.evidence_manifest.frameworks import FRAMEWORK_REGISTRY  # noqa: PLC0415

        controls = self._store.list_all()
        scores: list[RiskScore] = []
        for entry in controls:
            # Determine which frameworks this control maps to
            fw_refs = getattr(entry, "framework_refs", None) or list(FRAMEWORK_REGISTRY)
            for fw_id in fw_refs:
                try:
                    scores.append(self.compute(entry.control_id, fw_id))
                except (ValueError, KeyError):
                    continue
        return scores

    def compute_by_framework(self, framework_id: str) -> list[RiskScore]:
        """Compute residual risk for all controls mapped to *framework_id*.

        Parameters
        ----------
        framework_id:
            Compliance framework identifier.

        Returns
        -------
        list[RiskScore]
            One score per control mapped to this framework.
        """
        controls = self._store.list_all()
        scores: list[RiskScore] = []
        for entry in controls:
            fw_refs = getattr(entry, "framework_refs", None) or []
            if framework_id in fw_refs:
                try:
                    scores.append(self.compute(entry.control_id, framework_id))
                except (ValueError, KeyError):
                    continue
        return scores

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _compute_coverage_gap(self, control_id: str, framework_id: str) -> float:
        """Derive coverage gap risk from the CoverageMapper.

        Returns a value in [0.0, 1.0] where 1.0 = complete coverage gap.
        """
        try:
            mapper = getattr(self._store, "_mapper", None)
            if mapper is None:
                # Fallback: compute from coverage_mapper
                from src.protocols.runtime.compliance.ai_cbom.coverage_mapper import CoverageMapper  # noqa: PLC0415, F811
                mapper = CoverageMapper(store=self._store)

            gaps = mapper.get_gap_analysis()
            for gap in gaps:
                if gap.get("framework_id") == framework_id:
                    total = gap.get("total_requirements", 1)
                    uncovered = len(gap.get("requirement_ids", []))
                    if total > 0:
                        return min(1.0, uncovered / total)
            return 0.0
        except Exception:
            return 0.5  # Default moderate risk on error

    def _compute_violation_severity(self, violations: list) -> float:
        """Compute violation severity from a list of violations.

        Severity is based on count and kind:
          - 0 violations -> 0.0
          - 1 violation   -> 0.3
          - 2 violations  -> 0.5
          - 3-4 violations  -> 0.8
          - 5+ violations   -> 1.0
          - Bypass violations (P0) -> 1.0 regardless of count
        """
        if not violations:
            return 0.0

        # Check for bypass-level violations
        for v in violations:
            kind = getattr(v, "violation_kind", None) or getattr(v, "kind", "")
            kind_str = str(kind).lower() if kind else ""
            if "bypass" in kind_str:
                return 1.0

        count = len(violations)
        if count == 1:
            return 0.3
        if count == 2:
            return 0.5
        if count >= 5:
            return 1.0
        return 0.8  # 3-4 violations

    def _compute_attestation_freshness(self, framework_id: str) -> float:
        """Compute attestation freshness for a framework.

        Returns 1.0 if all requirements are satisfied, 0.0 if all are
        missing, and a proportional value in between.

        Raises
        ------
        ValueError
            Propagated from ManifestEngine for unknown frameworks.
        """
        try:
            manifest = self._manifest_engine.generate(framework_id)
        except ValueError:
            raise  # unknown framework — let caller handle / skip
        except Exception:
            return 0.5  # Default moderate freshness on unexpected errors
        reqs = manifest.requirements
        if not reqs:
            return 0.5
        satisfied = sum(1 for r in reqs if r.status == "satisfied")
        stale = sum(1 for r in reqs if r.status == "stale")
        total = len(reqs)
        # Freshness score: fully satisfied = 1.0, any stale reduces it
        freshness = satisfied / total
        if stale > 0:
            freshness *= max(0.0, 1.0 - (stale / total))
        return freshness

    def _check_shadow_mode(self, control_id: str) -> bool:
        """Check whether a control is in shadow mode.

        Returns True if the shadow_registry reports SHADOW or CANDIDATE
        mode for this control.
        """
        if self._shadow_registry is None:
            return False
        try:
            mode = self._shadow_registry.get_mode(control_id)
            mode_str = str(mode.value if hasattr(mode, "value") else mode).lower()
            return mode_str in ("shadow", "candidate")
        except Exception:
            return False
