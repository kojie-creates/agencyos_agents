"""
WQ-UNI-056 — Capability Risk vs Governance Readiness: Store

Append-only store for capability readiness assessments.

Design constraints:
    - Append-only: No modifications after recording
    - Complete: All assessments must be recorded
    - Queryable: Support lookup by capability_id, verdict, risk level
    - Deterministic: Same queries always return same results
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .capability_readiness_schema import (
    CapabilityReadinessAssessment,
    ReadinessSummary,
    CapabilityRiskLevel,
    GovernanceMaturityLevel,
    ReadinessVerdict,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_READINESS_ASSESSMENTS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "capability_readiness.jsonl"


# ---------------------------------------------------------------------------
# Capability Readiness Store
# ---------------------------------------------------------------------------

class CapabilityReadinessStore:
    """
    Append-only store for capability readiness assessments.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _READINESS_ASSESSMENTS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._assessments: List[CapabilityReadinessAssessment] = []
        self._index_by_capability: Dict[str, List[int]] = {}
        self._index_by_verdict: Dict[str, List[int]] = {}
        self._index_by_risk: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing assessments from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    assessment = CapabilityReadinessAssessment(
                        assessment_id=raw["assessment_id"],
                        capability_id=raw["capability_id"],
                        capability_risk_level=CapabilityRiskLevel(raw["capability_risk_level"]),
                        governance_maturity_level=GovernanceMaturityLevel(raw["governance_maturity_level"]),
                        verdict=ReadinessVerdict(raw["verdict"]),
                        gap_analysis=raw.get("gap_analysis", []),
                        required_mitigations=raw.get("required_mitigations", []),
                        assessed_at=raw["assessed_at"],
                        assessed_by=raw["assessed_by"],
                        temporal_validity=raw.get("temporal_validity"),
                        deterministic_hash=raw.get("deterministic_hash", ""),
                    )
                    self._assessments.append(assessment)
                    self._index_assessment(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_assessment(self, idx: int) -> None:
        """Index an assessment by capability_id, verdict, and risk level."""
        assessment = self._assessments[idx]

        # Index by capability
        if assessment.capability_id not in self._index_by_capability:
            self._index_by_capability[assessment.capability_id] = []
        self._index_by_capability[assessment.capability_id].append(idx)

        # Index by verdict
        verdict_key = assessment.verdict.value
        if verdict_key not in self._index_by_verdict:
            self._index_by_verdict[verdict_key] = []
        self._index_by_verdict[verdict_key].append(idx)

        # Index by risk level
        risk_key = assessment.capability_risk_level.value
        if risk_key not in self._index_by_risk:
            self._index_by_risk[risk_key] = []
        self._index_by_risk[risk_key].append(idx)

    def append(self, assessment: CapabilityReadinessAssessment) -> None:
        """
        Append an assessment to the store (append-only).

        Args:
            assessment: CapabilityReadinessAssessment to append

        Raises:
            ValueError: If assessment is None
        """
        if assessment is None:
            raise ValueError("CapabilityReadinessStore.append: assessment cannot be None")

        with self._lock:
            idx = len(self._assessments)
            self._assessments.append(assessment)
            self._index_assessment(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(assessment.to_dict()) + "\n")

    def get_by_capability_id(self, capability_id: str) -> List[CapabilityReadinessAssessment]:
        """Return all assessments for a specific capability."""
        indices = self._index_by_capability.get(capability_id, [])
        return [self._assessments[i] for i in indices]

    def get_by_verdict(self, verdict: ReadinessVerdict) -> List[CapabilityReadinessAssessment]:
        """Return all assessments with a specific verdict."""
        indices = self._index_by_verdict.get(verdict.value, [])
        return [self._assessments[i] for i in indices]

    def get_by_risk_level(self, risk_level: CapabilityRiskLevel) -> List[CapabilityReadinessAssessment]:
        """Return all assessments of a specific risk level."""
        indices = self._index_by_risk.get(risk_level.value, [])
        return [self._assessments[i] for i in indices]

    def get_all(self) -> List[CapabilityReadinessAssessment]:
        """Return all assessments in chronological order."""
        return list(self._assessments)

    def get_latest_assessment(self, capability_id: str) -> Optional[CapabilityReadinessAssessment]:
        """Return the most recent assessment for a capability."""
        indices = self._index_by_capability.get(capability_id, [])
        if not indices:
            return None
        return self._assessments[indices[-1]]

    def get_blocking_capabilities(self) -> List[str]:
        """Return list of capability IDs with NOT_READY verdict."""
        not_ready_indices = self._index_by_verdict.get("not_ready", [])
        blocking = []
        seen = set()
        for idx in not_ready_indices:
            cap_id = self._assessments[idx].capability_id
            if cap_id not in seen:
                blocking.append(cap_id)
                seen.add(cap_id)
        return sorted(blocking)

    def get_coverage_summary(self) -> Dict[str, Any]:
        """Return summary of capability readiness assessments."""
        risk_counts: Dict[str, int] = {}
        verdict_counts: Dict[str, int] = {}
        total_assessments = len(self._assessments)

        for assessment in self._assessments:
            risk_key = assessment.capability_risk_level.value
            verdict_key = assessment.verdict.value
            risk_counts[risk_key] = risk_counts.get(risk_key, 0) + 1
            verdict_counts[verdict_key] = verdict_counts.get(verdict_key, 0) + 1

        return {
            "total_assessments": total_assessments,
            "verdict_distribution": verdict_counts,
            "risk_distribution": risk_counts,
            "blocking_count": verdict_counts.get("not_ready", 0),
            "ready_count": verdict_counts.get("ready", 0),
        }

    def generate_summary(self, entity_id: str = "all") -> ReadinessSummary:
        """
        Generate a ReadinessSummary for an entity.

        Args:
            entity_id: Entity to summarize (default "all" for global summary)

        Returns:
            ReadinessSummary with aggregate statistics
        """
        import uuid
        from datetime import datetime, timezone

        assessments = self._assessments  # Global summary
        generated_at = datetime.now(timezone.utc).isoformat()

        by_verdict: Dict[str, int] = {}
        by_risk_level: Dict[str, int] = {}
        blocking_capabilities: List[str] = []

        for a in assessments:
            verdict_key = a.verdict.value
            risk_key = a.capability_risk_level.value
            by_verdict[verdict_key] = by_verdict.get(verdict_key, 0) + 1
            by_risk_level[risk_key] = by_risk_level.get(risk_key, 0) + 1

            if a.verdict == ReadinessVerdict.NOT_READY:
                if a.capability_id not in blocking_capabilities:
                    blocking_capabilities.append(a.capability_id)

        # Compute deterministic hash
        hash_input = json.dumps({
            "entity_id": entity_id,
            "total_assessments": len(assessments),
            "by_verdict": by_verdict,
            "by_risk_level": by_risk_level,
            "blocking_capabilities": sorted(blocking_capabilities),
            "generated_at": generated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return ReadinessSummary(
            summary_id=f"summary_{uuid.uuid4().hex[:16]}",
            entity_id=entity_id,
            total_assessments=len(assessments),
            by_verdict=by_verdict,
            by_risk_level=by_risk_level,
            blocking_capabilities=sorted(blocking_capabilities),
            generated_at=generated_at,
            deterministic_hash=deterministic_hash,
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_CAPABILITY_READINESS_STORE = CapabilityReadinessStore()


def get_capability_readiness_store() -> CapabilityReadinessStore:
    """Get the capability readiness store singleton."""
    return _CAPABILITY_READINESS_STORE
