"""
Sector Coverage Engine — WQ-UNI-045.

Provides validation that every mapped sector has at least one applicable control.
This is a schema + validation engine in the governance layer — NOT a runtime pipeline.

Usage:
    from tools.sector_coverage_engine import SectorCoverageEngine

    engine = SectorCoverageEngine()
    gaps = engine.find_gaps(["CTRL-001", "CTRL-002"])
    is_valid, missing = engine.validate_coverage(["CTRL-001", "CTRL-002", "CTRL-003", "CTRL-004"])
    summary = engine.get_sector_coverage(["CTRL-001"])
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

import yaml

SECTOR_MAPPING_PATH = Path(__file__).parent.parent / "context" / "governance" / "sector_coverage" / "sector_mapping.yaml"

SCHEMA_VERSION = "1.0.0"

GapReport = dict[
    str,
    list[dict] | int | float,
]


class SectorCoverageEngine:
    """
    Thread-safe sector coverage validation engine.

    Loads sector-to-control mapping from the governance layer and validates
    that given control_ids provide coverage for all mapped sectors.
    """

    def __init__(self, mapping_path: str | Path | None = None) -> None:
        self._mapping_path = Path(mapping_path) if mapping_path else SECTOR_MAPPING_PATH
        self._lock = threading.Lock()
        self._sectors: dict = {}
        self._load()

    # ---------------------------------------------------------------------- #
    # Persistence
    # ---------------------------------------------------------------------- #

    def _load(self) -> None:
        """Load sector mapping from governance layer YAML."""
        if not self._mapping_path.exists():
            self._sectors = {"sectors": {}}
            return
        with open(self._mapping_path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        self._sectors = data if isinstance(data, dict) else data.get("sectors", {})

    # ---------------------------------------------------------------------- #
    # Public API
    # ---------------------------------------------------------------------- #

    def validate_coverage(self, control_ids: list[str]) -> tuple[bool, list[dict]]:
        """
        Check that the given control_ids provide coverage for ALL sectors.

        Every sector.category.subcategory must have at least one of the given
        control_ids in its control_ids list for coverage to be valid.

        Args:
            control_ids: List of control IDs to check coverage for.

        Returns:
            (is_valid, missing_sectors) where:
            - is_valid: True if all sectors are covered
            - missing_sectors: List of {category, subcategory, missing_controls}
              for each uncovered sector
        """
        control_set = set(control_ids)
        missing: list[dict] = []

        sectors = self._sectors.get("sectors", {})
        for category, subcategories in sectors.items():
            for subcategory, details in subcategories.items():
                sector_controls = set(details.get("control_ids", []))
                if not sector_controls.intersection(control_set):
                    missing.append({
                        "category": category,
                        "subcategory": subcategory,
                        "missing_controls": list(sector_controls),
                    })

        return len(missing) == 0, missing

    def find_gaps(self, control_ids: list[str]) -> GapReport:
        """
        Return a structured gap report listing uncovered sectors.

        Args:
            control_ids: List of control IDs to check coverage for.

        Returns:
            Gap report with:
            - covered: List of {category, subcategory, controls} for covered sectors
            - uncovered: List of {category, subcategory, missing_controls} for uncovered
            - total_sectors: Total number of sectors (subcategories)
            - covered_count: Number of covered sectors
            - coverage_pct: Percentage of sectors covered (0.0 to 100.0)
        """
        control_set = set(control_ids)
        covered: list[dict] = []
        uncovered: list[dict] = []

        sectors = self._sectors.get("sectors", {})
        for category, subcategories in sectors.items():
            for subcategory, details in subcategories.items():
                sector_controls = set(details.get("control_ids", []))
                matched = sector_controls.intersection(control_set)
                if matched:
                    covered.append({
                        "category": category,
                        "subcategory": subcategory,
                        "controls": list(matched),
                    })
                else:
                    uncovered.append({
                        "category": category,
                        "subcategory": subcategory,
                        "missing_controls": list(sector_controls),
                    })

        total_sectors = len(covered) + len(uncovered)
        covered_count = len(covered)
        coverage_pct = (covered_count / total_sectors * 100.0) if total_sectors > 0 else 100.0

        return {
            "covered": covered,
            "uncovered": uncovered,
            "total_sectors": total_sectors,
            "covered_count": covered_count,
            "coverage_pct": coverage_pct,
        }

    def get_sector_coverage(self, control_ids: list[str]) -> dict:
        """
        Return per-sector coverage summary for the given control IDs.

        Args:
            control_ids: List of control IDs to check coverage for.

        Returns:
            Dict mapping (category, subcategory) to coverage status and controls.
        """
        control_set = set(control_ids)
        result: dict = {}

        sectors = self._sectors.get("sectors", {})
        for category, subcategories in sectors.items():
            for subcategory, details in subcategories.items():
                sector_controls = set(details.get("control_ids", []))
                matched = sector_controls.intersection(control_set)
                result[f"{category}/{subcategory}"] = {
                    "covered": bool(matched),
                    "matched_controls": list(matched),
                    "sector_controls": list(sector_controls),
                }

        return result


# --------------------------------------------------------------------------- #
# Module-level convenience functions
# --------------------------------------------------------------------------- #

_DEFAULT_ENGINE: Optional[SectorCoverageEngine] = None
_DEFAULT_ENGINE_LOCK = threading.Lock()


def get_default_engine() -> SectorCoverageEngine:
    """Get or create the default engine instance."""
    global _DEFAULT_ENGINE
    with _DEFAULT_ENGINE_LOCK:
        if _DEFAULT_ENGINE is None:
            _DEFAULT_ENGINE = SectorCoverageEngine()
        return _DEFAULT_ENGINE


def find_gaps(control_ids: list[str]) -> GapReport:
    """Convenience function: find gaps using default engine."""
    return get_default_engine().find_gaps(control_ids)


def validate_coverage(control_ids: list[str]) -> tuple[bool, list[dict]]:
    """Convenience function: validate coverage using default engine."""
    return get_default_engine().validate_coverage(control_ids)


def get_sector_coverage(control_ids: list[str]) -> dict:
    """Convenience function: get sector coverage using default engine."""
    return get_default_engine().get_sector_coverage(control_ids)


if __name__ == "__main__":
    import sys

    engine = SectorCoverageEngine()

    if len(sys.argv) > 1 and sys.argv[1] == "gaps":
        controls = sys.argv[2].split(",") if len(sys.argv) > 2 else []
        import json
        print(json.dumps(engine.find_gaps(controls), ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "validate":
        controls = sys.argv[2].split(",") if len(sys.argv) > 2 else []
        import json
        is_valid, missing = engine.validate_coverage(controls)
        print(f"Valid: {is_valid}")
        if missing:
            print(json.dumps(missing, ensure_ascii=False, indent=2))
    else:
        print("Usage: python sector_coverage_engine.py [gaps|validate] control_ids...")
        print("  gaps     — show gap report")
        print("  validate — check if all sectors covered")
