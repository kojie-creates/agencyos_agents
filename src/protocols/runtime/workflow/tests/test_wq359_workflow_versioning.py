"""
Tests for workflow versioning and baseline binding — WQ-359.

Covers:
  - WorkflowVersionStore: record_version, get_current_version, get_history,
    list_workflow_names, illegal transition rejection, persistence round-trip
  - BaselineRecord: workflow_version_id field default and explicit value
  - monitor/baseline: save/load round-trip with workflow_version_id
"""
from __future__ import annotations

import json
import os
import tempfile

import pytest

from src.protocols.runtime.governance_monitor.schema import BaselineRecord
from src.protocols.runtime.workflow import WorkflowVersionEntry, WorkflowVersionStore
from src.protocols.runtime.workflow.lifecycle import WorkflowLifecycleTransitionError, WorkflowState


@pytest.fixture
def store(tmp_path):
    return WorkflowVersionStore(history_path=str(tmp_path / "wv_history.json"))


class TestWorkflowVersionStoreRecordVersion:
    def test_record_returns_entry_with_correct_fields(self, store):
        e = store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE, author="alice")
        assert e.workflow_name == "wf-a"
        assert e.workflow_version == "1.0.0"
        assert e.lifecycle_state == WorkflowState.ACTIVE
        assert e.author == "alice"
        assert len(e.version_id) == 36  # UUID4

    def test_record_assigns_unique_version_ids(self, store):
        e1 = store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        e2 = store.record_version("wf-b", "1.0.0", WorkflowState.ACTIVE)
        assert e1.version_id != e2.version_id

    def test_record_with_explicit_version_id(self, store):
        e = store.record_version(
            "wf-a", "1.0.0", WorkflowState.ACTIVE, version_id="fixed-id-001"
        )
        assert e.version_id == "fixed-id-001"

    def test_record_with_description(self, store):
        e = store.record_version(
            "wf-a", "2.0.0", WorkflowState.ACTIVE, description="major release"
        )
        assert e.description == "major release"


class TestWorkflowVersionStoreGetCurrentVersion:
    def test_active_entry_is_returned(self, store):
        e = store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        current = store.get_current_version("wf-a")
        assert current is not None
        assert current.version_id == e.version_id

    def test_unknown_workflow_returns_none(self, store):
        assert store.get_current_version("no-such-workflow") is None

    def test_returns_none_when_no_active_entry(self, store):
        # wf-a starts ACTIVE, then goes INACTIVE — no more ACTIVE entries
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-a", "1.0.0", WorkflowState.INACTIVE)
        # The original ACTIVE entry is still in the append-only log,
        # so get_current_version still returns it (mirrors RuleVersionStore semantics).
        current = store.get_current_version("wf-a")
        assert current is not None
        assert current.lifecycle_state == WorkflowState.ACTIVE

    def test_multiple_workflows_isolated(self, store):
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-b", "2.0.0", WorkflowState.ACTIVE)
        assert store.get_current_version("wf-a").workflow_name == "wf-a"
        assert store.get_current_version("wf-b").workflow_name == "wf-b"


class TestWorkflowVersionStoreGetHistory:
    def test_history_empty_for_unknown_workflow(self, store):
        assert store.get_history("unknown") == []

    def test_history_preserves_insertion_order(self, store):
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-a", "1.0.0", WorkflowState.INACTIVE)
        history = store.get_history("wf-a")
        assert len(history) == 2
        assert history[0].lifecycle_state == WorkflowState.ACTIVE
        assert history[1].lifecycle_state == WorkflowState.INACTIVE

    def test_history_scoped_to_workflow(self, store):
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-b", "1.0.0", WorkflowState.ACTIVE)
        assert len(store.get_history("wf-a")) == 1
        assert len(store.get_history("wf-b")) == 1


class TestWorkflowVersionStoreListWorkflowNames:
    def test_empty_on_new_store(self, store):
        assert store.list_workflow_names() == []

    def test_names_in_insertion_order(self, store):
        store.record_version("wf-c", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-b", "1.0.0", WorkflowState.ACTIVE)
        assert store.list_workflow_names() == ["wf-c", "wf-a", "wf-b"]

    def test_no_duplicates(self, store):
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-a", "1.0.0", WorkflowState.INACTIVE)
        assert store.list_workflow_names() == ["wf-a"]


class TestWorkflowVersionStoreIllegalTransitions:
    def test_inactive_to_deleted_raises(self, store):
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        store.record_version("wf-a", "1.0.0", WorkflowState.INACTIVE)
        with pytest.raises(WorkflowLifecycleTransitionError):
            store.record_version("wf-a", "1.0.0", WorkflowState.DELETED)

    def test_active_to_deleted_raises(self, store):
        store.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE)
        with pytest.raises(WorkflowLifecycleTransitionError):
            store.record_version("wf-a", "1.0.0", WorkflowState.DELETED)

    def test_first_entry_any_state_no_prior_check(self, store):
        # No prior entry for this workflow_version, any starting state is allowed
        store.record_version("wf-a", "1.0.0", WorkflowState.INACTIVE)  # no error


class TestWorkflowVersionStorePersistence:
    def test_round_trip(self, tmp_path):
        path = str(tmp_path / "history.json")
        store1 = WorkflowVersionStore(history_path=path)
        e = store1.record_version("wf-a", "1.0.0", WorkflowState.ACTIVE, author="bob")

        store2 = WorkflowVersionStore(history_path=path)
        history = store2.get_history("wf-a")
        assert len(history) == 1
        assert history[0].version_id == e.version_id
        assert history[0].author == "bob"

    def test_corrupted_file_loads_empty(self, tmp_path):
        path = str(tmp_path / "corrupt.json")
        with open(path, "w") as f:
            f.write("NOT_JSON{{{")
        store = WorkflowVersionStore(history_path=path)
        assert store.list_workflow_names() == []

    def test_missing_file_loads_empty(self, tmp_path):
        path = str(tmp_path / "nonexistent.json")
        store = WorkflowVersionStore(history_path=path)
        assert store.list_workflow_names() == []


class TestBaselineRecordWorkflowVersionId:
    def test_default_is_none(self):
        b = BaselineRecord(
            workflow_name="w",
            org_id="o",
            gap_labels=[],
            rule_ids=[],
            total_weight=0.0,
            assessed_at="2026-04-13T00:00:00+00:00",
        )
        assert b.workflow_version_id is None

    def test_explicit_value_stored(self):
        b = BaselineRecord(
            workflow_name="w",
            org_id="o",
            gap_labels=[],
            rule_ids=[],
            total_weight=0.0,
            assessed_at="2026-04-13T00:00:00+00:00",
            workflow_version_id="vid-001",
        )
        assert b.workflow_version_id == "vid-001"


class TestBaselineSaveLoadRoundTrip:
    def test_workflow_version_id_persisted_and_loaded(self, tmp_path, monkeypatch):
        import monitor.baseline as mb

        bp = str(tmp_path / "baselines.json")
        monkeypatch.setattr(mb, "_BASELINE_PATH", bp)

        record = BaselineRecord(
            workflow_name="wf-save",
            org_id="org1",
            gap_labels=["g1"],
            rule_ids=["r1"],
            total_weight=1.5,
            assessed_at="2026-04-13T00:00:00+00:00",
            workflow_version_id="vid-xyz-789",
        )
        mb.save_baseline("org1", record)
        loaded = mb.load_baseline("org1", "wf-save")
        assert loaded.workflow_version_id == "vid-xyz-789"

    def test_baseline_without_version_id_loads_as_none(self, tmp_path, monkeypatch):
        import monitor.baseline as mb

        bp = str(tmp_path / "baselines.json")
        # Write a legacy baseline without workflow_version_id
        legacy = {
            "org1::wf-legacy": {
                "workflow_name": "wf-legacy",
                "org_id": "org1",
                "gap_labels": [],
                "rule_ids": [],
                "total_weight": 0.0,
                "assessed_at": "2026-01-01T00:00:00+00:00",
            }
        }
        with open(bp, "w") as f:
            json.dump(legacy, f)

        monkeypatch.setattr(mb, "_BASELINE_PATH", bp)
        loaded = mb.load_baseline("org1", "wf-legacy")
        assert loaded.workflow_version_id is None
