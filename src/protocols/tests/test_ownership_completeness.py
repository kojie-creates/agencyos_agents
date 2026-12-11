"""
Ownership completeness tests — WQ-UNI-3058.

Asserts that every action in the audit log has a preceding
ownership_resolved event with the same trace_id.
"""

from __future__ import annotations

import json
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.protocols.runtime.ownership.registry import OwnershipRecord, OwnershipRegistry
from src.protocols.runtime.ownership.resolver import OwnershipResolutionError, OwnershipResolver
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def _make_log() -> ImmutableEventLog:
    tmp = tempfile.mkstemp(suffix=".jsonl")
    return ImmutableEventLog(
        Path(tmp[1]),
        enable_crypto=False,
    )


class TestOwnershipRegistry:
    def test_register_and_resolve(self) -> None:
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))
        record = reg.register("sys-1", "action:evf_release", "ctx-1", "owner-a", "role-a", "contractual")
        assert record.consequence_owner == "owner-a"
        assert record.accountable_role == "role-a"

        resolved = reg.resolve("sys-1", "action:evf_release", "ctx-1")
        assert resolved is not None
        assert resolved.consequence_owner == "owner-a"

    def test_resolve_no_binding(self) -> None:
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))
        resolved = reg.resolve("sys-none", "action:none", "ctx-none")
        assert resolved is None

    def test_temporal_query(self) -> None:
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))
        reg.register("sys-1", "action:evf_release", "ctx-1", "owner-a", "role-a", "contractual")
        records = reg.resolve_temporal("sys-1", "action:evf_release", "ctx-1", "2099-12-31T23:59:59+00:00")
        assert len(records) == 1

    def test_has_binding(self) -> None:
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))
        assert not reg.has_binding("sys-1", "action:evf_release")
        reg.register("sys-1", "action:evf_release", "ctx-1", "owner-a", "role-a", "contractual")
        assert reg.has_binding("sys-1", "action:evf_release")

    def test_load_non_existent_path(self) -> None:
        path = Path(tempfile.gettempdir()) / f"test_ownership_{uuid.uuid4()}.jsonl"
        assert not path.exists()
        reg = OwnershipRegistry(path)
        assert reg.all_records == []

    def test_load_skips_empty_lines(self) -> None:
        # Write a file with a valid record, empty line, then another valid record
        tmp = tempfile.mkstemp(suffix=".jsonl")
        path = Path(tmp[1])
        # Generate a record first so we know the exact JSON format
        reg = OwnershipRegistry(path)
        reg.register("sys-1", "action:test", "ctx-1", "owner", "role", "contractual")
        reg2 = OwnershipRegistry(path)  # reloads from file
        line = ""
        with open(path) as f:
            line = f.read()
        # Now write: record, empty line, record
        with open(path, "w") as f:
            f.write(line)
            f.write("\n")
            f.write(line)
        reg3 = OwnershipRegistry(path)
        assert len(reg3.all_records) == 2

    def test_all_records(self) -> None:
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))
        reg.register("sys-1", "action:evf_release", "ctx-1", "owner-a", "role-a", "contractual")
        records = reg.all_records
        assert len(records) == 1
        assert records[0].consequence_owner == "owner-a"

    def test_persistence_across_reload(self) -> None:
        tmp = tempfile.mkstemp(suffix=".jsonl")
        path = Path(tmp[1])
        reg1 = OwnershipRegistry(path)
        reg1.register("sys-1", "action:evf_release", "ctx-1", "owner-a", "role-a", "contractual")
        reg2 = OwnershipRegistry(path)
        resolved = reg2.resolve("sys-1", "action:evf_release", "ctx-1")
        assert resolved is not None
        assert resolved.consequence_owner == "owner-a"


class TestOwnershipResolver:
    def test_resolve_success_fires_event(self) -> None:
        log = _make_log()
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))
        reg.register("sys-1", "action:evf_release", "ctx-1", "owner-a", "role-a", "contractual")

        resolver = OwnershipResolver(reg, log, region="EU", jurisdiction="EU")
        result = resolver.resolve("sys-1", "action:evf_release", "ctx-1")

        assert result.consequence_owner == "owner-a"
        assert result.accountable_role == "role-a"

        events = log.get_events()
        resolved_events = [e for e in events if e.event_type == "ownership_resolved"]
        assert len(resolved_events) == 1
        assert resolved_events[0].payload["consequence_owner"] == "owner-a"

    def test_resolve_failure_raises_and_fires_event(self) -> None:
        log = _make_log()
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))

        resolver = OwnershipResolver(reg, log, region="EU", jurisdiction="EU")
        try:
            resolver.resolve("sys-none", "action:none", "ctx-none")
            assert False, "Expected OwnershipResolutionError"
        except OwnershipResolutionError:
            pass

        events = log.get_events()
        unresolvable = [e for e in events if e.event_type == "ownership_unresolvable"]
        assert len(unresolvable) == 1
        assert unresolvable[0].payload["reason"] == "no_ownership_binding"

    def test_resolve_with_trace_id(self) -> None:
        log = _make_log()
        tmp = tempfile.mkstemp(suffix=".jsonl")
        reg = OwnershipRegistry(Path(tmp[1]))
        reg.register("sys-1", "action:evf_release", "ctx-1", "owner-a", "role-a", "contractual")

        resolver = OwnershipResolver(reg, log, region="EU", jurisdiction="EU")
        trace_id = str(uuid.uuid4())
        result = resolver.resolve("sys-1", "action:evf_release", "ctx-1", trace_id=trace_id)

        assert result.trace_id == trace_id
        events = log.get_events(trace_id=trace_id)
        assert len(events) == 1
