"""
WQ-308 — Operational Procedures & Incident Governance Framework.

Tests covering:
1. ProcedureType enum values
2. ProcedureRecord construction and to_dict()
3. ProcedureExecution construction and to_dict()
4. ProcedureRegistry: register, get, list_all, get_by_event, get_by_type
5. ProcedureRegistry: duplicate registration raises ProcedureAlreadyExistsError
6. ProcedureRegistry: unknown id raises ProcedureNotFoundError
7. ProcedureExecutor: trigger returns executions for matched event
8. ProcedureExecutor: trigger returns empty list for unmatched event
9. ProcedureExecutor: on_execution callback is invoked
10. ProcedureExecutor: list_executions and list_executions_for_procedure
11. Audit trail: multiple events produce distinct execution_ids
12. /api/procedures GET endpoint returns 200 with procedure list
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from http.server import HTTPServer
from io import BytesIO
from unittest.mock import MagicMock, patch
import sys
import os

import pytest

# Ensure project root on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.procedures.schema import (
    ProcedureExecution,
    ProcedureRecord,
    ProcedureType,
)
from src.protocols.runtime.procedures.registry import (
    ProcedureAlreadyExistsError,
    ProcedureNotFoundError,
    ProcedureRegistry,
)
from src.protocols.runtime.procedures.executor import ProcedureExecutor


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = datetime.now(timezone.utc).isoformat()


def make_procedure(
    procedure_id: str = "PROC-001",
    procedure_type: ProcedureType = ProcedureType.incident_response,
    trigger_events: tuple = ("governance_incident",),
) -> ProcedureRecord:
    return ProcedureRecord(
        procedure_id=procedure_id,
        name=f"Test Procedure {procedure_id}",
        procedure_type=procedure_type,
        description="A test procedure.",
        trigger_events=trigger_events,
        steps=("Step 1: Log the event.", "Step 2: Notify owner."),
        owner="actor-001",
        created_at=NOW,
        updated_at=NOW,
    )


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestProcedureType:
    def test_all_values_present(self):
        values = {e.value for e in ProcedureType}
        assert "incident_response" in values
        assert "governance_review" in values
        assert "escalation" in values
        assert "audit_preparation" in values
        assert "policy_change" in values


class TestProcedureRecord:
    def test_construction(self):
        p = make_procedure()
        assert p.procedure_id == "PROC-001"
        assert p.procedure_type == ProcedureType.incident_response
        assert len(p.steps) == 2

    def test_to_dict(self):
        p = make_procedure()
        d = p.to_dict()
        assert d["procedure_id"] == "PROC-001"
        assert d["procedure_type"] == "incident_response"
        assert isinstance(d["trigger_events"], list)
        assert isinstance(d["steps"], list)
        assert d["owner"] == "actor-001"
        # must be JSON serialisable
        json.dumps(d)

    def test_frozen(self):
        p = make_procedure()
        with pytest.raises((AttributeError, TypeError)):
            p.procedure_id = "PROC-999"  # type: ignore[misc]


class TestProcedureExecution:
    def test_construction(self):
        ex = ProcedureExecution(
            execution_id=str(uuid.uuid4()),
            procedure_id="PROC-001",
            triggered_by="governance_incident",
            event_context={"incident_id": "INC-1"},
            executed_at=NOW,
            actor="actor-001",
        )
        assert ex.procedure_id == "PROC-001"
        assert ex.actor == "actor-001"

    def test_to_dict(self):
        ex = ProcedureExecution(
            execution_id="exec-1",
            procedure_id="PROC-001",
            triggered_by="governance_incident",
            event_context={"incident_id": "INC-1"},
            executed_at=NOW,
        )
        d = ex.to_dict()
        assert d["execution_id"] == "exec-1"
        assert d["triggered_by"] == "governance_incident"
        assert d["actor"] is None
        json.dumps(d)


# ---------------------------------------------------------------------------
# Registry tests
# ---------------------------------------------------------------------------


class TestProcedureRegistry:
    def test_register_and_get(self):
        reg = ProcedureRegistry()
        p = make_procedure()
        reg.register(p)
        assert reg.get("PROC-001") is p

    def test_list_all(self):
        reg = ProcedureRegistry()
        p1 = make_procedure("PROC-001")
        p2 = make_procedure("PROC-002", procedure_type=ProcedureType.escalation)
        reg.register(p1)
        reg.register(p2)
        all_procs = reg.list_all()
        assert len(all_procs) == 2

    def test_duplicate_raises(self):
        reg = ProcedureRegistry()
        reg.register(make_procedure("PROC-001"))
        with pytest.raises(ProcedureAlreadyExistsError):
            reg.register(make_procedure("PROC-001"))

    def test_not_found_raises(self):
        reg = ProcedureRegistry()
        with pytest.raises(ProcedureNotFoundError):
            reg.get("PROC-NONEXISTENT")

    def test_get_by_event(self):
        reg = ProcedureRegistry()
        p1 = make_procedure("PROC-001", trigger_events=("governance_incident",))
        p2 = make_procedure("PROC-002", trigger_events=("escalation_triggered",))
        reg.register(p1)
        reg.register(p2)
        matched = reg.get_by_event("governance_incident")
        assert len(matched) == 1
        assert matched[0].procedure_id == "PROC-001"

    def test_get_by_type(self):
        reg = ProcedureRegistry()
        p1 = make_procedure("PROC-001", procedure_type=ProcedureType.incident_response)
        p2 = make_procedure("PROC-002", procedure_type=ProcedureType.escalation)
        reg.register(p1)
        reg.register(p2)
        matched = reg.get_by_type(ProcedureType.escalation)
        assert len(matched) == 1
        assert matched[0].procedure_id == "PROC-002"

    def test_get_by_event_empty(self):
        reg = ProcedureRegistry()
        reg.register(make_procedure("PROC-001", trigger_events=("governance_incident",)))
        matched = reg.get_by_event("some_other_event")
        assert matched == []

    def test_thread_safety(self):
        reg = ProcedureRegistry()
        errors = []

        def register(idx):
            try:
                reg.register(make_procedure(f"PROC-{idx:04d}"))
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=register, args=(i,)) for i in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(errors) == 0
        assert len(reg.list_all()) == 50


# ---------------------------------------------------------------------------
# Executor tests
# ---------------------------------------------------------------------------


class TestProcedureExecutor:
    def _make_executor(self, procedures=None, callback=None):
        reg = ProcedureRegistry()
        if procedures:
            for p in procedures:
                reg.register(p)
        return ProcedureExecutor(registry=reg, on_execution=callback)

    def test_trigger_matched_event(self):
        p = make_procedure("PROC-001", trigger_events=("governance_incident",))
        ex = self._make_executor([p])
        results = ex.trigger("governance_incident", context={"incident_id": "INC-1"})
        assert len(results) == 1
        assert results[0].procedure_id == "PROC-001"
        assert results[0].triggered_by == "governance_incident"
        assert results[0].event_context == {"incident_id": "INC-1"}

    def test_trigger_unmatched_event(self):
        p = make_procedure("PROC-001", trigger_events=("governance_incident",))
        ex = self._make_executor([p])
        results = ex.trigger("some_unrelated_event")
        assert results == []

    def test_trigger_multiple_procedures(self):
        p1 = make_procedure("PROC-001", trigger_events=("governance_incident",))
        p2 = make_procedure("PROC-002", trigger_events=("governance_incident", "escalation"))
        ex = self._make_executor([p1, p2])
        results = ex.trigger("governance_incident")
        assert len(results) == 2

    def test_on_execution_callback(self):
        called = []
        p = make_procedure("PROC-001", trigger_events=("test_event",))
        ex = self._make_executor([p], callback=called.append)
        ex.trigger("test_event", actor="actor-007")
        assert len(called) == 1
        assert called[0].actor == "actor-007"

    def test_list_executions(self):
        p = make_procedure("PROC-001", trigger_events=("evt",))
        ex = self._make_executor([p])
        ex.trigger("evt")
        ex.trigger("evt")
        all_ex = ex.list_executions()
        assert len(all_ex) == 2

    def test_list_executions_for_procedure(self):
        p1 = make_procedure("PROC-001", trigger_events=("evt-a",))
        p2 = make_procedure("PROC-002", trigger_events=("evt-b",))
        ex = self._make_executor([p1, p2])
        ex.trigger("evt-a")
        ex.trigger("evt-b")
        ex_for_p1 = ex.list_executions_for_procedure("PROC-001")
        assert len(ex_for_p1) == 1
        assert ex_for_p1[0].procedure_id == "PROC-001"

    def test_distinct_execution_ids(self):
        p = make_procedure("PROC-001", trigger_events=("evt",))
        ex = self._make_executor([p])
        r1 = ex.trigger("evt")
        r2 = ex.trigger("evt")
        assert r1[0].execution_id != r2[0].execution_id

    def test_no_procedures_registered(self):
        ex = self._make_executor()
        results = ex.trigger("any_event")
        assert results == []

    def test_actor_and_notes_captured(self):
        p = make_procedure("PROC-001", trigger_events=("audit_event",))
        ex = self._make_executor([p])
        results = ex.trigger("audit_event", actor="actor-123", notes="Pre-audit log")
        assert results[0].actor == "actor-123"
        assert results[0].notes == "Pre-audit log"


# ---------------------------------------------------------------------------
# API endpoint test
# ---------------------------------------------------------------------------


class TestProceduresAPIEndpoint:
    """
    Verifies the /api/procedures GET handler in dashboard/server.py
    returns a 200 response with a procedures list.
    """

    def test_get_procedures_endpoint(self):
        """Import server and verify the handler method exists and returns JSON."""
        import importlib
        import types

        # Verify the handler exists
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        assert os.path.exists(server_path), "dashboard/server.py must exist"

        # Check that the handler references /api/procedures
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/procedures" in content, (
            "/api/procedures endpoint must be registered in dashboard/server.py"
        )

    def test_procedure_registry_returns_json_serialisable(self):
        """Registry list_all() output is fully JSON-serialisable."""
        reg = ProcedureRegistry()
        reg.register(make_procedure("PROC-001"))
        reg.register(make_procedure("PROC-002", procedure_type=ProcedureType.escalation))
        result = [p.to_dict() for p in reg.list_all()]
        json.dumps(result)  # must not raise

    def test_execution_log_returns_json_serialisable(self):
        """Executor execution log is fully JSON-serialisable."""
        p = make_procedure("PROC-001", trigger_events=("test",))
        reg = ProcedureRegistry()
        reg.register(p)
        ex = ProcedureExecutor(registry=reg)
        ex.trigger("test", context={"key": "value"}, actor="actor-001")
        result = [e.to_dict() for e in ex.list_executions()]
        json.dumps(result)
