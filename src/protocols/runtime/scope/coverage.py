"""
GovernanceCoverageChecker — WQ-311.

Detects and surfaces ungoverned areas by computing a coverage score and
categorising all identified blind spots for an organisation.

Coverage model
--------------
An org has complete governance coverage when:
  1. Every asset discoverable via ScopeGapDetector is declared and included.
  2. Every submitted workflow is registered against a scope entry via
     WorkflowScopeTracker.
  3. No declared exclusions are missing an exclusion_reason (data-quality gaps
     surfaced by ScopeRegistry.list_gaps()).

Coverage score
--------------
score = governed_count / total_count

  governed_count = (declared+included assets) + (registered workflows)
  total_count    = (discovered assets) + (all_workflow_ids count)

Score is 0.0 when total_count == 0 (nothing known → nothing governed).
Score is in [0.0, 1.0].

Blind-spot categories
---------------------
  undeclared_asset     — asset name discoverable but absent from declaration
  ungoverned_workflow  — workflow ID present but not registered against a scope entry
  exclusion_data_gap   — ScopeEntry with included=False and no exclusion_reason

All consumers should treat score < 1.0 as requiring attention.  A score of 1.0
combined with zero blind_spots is the only fully-governed state.  Note that
exclusion_data_gaps do NOT penalise the score (they are data-quality issues on
intentionally excluded items, not ungoverned items), but they are surfaced as
blind spots so they can be remediated.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.protocols.runtime.scope.gap_detector import ScopeGapDetector
from src.protocols.runtime.scope.registry import ScopeRegistry
from src.protocols.runtime.scope.tracker import WorkflowScopeTracker


# ---------------------------------------------------------------------------
# Value types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BlindSpot:
    """
    A single identified governance blind spot.

    Fields
    ------
    category : One of "undeclared_asset", "ungoverned_workflow",
               "exclusion_data_gap".
    name     : Asset name, workflow ID, or entry name that is the subject.
    detail   : Human-readable explanation of why this is a blind spot.
    """

    category: str  # undeclared_asset | ungoverned_workflow | exclusion_data_gap
    name: str
    detail: str

    def to_dict(self) -> dict:
        return {"category": self.category, "name": self.name, "detail": self.detail}


@dataclass(frozen=True)
class CoverageReport:
    """
    Governance coverage assessment for one organisation.

    Fields
    ------
    org_id          : The organisation assessed.
    score           : Float in [0.0, 1.0]. 1.0 = fully governed.
    governed_count  : Number of governed items (declared+included assets +
                      registered workflows).
    total_count     : Total items assessed (discovered assets + all workflows).
    blind_spots     : Tuple of BlindSpot items identifying ungoverned areas.
    """

    org_id: str
    score: float
    governed_count: int
    total_count: int
    blind_spots: tuple[BlindSpot, ...]

    def to_dict(self) -> dict:
        return {
            "org_id": self.org_id,
            "score": self.score,
            "governed_count": self.governed_count,
            "total_count": self.total_count,
            "blind_spots": [bs.to_dict() for bs in self.blind_spots],
        }


# ---------------------------------------------------------------------------
# Checker
# ---------------------------------------------------------------------------

class GovernanceCoverageChecker:
    """
    Stateless assessor of governance coverage completeness for an org.

    Parameters
    ----------
    registry    : ScopeRegistry to resolve declarations and data-quality gaps.
    gap_detector: ScopeGapDetector to enumerate undeclared assets.
    tracker     : WorkflowScopeTracker to identify ungoverned workflows.

    All three default to default-path instances if not supplied.
    """

    def __init__(
        self,
        registry: Optional[ScopeRegistry] = None,
        gap_detector: Optional[ScopeGapDetector] = None,
        tracker: Optional[WorkflowScopeTracker] = None,
    ) -> None:
        self._registry = registry or ScopeRegistry()
        self._gap_detector = gap_detector or ScopeGapDetector(registry=self._registry)
        self._tracker = tracker or WorkflowScopeTracker()

    def assess(self, org_id: str, all_workflow_ids: list[str]) -> CoverageReport:
        """
        Assess governance coverage completeness for org_id.

        Parameters
        ----------
        org_id           : Organisation to assess.
        all_workflow_ids : Complete list of workflow IDs known to exist for
                           this org.  Workflows absent from the scope tracker
                           are flagged as blind spots.

        Returns
        -------
        CoverageReport with score, counts, and categorised blind spots.
        """
        blind_spots: list[BlindSpot] = []

        # 1. Undeclared assets (discovered but not in declaration)
        undeclared = self._gap_detector.detect(org_id)
        for name in undeclared:
            blind_spots.append(BlindSpot(
                category="undeclared_asset",
                name=name,
                detail=f"Asset '{name}' is discoverable but has no scope declaration entry for org '{org_id}'.",
            ))

        # 2. Ungoverned workflows (exist but not registered against a scope entry)
        ungoverned_wf_ids = self._tracker.list_ungoverned_workflow_ids(
            org_id, all_workflow_ids
        )
        for wf_id in ungoverned_wf_ids:
            blind_spots.append(BlindSpot(
                category="ungoverned_workflow",
                name=wf_id,
                detail=f"Workflow '{wf_id}' has no scope registration for org '{org_id}'.",
            ))

        # 3. Exclusion data-quality gaps (excluded with no reason — not ungoverned,
        #    but a data-quality blind spot that must be remediated)
        all_data_gaps = self._registry.list_gaps()
        org_data_gaps = [g for g in all_data_gaps if True]  # list_gaps() is global;
        # we emit blind spots for every entry regardless of org since list_gaps()
        # doesn't expose org_id — we include them as they indicate declaration quality
        # issues that affect coverage auditability.
        # Note: if list_gaps() is scoped in future, filter by org_id here.
        for entry in all_data_gaps:
            blind_spots.append(BlindSpot(
                category="exclusion_data_gap",
                name=entry.name,
                detail=(
                    f"ScopeEntry '{entry.name}' is excluded (included=False) "
                    "but has no exclusion_reason recorded — declaration is incomplete."
                ),
            ))

        # Score calculation
        # governed = discovered assets that ARE declared (not in undeclared list)
        # + workflows that ARE registered
        declaration = self._registry.get_current(org_id)
        declared_included_count = 0
        if declaration is not None:
            # All discovered assets = undeclared + declared. Declared+included = those
            # that are in the declaration with included=True.
            declared_included_count = sum(
                1 for e in declaration.entries if e.included
            )

        # Total discovered assets = undeclared + all declared entries (included or not)
        declared_total = len(declaration.entries) if declaration else 0
        total_discovered = len(undeclared) + declared_total

        registered_wf_count = len(all_workflow_ids) - len(ungoverned_wf_ids)
        total_count = total_discovered + len(all_workflow_ids)
        governed_count = declared_included_count + registered_wf_count

        if total_count == 0:
            score = 0.0
        else:
            score = round(governed_count / total_count, 4)
            score = min(score, 1.0)

        return CoverageReport(
            org_id=org_id,
            score=score,
            governed_count=governed_count,
            total_count=total_count,
            blind_spots=tuple(blind_spots),
        )
