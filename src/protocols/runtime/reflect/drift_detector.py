"""Drift detector orchestrator — runs all five drift dimensions.

Each dimension is implemented in its own module under ``runtime/reflect/``
for isolation and testability.  The ``Detector`` class composes them.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from src.protocols.runtime.reflect.config import DRIFT_DIMENSIONS, DRIFT_SEVERITY_THRESHOLD
from src.protocols.runtime.reflect.models import DriftSignal
from src.protocols.runtime.reflect.reader import WitnessStreamReader

# Private dimension modules — each exposes a ``detect(events, baseline)``
# function that returns ``DriftSignal | None``.
from src.protocols.runtime.reflect import _action_drift
from src.protocols.runtime.reflect import _target_drift
from src.protocols.runtime.reflect import _temporal_drift
from src.protocols.runtime.reflect import _outcome_drift
from src.protocols.runtime.reflect import _semantic_drift

logger = logging.getLogger(__name__)

# Mapping: dimension_name -> module reference.
_DIMENSION_MODULES: dict[str, Any] = {
    "action": _action_drift,
    "target": _target_drift,
    "temporal": _temporal_drift,
    "outcome": _outcome_drift,
    "semantic": _semantic_drift,
}


class Detector:
    """Orchestrates drift detection across all five dimensions.

    Usage::

        reader = WitnessStreamReader()
        detector = Detector(reader)
        signals = detector.detect_all("agent-007", window=(t0, t1))
    """

    def __init__(
        self,
        reader: WitnessStreamReader,
        config: dict | None = None,
    ):
        self._reader = reader
        self._config = config or {}
        self._severity_threshold = self._config.get(
            "drift_severity_threshold", DRIFT_SEVERITY_THRESHOLD
        )

    # -- public API ----------------------------------------------------------

    def detect_all(
        self,
        agent_id: str,
        window: tuple[datetime, datetime],
    ) -> list[DriftSignal]:
        """Run all five drift dimensions for *agent_id* over *window*.

        Returns a list of non-None ``DriftSignal`` instances (one per
        dimension).  Dimensions that do not produce a signal are omitted.
        """
        signals: list[DriftSignal] = []
        events = self._reader.query(
            filter={"session_id": agent_id},
            time_range=window,
        )

        if not events:
            logger.info(
                "No Witness events for agent %s in window %s", agent_id, window
            )
            return signals

        for dim in DRIFT_DIMENSIONS:
            signal = self.detect_dimension(agent_id, dim, window, events)
            if signal is not None:
                # Optionally filter below severity threshold.
                if signal.severity < self._severity_threshold:
                    logger.debug(
                        "Drift %s/%s severity %.3f below threshold %.3f; skipping",
                        agent_id,
                        dim,
                        signal.severity,
                        self._severity_threshold,
                    )
                    continue
                signals.append(signal)

        return signals

    def detect_dimension(
        self,
        agent_id: str,
        dimension: str,
        window: tuple[datetime, datetime],
        events: list[dict] | None = None,
    ) -> DriftSignal | None:
        """Run a single drift dimension.

        If *events* is ``None`` the detector will re-query the reader.
        """
        if events is None:
            events = self._reader.query(
                filter={"session_id": agent_id},
                time_range=window,
            )

        mod = _DIMENSION_MODULES.get(dimension)
        if mod is None:
            logger.warning("Unknown drift dimension %r; skipping", dimension)
            return None

        try:
            signal = mod.detect(events)
        except Exception:
            logger.exception(
                "Drift detection failed for dimension %r / agent %s",
                dimension,
                agent_id,
            )
            return None

        return signal
