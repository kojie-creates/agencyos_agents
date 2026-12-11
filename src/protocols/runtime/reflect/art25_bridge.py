# coding: utf-8
# WQ-UNI-3125
"""
runtime/reflect/art25_bridge.py -- WQ-UNI-3125 (3114-C)

DriftSignal -> EU AI Act Article 25 reclassification bridge.

Consumes ``DriftSignal`` instances from ``runtime.reflect.drift_detector``
and routes them into an ``Art25SubstantialModificationEngine`` as
``ChangeDescriptor`` inputs.

Architectural constraints (plan §6 / §10):
    - One-way arrow: bridge calls engine; engine NEVER calls bridge.
    - Read-only seam to EnforcementGate via ``get_active_response``.
    - Two-layer idempotency: stable change_id hash + per-system LRU latch.
    - No persistence; in-memory only.
    - All Art-25 events emitted by the engine (no new event types here).
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections import OrderedDict
from datetime import datetime
from typing import Callable, Optional

from src.protocols.runtime.compliance.eu_ai_act.art25_event_types import (
    ART25_VALID_DIMENSIONS,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification import (
    Art25SubstantialModificationEngine,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    ChangeDescriptor,
    EngineState,
    GateResponse,
    SubstantialModificationDecision,
)
from src.protocols.runtime.reflect.models import DriftSignal


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pure helper: stable change_id hash
# ---------------------------------------------------------------------------

def _canonical(obj: object) -> str:
    """Deterministic canonical JSON for hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def signal_change_id(
    agent_id: str,
    dimension: str,
    severity: float,
    divergence: float,
    baseline: dict,
    observed: dict,
) -> str:
    """
    Derive a stable ``change_id`` from a DriftSignal's logical content.

    Severity and divergence are rounded to 3 decimal places so that
    identical underlying drift across ticks produces an identical id.
    Baseline and observed dicts are canonicalised via sorted JSON.
    """
    parts = "|".join(
        [
            agent_id,
            dimension,
            f"{round(float(severity), 3):.3f}",
            f"{round(float(divergence), 3):.3f}",
            _canonical(baseline),
            _canonical(observed),
        ]
    )
    return hashlib.sha256(parts.encode("utf-8")).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Art25Bridge
# ---------------------------------------------------------------------------

class Art25Bridge:
    """
    DriftSignal -> Art-25 engine bridge (WQ-UNI-3125).

    Stateless except for an in-memory per-system LRU idempotency latch.
    """

    def __init__(
        self,
        engine: Art25SubstantialModificationEngine,
        prior_cert_resolver: Optional[Callable[[str], Optional[str]]] = None,
        lru_capacity: int = 1024,
    ) -> None:
        if lru_capacity <= 0:
            raise ValueError("lru_capacity must be positive")
        self._engine = engine
        self._prior_cert_resolver: Callable[[str], Optional[str]] = (
            prior_cert_resolver if prior_cert_resolver is not None
            else (lambda _sid: None)
        )
        self._lru_capacity = lru_capacity
        # system_id -> OrderedDict[change_id, None] (move-to-end LRU)
        self._latch: dict[str, "OrderedDict[str, None]"] = {}
        self._lock = threading.RLock()

    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------

    def consume(
        self,
        signal: DriftSignal,
        system_id: str,
        agent_id: str,
        *,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> Optional[SubstantialModificationDecision]:
        """
        Consume a DriftSignal and drive the Art-25 engine.

        Returns the engine decision when classification fires, or ``None``
        when:
          - dimension is not in ART25_VALID_DIMENSIONS,
          - the signal has already been seen (latch hit).
        """
        if signal.dimension not in ART25_VALID_DIMENSIONS:
            return None

        baseline = dict(signal.baseline) if signal.baseline else {}
        observed = dict(signal.observed) if signal.observed else {}

        change_id = signal_change_id(
            agent_id=agent_id,
            dimension=signal.dimension,
            severity=signal.severity,
            divergence=signal.divergence,
            baseline=baseline,
            observed=observed,
        )

        # Layer 2: per-system LRU latch.
        with self._lock:
            seen = self._latch.setdefault(system_id, OrderedDict())
            if change_id in seen:
                seen.move_to_end(change_id)
                return None
            seen[change_id] = None
            while len(seen) > self._lru_capacity:
                seen.popitem(last=False)

        # detected_at: DriftSignal.detected_at is a datetime.
        detected_at_iso = (
            signal.detected_at.isoformat()
            if isinstance(signal.detected_at, datetime)
            else str(signal.detected_at)
        )

        prior_cert_id = self._prior_cert_resolver(system_id) or ""

        change = ChangeDescriptor(
            change_id=change_id,
            dimension=signal.dimension,
            severity=float(signal.severity),
            divergence=float(signal.divergence),
            baseline=baseline,
            observed=observed,
            evidence_refs=tuple(signal.evidence_refs or ()),
            detected_at=detected_at_iso,
            prior_cert_id=prior_cert_id,
        )

        _trace = trace_id or f"art25-bridge-{change_id[:8]}"
        decision = self._engine.classify_change(
            change,
            trace_id=_trace,
            turn_number=turn_number,
            sequence=sequence,
        )

        # SUBSTANTIAL drives the gate state machine.
        from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
            Classification,
        )
        if decision.classification == Classification.SUBSTANTIAL:
            self._engine.record_gate_response(
                decision_id=decision.decision_id,
                trace_id=_trace,
                turn_number=turn_number,
                sequence=sequence,
            )

        return decision

    def get_active_response(
        self, system_id: str
    ) -> tuple[EngineState, Optional[GateResponse]]:
        """Read-only proxy to ``engine.get_active_response``."""
        return self._engine.get_active_response(system_id)

    def reset_latch(self, system_id: Optional[str] = None) -> None:
        """Test seam: clear the LRU latch (one system or all)."""
        with self._lock:
            if system_id is None:
                self._latch.clear()
            else:
                self._latch.pop(system_id, None)
