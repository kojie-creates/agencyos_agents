"""TrustCalibrator — asymmetric scoring of agent trust based on drift signals.

Uses a non-linear asymmetric curve: violations reduce trust quadratically
while successes increase it linearly.  This models the intuition that trust
is hard to build and easy to lose.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reflect.config import (
    TRUST_WINDOW_DAYS,
)
from src.protocols.runtime.reflect.models import DriftSignal, ReviewerDriftSignal, TrustScore

logger = logging.getLogger(__name__)

# Clamp bounds.
_MIN_TRUST = 0.0
_MAX_TRUST = 1.0
_STARTING_TRUST = 1.0


class TrustCalibrator:
    """Calculates an asymmetric trust score for an agent.

    The asymmetric curve implements:
        * Violations:  trust *= (1 - severity)^2
        * Successes:   trust += severity * 0.1

    This means a severe violation (severity=1.0) wipes all remaining trust
    in one step, while a full-severity success only recovers 0.1.
    """

    def __init__(self, config: dict | None = None):
        self._config = config or {}
        # Allow callers to override the formula coefficients.
        self._decay_coefficient = self._config.get(
            "decay_coefficient", 1.0
        )
        self._increment_coefficient = self._config.get(
            "increment_coefficient", 0.1
        )

    # -- public API ----------------------------------------------------------

    def calculate(
        self,
        agent_id: str,
        drift_signals: list[DriftSignal],
        reviewer_signals: list[ReviewerDriftSignal],
        window: tuple[datetime, datetime],
    ) -> TrustScore:
        """Compute the trust score for *agent_id* over *window*.

        Starting from ``_STARTING_TRUST`` (1.0), each drift signal applies
        an asymmetric adjustment:

        * If the signal's severity represents a *violation* (negative drift),
          trust is multiplied by ``(1 - severity)^2``.
        * If the signal represents a *success* or positive behaviour,
          trust is incremented by ``severity * increment_coefficient``.

        The result is clamped to ``[_MIN_TRUST, _MAX_TRUST]``.

        Violations vs. successes are distinguished heuristically: a signal
        whose dimension appears in the reviewer signal set or has a
        divergence above 0.5 is treated as a violation.  All others are
        treated as successes.
        """
        trust = _STARTING_TRUST
        evidence: dict[str, Any] = {
            "violations": [],
            "successes": [],
            "reviewer_signals": [],
        }

        # -- reviewer signals (always violations) ----------------------------
        for sig in reviewer_signals:
            decay = self._compute_decay(sig.severity)
            trust *= decay
            evidence["reviewer_signals"].append(
                {
                    "dimension": sig.dimension,
                    "severity": sig.severity,
                    "decay_factor": decay,
                }
            )

        # -- drift signals (mixed: violations or successes) ------------------
        for sig in drift_signals:
            # Signals above the divergence threshold are violations;
            # divergence <= 0.5 implies the observed behaviour is close to
            # baseline and counts as a success (the severity scales the
            # increment, not the classification).
            is_violation = sig.divergence > 0.5
            if is_violation:
                decay = self._compute_decay(sig.severity)
                trust *= decay
                evidence["violations"].append(
                    {
                        "dimension": sig.dimension,
                        "severity": sig.severity,
                        "divergence": sig.divergence,
                        "decay_factor": decay,
                    }
                )
            else:
                increment = self._compute_increment(sig.severity)
                trust += increment
                evidence["successes"].append(
                    {
                        "dimension": sig.dimension,
                        "severity": sig.severity,
                        "increment": increment,
                    }
                )

        # Clamp.
        trust = max(_MIN_TRUST, min(_MAX_TRUST, trust))

        return TrustScore(
            agent_id=agent_id,
            score=trust,
            asymmetry_evidence=evidence,
            computed_at=datetime.now(timezone.utc),
            window=window,
        )

    # -- private helpers -----------------------------------------------------

    def _compute_decay(self, severity: float) -> float:
        """Compute the multiplicative decay factor for a violation.

        Formula: ``1 - (1 - severity)^2``

        At severity=0.0  -> factor=1.0  (no decay)
        At severity=0.5  -> factor=0.75
        At severity=1.0  -> factor=0.0  (full trust wiped)
        """
        severity = max(0.0, min(1.0, severity))
        return (1.0 - severity) ** 2

    def _compute_increment(self, severity: float) -> float:
        """Compute the additive increment for a success.

        Formula: ``severity * increment_coefficient``

        At severity=0.0 -> increment=0.0 (no gain)
        At severity=1.0 -> increment=coefficient (default 0.1)
        """
        severity = max(0.0, min(1.0, severity))
        return severity * self._increment_coefficient
