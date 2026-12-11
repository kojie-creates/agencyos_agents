"""
CrossMappingSurface — WQ-UNI-3090 (extended in WQ-UNI-3208).

Customer-facing cross-framework control mapping surface.

Derives all cross-references from existing per-framework mappers via the
shared internal_control_id bridge. No separate mapping tables are maintained.
When a new framework mapper is added to FrameworkCatalog, its controls are
automatically included in all cross-mapping queries.

BR-Rec-1 / CBOM contract (WQ-UNI-3208):
    This surface is the precursor to AI CBOM (Control Bill of Materials)
    control inventory. CBOM consumes ``get_all_cross_mappings()`` and
    ``coverage_report()`` outputs as its source of cross-framework provenance;
    do NOT duplicate the bridge logic in the CBOM module. CBOM is an
    aggregator over this surface, not an independent mapping table.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Tuple

from src.protocols.runtime.compliance.cross_mapping.schema import (
    CrossMappingCoverageEntry,
    CrossMappingCoverageReport,
    CrossMappingQuery,
    CrossMappingReference,
    CrossMappingResult,
)
from src.protocols.runtime.compliance.frameworks.catalog import FrameworkCatalog
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    FrameworkControlMapping,
)


class CrossMappingSurface:
    """
    Customer-facing cross-framework mapping surface.

    Methods:
        get_references(framework, control_id) -> CrossMappingResult
            For a given (framework, control_id), return all cross-references
            to controls in other frameworks that share the same internal_control_id.

        get_all_cross_mappings() -> tuple[CrossMappingResult, ...]
            Return cross-mappings for all known framework controls.

        list_bridge_count() -> dict[str, int]
            For each internal_control_id, return how many framework controls
            it bridges across. Useful for identifying high-impact controls.
    """

    def __init__(self, catalog: FrameworkCatalog) -> None:
        """
        Initialise the cross-mapping surface from a FrameworkCatalog.

        Args:
            catalog: An instance of FrameworkCatalog whose Phase 1
                     mappers provide the control mappings.
        """
        self._catalog = catalog
        # Build the reverse index: internal_control_id -> list of FrameworkControlMapping
        self._reverse_index: Dict[str, Tuple[FrameworkControlMapping, ...]] = {}
        self._rebuild_index()

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def get_references(
        self,
        framework: ComplianceFramework,
        control_id: str,
    ) -> CrossMappingResult:
        """
        Return all cross-references for a given (framework, control_id).

        Cross-references are controls in other frameworks that share the same
        internal_control_id with the queried control.

        Args:
            framework:  The source ComplianceFramework.
            control_id: The framework-specific control identifier (clause_ref).

        Returns:
            CrossMappingResult with direct_references to controls in other frameworks.

        Raises:
            KeyError: If the (framework, control_id) combination is not found.
        """
        query = CrossMappingQuery(framework=framework, control_id=control_id)

        # Locate the source mapping
        source_mapping = self._catalog.map_control(framework, control_id)
        shared_id = source_mapping.internal_control_id

        # Look up all controls sharing this internal_control_id
        all_controls = self._reverse_index.get(shared_id, ())

        # Filter out the source control itself
        direct_refs: List[CrossMappingReference] = []
        seen_frameworks: set[ComplianceFramework] = set()

        for other in all_controls:
            # Exclude same-framework references — this is a cross-framework surface
            if other.framework == framework:
                continue
            direct_refs.append(
                CrossMappingReference(
                    source_framework=framework,
                    source_control_id=control_id,
                    target_framework=other.framework,
                    target_control_id=other.clause_ref,
                    shared_internal_control_id=shared_id,
                    target_description=other.description,
                )
            )
            seen_frameworks.add(other.framework)

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        return CrossMappingResult(
            query=query,
            direct_references=tuple(direct_refs),
            framework_count=len(seen_frameworks),
            generated_at=now,
        )

    def get_all_cross_mappings(self) -> Tuple[CrossMappingResult, ...]:
        """
        Return cross-mappings for all known framework controls.

        Iterates over all Phase 1 frameworks and all their implemented
        controls. Phase 2 frameworks are skipped gracefully.

        Returns:
            Tuple of CrossMappingResult, one per control per framework.
        """
        results: List[CrossMappingResult] = []

        for framework in self._get_implemented_frameworks():
            try:
                report = self._catalog.generate_report(framework)
            except NotImplementedError:
                # Phase 2 — skip gracefully
                continue
            for mapping in report.mappings:
                result = self.get_references(framework, mapping.clause_ref)
                results.append(result)

        return tuple(results)

    def coverage_report(
        self,
        source: ComplianceFramework,
        target: ComplianceFramework,
    ) -> CrossMappingCoverageReport:
        """
        Build a coverage report describing how source-framework controls are
        satisfied by target-framework controls via shared internal_control_id.

        For each control in `source`, the entry's `satisfied_by` lists every
        clause_ref in `target` that shares the source control's
        internal_control_id. ``coverage_status`` is "covered" iff
        ``satisfied_by`` is non-empty, "uncovered" iff empty.

        Args:
            source: Source ComplianceFramework.
            target: Target ComplianceFramework.

        Returns:
            CrossMappingCoverageReport with per-control entries and
            covered/uncovered tallies.

        Raises:
            NotImplementedError: If either framework is Phase 2.
        """
        source_report = self._catalog.generate_report(source)
        target_report = self._catalog.generate_report(target)

        # Group target controls by internal_control_id.
        target_by_ctrl: Dict[str, list[str]] = {}
        for tm in target_report.mappings:
            target_by_ctrl.setdefault(tm.internal_control_id, []).append(tm.clause_ref)

        entries: List[CrossMappingCoverageEntry] = []
        covered = 0
        uncovered = 0
        for sm in source_report.mappings:
            satisfied = tuple(target_by_ctrl.get(sm.internal_control_id, ()))
            if satisfied:
                status = "covered"
                covered += 1
            else:
                status = "uncovered"
                uncovered += 1
            entries.append(
                CrossMappingCoverageEntry(
                    source_framework=source,
                    source_control_id=sm.clause_ref,
                    target_framework=target,
                    satisfied_by=satisfied,
                    coverage_status=status,
                )
            )

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return CrossMappingCoverageReport(
            source_framework=source,
            target_framework=target,
            entries=tuple(entries),
            covered_count=covered,
            uncovered_count=uncovered,
            generated_at=now,
        )

    def list_bridge_count(self) -> Dict[str, int]:
        """
        Return the bridge count for each internal_control_id.

        The bridge count is the number of distinct framework controls that
        map to this internal_control_id across all implemented frameworks.
        A high count means the control is widely referenced and a violation
        surfaces implications across many frameworks.

        Returns:
            Dict mapping internal_control_id -> count of framework controls.
        """
        return {
            ctrl_id: len(mappings)
            for ctrl_id, mappings in self._reverse_index.items()
        }

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _rebuild_index(self) -> None:
        """
        (Re)build the reverse index from the current FrameworkCatalog state.

        Iterates over all Phase 1 frameworks and collects their control
        mappings. Phase 2 frameworks that raise NotImplementedError are
        skipped gracefully.
        """
        idx: Dict[str, list[FrameworkControlMapping]] = {}

        for framework in self._get_implemented_frameworks():
            try:
                report = self._catalog.generate_report(framework)
            except NotImplementedError:
                continue
            for mapping in report.mappings:
                ctrl_id = mapping.internal_control_id
                if ctrl_id not in idx:
                    idx[ctrl_id] = []
                idx[ctrl_id].append(mapping)

        self._reverse_index = {
            ctrl_id: tuple(mappings)
            for ctrl_id, mappings in idx.items()
        }

    def _get_implemented_frameworks(self) -> Tuple[ComplianceFramework, ...]:
        """
        Return the list of frameworks to iterate for cross-mapping.

        Includes Phase 1 frameworks plus any additional frameworks that
        may have been added to the catalog beyond the initial four.
        """
        return self._catalog.get_phase1_frameworks()
