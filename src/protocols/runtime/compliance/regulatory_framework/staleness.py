# WQ-UNI-3545
"""
StalenessDetector — flag mappings that are outdated relative to the
latest framework version.

Depends on IngestionEngine (version info) and MappingEngine (mappings).
Version-currency check — not TTL-expiry (see regulatory_expiry.py for that).

Usage::

    detector = StalenessDetector(ingestion_engine, mapping_engine)
    report = detector.check_staleness()
    detector.flag_mapping("MAP_X", StalenessStatus.STALE)
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.compliance.regulatory_framework.ingestion import IngestionEngine
from src.protocols.runtime.compliance.regulatory_framework.mapping import MappingEngine
from src.protocols.runtime.compliance.regulatory_framework.schema import (
    ControlMapping,
    StalenessReport,
    StalenessStatus,
)


def _mk_ts() -> str:
    return datetime.now(timezone.utc).isoformat()


_report_counter: int = 0


def _mk_report_id() -> str:
    global _report_counter
    _report_counter += 1
    return f"STALE-{_report_counter:04d}"


class StalenessDetector:
    """
    Detects and flags mappings that are outdated relative to the latest
    framework version.
    """

    def __init__(
        self,
        ingestion_engine: IngestionEngine,
        mapping_engine: MappingEngine,
    ) -> None:
        self._ingestion = ingestion_engine
        self._mapping = mapping_engine

    def check_staleness(
        self, framework_id: str | None = None
    ) -> StalenessReport:
        """Check all mappings for staleness.

        A mapping is stale if its version_id does not match the latest
        framework version, or if its staleness field is already explicitly
        STALE / UNDER_REVIEW.

        Returns a StalenessReport; does NOT auto-flag.
        """
        frameworks = self._ingestion.list_frameworks()
        if framework_id is not None:
            frameworks = tuple(
                fw for fw in frameworks if fw.framework_id == framework_id
            )

        all_stale: list[ControlMapping] = []
        total = 0
        stale_count = 0
        under_review_count = 0
        superseded_count = 0

        for fw in frameworks:
            try:
                latest = self._ingestion.get_latest_version(fw.framework_id)
            except KeyError:
                # No versions ingested — nothing to check
                continue

            mappings = self._mapping.get_mappings_for_framework(
                fw.framework_id
            )
            for m in mappings:
                total += 1
                is_version_stale = m.version_id != latest.version_id
                is_explicit_stale = m.staleness in (
                    StalenessStatus.STALE,
                    StalenessStatus.UNDER_REVIEW,
                    StalenessStatus.SUPERSEDED,
                )

                if is_version_stale or is_explicit_stale:
                    all_stale.append(m)

                    if m.staleness == StalenessStatus.STALE:
                        stale_count += 1
                    elif m.staleness == StalenessStatus.UNDER_REVIEW:
                        under_review_count += 1
                    elif m.staleness == StalenessStatus.SUPERSEDED:
                        superseded_count += 1
                    else:
                        # Version-stale but not explicitly flagged yet
                        stale_count += 1

        return StalenessReport(
            report_id=_mk_report_id(),
            generated_at=_mk_ts(),
            framework_id=framework_id,
            total_mappings=total,
            stale_count=stale_count,
            under_review_count=under_review_count,
            superseded_count=superseded_count,
            stale_mappings=tuple(all_stale),
        )

    def flag_mapping(
        self, mapping_id: str, status: StalenessStatus
    ) -> ControlMapping:
        """Explicitly set a mapping's staleness status.

        Valid transitions:
          - CURRENT → STALE
          - CURRENT → UNDER_REVIEW

        To reset: use clear_flag().

        Raises ValueError for invalid transitions.
        """
        mapping = self._mapping.get_mapping(mapping_id)

        if mapping.staleness != StalenessStatus.CURRENT:
            raise ValueError(
                f"Mapping '{mapping_id}' is already flagged as "
                f"'{mapping.staleness.value}'. Use clear_flag() first "
                f"to reset to CURRENT before re-flagging."
            )

        if status not in (
            StalenessStatus.STALE,
            StalenessStatus.UNDER_REVIEW,
        ):
            raise ValueError(
                f"flag_mapping() only accepts STALE or UNDER_REVIEW, "
                f"got '{status.value}'."
            )

        # Create an updated mapping with the new staleness
        updated = ControlMapping(
            mapping_id=mapping.mapping_id,
            framework_id=mapping.framework_id,
            version_id=mapping.version_id,
            control_id=mapping.control_id,
            internal_rule_id=mapping.internal_rule_id,
            mapping_type=mapping.mapping_type,
            rationale=mapping.rationale,
            mapped_by=mapping.mapped_by,
            staleness=status,
            created_at=mapping.created_at,
            updated_at=_mk_ts(),
        )

        # Write directly to the underlying store (bypassing MappingEngine
        # update_mapping which would create a MappingVersion; this is a
        # staleness metadata change, not a mapping content change)
        self._mapping._mappings[mapping_id] = updated
        return updated

    def clear_flag(self, mapping_id: str) -> ControlMapping:
        """Reset a mapping's staleness to CURRENT.

        Call after the mapping has been updated to the latest version.
        """
        mapping = self._mapping.get_mapping(mapping_id)

        updated = ControlMapping(
            mapping_id=mapping.mapping_id,
            framework_id=mapping.framework_id,
            version_id=mapping.version_id,
            control_id=mapping.control_id,
            internal_rule_id=mapping.internal_rule_id,
            mapping_type=mapping.mapping_type,
            rationale=mapping.rationale,
            mapped_by=mapping.mapped_by,
            staleness=StalenessStatus.CURRENT,
            created_at=mapping.created_at,
            updated_at=_mk_ts(),
        )

        self._mapping._mappings[mapping_id] = updated
        return updated

    def get_stale_mappings(
        self, framework_id: str | None = None
    ) -> tuple[ControlMapping, ...]:
        """Convenience: return all mappings with staleness != CURRENT."""
        all_mappings = self._mapping.list_mappings()
        if framework_id is not None:
            all_mappings = tuple(
                m
                for m in all_mappings
                if m.framework_id == framework_id
            )
        return tuple(
            m for m in all_mappings if m.staleness != StalenessStatus.CURRENT
        )
