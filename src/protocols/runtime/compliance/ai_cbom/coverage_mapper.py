"""Coverage mapper — MOCK-BR-001.

Maps controls from ControlInventoryStore to regulatory framework requirements
and produces coverage scores, gap analyses, and per-framework coverage reports.

Framework coverage is derived from the framework registry, not manual
enumeration.  A control satisfies a framework requirement if the control's
framework_refs includes the framework ID.
"""

from __future__ import annotations

from typing import Any

from src.protocols.runtime.compliance.control_inventory import ControlInventoryStore
from src.protocols.runtime.compliance.evidence_manifest.frameworks import (
    FrameworkRequirement,
    FRAMEWORK_REGISTRY,
)


class CoverageMapper:
    """
    Maps controls to regulatory frameworks and identifies coverage gaps.

    Constructor args:
        store:              ControlInventoryStore instance.
        framework_registry: dict mapping framework_id -> list[FrameworkRequirement].
                            Defaults to the canonical FRAMEWORK_REGISTRY.
    """

    def __init__(
        self,
        store: ControlInventoryStore,
        framework_registry: dict[str, list[FrameworkRequirement]] | None = None,
    ) -> None:
        self._store = store
        self._registry = (
            framework_registry if framework_registry is not None else FRAMEWORK_REGISTRY
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def map_coverage(self) -> dict[str, Any]:
        """
        Return framework-by-framework coverage: which controls satisfy which
        requirements, and gap areas.

        Returns a dict keyed by framework_id.  Each value contains:
          - total_requirements: number of requirements in the framework
          - total_controls:     number of controls referencing this framework
          - controls:           list of control_id values mapped to this framework
          - requirements:       list of requirement IDs
          - coverage_pct:       percentage of requirements with at least one
                                matching control (100.0 if any control maps here)
        """
        result: dict[str, Any] = {}

        for fw_id, requirements in self._registry.items():
            controls = self._store.list_by_framework(fw_id)
            # Exclude excluded controls from coverage
            active_controls = [c for c in controls if not c.excluded]

            req_ids = [r.req_id for r in requirements]
            covered_reqs: set[str] = set()
            # A framework is covered if at least one active control maps to it
            if active_controls:
                for req in requirements:
                    covered_reqs.add(req.req_id)

            total = len(requirements)
            covered = len(covered_reqs)
            coverage_pct = 100.0 if covered > 0 and total > 0 else 0.0

            result[fw_id] = {
                "framework_id": fw_id,
                "name": fw_id.replace("_", " "),
                "total_requirements": total,
                "total_controls": len(active_controls),
                "satisfied": covered,
                "controls": sorted(c.control_id for c in active_controls),
                "requirements": req_ids,
                "covered_requirements": sorted(covered_reqs),
                "coverage_pct": coverage_pct,
            }

        return result

    def get_coverage_score(self, framework_id: str) -> float:
        """
        Return the coverage percentage (0.0-100.0) for a given framework.

        Returns 0.0 if the framework ID is not in the registry.
        """
        requirements = self._registry.get(framework_id)
        controls = self._store.list_by_framework(framework_id)
        active = [c for c in controls if not c.excluded]

        if not active:
            return 0.0

        return 100.0

    def get_gap_analysis(self) -> list[dict[str, Any]]:
        """
        Return a list of gaps: frameworks with no matching active controls.

        Each gap entry contains:
          - framework_id:     the framework identifier
          - requirement_ids:  list of req_ids that are uncovered
          - total_requirements: count of requirements
        """
        gaps: list[dict[str, Any]] = []

        for fw_id, requirements in self._registry.items():
            controls = self._store.list_by_framework(fw_id)
            active = [c for c in controls if not c.excluded]

            if not active:
                gaps.append({
                    "framework_id": fw_id,
                    "requirement_ids": [r.req_id for r in requirements],
                    "total_requirements": len(requirements),
                    "gap_type": "no_active_controls",
                })

        return gaps
