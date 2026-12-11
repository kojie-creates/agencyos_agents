"""JesterLoop — continuous drift detection loop.

Runs asynchronously in a daemon thread so it never blocks runtime gates.
Each cycle reads recent Witness events via the Detector, aggregates drift
signals, and emits jester_dissent events when the drift accumulation
threshold is breached.

Jester is the continuous-drift-detection archetype — always watching,
never blocking.

WQ-UNI-3124 (3114-B): JesterLoop reads agent IDs from an injected
``AgentRegistry`` per-tick (snapshot-on-tick). The legacy ``agent_ids=``
parameter is retained as a deprecated path that wraps the list in a
fresh registry; callers should migrate to ``registry=...``.
"""

from __future__ import annotations

import logging
import threading
import time
import warnings
from datetime import datetime, timezone
from typing import Callable

from src.protocols.runtime.reflect.agent_registry import AgentRegistry
from src.protocols.runtime.reflect.drift_detector import Detector
from src.protocols.runtime.reflect.witness_bridge import emit_reflect_event

logger = logging.getLogger(__name__)

# Accumulation threshold: when total drift severity summed across all signals
# for an agent exceeds this value, a jester_dissent event is emitted.
ACCUMULATION_THRESHOLD: float = 1.5


class JesterLoop:
    """Continuous drift detection loop -- runs asynchronously.

    Parameters
    ----------
    detector:
        The drift ``Detector`` instance used for each detection cycle.
    registry:
        ``AgentRegistry`` providing the per-tick agent ID snapshot.
        Either ``registry`` or the deprecated ``agent_ids`` must be supplied
        (or neither, for an empty registry).
    agent_ids:
        DEPRECATED. Static list of agent identifiers. When provided without
        ``registry``, the loop wraps the list in a fresh ``AgentRegistry``
        and emits a ``DeprecationWarning``.
    window:
        Optional ``(start, end)`` time window passed to the detector.
    interval_seconds:
        Sleep interval between detection cycles (default 300).
    emit:
        Callback for artefact persistence.  Defaults to
        ``emit_reflect_event``.
    """

    def __init__(
        self,
        detector: Detector,
        registry: AgentRegistry | None = None,
        agent_ids: list[str] | None = None,
        window: tuple[datetime, datetime] | None = None,
        interval_seconds: int = 300,
        emit: Callable | None = None,
        art25_bridge: "object | None" = None,
        system_id: str | None = None,
    ):
        self._detector = detector
        # WQ-UNI-3125 — optional Art 25 bridge fan-out (additive only).
        self._art25_bridge = art25_bridge
        self._art25_system_id = system_id
        if registry is None:
            registry = AgentRegistry()
            if agent_ids:
                warnings.warn(
                    "JesterLoop(agent_ids=...) is deprecated; "
                    "pass an AgentRegistry via registry=... instead.",
                    DeprecationWarning,
                    stacklevel=2,
                )
                logger.warning(
                    "JesterLoop legacy agent_ids= path used; migrate to registry=..."
                )
                registry.bulk_register(agent_ids)
        elif agent_ids:
            # Both supplied: registry wins; warn.
            warnings.warn(
                "JesterLoop received both registry= and agent_ids=; "
                "agent_ids is ignored.",
                DeprecationWarning,
                stacklevel=2,
            )
        self._registry = registry
        self._window = window
        self._interval = interval_seconds
        self._emit = emit or emit_reflect_event
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    # -- lifecycle ----------------------------------------------------------

    def start(self) -> None:
        """Start the background detection thread.  Idempotent."""
        if self._thread is not None and self._thread.is_alive():
            logger.debug("JesterLoop already running; start() is a no-op")
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name="jester-loop",
        )
        self._thread.start()
        logger.info("JesterLoop started (interval=%ds, agents=%d)",
                     self._interval, len(self._registry))

    def stop(self) -> None:
        """Signal the loop thread to stop and wait for it.  Idempotent."""
        if self._thread is None:
            return
        self._stop_event.set()
        self._thread.join(timeout=10)
        if self._thread.is_alive():
            logger.warning("JesterLoop thread did not stop within timeout")
        self._thread = None
        logger.info("JesterLoop stopped")

    @property
    def running(self) -> bool:
        """``True`` while the background thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    # -- internal loop ------------------------------------------------------

    def _run(self) -> None:
        """Main loop — runs on the daemon thread."""
        while not self._stop_event.is_set():
            try:
                self._cycle()
            except Exception:
                logger.exception("JesterLoop cycle failed; continuing")
            self._stop_event.wait(self._interval)

    def _cycle(self) -> None:
        """Execute one detection cycle.

        Snapshot-on-tick: take an immutable tuple of agent IDs from the
        registry once, then iterate. Registrations during this cycle apply
        on the next tick. Deregistrations during this cycle do not interrupt
        an in-flight detection (audit completeness).
        """
        agents = self._registry.snapshot()
        for agent_id in agents:
            logger.debug("JesterLoop checking agent %s", agent_id)
            try:
                signals = self._detector.detect_all(
                    agent_id,
                    self._window,
                )
            except Exception:
                logger.exception(
                    "JesterLoop detect_all failed for agent %s; skipping",
                    agent_id,
                )
                continue
            if signals:
                # WQ-UNI-3125 — Art 25 bridge fan-out (per-signal).
                if self._art25_bridge is not None:
                    sys_id = self._art25_system_id or agent_id
                    for sig in signals:
                        try:
                            self._art25_bridge.consume(
                                sig, sys_id, agent_id
                            )
                        except Exception:
                            logger.exception(
                                "Art25Bridge.consume failed for %s/%s",
                                agent_id,
                                getattr(sig, "dimension", "?"),
                            )
                            continue
                total = sum(s.severity for s in signals)
                payload = {
                    "agent_id": agent_id,
                    "drift_count": len(signals),
                    "total_severity": total,
                    "dimensions": [s.dimension for s in signals],
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                }
                if total > ACCUMULATION_THRESHOLD:
                    self._emit("jester_dissent", payload)
                    logger.info(
                        "JesterDissent for agent %s (total_severity=%.3f)",
                        agent_id,
                        total,
                    )
        # If no agents configured, sleep is the only activity.
        if not agents:
            time.sleep(0)
