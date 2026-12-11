# coding: utf-8
# WQ-UNI-3449
"""
runtime/compliance/eu_ai_act/art25_regulatory_ingestion.py -- WQ-UNI-3449

RegulatoryIngestionAdapter: converts RegulatoryEvent -> ChangeDescriptor ->
engine.classify_change() for each governed AI system.

Separate pathway from art25_bridge.py (drift detection). Both converge at
engine.classify_change() but remain independent upstream.

Authority: WQ-UNI-3449 architect design (2026-05-20)
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

from src.protocols.runtime.compliance.eu_ai_act.art25_event_types import (
    ART25_ANCHORS,
    ART25_VALID_DIMENSIONS,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_events import (
    RegulatoryEvent,
    RegulatoryEventKind,
    annex_iii_reevaluation_queued,
    regulatory_event_ingested,
    regulatory_reclassification_triggered,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_event_feed import (
    RegulatoryEventStore,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    ChangeDescriptor,
    Classification,
    SubstantialModificationDecision,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# RegulatoryIngestionResult frozen dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegulatoryIngestionResult:
    """Per-system result of regulatory event ingestion.

    Fields:
        system_id:  The AI system identifier.
        event_id:   Back-link to the RegulatoryEvent that triggered this.
        decision:   The engine's classification decision (None if no match).
        triggered:  True if classification == SUBSTANTIAL.
    """

    system_id: str
    event_id: str
    decision: Optional[SubstantialModificationDecision]
    triggered: bool


# ---------------------------------------------------------------------------
# RegulatoryIngestionAdapter
# ---------------------------------------------------------------------------

class RegulatoryIngestionAdapter:
    """Converts external regulatory events into engine.classify_change() calls.

    Constructor args:
        engine_factory:   Callable(system_id) -> Art25SubstantialModificationEngine.
                          Each system_id gets its own engine instance (engines are
                          bound to a single system_id at construction time).
        event_log:        ImmutableEventLog for event emission.
        event_store:      Optional RegulatoryEventStore for dashboard feed.
    """

    def __init__(
        self,
        engine_factory: Callable[[str], object],
        event_log: ImmutableEventLog,
        event_store: Optional[RegulatoryEventStore] = None,
    ) -> None:
        self._engine_factory: Callable[[str], object] = engine_factory
        self._event_log = event_log
        self._event_store = event_store

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest(
        self,
        event: RegulatoryEvent,
        system_ids: list[str],
        *,
        dimension_overrides: Optional[dict[str, str]] = None,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> list[RegulatoryIngestionResult]:
        """Ingest a regulatory event and trigger reclassification per system.

        Algorithm (design doc §5.3):
          1. Validate event (delegated to RegulatoryEvent.__post_init__)
          2. Emit ``regulatory_event_ingested`` to event_log
          3. Append event to RegulatoryEventStore (if provided)
          4. For each system_id:
             a. Select primary dimension (overrides or affected_dimensions[0])
             b. Construct ChangeDescriptor (severity=0.90, divergence=1.0)
             c. Call engine.classify_change(change, ...)
             d. Record RegulatoryIngestionResult
             e. If SUBSTANTIAL, emit ``regulatory_reclassification_triggered``
             f. If SUBSTANTIAL and categories non-empty, emit
                ``annex_iii_reevaluation_queued``
          5. Return list of results
        """
        overrides = dimension_overrides or {}
        results: list[RegulatoryIngestionResult] = []

        # Step 2: emit ingested event (validation already done by dataclass)
        ingested_seq = sequence
        self._event_log.append_event(
            trace_id=trace_id or f"reg-ingest-{event.event_id}",
            turn_number=turn_number,
            sequence=ingested_seq,
            event_type=regulatory_event_ingested,
            payload={
                "event_id": event.event_id,
                "kind": event.kind.value,
                "source": event.source,
                "summary": event.summary,
                "affected_dimensions": list(event.affected_dimensions),
                "affected_annex_iii_categories": list(
                    event.affected_annex_iii_categories
                ),
                "effective_date": event.effective_date,
                "url": event.url,
                "detected_at": event.detected_at,
            },
            region="EU",
            jurisdiction="EU",
            ai_system_id=system_ids[0] if system_ids else "unknown",
        )

        # Step 3: store event for dashboard feed
        if self._event_store is not None:
            self._event_store.append(event)

        # Step 4: per-system processing
        for idx, system_id in enumerate(system_ids):
            result = self._ingest_for_system(
                event=event,
                system_id=system_id,
                dimension_override=overrides.get(system_id),
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=ingested_seq + 1 + idx,
            )
            results.append(result)

        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ingest_for_system(
        self,
        event: RegulatoryEvent,
        system_id: str,
        dimension_override: Optional[str],
        trace_id: Optional[str],
        turn_number: int,
        sequence: int,
    ) -> RegulatoryIngestionResult:
        # Step 4a: select primary dimension
        if dimension_override is not None:
            dimension = dimension_override
        elif event.affected_dimensions:
            dimension = event.affected_dimensions[0]
        else:
            return RegulatoryIngestionResult(
                system_id=system_id,
                event_id=event.event_id,
                decision=None,
                triggered=False,
            )

        # Validate dimension is a valid Art25 dimension
        if dimension not in ART25_VALID_DIMENSIONS:
            return RegulatoryIngestionResult(
                system_id=system_id,
                event_id=event.event_id,
                decision=None,
                triggered=False,
            )

        # Step 4b: construct ChangeDescriptor
        change_id = hashlib.sha256(
            f"{event.event_id}|{system_id}".encode("utf-8")
        ).hexdigest()[:32]

        anchor = ART25_ANCHORS.get(dimension, "")

        change = ChangeDescriptor(
            change_id=change_id,
            dimension=dimension,
            severity=0.90,  # regulatory events are inherently high-severity
            divergence=1.0,  # maximum; new external mandate, not a drift
            baseline={},
            observed={
                "regulatory_event_id": event.event_id,
                "kind": event.kind.value,
            },
            evidence_refs=(event.url,) if event.url else (),
            detected_at=event.detected_at,
            prior_cert_id="",
        )

        # Step 4c: call engine.classify_change()
        engine = self._engine_factory(system_id)
        decision = engine.classify_change(
            change=change,
            trace_id=trace_id or f"reg-sys-{system_id}-{event.event_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        triggered = decision.classification == Classification.SUBSTANTIAL

        # Step 4e: emit regulatory_reclassification_triggered if SUBSTANTIAL
        now_iso = datetime.now(timezone.utc).isoformat()
        if triggered:
            self._event_log.append_event(
                trace_id=trace_id or f"reg-trig-{system_id}-{event.event_id[:8]}",
                turn_number=turn_number,
                sequence=sequence + 1,
                event_type=regulatory_reclassification_triggered,
                payload={
                    "event_id": event.event_id,
                    "system_id": system_id,
                    "decision_id": decision.decision_id,
                    "classification": decision.classification.value,
                    "art25_anchor": anchor,
                    "triggered_at": now_iso,
                },
                region="EU",
                jurisdiction="EU",
                ai_system_id=system_id,
            )

            # Step 4f: emit annex_iii_reevaluation_queued if categories present
            if event.affected_annex_iii_categories:
                self._event_log.append_event(
                    trace_id=trace_id or f"reg-annex3-{system_id}-{event.event_id[:8]}",
                    turn_number=turn_number,
                    sequence=sequence + 2,
                    event_type=annex_iii_reevaluation_queued,
                    payload={
                        "event_id": event.event_id,
                        "system_id": system_id,
                        "annex_iii_categories": list(
                            event.affected_annex_iii_categories
                        ),
                        "art25_decision_id": decision.decision_id,
                        "queued_at": now_iso,
                    },
                    region="EU",
                    jurisdiction="EU",
                    ai_system_id=system_id,
                )

        return RegulatoryIngestionResult(
            system_id=system_id,
            event_id=event.event_id,
            decision=decision,
            triggered=triggered,
        )
