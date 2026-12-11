# coding: utf-8
# WQ-UNI-3449
"""
Tests for RegulatoryIngestionAdapter + RegulatoryIngestionResult.

REQ-3449-010: Unit tests for RegulatoryIngestionAdapter (event -> ChangeDescriptor
conversion, dimension mapping).

REQ-3449-011: Integration test: synthetic RegulatoryEvent -> adapter ->
engine.classify_change() -> SUBSTANTIAL classification ->
regulatory_reclassification_triggered event emitted ->
annex_iii_reevaluation_queued event emitted.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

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
from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_ingestion import (
    RegulatoryIngestionAdapter,
    RegulatoryIngestionResult,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification import (
    Art25SubstantialModificationEngine,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    ChangeDescriptor,
    Classification,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_MOCK_PROVIDER = "TestProvider"


def _make_event(**overrides) -> RegulatoryEvent:
    kwargs = {
        "event_id": "test-ev-001",
        "kind": RegulatoryEventKind.COMMISSION_GUIDELINES_ADOPTED,
        "source": "EU Commission",
        "summary": "Updated guidelines on biometric categorization",
        "affected_dimensions": ("intended_purpose",),
        "affected_annex_iii_categories": ("biometric",),
        "effective_date": "2026-06-01",
        "url": "https://example.com/guidelines",
        "detected_at": "2026-05-20T00:00:00Z",
    }
    kwargs.update(overrides)
    return RegulatoryEvent(**kwargs)


def _make_engine_factory(event_log, system_id):
    """Create an engine factory that returns an engine bound to *system_id*."""
    def factory(sid):
        return Art25SubstantialModificationEngine(
            event_log=event_log,
            provider_name=_MOCK_PROVIDER,
            system_id=sid,
        )
    return factory


def _make_adapter(event_log, engine_factory, event_store=None):
    return RegulatoryIngestionAdapter(
        engine_factory=engine_factory,
        event_log=event_log,
        event_store=event_store,
    )


def _read_event_log_events(log_path):
    """Read JSONL event log entries as list of dicts."""
    events = []
    with open(log_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


# ---------------------------------------------------------------------------
# Unit tests: adapter converts event -> ChangeDescriptor
# ---------------------------------------------------------------------------

class TestAdapterUnit:
    def test_result_construction(self):
        result = RegulatoryIngestionResult(
            system_id="sys-001",
            event_id="ev-001",
            decision=None,
            triggered=False,
        )
        assert result.system_id == "sys-001"
        assert result.event_id == "ev-001"
        assert result.decision is None
        assert result.triggered is False

    def test_adapter_ingest_emits_ingested_event(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            log_path = f.name

        try:
            event_log = ImmutableEventLog(
                log_path=log_path, enable_crypto=False
            )
            engine_factory = _make_engine_factory(event_log, "sys-001")
            adapter = _make_adapter(event_log, engine_factory)

            event = _make_event()
            results = adapter.ingest(event, system_ids=["sys-001"])

            events = _read_event_log_events(log_path)
            ingested_events = [
                e for e in events
                if e["event_type"] == regulatory_event_ingested
            ]
            assert len(ingested_events) == 1
            assert ingested_events[0]["payload"]["event_id"] == "test-ev-001"
        finally:
            Path(log_path).unlink(missing_ok=True)

    def test_adapter_no_dimensions_returns_no_match(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            log_path = f.name

        try:
            event_log = ImmutableEventLog(
                log_path=log_path, enable_crypto=False
            )
            engine_factory = _make_engine_factory(event_log, "sys-001")
            adapter = _make_adapter(event_log, engine_factory)

            event = _make_event(affected_dimensions=())
            results = adapter.ingest(event, system_ids=["sys-001"])

            assert len(results) == 1
            assert results[0].triggered is False
            assert results[0].decision is None
        finally:
            Path(log_path).unlink(missing_ok=True)

    def test_dimension_override_used(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            log_path = f.name

        try:
            event_log = ImmutableEventLog(
                log_path=log_path, enable_crypto=False
            )
            engine_factory = _make_engine_factory(event_log, "sys-001")
            adapter = _make_adapter(event_log, engine_factory)

            event = _make_event(
                affected_dimensions=("intended_purpose", "performance"),
            )
            results = adapter.ingest(
                event,
                system_ids=["sys-001"],
                dimension_overrides={"sys-001": "performance"},
            )

            assert len(results) == 1
            assert results[0].triggered is True
            assert results[0].decision is not None
        finally:
            Path(log_path).unlink(missing_ok=True)

    def test_event_store_appended(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            log_path = f.name

        try:
            event_log = ImmutableEventLog(
                log_path=log_path, enable_crypto=False
            )
            engine_factory = _make_engine_factory(event_log, "sys-001")
            store = RegulatoryEventStore()
            adapter = _make_adapter(event_log, engine_factory, event_store=store)

            event = _make_event()
            adapter.ingest(event, system_ids=["sys-001"])

            stored = store.list_all()
            assert len(stored) == 1
            assert stored[0].event_id == "test-ev-001"
        finally:
            Path(log_path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Integration test: full chain
# ---------------------------------------------------------------------------

class TestIntegrationFullChain:
    def test_synthetic_event_to_substantial_to_annex_iii_queued(self):
        """REQ-3449-011: Full-chain integration test.

        synthetic RegulatoryEvent -> adapter.ingest() ->
        engine.classify_change() -> SUBSTANTIAL ->
        regulatory_reclassification_triggered emitted ->
        annex_iii_reevaluation_queued emitted.
        """
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            log_path = f.name

        try:
            event_log = ImmutableEventLog(
                log_path=log_path, enable_crypto=False
            )
            engine_factory = _make_engine_factory(event_log, "sys-001")
            store = RegulatoryEventStore()
            adapter = _make_adapter(event_log, engine_factory, event_store=store)

            event = _make_event()

            # Step 4: call ingest
            results = adapter.ingest(
                event,
                system_ids=["sys-001"],
                trace_id="integration-test-trace",
            )

            # Step 5a: Result list has 1 entry for sys-001
            assert len(results) == 1
            assert results[0].system_id == "sys-001"

            # Step 5b: triggered == True
            assert results[0].triggered is True

            # Step 5c: classification == SUBSTANTIAL
            decision = results[0].decision
            assert decision is not None
            assert decision.classification == Classification.SUBSTANTIAL

            # Step 5d: severity_max == 0.90
            assert decision.severity_max == 0.90

            # Step 6: Read event_log and assert
            raw_events = _read_event_log_events(log_path)
            event_types = [e["event_type"] for e in raw_events]

            # 6a: regulatory_event_ingested exists
            assert regulatory_event_ingested in event_types
            ingested = next(
                e for e in raw_events
                if e["event_type"] == regulatory_event_ingested
            )
            assert ingested["payload"]["event_id"] == "test-ev-001"

            # 6b: art25_change_classified exists (engine emission)
            assert "art25_change_classified" in event_types

            # 6c: regulatory_reclassification_triggered exists
            assert regulatory_reclassification_triggered in event_types
            triggered = next(
                e for e in raw_events
                if e["event_type"] == regulatory_reclassification_triggered
            )
            assert triggered["payload"]["system_id"] == "sys-001"

            # 6d: annex_iii_reevaluation_queued exists with categories
            assert annex_iii_reevaluation_queued in event_types
            reval = next(
                e for e in raw_events
                if e["event_type"] == annex_iii_reevaluation_queued
            )
            assert reval["payload"]["annex_iii_categories"] == ["biometric"]

            # Step 7: event_store contains the event
            stored = store.list_all()
            assert len(stored) == 1
            assert stored[0].event_id == "test-ev-001"
        finally:
            Path(log_path).unlink(missing_ok=True)

    def test_multiple_systems(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            log_path = f.name

        try:
            event_log = ImmutableEventLog(
                log_path=log_path, enable_crypto=False
            )
            adapter = RegulatoryIngestionAdapter(
                engine_factory=lambda sid: Art25SubstantialModificationEngine(
                    event_log=event_log,
                    provider_name=_MOCK_PROVIDER,
                    system_id=sid,
                ),
                event_log=event_log,
            )

            event = _make_event()
            results = adapter.ingest(
                event,
                system_ids=["sys-001", "sys-002"],
            )

            assert len(results) == 2
            assert results[0].system_id == "sys-001"
            assert results[0].triggered is True
            assert results[1].system_id == "sys-002"
            assert results[1].triggered is True

            raw_events = _read_event_log_events(log_path)
            # Two re-evaluation events (one per system with categories)
            reval_events = [
                e for e in raw_events
                if e["event_type"] == annex_iii_reevaluation_queued
            ]
            assert len(reval_events) == 2
        finally:
            Path(log_path).unlink(missing_ok=True)

    def test_no_annex_iii_when_categories_empty(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            log_path = f.name

        try:
            event_log = ImmutableEventLog(
                log_path=log_path, enable_crypto=False
            )
            engine_factory = _make_engine_factory(event_log, "sys-001")
            adapter = _make_adapter(event_log, engine_factory)

            event = _make_event(affected_annex_iii_categories=())
            adapter.ingest(event, system_ids=["sys-001"])

            raw_events = _read_event_log_events(log_path)
            event_types = [e["event_type"] for e in raw_events]

            # Should have ingested, classified, triggered — but NOT re-evaluation queued
            assert regulatory_event_ingested in event_types
            assert "art25_change_classified" in event_types
            assert regulatory_reclassification_triggered in event_types
            assert annex_iii_reevaluation_queued not in event_types
        finally:
            Path(log_path).unlink(missing_ok=True)
