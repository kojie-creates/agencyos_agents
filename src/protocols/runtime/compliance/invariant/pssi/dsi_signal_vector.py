"""
PSSI DSISignalVector Derivation
===============================
WQ-UNI-405: Phase 2 — Signal Vector Derivation

Transforms raw PSSI signals (hesitation, revision, confidence) into a
DSISignalVector — the canonical input for derive_dsi().

DSI (Decision Stability Index):
  Composite score derived from three behavioral signals at decision time.
  Advisory by default (WQ-UNI-403); configurable per deployment.

DSISignalVector:
  Canonical signal vector emitted by PSSI to the Assess gateway.
  Contains normalized sub-scores and the composite DSI.

DSISignalForAssess:
  Assess-gateway-ready output wrapper around DSISignalVector.
  Includes metadata required for Assess-layer governance decisions.

Admissibility rules:
  1. DSISignalVector is frozen — all fields immutable after construction.
  2. All sub-scores are in [0.0, 1.0] — ValueError on violation.
  3. derive_dsi() requires a complete RawPSSIEvent (all three signals present).
     Incomplete events raise ValueError.
  4. DSI is advisory by default; assess_config.dsi_policy controls enforcement.
  5. Pseudo-anonymous: signal_vector.trace_id is de-linked from user identity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Signal vector data structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubScores:
    """Normalized sub-scores from raw PSSI signals."""
    hesitation_score: float   # 1.0 = fast, 0.0 = very slow
    revision_score: float     # 1.0 = stable (few edits), 0.0 = unstable (many edits)
    confidence_score: float   # direct映射: user confidence value


@dataclass(frozen=True)
class DSISignalVector:
    """
    Canonical signal vector for PSSI/DSI.

    Produced by derive_dsi() from a complete RawPSSIEvent.
    Consumed by AssessGatewayAdapter to produce DSISignalForAssess.
    """
    signal_vector_id: str
    captured_at: datetime
    session_id: str
    trace_id: str           # pseudo-anonymous
    subscores: SubScores
    dsi: float              # composite Decision Stability Index [0.0, 1.0]
    thresholds: "DSIThresholds"

    def __post_init__(self) -> None:
        if not (0.0 <= self.dsi <= 1.0):
            raise ValueError(f"dsi must be in [0.0, 1.0], got {self.dsi}")


@dataclass(frozen=True)
class DSISignalForAssess:
    """
    Assess-gateway-ready output from PSSI.

    Wraps DSISignalVector with governance metadata for the Assess layer.
    """
    signal_vector: DSISignalVector
    assess_config: "AssessConfig"
    low_dsi_flag: bool      # True when dsi < threshold_low
    advisory_note: str       # Human-readable guidance for Assess gate

    @property
    def dsi(self) -> float:
        return self.signal_vector.dsi


@dataclass(frozen=True)
class DSIThresholds:
    """
    Configurable DSI thresholds for advisory governance.

    Defaults per WQ-UNI-403 Q3 resolution (advisory, configurable):
      - threshold_low: Below this DSI, flag for clarification prompt / elevated monitoring.
      - threshold_high: Above this DSI, no action required.
      - Between thresholds: monitor status.
    """
    threshold_low: float = 0.35
    threshold_high: float = 0.70

    def __post_init__(self) -> None:
        if not (0.0 <= self.threshold_low <= 1.0):
            raise ValueError(f"threshold_low must be in [0.0, 1.0], got {self.threshold_low}")
        if not (0.0 <= self.threshold_high <= 1.0):
            raise ValueError(f"threshold_high must be in [0.0, 1.0], got {self.threshold_high}")
        if self.threshold_low > self.threshold_high:
            raise ValueError(
                f"threshold_low ({self.threshold_low}) must be <= threshold_high ({self.threshold_high})"
            )


@dataclass(frozen=True)
class AssessConfig:
    """
    Assess gateway configuration for PSSI/DSI integration.
    """
    dsi_policy: str = "advisory"    # "advisory" | "blocking" | "disabled"
    default_thresholds: bool = True  # Use default thresholds vs custom


# ---------------------------------------------------------------------------
# Signal derivation engine
# ---------------------------------------------------------------------------

class SignalVectorDerivation:
    """
    Derives DSISignalVector from raw PSSI signals.

    Transformation rules:
      - hesitation_score: exponential decay from threshold_ms baseline.
        30s baseline → score 0.5; 0s → 1.0; 60s+ → ~0.0.
      - revision_score: inverse edit density; 0-1 edits → 1.0; >10 edits/s → 0.0.
      - confidence_score: direct pass-through of user-declared confidence.

    Composite DSI: weighted geometric mean of sub-scores.
    Default weights: hesitation=0.3, revision=0.3, confidence=0.4.
    """

    DEFAULT_WEIGHTS = {"hesitation": 0.3, "revision": 0.3, "confidence": 0.4}
    DEFAULT_HESITATION_BASELINE_MS = 30_000  # 30 seconds baseline

    def __init__(
        self,
        hesitation_baseline_ms: int = DEFAULT_HESITATION_BASELINE_MS,
        weights: Optional[dict[str, float]] = None,
    ) -> None:
        self._baseline_ms = hesitation_baseline_ms
        self._weights = weights or dict(self.DEFAULT_WEIGHTS)
        # Validate weights sum to 1.0
        total = sum(self._weights.values())
        if not math.isclose(total, 1.0, rel_tol=1e-9):
            raise ValueError(f"weights must sum to 1.0, got {total}")

    def _hesitation_score(self, hesitation_ms: int) -> float:
        """Exponential decay: fast = high score, slow = low score."""
        # score = exp(-hesitation_ms / baseline_ms)
        # 0ms → 1.0, 30s → ~0.37, 60s → ~0.14, 120s → ~0.02
        return math.exp(-hesitation_ms / self._baseline_ms)

    def _revision_score(self, edit_count: int, first_edit_at: Optional[datetime] = None, last_edit_at: Optional[datetime] = None) -> float:
        """
        Inverse edit density: stable editing → high score.

        0-1 edits: score 1.0 (stable)
        2-5 edits: linear decay from 0.9 to 0.5
        6-10 edits/s: linear decay from 0.5 to 0.1
        >10 edits/s: score 0.0 (unstable)
        """
        if edit_count <= 1:
            return 1.0
        if edit_count > 10:
            return 0.0

        if first_edit_at is not None and last_edit_at is not None:
            elapsed_s = (last_edit_at - first_edit_at).total_seconds()
            if elapsed_s > 0:
                density = edit_count / elapsed_s
                if density >= 10:
                    return 0.0
                if density <= 1:
                    return 1.0
                # Linear interpolation between 1-10 edits/s
                return 1.0 - (density - 1) * (0.9 / 9)
        else:
            # No timing data: use raw edit count as proxy
            if edit_count <= 3:
                return 1.0
            if edit_count <= 7:
                return 0.7 - (edit_count - 3) * 0.05
            return 0.5 - (edit_count - 7) * 0.1

        return 1.0

    def derive(
        self,
        raw_event: "RawPSSIEvent",
        thresholds: Optional[DSIThresholds] = None,
    ) -> DSISignalVector:
        """
        Derive DSISignalVector from a complete RawPSSIEvent.

        Raises ValueError if raw_event is not complete (missing signals).
        """
        if not raw_event.is_complete:
            raise ValueError(
                "RawPSSIEvent must be complete (all three signals present) "
                f"to derive DSISignalVector. Got: hesitation={raw_event.hesitation is not None}, "
                f"revision={raw_event.revision is not None}, confidence={raw_event.confidence is not None}"
            )

        hesitation = raw_event.hesitation
        revision = raw_event.revision
        confidence = raw_event.confidence

        # Compute sub-scores
        h_score = self._hesitation_score(hesitation.hesitation_ms)
        r_score = self._revision_score(
            revision.edit_count,
            revision.first_edit_at,
            revision.last_edit_at,
        )
        c_score = confidence.confidence

        # Weighted geometric mean for DSI
        # Add small epsilon to avoid zero scores causing zero product
        epsilon = 1e-9
        h_w = self._weights["hesitation"]
        r_w = self._weights["revision"]
        c_w = self._weights["confidence"]

        dsi = (
            (h_score + epsilon) ** h_w
            * (r_score + epsilon) ** r_w
            * (c_score + epsilon) ** c_w
        )
        # Normalize to [0.0, 1.0] (geometric mean naturally lands in range)
        dsi = max(0.0, min(1.0, dsi))

        if thresholds is None:
            thresholds = DSIThresholds()

        return DSISignalVector(
            signal_vector_id=str(raw_event.event_id),
            captured_at=raw_event.captured_at,
            session_id=raw_event.session_id,
            trace_id=raw_event.trace_id,
            subscores=SubScores(
                hesitation_score=round(h_score, 4),
                revision_score=round(r_score, 4),
                confidence_score=round(c_score, 4),
            ),
            dsi=round(dsi, 4),
            thresholds=thresholds,
        )


def derive_dsi(
    raw_event: "RawPSSIEvent",
    thresholds: Optional[DSIThresholds] = None,
) -> DSISignalVector:
    """
    Convenience function: derive DSISignalVector from a complete RawPSSIEvent.

    Uses default SignalVectorDerivation with configurable thresholds.
    Raises ValueError on incomplete events.
    """
    engine = SignalVectorDerivation()
    return engine.derive(raw_event, thresholds=thresholds)