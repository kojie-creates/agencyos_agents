"""AgentRegistry — canonical in-process set of agent IDs monitored by Reflect.

WQ-UNI-3124 (3114-B). Source-of-truth for JesterLoop's per-tick agent
enumeration. A small, thread-safe wrapper around ``set[str]`` that exposes
an immutable ``snapshot()`` for copy-on-iterate semantics.

Boot-seeding from Witness is best-effort: ``seed_from_witness`` enumerates
distinct ``session_id`` values from a ``WitnessStreamReader``-like object.
Reflect treats Witness as read-only; the registry is a Reflect-side cache.
"""

from __future__ import annotations

import logging
import threading
from typing import Iterable, Protocol

logger = logging.getLogger(__name__)


class _StreamReaderLike(Protocol):
    def iter_stream(self, *args, **kwargs): ...  # pragma: no cover - typing only


class AgentRegistry:
    """Thread-safe registry of monitored agent IDs.

    All mutating operations and ``snapshot`` acquire an internal lock briefly.
    ``snapshot()`` returns an immutable ``tuple`` so callers may iterate
    without holding the lock and without observing mid-iteration mutations.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._agents: set[str] = set()

    # -- mutation -----------------------------------------------------------

    def register(self, agent_id: str) -> bool:
        """Add *agent_id*; return True if newly added, False if already present."""
        with self._lock:
            if agent_id in self._agents:
                return False
            self._agents.add(agent_id)
            return True

    def unregister(self, agent_id: str) -> bool:
        """Remove *agent_id*; return True if removed, False if absent."""
        with self._lock:
            if agent_id not in self._agents:
                return False
            self._agents.discard(agent_id)
            return True

    # -- read ---------------------------------------------------------------

    def snapshot(self) -> tuple[str, ...]:
        """Return an immutable snapshot of the current agent IDs."""
        with self._lock:
            return tuple(self._agents)

    def __contains__(self, agent_id: object) -> bool:
        with self._lock:
            return agent_id in self._agents

    def __len__(self) -> int:
        with self._lock:
            return len(self._agents)

    # -- boot seed ----------------------------------------------------------

    def seed_from_witness(
        self,
        reader: _StreamReaderLike,
        time_range=None,
    ) -> int:
        """Seed registry from distinct ``session_id`` values in Witness stream.

        Best-effort: malformed events / missing ``session_id`` are skipped.
        Returns the count of agents newly added by the seed.
        """
        added = 0
        try:
            for event in reader.iter_stream(time_range=time_range):
                session_id = event.get("session_id") if isinstance(event, dict) else None
                if not session_id:
                    continue
                if self.register(session_id):
                    added += 1
        except Exception:
            logger.exception("AgentRegistry.seed_from_witness failed; partial seed")
        return added

    # -- bulk seed (used by legacy agent_ids deprecation path) -------------

    def bulk_register(self, agent_ids: Iterable[str]) -> int:
        added = 0
        for aid in agent_ids:
            if self.register(aid):
                added += 1
        return added
