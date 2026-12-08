"""
WQ-UNI-048 — AI System Classification Engine: Store

Append-only store for AI system classifications.

Design constraints:
    - Append-only: No modifications after recording
    - Complete: All classifications must be recorded
    - Queryable: Support lookup by system_id, type, risk tier
    - Deterministic: Same queries always return same results
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ai_system_schema import (
    AISystemClassification,
    ClassificationSummary,
    AISystemType,
    RiskTier,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_AI_CLASSIFICATIONS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "ai_classifications.jsonl"


# ---------------------------------------------------------------------------
# AI System Classification Store
# ---------------------------------------------------------------------------

class AISystemClassificationStore:
    """
    Append-only store for AI system classifications.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _AI_CLASSIFICATIONS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._classifications: List[AISystemClassification] = []
        self._index_by_system: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_risk: Dict[str, List[int]] = {}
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
                        system_type=AISystemType(raw["system_type"]),
                        risk_tier=RiskTier(raw["risk_tier"]),
                        applicable_controls=raw.get("applicable_controls", []),
                        classified_at=raw["classified_at"],
                        classified_by=raw["classified_by"],
                        temporal_validity=raw.get("temporal_validity"),
                        classification_basis=raw.get("classification_basis"),
                    )
                    self._classifications.append(classification)
                    self._index_classification(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_classification(self, idx: int) -> None:
        """Index a classification by system_id, type, and risk tier."""
        classification = self._classifications[idx]

        # Index by system
        if classification.system_id not in self._index_by_system:
            self._index_by_system[classification.system_id] = []
        self._index_by_system[classification.system_id].append(idx)

        # Index by type
        type_key = classification.system_type.value
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by risk tier
        risk_key = classification.risk_tier.value
        if risk_key not in self._index_by_risk:
            self._index_by_risk[risk_key] = []
        self._index_by_risk[risk_key].append(idx)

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

    def get_by_system_id(self, system_id: str) -> List[AISystemClassification]:
        """Return all classifications for a specific system."""
        indices = self._index_by_system.get(system_id, [])
        return [self._classifications[i] for i in indices]

    def get_by_type(self, system_type: AISystemType) -> List[AISystemClassification]:
        """Return all classifications of a specific system type."""
        indices = self._index_by_type.get(system_type.value, [])
        return [self._classifications[i] for i in indices]

    def get_by_risk_tier(self, risk_tier: RiskTier) -> List[AISystemClassification]:
        """Return all classifications of a specific risk tier."""
        indices = self._index_by_risk.get(risk_tier.value, [])
        return [self._classifications[i] for i in indices]

    def get_all(self) -> List[AISystemClassification]:
        """Return all classifications in chronological order."""
        return list(self._classifications)

    def get_latest_for_system(self, system_id: str) -> Optional[AISystemClassification]:
        """Return the most recent classification for a system."""
        indices = self._index_by_system.get(system_id, [])
        if not indices:
            return None
        return self._classifications[indices[-1]]

    def get_coverage_summary(self) -> Dict[str, Any]:
        """Return summary of AI system classifications."""
        type_counts: Dict[str, int] = {}
        risk_counts: Dict[str, int] = {}
        total_systems = len(self._classifications)

        for classification in self._classifications:
            type_key = classification.system_type.value
            risk_key = classification.risk_tier.value
            type_counts[type_key] = type_counts.get(type_key, 0) + 1
            risk_counts[risk_key] = risk_counts.get(risk_key, 0) + 1

        return {
            "total_systems": total_systems,
            "types_covered": len(type_counts),
            "type_distribution": type_counts,
            "risk_distribution": risk_counts,
        }

    def generate_summary(self, entity_id: str = "all") -> ClassificationSummary:
        """
        Generate a ClassificationSummary for an entity.

        Args:
            entity_id: Entity to summarize (default "all" for global summary)

        Returns:
            ClassificationSummary with aggregate statistics
        """
        import uuid
        from datetime import datetime, timezone

        classifications = self._classifications  # Global summary
        generated_at = datetime.now(timezone.utc).isoformat()

        by_type: Dict[str, int] = {}
        by_risk_tier: Dict[str, int] = {}

        for c in classifications:
            type_key = c.system_type.value
            risk_key = c.risk_tier.value
            by_type[type_key] = by_type.get(type_key, 0) + 1
            by_risk_tier[risk_key] = by_risk_tier.get(risk_key, 0) + 1

        # Compute deterministic hash
        hash_input = json.dumps({
            "entity_id": entity_id,
            "total_systems": len(classifications),
            "by_type": by_type,
            "by_risk_tier": by_risk_tier,
            "generated_at": generated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return ClassificationSummary(
            summary_id=f"summary_{uuid.uuid4().hex[:16]}",
            entity_id=entity_id,
            total_systems=len(classifications),
            by_type=by_type,
            by_risk_tier=by_risk_tier,
            generated_at=generated_at,
            deterministic_hash=deterministic_hash,
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_AI_CLASSIFICATION_STORE = AISystemClassificationStore()


def get_ai_classification_store() -> AISystemClassificationStore:
    """Get the AI system classification store singleton."""
    return _AI_CLASSIFICATION_STORE
