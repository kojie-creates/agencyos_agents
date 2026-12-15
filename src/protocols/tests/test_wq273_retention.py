"""
test_wq273_retention.py — QA Tester pass for WQ-273 / WQ-255.

Validates the data retention and deletion policy engine implemented in
runtime/retention/.

Success criteria covered:
  - Policy enforcement: RetentionPolicyStore provides correct policies per DataCategory
  - Legal hold blocking: LegalHoldRegistry.is_on_hold() returns True for held objects;
    DeletionEngine raises LegalHoldActiveError when any object in a batch is held
  - Deletion scheduling: DeletionEngine.schedule_deletion() records a DeletionRecord
    with all required fields; aborts entire batch if any object is held
  - LegalHoldActiveError propagation: error is never swallowed; carries hold_id and object_id
  - purge_expired: returns empty list when the registry is empty (no candidates)
  - WQ-255: OSError rollback in register_object; compaction idempotency; constructor
    injection with custom runtime_state_dir; purge_expired with populated registry
"""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.retention.deletion_engine import DeletionEngine
from src.protocols.runtime.retention.hold_registry import LegalHoldRegistry
from src.protocols.runtime.retention.policy_store import RetentionPolicyStore
from src.protocols.runtime.retention.schema import (
    DataCategory,
    DeletionRecord,
    LegalHold,
    LegalHoldActiveError,
    RetentionPolicy,
    RetentionUnit,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _event_log():
    """Return a mock event log that silently accepts append() calls."""
    return MagicMock()


def _engine(policy_store=None, hold_registry=None, event_log=None):
    return DeletionEngine(
        policy_store=policy_store or RetentionPolicyStore(),
        hold_registry=hold_registry or LegalHoldRegistry(event_log=_event_log()),
        event_log=event_log or _event_log(),
    )


# ---------------------------------------------------------------------------
# RetentionPolicyStore — policy enforcement
# ---------------------------------------------------------------------------

def test_policy_store_has_default_policy_for_audit_log():
    """Default policy for audit_log is pre-loaded at construction."""
    store = RetentionPolicyStore()
    policy = store.get_policy(DataCategory.audit_log)
    assert policy is not None
    assert policy.category == DataCategory.audit_log


def test_policy_store_default_audit_log_retains_7_years():
    """Default audit_log retention is 7 years (regulatory minimum)."""
    store = RetentionPolicyStore()
    policy = store.get_policy(DataCategory.audit_log)
    assert policy.retain_for == 7
    assert policy.unit == RetentionUnit.years


def test_policy_store_default_snapshot_retains_3_years():
    """Default snapshot retention is 3 years (shorter than other categories)."""
    store = RetentionPolicyStore()
    policy = store.get_policy(DataCategory.snapshot)
    assert policy.retain_for == 3
    assert policy.unit == RetentionUnit.years


def test_policy_store_covers_all_data_categories():
    """All DataCategory values have a default policy at startup."""
    store = RetentionPolicyStore()
    for category in DataCategory:
        policy = store.get_policy(category)
        assert policy is not None, f"Missing default policy for {category.value}"


def test_policy_store_all_defaults_have_legal_hold_override_true():
    """All default policies must have legal_hold_override=True."""
    store = RetentionPolicyStore()
    for category in DataCategory:
        policy = store.get_policy(category)
        assert policy.legal_hold_override is True, (
            f"Policy for {category.value} must have legal_hold_override=True"
        )


def test_policy_store_add_policy_replaces_existing():
    """add_policy() replaces a prior policy for the same category."""
    store = RetentionPolicyStore()
    new_policy = RetentionPolicy(
        policy_id="custom-audit",
        category=DataCategory.audit_log,
        retain_for=10,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    )
    store.add_policy(new_policy)
    retrieved = store.get_policy(DataCategory.audit_log)
    assert retrieved.policy_id == "custom-audit"
    assert retrieved.retain_for == 10


def test_policy_store_get_policy_returns_none_for_absent_category():
    """get_policy() returns None if a category has been explicitly removed (edge case)."""
    store = RetentionPolicyStore()
    # Directly manipulate internal dict to test None path
    store._policies.clear()
    assert store.get_policy(DataCategory.report) is None


def test_policy_store_list_policies_returns_all():
    """list_policies() returns one entry per registered category."""
    store = RetentionPolicyStore()
    policies = store.list_policies()
    categories_found = {p.category for p in policies}
    for category in DataCategory:
        assert category in categories_found


def test_policy_store_policy_is_frozen():
    """RetentionPolicy dataclass is immutable."""
    store = RetentionPolicyStore()
    policy = store.get_policy(DataCategory.audit_log)
    with pytest.raises((AttributeError, TypeError)):
        policy.retain_for = 99  # type: ignore


# ---------------------------------------------------------------------------
# LegalHoldRegistry — hold placement and query
# ---------------------------------------------------------------------------

def test_hold_registry_place_hold_returns_legal_hold():
    """place_hold() returns a LegalHold with the correct fields."""
    registry = LegalHoldRegistry(event_log=_event_log())
    hold = registry.place_hold(
        category=DataCategory.audit_log,
        object_ids=["obj-1", "obj-2"],
        held_by="compliance-team",
        reason="Litigation hold",
    )
    assert isinstance(hold, LegalHold)
    assert hold.category == DataCategory.audit_log
    assert "obj-1" in hold.object_ids
    assert "obj-2" in hold.object_ids
    assert hold.held_by == "compliance-team"
    assert hold.reason == "Litigation hold"
    assert hold.released_at is None


def test_hold_registry_is_on_hold_true_for_held_object():
    """is_on_hold() returns True for an object that is currently held."""
    registry = LegalHoldRegistry(event_log=_event_log())
    registry.place_hold(
        category=DataCategory.causal_trace,
        object_ids=["trace-99"],
        held_by="legal",
        reason="Regulatory inquiry",
    )
    assert registry.is_on_hold(DataCategory.causal_trace, "trace-99") is True


def test_hold_registry_is_on_hold_false_for_unheld_object():
    """is_on_hold() returns False for an object that has no active hold."""
    registry = LegalHoldRegistry(event_log=_event_log())
    assert registry.is_on_hold(DataCategory.report, "rpt-001") is False


def test_hold_registry_is_on_hold_false_after_release():
    """is_on_hold() returns False after the hold has been released."""
    registry = LegalHoldRegistry(event_log=_event_log())
    hold = registry.place_hold(
        category=DataCategory.audit_log,
        object_ids=["obj-3"],
        held_by="legal",
        reason="Temporary",
    )
    registry.release_hold(hold.hold_id, released_by="legal")
    assert registry.is_on_hold(DataCategory.audit_log, "obj-3") is False


def test_hold_registry_release_sets_released_at():
    """release_hold() returns a LegalHold with released_at populated."""
    registry = LegalHoldRegistry(event_log=_event_log())
    hold = registry.place_hold(
        category=DataCategory.snapshot,
        object_ids=["snap-1"],
        held_by="ops",
        reason="Freeze",
    )
    released = registry.release_hold(hold.hold_id, released_by="ops")
    assert released.released_at is not None


def test_hold_registry_release_unknown_hold_raises_key_error():
    """release_hold() raises KeyError when hold_id is not found."""
    registry = LegalHoldRegistry(event_log=_event_log())
    with pytest.raises(KeyError):
        registry.release_hold("nonexistent-hold-id", released_by="ops")


def test_hold_registry_multiple_holds_independent():
    """Multiple holds may exist simultaneously; each is independent."""
    registry = LegalHoldRegistry(event_log=_event_log())
    h1 = registry.place_hold(DataCategory.audit_log, ["obj-A"], "team-1", "Case A")
    h2 = registry.place_hold(DataCategory.audit_log, ["obj-B"], "team-2", "Case B")
    assert registry.is_on_hold(DataCategory.audit_log, "obj-A") is True
    assert registry.is_on_hold(DataCategory.audit_log, "obj-B") is True
    # Release first hold — second hold still active
    registry.release_hold(h1.hold_id, released_by="team-1")
    assert registry.is_on_hold(DataCategory.audit_log, "obj-A") is False
    assert registry.is_on_hold(DataCategory.audit_log, "obj-B") is True


def test_hold_registry_place_hold_writes_event_log():
    """place_hold() calls event_log.append once for audit."""
    log = _event_log()
    registry = LegalHoldRegistry(event_log=log)
    registry.place_hold(DataCategory.report, ["r1"], "auditor", "Audit")
    log.append.assert_called_once()


def test_hold_registry_release_hold_writes_event_log():
    """release_hold() calls event_log.append once for audit."""
    log = _event_log()
    registry = LegalHoldRegistry(event_log=log)
    hold = registry.place_hold(DataCategory.report, ["r1"], "auditor", "Audit")
    log.reset_mock()
    registry.release_hold(hold.hold_id, released_by="auditor")
    log.append.assert_called_once()


def test_hold_registry_event_log_failure_does_not_raise():
    """A failing event log must not propagate to the caller (fire-and-forget)."""
    log = MagicMock()
    log.append.side_effect = RuntimeError("log unavailable")
    registry = LegalHoldRegistry(event_log=log)
    # Must not raise despite log failure
    hold = registry.place_hold(DataCategory.audit_log, ["obj-x"], "team", "reason")
    assert hold is not None


# ---------------------------------------------------------------------------
# DeletionEngine — schedule_deletion (happy path)
# ---------------------------------------------------------------------------

def test_schedule_deletion_returns_deletion_record():
    """schedule_deletion() returns a DeletionRecord on success."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.report,
        object_ids=["rpt-001", "rpt-002"],
        operator="admin",
    )
    assert isinstance(record, DeletionRecord)


def test_schedule_deletion_record_has_correct_category():
    """DeletionRecord.category matches the requested category."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.causal_trace,
        object_ids=["ct-001"],
        operator="sys",
    )
    assert record.category == DataCategory.causal_trace


def test_schedule_deletion_record_carries_object_ids():
    """DeletionRecord.object_ids is a tuple of the supplied IDs."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.audit_log,
        object_ids=["al-1", "al-2", "al-3"],
        operator="ops",
    )
    assert set(record.object_ids) == {"al-1", "al-2", "al-3"}


def test_schedule_deletion_record_carries_operator():
    """DeletionRecord.operator matches the supplied operator identity."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.snapshot,
        object_ids=["snap-1"],
        operator="retention-job",
    )
    assert record.operator == "retention-job"


def test_schedule_deletion_record_has_policy_id():
    """DeletionRecord.policy_id matches the active policy for the category."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.report,
        object_ids=["rpt-1"],
        operator="admin",
    )
    assert record.policy_id  # non-empty
    assert record.policy_id.startswith("default-report")


def test_schedule_deletion_record_legal_hold_bypassed_false():
    """DeletionRecord.legal_hold_bypassed must be False on a normal deletion."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.attribution,
        object_ids=["attr-1"],
        operator="admin",
    )
    assert record.legal_hold_bypassed is False


def test_schedule_deletion_record_has_deletion_id():
    """DeletionRecord.deletion_id is a non-empty UUID string."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.decision_chain,
        object_ids=["dc-1"],
        operator="admin",
    )
    assert record.deletion_id  # non-empty string


def test_schedule_deletion_writes_event_log():
    """schedule_deletion() appends one audit event to the event log."""
    log = _event_log()
    engine = _engine(event_log=log)
    engine.schedule_deletion(
        category=DataCategory.report,
        object_ids=["rpt-1"],
        operator="admin",
    )
    log.append.assert_called_once()


def test_schedule_deletion_record_is_frozen():
    """DeletionRecord is immutable once returned."""
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.audit_log,
        object_ids=["al-1"],
        operator="admin",
    )
    with pytest.raises((AttributeError, TypeError)):
        record.operator = "changed"  # type: ignore


def test_schedule_deletion_to_dict_is_json_serialisable():
    """DeletionRecord.to_dict() must return a JSON-serialisable dict."""
    import json
    engine = _engine()
    record = engine.schedule_deletion(
        category=DataCategory.causal_trace,
        object_ids=["ct-5"],
        operator="admin",
    )
    d = record.to_dict()
    json.dumps(d)  # must not raise
    assert d["category"] == DataCategory.causal_trace.value
    assert d["operator"] == "admin"
    assert d["legal_hold_bypassed"] is False


# ---------------------------------------------------------------------------
# LegalHoldActiveError — propagation (must never be swallowed)
# ---------------------------------------------------------------------------

def test_schedule_deletion_raises_legal_hold_active_error_when_object_held():
    """
    CRITICAL: schedule_deletion() must raise LegalHoldActiveError when any
    object in the batch is under an active legal hold.  This error must NOT
    be swallowed by the engine or any calling layer.
    """
    hold_registry = LegalHoldRegistry(event_log=_event_log())
    hold_registry.place_hold(
        category=DataCategory.audit_log,
        object_ids=["held-obj"],
        held_by="compliance",
        reason="Active litigation",
    )
    engine = _engine(hold_registry=hold_registry)
    with pytest.raises(LegalHoldActiveError):
        engine.schedule_deletion(
            category=DataCategory.audit_log,
            object_ids=["held-obj"],
            operator="admin",
        )


def test_legal_hold_active_error_carries_hold_id_and_object_id():
    """LegalHoldActiveError must expose hold_id and object_id for upstream handling."""
    hold_registry = LegalHoldRegistry(event_log=_event_log())
    hold = hold_registry.place_hold(
        category=DataCategory.audit_log,
        object_ids=["al-held"],
        held_by="legal",
        reason="Case #99",
    )
    engine = _engine(hold_registry=hold_registry)
    with pytest.raises(LegalHoldActiveError) as exc_info:
        engine.schedule_deletion(
            category=DataCategory.audit_log,
            object_ids=["al-held"],
            operator="admin",
        )
    err = exc_info.value
    assert err.object_id == "al-held"
    assert err.hold_id == hold.hold_id


def test_batch_aborted_if_any_object_held():
    """
    If one object in a multi-object batch is held, the entire batch must be
    aborted — no partial deletion.
    """
    hold_registry = LegalHoldRegistry(event_log=_event_log())
    hold_registry.place_hold(
        category=DataCategory.report,
        object_ids=["rpt-held"],
        held_by="legal",
        reason="Partial hold",
    )
    log = _event_log()
    engine = _engine(hold_registry=hold_registry, event_log=log)
    with pytest.raises(LegalHoldActiveError):
        engine.schedule_deletion(
            category=DataCategory.report,
            object_ids=["rpt-001", "rpt-held", "rpt-002"],
            operator="admin",
        )
    # Audit log must NOT have been written — the batch was aborted before completion
    log.append.assert_not_called()


def test_schedule_deletion_succeeds_after_hold_released():
    """Deletion succeeds once the legal hold is released."""
    hold_registry = LegalHoldRegistry(event_log=_event_log())
    hold = hold_registry.place_hold(
        category=DataCategory.snapshot,
        object_ids=["snap-1"],
        held_by="legal",
        reason="Temporary",
    )
    hold_registry.release_hold(hold.hold_id, released_by="legal")
    engine = _engine(hold_registry=hold_registry)
    record = engine.schedule_deletion(
        category=DataCategory.snapshot,
        object_ids=["snap-1"],
        operator="admin",
    )
    assert record is not None
    assert record.legal_hold_bypassed is False


def test_legal_hold_active_error_has_str_message():
    """LegalHoldActiveError produces a non-empty string message."""
    err = LegalHoldActiveError(hold_id="hold-123", object_id="obj-abc")
    assert "obj-abc" in str(err)
    assert "hold-123" in str(err)


# ---------------------------------------------------------------------------
# DeletionEngine — no policy registered raises ValueError
# ---------------------------------------------------------------------------

def test_schedule_deletion_raises_value_error_when_no_policy():
    """schedule_deletion() raises ValueError if no policy is registered for the category."""
    store = RetentionPolicyStore()
    store._policies.clear()  # remove all policies
    engine = _engine(policy_store=store)
    with pytest.raises(ValueError, match="retention policy"):
        engine.schedule_deletion(
            category=DataCategory.audit_log,
            object_ids=["al-1"],
            operator="admin",
        )


# ---------------------------------------------------------------------------
# DeletionEngine — purge_expired (documented limitation)
# ---------------------------------------------------------------------------

def test_purge_expired_returns_empty_list():
    """
    purge_expired() returns an empty list when the object registry is empty —
    there are no registered candidates to evaluate against the cutoff date.

    Note: enumeration is fully implemented (WQ-255).  This test returns [] because
    no objects have been registered, not because enumeration is deferred.
    """
    engine = _engine()
    result = engine.purge_expired(
        category=DataCategory.audit_log,
        cutoff_date=date(2026, 1, 1),
        operator="retention-job",
    )
    assert result == [], (
        "purge_expired returns [] when the registry is empty — no candidates exist."
    )


def test_purge_expired_returns_list_type():
    """purge_expired() return type is always list (even when empty)."""
    engine = _engine()
    result = engine.purge_expired(
        category=DataCategory.causal_trace,
        cutoff_date=date(2025, 12, 31),
        operator="sys",
    )
    assert isinstance(result, list)


# ---------------------------------------------------------------------------
# Schema — LegalHold frozen / to_dict
# ---------------------------------------------------------------------------

def test_legal_hold_is_frozen():
    """LegalHold is immutable once constructed."""
    registry = LegalHoldRegistry(event_log=_event_log())
    hold = registry.place_hold(DataCategory.audit_log, ["o1"], "team", "reason")
    with pytest.raises((AttributeError, TypeError)):
        hold.held_by = "changed"  # type: ignore


def test_legal_hold_to_dict_is_json_serialisable():
    """LegalHold.to_dict() must return a JSON-serialisable dict."""
    import json
    registry = LegalHoldRegistry(event_log=_event_log())
    hold = registry.place_hold(DataCategory.report, ["r1"], "auditor", "Audit hold")
    d = hold.to_dict()
    json.dumps(d)  # must not raise
    assert d["category"] == DataCategory.report.value
    assert d["held_by"] == "auditor"
    assert d["released_at"] is None


# ---------------------------------------------------------------------------
# DataCategory enumeration coverage
# ---------------------------------------------------------------------------

def test_all_data_categories_defined():
    """All six canonical data categories must be present."""
    values = {c.value for c in DataCategory}
    assert "audit_log" in values
    assert "causal_trace" in values
    assert "report" in values
    assert "decision_chain" in values
    assert "snapshot" in values
    assert "attribution" in values


# ---------------------------------------------------------------------------
# WQ-255 — register_object, compaction, constructor injection, purge_expired
# ---------------------------------------------------------------------------

def test_register_object_rolls_back_on_oserror():
    """
    When _append_registry_entry_to raises OSError (e.g. registry path is a
    non-writable directory), register_object must NOT leave the in-memory
    _object_registry in an updated state — it must roll back to its prior
    contents.
    """
    import tempfile, os
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        # Create a directory at the registry path location so open(..., "a") raises OSError.
        bad_registry = tmp_path / "retention_registry.jsonl"
        bad_registry.mkdir()  # directory masquerading as the file path

        engine = DeletionEngine(
            policy_store=RetentionPolicyStore(),
            hold_registry=LegalHoldRegistry(event_log=_event_log()),
            event_log=_event_log(),
            object_registry={},          # start with empty in-memory registry
            runtime_state_dir=tmp_path,
        )
        # Confirm the registry is empty before the failing call.
        assert len(engine._object_registry) == 0

        with pytest.raises(OSError):
            engine.register_object(
                category=DataCategory.audit_log,
                object_id="al-rollback-1",
                created_on=date(2024, 1, 1),
            )

        # After the OSError the in-memory registry must be unchanged.
        assert (DataCategory.audit_log, "al-rollback-1") not in engine._object_registry
        assert len(engine._object_registry) == 0


def test_compact_registry_idempotent():
    """
    Calling compact_registry() twice on a DeletionEngine with a populated
    _object_registry must produce an identical JSONL file on both calls —
    same number of lines and same content.
    """
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        pre_populated = {
            (DataCategory.audit_log, "al-001"): date(2023, 6, 1),
            (DataCategory.snapshot, "snap-001"): date(2022, 3, 15),
        }
        engine = DeletionEngine(
            policy_store=RetentionPolicyStore(),
            hold_registry=LegalHoldRegistry(event_log=_event_log()),
            event_log=_event_log(),
            object_registry=dict(pre_populated),
            runtime_state_dir=tmp_path,
        )

        engine.compact_registry()
        first_content = engine._registry_path.read_text(encoding="utf-8")

        engine.compact_registry()
        second_content = engine._registry_path.read_text(encoding="utf-8")

        assert first_content == second_content
        # Sanity: both objects are present.
        assert first_content.count("\n") == 2


def test_constructor_injection_resolves_paths_relative_to_runtime_state_dir():
    """
    DeletionEngine(runtime_state_dir=tmp_path) must resolve _registry_path and
    _archive_dir relative to tmp_path.  register_object must write to
    tmp_path/retention_registry.jsonl — not to the module-level default path.
    """
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        engine = DeletionEngine(
            policy_store=RetentionPolicyStore(),
            hold_registry=LegalHoldRegistry(event_log=_event_log()),
            event_log=_event_log(),
            object_registry={},
            runtime_state_dir=tmp_path,
        )

        # Verify path resolution.
        assert engine._registry_path == tmp_path / "retention_registry.jsonl"
        assert engine._archive_dir == tmp_path / "retention_archive"

        # register_object must write to the injected path, not the default.
        engine.register_object(
            category=DataCategory.report,
            object_id="rpt-inject-1",
            created_on=date(2024, 5, 10),
        )
        registry_file = tmp_path / "retention_registry.jsonl"
        assert registry_file.exists(), "Registry file must be created under tmp_path"
        content = registry_file.read_text(encoding="utf-8")
        assert "rpt-inject-1" in content


def test_purge_expired_with_populated_registry():
    """
    When a DeletionEngine has objects registered past their retention window
    (and not under legal hold), purge_expired() must:
      - Return a non-empty list of DeletionRecord objects.
      - Remove the purged objects from _object_registry.
      - Compact the registry file so purged objects are absent from it.
      - Emit an event log entry whose archival_note starts with one of the
        three canonical prefixes: "archived:", "archive_error:", or
        "no_op:source_file_not_found".
    """
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        cutoff = date(2026, 1, 1)

        # Object whose creation date is before the cutoff — eligible for purge.
        eligible_key = (DataCategory.report, "rpt-expired-1")
        # Object created after the cutoff — must NOT be purged.
        future_key = (DataCategory.report, "rpt-future-1")

        pre_populated = {
            eligible_key: date(2020, 6, 1),   # before cutoff
            future_key: date(2027, 1, 1),      # after cutoff
        }
        log = _event_log()
        engine = DeletionEngine(
            policy_store=RetentionPolicyStore(),
            hold_registry=LegalHoldRegistry(event_log=_event_log()),
            event_log=log,
            object_registry=dict(pre_populated),
            runtime_state_dir=tmp_path,
        )

        records = engine.purge_expired(
            category=DataCategory.report,
            cutoff_date=cutoff,
            operator="retention-job",
        )

        # Must return at least one record.
        assert len(records) >= 1
        assert all(isinstance(r, DeletionRecord) for r in records)

        # The eligible object must be removed from the in-memory registry.
        assert eligible_key not in engine._object_registry

        # The future object must still be present.
        assert future_key in engine._object_registry

        # The on-disk registry must no longer contain the purged object.
        registry_file = tmp_path / "retention_registry.jsonl"
        if registry_file.exists():
            disk_content = registry_file.read_text(encoding="utf-8")
            assert "rpt-expired-1" not in disk_content

        # The event log must have been called; its payload must carry a valid archival_note.
        log.append.assert_called()
        call_payload = log.append.call_args[0][0]
        archival_note = call_payload.get("archival_note", "")
        valid_prefixes = ("archived:", "archive_error:", "no_op:source_file_not_found")
        assert any(archival_note.startswith(p) for p in valid_prefixes), (
            f"Unexpected archival_note value: {archival_note!r}"
        )
