"""
WQ-UNI-043 — External Action Inventory: Test Suite

Tests for external_action_schema.py, external_action_inventory.py, and external_action_logger.py.
"""

from __future__ import annotations

import json
import pytest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import Mock, call

from src.protocols.runtime.admissibility.external_action_schema import (
    ExternalActionType,
    ExternalActionRecord,
    ExternalActionInventorySummary,
)
from src.protocols.runtime.admissibility.external_action_inventory import (
    ExternalActionInventoryStore,
    record_external_action,
    get_inventory_store,
)
from src.protocols.runtime.admissibility.external_action_logger import (
    ExternalActionLogger,
    create_logger,
)


# ---------------------------------------------------------------------------
# ExternalActionType tests
# ---------------------------------------------------------------------------

class TestExternalActionType:
    def test_action_types_exist(self):
        assert ExternalActionType.CREATE == "create"
        assert ExternalActionType.UPDATE == "update"
        assert ExternalActionType.DELETE == "delete"
        assert ExternalActionType.NOTIFY == "notify"
        assert ExternalActionType.READ == "read"
        assert ExternalActionType.EXECUTE == "execute"

    def test_all_types_in_frozenset(self):
        from src.protocols.runtime.admissibility.external_action_schema import EXTERNAL_ACTION_TYPES
        assert ExternalActionType.CREATE in EXTERNAL_ACTION_TYPES
        assert ExternalActionType.EXECUTE in EXTERNAL_ACTION_TYPES


# ---------------------------------------------------------------------------
# ExternalActionRecord tests
# ---------------------------------------------------------------------------

class TestExternalActionRecord:
    def test_record_creation(self):
        record = ExternalActionRecord(
            action_id="act_001",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Send incident alert",
            originating_decision_id="dec_123",
            input_state={"incident_id": "INC-001"},
            output_state={"message_id": "msg_456"},
            affected_systems=["slack"],
            affected_data=["incident_alert"],
            stakeholders=["oncall"],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_789",
        )
        assert record.action_id == "act_001"
        assert record.integration_id == "slack"
        assert record.action_type == ExternalActionType.NOTIFY

    def test_record_with_hold_id(self):
        record = ExternalActionRecord(
            action_id="act_002",
            integration_id="pagerduty",
            action_type=ExternalActionType.CREATE,
            action_description="Create incident",
            originating_decision_id="dec_124",
            input_state={},
            output_state={},
            affected_systems=["pagerduty"],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_790",
            hold_id="hold_001",
        )
        assert record.hold_id == "hold_001"

    def test_record_with_error(self):
        record = ExternalActionRecord(
            action_id="act_003",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Send alert",
            originating_decision_id="dec_125",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_791",
            error="Connection timeout",
        )
        assert record.error == "Connection timeout"

    def test_to_dict(self):
        record = ExternalActionRecord(
            action_id="act_004",
            integration_id="email",
            action_type=ExternalActionType.NOTIFY,
            action_description="Send email",
            originating_decision_id="dec_126",
            input_state={"to": "user@example.com"},
            output_state={"sent": True},
            affected_systems=["smtp"],
            affected_data=["email_recipient"],
            stakeholders=["user"],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_792",
        )
        d = record.to_dict()
        assert d["action_id"] == "act_004"
        assert d["action_type"] == "notify"
        assert d["integration_id"] == "email"


# ---------------------------------------------------------------------------
# ExternalActionInventorySummary tests
# ---------------------------------------------------------------------------

class TestExternalActionInventorySummary:
    def test_summary_to_dict(self):
        summary = ExternalActionInventorySummary(
            total_actions=10,
            by_type={"notify": 5, "create": 3, "update": 2},
            by_integration={"slack": 5, "pagerduty": 3, "email": 2},
            with_errors=1,
            time_range_start="2026-04-14T10:00:00Z",
            time_range_end="2026-04-14T12:00:00Z",
        )
        d = summary.to_dict()
        assert d["total_actions"] == 10
        assert d["by_type"]["notify"] == 5


# ---------------------------------------------------------------------------
# ExternalActionInventoryStore tests
# ---------------------------------------------------------------------------

class TestExternalActionInventoryStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_actions.jsonl"
        store = ExternalActionInventoryStore(storage_path=store_path)
        return store, store_path

    def test_append_action(self, temp_store):
        store, store_path = temp_store
        record = ExternalActionRecord(
            action_id="act_100",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Test notification",
            originating_decision_id="dec_200",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_300",
        )
        store.append(record)

        # Verify in-memory
        all_actions = store.get_all()
        assert len(all_actions) == 1
        assert all_actions[0].action_id == "act_100"

        # Verify persisted to file
        with open(store_path, "r") as f:
            lines = f.readlines()
            assert len(lines) == 1
            data = json.loads(lines[0])
            assert data["action_id"] == "act_100"

    def test_append_none_raises(self, temp_store):
        store, _ = temp_store
        with pytest.raises(ValueError, match="action cannot be None"):
            store.append(None)

    def test_get_by_integration(self, temp_store):
        store, _ = temp_store

        for i in range(3):
            store.append(ExternalActionRecord(
                action_id=f"slack_{i}",
                integration_id="slack",
                action_type=ExternalActionType.NOTIFY,
                action_description=f"Slack {i}",
                originating_decision_id=f"dec_{i}",
                input_state={},
                output_state={},
                affected_systems=[],
                affected_data=[],
                stakeholders=[],
                executed_at="2026-04-14T12:00:00Z",
                trace_id=f"trace_{i}",
            ))

        store.append(ExternalActionRecord(
            action_id="pd_0",
            integration_id="pagerduty",
            action_type=ExternalActionType.CREATE,
            action_description="Create incident",
            originating_decision_id="dec_pd",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_pd",
        ))

        slack_actions = store.get_by_integration("slack")
        assert len(slack_actions) == 3

        pd_actions = store.get_by_integration("pagerduty")
        assert len(pd_actions) == 1

    def test_get_by_type(self, temp_store):
        store, _ = temp_store

        store.append(ExternalActionRecord(
            action_id="notify_1",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Notify 1",
            originating_decision_id="dec_1",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_n1",
        ))

        store.append(ExternalActionRecord(
            action_id="create_1",
            integration_id="pagerduty",
            action_type=ExternalActionType.CREATE,
            action_description="Create 1",
            originating_decision_id="dec_2",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="trace_c1",
        ))

        notify_actions = store.get_by_type(ExternalActionType.NOTIFY)
        assert len(notify_actions) == 1
        assert notify_actions[0].action_id == "notify_1"

    def test_get_by_trace(self, temp_store):
        store, _ = temp_store

        record = ExternalActionRecord(
            action_id="act_trace",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Test",
            originating_decision_id="dec_trace",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T12:00:00Z",
            trace_id="unique_trace_999",
        )
        store.append(record)

        found = store.get_by_trace("unique_trace_999")
        assert found is not None
        assert found.action_id == "act_trace"

        not_found = store.get_by_trace("nonexistent")
        assert not_found is None

    def test_get_summary(self, temp_store):
        store, _ = temp_store

        # Add actions with errors
        store.append(ExternalActionRecord(
            action_id="ok_1",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="OK",
            originating_decision_id="dec_ok",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T10:00:00Z",
            trace_id="trace_ok",
        ))

        store.append(ExternalActionRecord(
            action_id="err_1",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Error",
            originating_decision_id="dec_err",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at="2026-04-14T11:00:00Z",
            trace_id="trace_err",
            error="Failed",
        ))

        summary = store.get_summary()
        assert summary.total_actions == 2
        assert summary.by_type["notify"] == 2
        assert summary.by_integration["slack"] == 2
        assert summary.with_errors == 1

    def test_query_with_filters(self, temp_store):
        store, _ = temp_store

        base_time = "2026-04-14T"
        store.append(ExternalActionRecord(
            action_id="early",
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Early",
            originating_decision_id="dec_1",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at=f"{base_time}10:00:00Z",
            trace_id="trace_early",
        ))

        store.append(ExternalActionRecord(
            action_id="late",
            integration_id="pagerduty",
            action_type=ExternalActionType.CREATE,
            action_description="Late",
            originating_decision_id="dec_2",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            executed_at=f"{base_time}12:00:00Z",
            trace_id="trace_late",
        ))

        # Filter by integration
        slack_only = store.query(integration_id="slack")
        assert len(slack_only) == 1
        assert slack_only[0].action_id == "early"

        # Filter by type
        create_only = store.query(action_type=ExternalActionType.CREATE)
        assert len(create_only) == 1
        assert create_only[0].action_id == "late"

        # Filter by time
        after_11 = store.query(since=f"{base_time}11:00:00Z")
        assert len(after_11) == 1
        assert after_11[0].action_id == "late"


# ---------------------------------------------------------------------------
# ExternalActionLogger tests
# ---------------------------------------------------------------------------

class TestExternalActionLogger:
    def test_log_action_emits_to_inventory(self):
        logger = create_logger()

        record = logger.log_action(
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Test notification",
            originating_decision_id="dec_001",
            input_state={"test": "input"},
            output_state={"test": "output"},
            affected_systems=["slack"],
            affected_data=["test_data"],
            stakeholders=["tester"],
            trace_id="trace_test_001",
        )

        assert record.action_id is not None
        assert record.integration_id == "slack"

        # Verify it's in the store
        store = get_inventory_store()
        found = store.get_by_trace("trace_test_001")
        assert found is not None
        assert found.action_id == record.action_id

    def test_log_action_with_trace_emitter(self):
        mock_trace_emitter = Mock()
        logger = create_logger(trace_emitter=mock_trace_emitter)

        logger.log_action(
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Test",
            originating_decision_id="dec_002",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            trace_id="trace_test_002",
        )

        # Verify trace event was emitted
        assert mock_trace_emitter.emit.called
        call_args = mock_trace_emitter.emit.call_args
        assert call_args[1]["event_type"] == "external_action_executed"
        assert call_args[1]["actor"] == "external_action_logger"

    def test_log_action_with_proof_emit(self):
        mock_proof_emit = Mock()
        logger = create_logger(proof_emit_fn=mock_proof_emit)

        logger.log_action(
            integration_id="pagerduty",
            action_type=ExternalActionType.CREATE,
            action_description="Create incident",
            originating_decision_id="dec_003",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            trace_id="trace_test_003",
        )

        # Verify proof event was emitted
        assert mock_proof_emit.called
        call_args = mock_proof_emit.call_args
        assert call_args[0][0] == "external_action_logged"
        assert "action_id" in call_args[0][1]
        assert call_args[0][1]["integration_id"] == "pagerduty"

    def test_log_action_with_error(self):
        logger = create_logger()

        record = logger.log_action(
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Failed notification",
            originating_decision_id="dec_004",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            trace_id="trace_test_004",
            error="Connection refused",
        )

        assert record.error == "Connection refused"

        # Verify in store with error
        store = get_inventory_store()
        found = store.get_by_trace("trace_test_004")
        assert found is not None
        assert found.error == "Connection refused"

    def test_log_action_with_hold_id(self):
        logger = create_logger()

        record = logger.log_action(
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Held action",
            originating_decision_id="dec_005",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            trace_id="trace_test_005",
            hold_id="hold_test_001",
        )

        assert record.hold_id == "hold_test_001"

    def test_trace_emission_failure_logged_as_warning(self, caplog):
        mock_trace_emitter = Mock()
        mock_trace_emitter.emit.side_effect = Exception("Trace emit failed")

        logger = create_logger(trace_emitter=mock_trace_emitter)

        # Should not raise, just log warning
        logger.log_action(
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Test",
            originating_decision_id="dec_006",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            trace_id="trace_test_006",
        )

        # Verify warning was logged
        assert "Trace event emission failed" in caplog.text

    def test_proof_emission_failure_logged_as_warning(self, caplog):
        mock_proof_emit = Mock()
        mock_proof_emit.side_effect = Exception("Proof emit failed")

        logger = create_logger(proof_emit_fn=mock_proof_emit)

        # Should not raise, just log warning
        logger.log_action(
            integration_id="slack",
            action_type=ExternalActionType.NOTIFY,
            action_description="Test",
            originating_decision_id="dec_007",
            input_state={},
            output_state={},
            affected_systems=[],
            affected_data=[],
            stakeholders=[],
            trace_id="trace_test_007",
        )

        # Verify warning was logged
        assert "Proof event emission failed" in caplog.text


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_full_workflow(self):
        """Test complete workflow: create logger, log action, verify storage."""
        mock_trace = Mock()
        mock_proof = Mock()

        logger = create_logger(trace_emitter=mock_trace, proof_emit_fn=mock_proof)

        # Log multiple actions
        actions = []
        for i in range(5):
            record = logger.log_action(
                integration_id="slack" if i % 2 == 0 else "pagerduty",
                action_type=ExternalActionType.NOTIFY if i % 2 == 0 else ExternalActionType.CREATE,
                action_description=f"Action {i}",
                originating_decision_id=f"dec_{i}",
                input_state={"index": i},
                output_state={"success": True},
                affected_systems=["system"],
                affected_data=["data"],
                stakeholders=["team"],
                trace_id=f"trace_integration_{i}",
            )
            actions.append(record)

        # Verify all stored
        store = get_inventory_store()
        all_actions = store.get_all()
        assert len(all_actions) >= 5

        # Verify trace and proof called for each
        assert mock_trace.emit.call_count == 5
        assert mock_proof.call_count == 5

        # Verify summary
        summary = store.get_summary()
        assert summary.total_actions >= 5
        assert ExternalActionType.NOTIFY.value in summary.by_type
        assert ExternalActionType.CREATE.value in summary.by_type
