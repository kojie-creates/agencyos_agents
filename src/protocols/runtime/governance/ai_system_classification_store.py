"""
WQ-UNI-048 — AI System Classification Engine: Store

Append-only stores for AI system classifications and control mappings.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All AI systems must be classified
  - Queryable: Support lookup by system_id, system_type
  - Deterministic: Same queries always return same results
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ai_system_classification_schema import (
    AISystemClassification,
    ClassificationControlMapping,
    ClassificationValidationReport,
    ClassificationAmbiguityError,
    AISystemType,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_CLASSIFICATIONS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "ai_system_classifications.jsonl"
_CONTROL_MAPPINGS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "ai_classification_control_mappings.jsonl"
_AMBIGUITY_ERRORS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "ai_classification_ambiguity_errors.jsonl"


# ---------------------------------------------------------------------------
# AI System Classification Store
# ---------------------------------------------------------------------------

class AISystemClassificationStore:
    """
    Append-only store for AI system classifications.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _CLASSIFICATIONS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._classifications: List[AISystemClassification] = []
        self._index_by_system: Dict[str, int] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing classifications from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    classification = AISystemClassification(
                        classification_id=raw["classification_id"],
                        system_id=raw["system_id"],
                        system_types=[AISystemType(st) for st in raw["system_types"]],
                        classification_basis=raw["classification_basis"],
                        classified_by=raw["classified_by"],
                        classified_at=raw["classified_at"],
                        validated=raw["validated"],
                        validation_hash=raw["validation_hash"],
                    )
                    self._classifications.append(classification)
                    self._index_classification(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_classification(self, idx: int) -> None:
        """Index a classification by system_id and system_type."""
        classification = self._classifications[idx]

        # Index by system (unique)
        self._index_by_system[classification.system_id] = idx

        # Index by type
        for system_type in classification.system_types:
            type_key = system_type.value
            if type_key not in self._index_by_type:
                self._index_by_type[type_key] = []
            self._index_by_type[type_key].append(idx)

    def append(self, classification: AISystemClassification) -> None:
        """
        Append a classification to the store (append-only).

        Args:
            classification: AISystemClassification to append

        Raises:
            ValueError: If classification is None
        """
        if classification is None:
            raise ValueError("AISystemClassificationStore.append: classification cannot be None")

        with self._lock:
            idx = len(self._classifications)
            self._classifications.append(classification)
            self._index_classification(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(classification.to_dict()) + "\n")

    def get_by_system(self, system_id: str) -> Optional[AISystemClassification]:
        """Return classification for a specific system, or None if not found."""
        idx = self._index_by_system.get(system_id)
        if idx is None:
            return None
        return self._classifications[idx]

    def get_by_type(self, system_type: AISystemType) -> List[AISystemClassification]:
        """Return all classifications for a specific system type."""
        indices = self._index_by_type.get(system_type.value, [])
        return [self._classifications[i] for i in indices]

    def get_all(self) -> List[AISystemClassification]:
        """Return all classifications in chronological order."""
        return list(self._classifications)

    def get_classification_summary(self) -> Dict[str, Any]:
        """Return summary statistics for classifications."""
        classified_count = len(self._classifications)
        validated_count = sum(1 for c in self._classifications if c.validated)

        type_counts: Dict[str, int] = {}
        for classification in self._classifications:
            for system_type in classification.system_types:
                type_counts[system_type.value] = type_counts.get(system_type.value, 0) + 1

        return {
            "total_classifications": classified_count,
            "validated_count": validated_count,
            "unvalidated_count": classified_count - validated_count,
            "type_distribution": type_counts,
        }


# ---------------------------------------------------------------------------
# Classification Control Mapping Store
# ---------------------------------------------------------------------------

class ClassificationControlMappingStore:
    """
    Append-only store for classification-to-control mappings.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _CONTROL_MAPPINGS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._mappings: List[ClassificationControlMapping] = []
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_control: Dict[str, List[int]] = {}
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
                    mapping = ClassificationControlMapping(
                        mapping_id=raw["mapping_id"],
                        system_type=AISystemType(raw["system_type"]),
                        control_id=raw["control_id"],
                        applicability=raw["applicability"],
                        rationale=raw["rationale"],
                        mapped_at=raw["mapped_at"],
                        mapped_by=raw["mapped_by"],
                    )
                    self._mappings.append(mapping)
                    self._index_mapping(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_mapping(self, idx: int) -> None:
        """Index a mapping by system_type and control_id."""
        mapping = self._mappings[idx]

        if mapping.system_type.value not in self._index_by_type:
            self._index_by_type[mapping.system_type.value] = []
        self._index_by_type[mapping.system_type.value].append(idx)

        if mapping.control_id not in self._index_by_control:
            self._index_by_control[mapping.control_id] = []
        self._index_by_control[mapping.control_id].append(idx)

    def append(self, mapping: ClassificationControlMapping) -> None:
        """Append a mapping to the store (append-only)."""
        if mapping is None:
            raise ValueError("ClassificationControlMappingStore.append: mapping cannot be None")

        with self._lock:
            idx = len(self._mappings)
            self._mappings.append(mapping)
            self._index_mapping(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(mapping.to_dict()) + "\n")

    def get_by_type(self, system_type: AISystemType) -> List[ClassificationControlMapping]:
        """Return all mappings for a specific system type."""
        indices = self._index_by_type.get(system_type.value, [])
        return [self._mappings[i] for i in indices]

    def get_by_control(self, control_id: str) -> List[ClassificationControlMapping]:
        """Return all mappings for a specific control."""
        indices = self._index_by_control.get(control_id, [])
        return [self._mappings[i] for i in indices]

    def get_all(self) -> List[ClassificationControlMapping]:
        """Return all mappings in chronological order."""
        return list(self._mappings)


# ---------------------------------------------------------------------------
# Ambiguity Error Store
# ---------------------------------------------------------------------------

class ClassificationAmbiguityErrorStore:
    """
    Append-only store for classification ambiguity errors.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _AMBIGUITY_ERRORS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._errors: List[ClassificationAmbiguityError] = []
        self._index_by_system: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing errors from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    error = ClassificationAmbiguityError(
                        error_id=raw["error_id"],
                        system_id=raw["system_id"],
                        error_type=raw["error_type"],
                        reason=raw["reason"],
                        detected_at=raw["detected_at"],
                        detected_by=raw["detected_by"],
                    )
                    self._errors.append(error)
                    self._index_error(idx)
                except (json.JSONDecodeError, KeyError):
                    continue

    def _index_error(self, idx: int) -> None:
        """Index an error by system_id and error_type."""
        error = self._errors[idx]

        if error.system_id not in self._index_by_system:
            self._index_by_system[error.system_id] = []
        self._index_by_system[error.system_id].append(idx)

        if error.error_type not in self._index_by_type:
            self._index_by_type[error.error_type] = []
        self._index_by_type[error.error_type].append(idx)

    def append(self, error: ClassificationAmbiguityError) -> None:
        """Append an error to the store (append-only)."""
        if error is None:
            raise ValueError("ClassificationAmbiguityErrorStore.append: error cannot be None")

        with self._lock:
            idx = len(self._errors)
            self._errors.append(error)
            self._index_error(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(error.to_dict()) + "\n")

    def get_by_system(self, system_id: str) -> List[ClassificationAmbiguityError]:
        """Return all errors for a specific system."""
        indices = self._index_by_system.get(system_id, [])
        return [self._errors[i] for i in indices]

    def get_by_type(self, error_type: str) -> List[ClassificationAmbiguityError]:
        """Return all errors of a specific type."""
        indices = self._index_by_type.get(error_type, [])
        return [self._errors[i] for i in indices]

    def get_all(self) -> List[ClassificationAmbiguityError]:
        """Return all errors in chronological order."""
        return list(self._errors)


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------

_AI_SYSTEM_CLASSIFICATION_STORE = AISystemClassificationStore()
_CLASSIFICATION_CONTROL_MAPPING_STORE = ClassificationControlMappingStore()
_CLASSIFICATION_AMBIGUITY_ERROR_STORE = ClassificationAmbiguityErrorStore()


def get_ai_system_classification_store() -> AISystemClassificationStore:
    """Get the AI system classification store singleton."""
    return _AI_SYSTEM_CLASSIFICATION_STORE


def get_classification_control_mapping_store() -> ClassificationControlMappingStore:
    """Get the classification control mapping store singleton."""
    return _CLASSIFICATION_CONTROL_MAPPING_STORE


def get_classification_ambiguity_error_store() -> ClassificationAmbiguityErrorStore:
    """Get the classification ambiguity error store singleton."""
    return _CLASSIFICATION_AMBIGUITY_ERROR_STORE
