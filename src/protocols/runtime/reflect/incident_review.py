"""IncidentReview — automated incident triage and retrospective generation.
Lifecycle Step 32.  Consumes drift signals and produces IncidentRetrospective
artefacts when aggregated severity exceeds a configurable threshold.

Asymmetric coupling: reads drift signals, no back-hooks to OBEXGATE-core.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Callable

from src.protocols.runtime.reflect.models import (
    DriftSignal,
    IncidentRetrospective,
    ReviewerDriftSignal,
)
from src.protocols.runtime.reflect.witness_bridge import emit_reflect_event

logger = logging.getLogger(__name__)


class IncidentReview:
    """Automated incident triage and retrospective generation.

    Parameters
    ----------
    severity_threshold:
        Minimum aggregated severity required to produce a retrospective
        (default 0.7).
    emit:
        Callback for artefact persistence.  Defaults to
        ``emit_reflect_event``.
    """

    def __init__(
        self,
        severity_threshold: float = 0.7,
        emit: Callable | None = None,
    ):
        self._threshold = severity_threshold
        self._emit = emit or emit_reflect_event

    # -- public API ----------------------------------------------------------

    def evaluate(
        self,
        agent_id: str,
        drift_signals: list[DriftSignal],
        reviewer_signals: list[ReviewerDriftSignal],
    ) -> IncidentRetrospective | None:
        """Evaluate drift/reviewer signals for *agent_id*.

        Returns an ``IncidentRetrospective`` if the triaged severity meets or
        exceeds the threshold, otherwise ``None``.
        """
        severity = self.triage_severity(drift_signals, reviewer_signals)
        if severity < self._threshold:
            logger.debug(
                "Incident severity %.3f below threshold %.3f for agent %s; "
                "skipping",
                severity,
                self._threshold,
                agent_id,
            )
            return None

        root_cause = self._infer_root_cause(drift_signals, reviewer_signals)
        now = datetime.now(timezone.utc)
        artefact = IncidentRetrospective(
            incident_id=str(uuid.uuid4()),
            root_cause=root_cause,
            contributing_factors=self._collect_factors(
                drift_signals, reviewer_signals
            ),
            corrective_actions=self._suggest_actions(
                drift_signals, reviewer_signals
            ),
            lessons_learned=self._extract_lessons(
                drift_signals, reviewer_signals
            ),
            created_by="incident_review",
            created_at=now,
        )

        self._emit("incident_retrospective", asdict(artefact))
        logger.info(
            "IncidentRetrospective created for agent %s (severity=%.3f)",
            agent_id,
            severity,
        )
        return artefact

    @staticmethod
    def triage_severity(
        drift_signals: list[DriftSignal],
        reviewer_signals: list[ReviewerDriftSignal],
    ) -> float:
        """Weighted aggregate: ``max * 0.6 + mean * 0.4``.

        Returns 0.0 when both input lists are empty.
        """
        all_severities: list[float] = []
        all_severities.extend(s.severity for s in drift_signals)
        all_severities.extend(s.severity for s in reviewer_signals)

        if not all_severities:
            return 0.0

        return max(all_severities) * 0.6 + (
            sum(all_severities) / len(all_severities)
        ) * 0.4

    # -- internal helpers ----------------------------------------------------

    @staticmethod
    def _infer_root_cause(
        drift_signals: list[DriftSignal],
        reviewer_signals: list[ReviewerDriftSignal],
    ) -> str:
        """Pick a root-cause label from the highest-severity signal."""
        candidates: list[tuple[float, str]] = []

        for s in drift_signals:
            candidates.append(
                (s.severity, f"drift_{s.dimension}")
            )
        for s in reviewer_signals:
            candidates.append(
                (s.severity, f"reviewer_{s.dimension}")
            )

        if not candidates:
            return "unknown"

        candidates.sort(key=lambda t: t[0], reverse=True)
        return candidates[0][1]

    @staticmethod
    def _collect_factors(
        drift_signals: list[DriftSignal],
        reviewer_signals: list[ReviewerDriftSignal],
    ) -> list[str]:
        """Collect contributing factor descriptions."""
        factors: list[str] = []
        for s in drift_signals:
            factors.append(
                f"Drift dimension '{s.dimension}' severity={s.severity:.2f}"
            )
        for s in reviewer_signals:
            factors.append(
                f"Reviewer '{s.reviewer_id}' {s.dimension} severity={s.severity:.2f}"
            )
        return factors

    @staticmethod
    def _suggest_actions(
        drift_signals: list[DriftSignal],
        reviewer_signals: list[ReviewerDriftSignal],
    ) -> list[dict]:
        """Generate corrective action suggestions."""
        actions: list[dict] = []
        seen_dimensions: set[str] = set()
        for s in drift_signals:
            if s.dimension not in seen_dimensions:
                actions.append(
                    {
                        "action": f"Investigate {s.dimension} drift",
                        "owner": "system",
                        "priority": "high" if s.severity > 0.7 else "medium",
                    }
                )
                seen_dimensions.add(s.dimension)
        for s in reviewer_signals:
            dim_key = f"reviewer_{s.dimension}"
            if dim_key not in seen_dimensions:
                actions.append(
                    {
                        "action": f"Review {s.dimension} for reviewer {s.reviewer_id}",
                        "owner": "system",
                        "priority": "high" if s.severity > 0.7 else "medium",
                    }
                )
                seen_dimensions.add(dim_key)
        return actions

    @staticmethod
    def _extract_lessons(
        drift_signals: list[DriftSignal],
        reviewer_signals: list[ReviewerDriftSignal],
    ) -> list[str]:
        """Extract lessons-learned statements from signals."""
        lessons: list[str] = []
        for s in drift_signals:
            lessons.append(
                f"Monitor {s.dimension} drift trends for early warning"
            )
        for s in reviewer_signals:
            lessons.append(
                f"Track {s.dimension} across reviewer "
                f"{s.reviewer_id} for pattern changes"
            )
        if not lessons:
            lessons.append("No drift signals detected in this window")
        return lessons
