"""
WQ-UNI-045 — Sector Coverage Enforcement Engine: Store

Append-only store for sector coverage mappings and violations.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All sector mappings must be recorded
  - Queryable: Support lookup by entity_id, sector, coverage status
  - Deterministic: Same queries always return same results
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .sector_coverage_schema import (
    SectorMapping,
    SectorCoverageViolation,
    SectorCoverageResult,
    SectorType,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_SECTOR_MAPPINGS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "sector_mappings.jsonl"
_SECTOR_VIOLATIONS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "sector_violations.jsonl"
_SECTOR_RESULTS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "sector_results.jsonl"


# ---------------------------------------------------------------------------
# Sector Mapping Store
# ---------------------------------------------------------------------------

class SectorMappingStore:
    """
    Append-only store for sector mappings.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _SECTOR_MAPPINGS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._mappings: List[SectorMapping] = []
        self._index_by_entity: Dict[str, List[int]] = {}
        self._index_by_sector: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing mappings from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    mapping = SectorMapping(
                        mapping_id=raw["mapping_id"],
                        entity_id=raw["entity_id"],
                        entity_type=raw["entity_type"],
                        sectors=[SectorType(s) for s in raw["sectors"]],
                        mapped_by=raw["mapped_by"],
                        mapped_at=raw["mapped_at"],
                        temporal_validity=raw.get("temporal_validity"),
                    )
                    self._mappings.append(mapping)
                    self._index_mapping(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_mapping(self, idx: int) -> None:
        """Index a mapping by entity_id and sector."""
        mapping = self._mappings[idx]

        # Index by entity
        if mapping.entity_id not in self._index_by_entity:
            self._index_by_entity[mapping.entity_id] = []
        self._index_by_entity[mapping.entity_id].append(idx)

        # Index by sector
        for sector in mapping.sectors:
            sector_key = sector.value
            if sector_key not in self._index_by_sector:
                self._index_by_sector[sector_key] = []
            self._index_by_sector[sector_key].append(idx)

    def append(self, mapping: SectorMapping) -> None:
        """
        Append a sector mapping to the store (append-only).

        Args:
            mapping: SectorMapping to append

        Raises:
            ValueError: If mapping is None
        """
        if mapping is None:
            raise ValueError("SectorMappingStore.append: mapping cannot be None")

        with self._lock:
            idx = len(self._mappings)
            self._mappings.append(mapping)
            self._index_mapping(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(mapping.to_dict()) + "\n")

    def get_by_entity(self, entity_id: str) -> List[SectorMapping]:
        """Return all mappings for a specific entity."""
        indices = self._index_by_entity.get(entity_id, [])
        return [self._mappings[i] for i in indices]

    def get_by_sector(self, sector: SectorType) -> List[SectorMapping]:
        """Return all mappings for a specific sector."""
        indices = self._index_by_sector.get(sector.value, [])
        return [self._mappings[i] for i in indices]

    def get_all(self) -> List[SectorMapping]:
        """Return all mappings in chronological order."""
        return list(self._mappings)

    def get_coverage_summary(self) -> Dict[str, Any]:
        """Return summary of sector coverage across all entities."""
        sector_counts: Dict[str, int] = {}
        entity_count = len(self._mappings)

        for mapping in self._mappings:
            for sector in mapping.sectors:
                sector_counts[sector.value] = sector_counts.get(sector.value, 0) + 1

        return {
            "total_entities": entity_count,
            "sectors_covered": len(sector_counts),
            "sector_distribution": sector_counts,
        }


# ---------------------------------------------------------------------------
# Sector Violation Store
# ---------------------------------------------------------------------------

class SectorViolationStore:
    """
    Append-only store for sector coverage violations.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _SECTOR_VIOLATIONS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._violations: List[SectorCoverageViolation] = []
        self._index_by_entity: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing violations from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    violation = SectorCoverageViolation(
                        violation_id=raw["violation_id"],
                        entity_id=raw["entity_id"],
                        violation_type=raw["violation_type"],
                        missing_sectors=raw.get("missing_sectors", []),
                        reason=raw["reason"],
                        detected_at=raw["detected_at"],
                        detected_by=raw["detected_by"],
                    )
                    self._violations.append(violation)
                    self._index_violation(idx)
                except (json.JSONDecodeError, KeyError):
                    continue

    def _index_violation(self, idx: int) -> None:
        """Index a violation by entity_id and violation_type."""
        violation = self._violations[idx]

        if violation.entity_id not in self._index_by_entity:
            self._index_by_entity[violation.entity_id] = []
        self._index_by_entity[violation.entity_id].append(idx)

        if violation.violation_type not in self._index_by_type:
            self._index_by_type[violation.violation_type] = []
        self._index_by_type[violation.violation_type].append(idx)

    def append(self, violation: SectorCoverageViolation) -> None:
        """Append a violation to the store (append-only)."""
        if violation is None:
            raise ValueError("SectorViolationStore.append: violation cannot be None")

        with self._lock:
            idx = len(self._violations)
            self._violations.append(violation)
            self._index_violation(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(violation.to_dict()) + "\n")

    def get_by_entity(self, entity_id: str) -> List[SectorCoverageViolation]:
        """Return all violations for a specific entity."""
        indices = self._index_by_entity.get(entity_id, [])
        return [self._violations[i] for i in indices]

    def get_by_type(self, violation_type: str) -> List[SectorCoverageViolation]:
        """Return all violations of a specific type."""
        indices = self._index_by_type.get(violation_type, [])
        return [self._violations[i] for i in indices]

    def get_all(self) -> List[SectorCoverageViolation]:
        """Return all violations in chronological order."""
        return list(self._violations)


# ---------------------------------------------------------------------------
# Sector Result Store
# ---------------------------------------------------------------------------

class SectorResultStore:
    """
    Append-only store for sector coverage evaluation results.

    Thread-safe: Uses a lock for append operations.
    Supports deterministic replay via hash verification.
    """

    def __init__(self, storage_path: Path = _SECTOR_RESULTS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._results: List[SectorCoverageResult] = []
        self._index_by_entity: Dict[str, List[int]] = {}
        self._index_by_hash: Dict[str, int] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing results from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    result = SectorCoverageResult(
                        result_id=raw["result_id"],
                        entity_id=raw["entity_id"],
                        coverage_status=raw["coverage_status"],
                        covered_sectors=raw.get("covered_sectors", []),
                        missing_sectors=raw.get("missing_sectors", []),
                        controls_enforced=raw.get("controls_enforced", []),
                        evaluated_at=raw["evaluated_at"],
                        trace_id=raw["trace_id"],
                        deterministic_hash=raw["deterministic_hash"],
                    )
                    self._results.append(result)
                    self._index_result(idx)
                except (json.JSONDecodeError, KeyError):
                    continue

    def _index_result(self, idx: int) -> None:
        """Index a result by entity_id and hash."""
        result = self._results[idx]

        if result.entity_id not in self._index_by_entity:
            self._index_by_entity[result.entity_id] = []
        self._index_by_entity[result.entity_id].append(idx)

        self._index_by_hash[result.deterministic_hash] = idx

    def append(self, result: SectorCoverageResult) -> None:
        """Append a result to the store (append-only)."""
        if result is None:
            raise ValueError("SectorResultStore.append: result cannot be None")

        with self._lock:
            idx = len(self._results)
            self._results.append(result)
            self._index_result(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(result.to_dict()) + "\n")

    def get_by_entity(self, entity_id: str) -> List[SectorCoverageResult]:
        """Return all results for a specific entity."""
        indices = self._index_by_entity.get(entity_id, [])
        return [self._results[i] for i in indices]

    def get_by_hash(self, deterministic_hash: str) -> Optional[SectorCoverageResult]:
        """Return result by deterministic hash (for replay validation)."""
        idx = self._index_by_hash.get(deterministic_hash)
        if idx is None:
            return None
        return self._results[idx]

    def get_all(self) -> List[SectorCoverageResult]:
        """Return all results in chronological order."""
        return list(self._results)


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------

_SECTOR_MAPPING_STORE = SectorMappingStore()
_SECTOR_VIOLATION_STORE = SectorViolationStore()
_SECTOR_RESULT_STORE = SectorResultStore()


def get_sector_mapping_store() -> SectorMappingStore:
    """Get the sector mapping store singleton."""
    return _SECTOR_MAPPING_STORE


def get_sector_violation_store() -> SectorViolationStore:
    """Get the sector violation store singleton."""
    return _SECTOR_VIOLATION_STORE


def get_sector_result_store() -> SectorResultStore:
    """Get the sector result store singleton."""
    return _SECTOR_RESULT_STORE
