"""Tests for WQ-UNI-3350 Discourse Feedback Loop Risk Register.

Covers:
- REQ-1: DiscourseRiskEntry schema validation + enum rejection.
- REQ-2: Append-only revision semantics + round-trip through disk.
- REQ-3: Cross-link to ClaimStore; unknown claim_id raises.
- REQ-4: to_dashboard_dict() stable-key snapshot.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.claims.store import ClaimStore, UnknownClaimError
from src.protocols.runtime.governance.discourse_risk_register import (
    DiscourseRiskEntry,
    DiscourseRiskRegister,
    EntryNotFoundError,
    EntryStatus,
    LoopKind,
    Severity,
)


# --------- fixtures ---------


@pytest.fixture
def claim_store() -> ClaimStore:
    store = ClaimStore()
    store.register_claim(
        claim_id="claim-A",
        claim_kind="engine_count",
        evidence_locator="callable://x",
        asserted_runtime_value=7,
    )
    store.register_claim(
        claim_id="claim-B",
        claim_kind="coverage_percent",
        evidence_locator="callable://y",
        asserted_runtime_value=100,
    )
    return store


@pytest.fixture
def register(tmp_path: Path, claim_store: ClaimStore) -> DiscourseRiskRegister:
    return DiscourseRiskRegister(
        storage_path=tmp_path / "register.jsonl",
        claim_store=claim_store,
    )


def _base_kwargs(**overrides):
    kwargs = dict(
        loop_kind=LoopKind.SELF_CITATION,
        description="AI tool cites our coverage claim",
        evidence_refs=["url://x", "ticket://wq"],
        severity=Severity.MED,
        affected_claims=["claim-A"],
        mitigation="Add provenance receipt",
    )
    kwargs.update(overrides)
    return kwargs


# --------- REQ-1 ---------


def test_entry_validates_required_fields():
    now = datetime.now(timezone.utc)
    e = DiscourseRiskEntry(
        entry_id="e1",
        created_at=now,
        loop_kind="self_citation",
        description="d",
        evidence_refs=[],
        severity="low",
        affected_claims=[],
        mitigation="m",
        status="open",
    )
    assert e.loop_kind is LoopKind.SELF_CITATION
    assert e.severity is Severity.LOW
    assert e.status is EntryStatus.OPEN
    assert e.revision == 1
    assert e.revision_at == now


@pytest.mark.parametrize(
    "field,bad",
    [
        ("loop_kind", "not_a_loop"),
        ("severity", "catastrophic"),
        ("status", "wontfix"),
    ],
)
def test_entry_rejects_unknown_enum(field, bad):
    kwargs = dict(
        entry_id="e",
        created_at=datetime.now(timezone.utc),
        loop_kind="self_citation",
        description="d",
        evidence_refs=[],
        severity="low",
        affected_claims=[],
        mitigation="m",
        status="open",
    )
    kwargs[field] = bad
    with pytest.raises(ValueError):
        DiscourseRiskEntry(**kwargs)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("entry_id", ""),
        ("description", ""),
        ("mitigation", ""),
    ],
)
def test_entry_rejects_empty_strings(field, bad):
    kwargs = dict(
        entry_id="e",
        created_at=datetime.now(timezone.utc),
        loop_kind="self_citation",
        description="d",
        evidence_refs=[],
        severity="low",
        affected_claims=[],
        mitigation="m",
        status="open",
    )
    kwargs[field] = bad
    with pytest.raises(ValueError):
        DiscourseRiskEntry(**kwargs)


def test_entry_rejects_bad_created_at():
    with pytest.raises(ValueError):
        DiscourseRiskEntry(
            entry_id="e",
            created_at="2026-01-01",  # type: ignore[arg-type]
            loop_kind="self_citation",
            description="d",
            evidence_refs=[],
            severity="low",
            affected_claims=[],
            mitigation="m",
            status="open",
        )


@pytest.mark.parametrize("field", ["evidence_refs", "affected_claims"])
def test_entry_rejects_non_list(field):
    kwargs = dict(
        entry_id="e",
        created_at=datetime.now(timezone.utc),
        loop_kind="self_citation",
        description="d",
        evidence_refs=[],
        severity="low",
        affected_claims=[],
        mitigation="m",
        status="open",
    )
    kwargs[field] = "not-a-list"
    with pytest.raises(ValueError):
        DiscourseRiskEntry(**kwargs)


# --------- REQ-2 ---------


def test_add_entry_persists_and_returns(register: DiscourseRiskRegister):
    entry = register.add_entry(**_base_kwargs())
    assert entry.entry_id.startswith("dre_")
    assert entry.revision == 1
    fetched = register.get_entry(entry.entry_id)
    assert fetched.entry_id == entry.entry_id
    assert fetched.status is EntryStatus.OPEN


def test_add_entry_with_explicit_id(register: DiscourseRiskRegister):
    entry = register.add_entry(entry_id="dre_fixed", **_base_kwargs())
    assert entry.entry_id == "dre_fixed"


def test_add_entry_duplicate_id_raises(register: DiscourseRiskRegister):
    register.add_entry(entry_id="dup", **_base_kwargs())
    with pytest.raises(ValueError):
        register.add_entry(entry_id="dup", **_base_kwargs())


def test_update_status_appends_new_revision(register: DiscourseRiskRegister):
    entry = register.add_entry(**_base_kwargs())
    updated = register.update_status(entry.entry_id, EntryStatus.MONITORING)
    assert updated.revision == 2
    assert updated.status is EntryStatus.MONITORING
    # latest reflects the new status
    assert register.get_entry(entry.entry_id).status is EntryStatus.MONITORING
    # all revisions preserved, oldest first
    revisions = register.all_revisions(entry.entry_id)
    assert [r.revision for r in revisions] == [1, 2]
    assert revisions[0].status is EntryStatus.OPEN  # original untouched


def test_update_status_with_explicit_revision_at(register: DiscourseRiskRegister):
    entry = register.add_entry(**_base_kwargs())
    when = datetime(2026, 6, 1, tzinfo=timezone.utc)
    updated = register.update_status(entry.entry_id, "closed", revision_at=when)
    assert updated.revision_at == when
    assert updated.status is EntryStatus.CLOSED


def test_list_open_returns_only_open_latest(register: DiscourseRiskRegister):
    a = register.add_entry(entry_id="a", **_base_kwargs())
    b = register.add_entry(entry_id="b", **_base_kwargs())
    register.update_status(a.entry_id, EntryStatus.CLOSED)
    open_ids = {e.entry_id for e in register.list_open()}
    assert open_ids == {b.entry_id}


def test_round_trip_through_disk(tmp_path, claim_store):
    path = tmp_path / "rr.jsonl"
    r1 = DiscourseRiskRegister(storage_path=path, claim_store=claim_store)
    e = r1.add_entry(entry_id="rt", **_base_kwargs())
    r1.update_status(e.entry_id, EntryStatus.CLOSED)

    r2 = DiscourseRiskRegister(storage_path=path, claim_store=claim_store)
    revs = r2.all_revisions("rt")
    assert [x.status for x in revs] == [EntryStatus.OPEN, EntryStatus.CLOSED]
    assert r2.get_entry("rt").revision == 2


def test_get_entry_missing_raises(register: DiscourseRiskRegister):
    with pytest.raises(EntryNotFoundError):
        register.get_entry("nope")


def test_update_status_missing_raises(register: DiscourseRiskRegister):
    with pytest.raises(EntryNotFoundError):
        register.update_status("nope", EntryStatus.CLOSED)


def test_all_revisions_missing_raises(register: DiscourseRiskRegister):
    with pytest.raises(EntryNotFoundError):
        register.all_revisions("nope")


def test_load_skips_blank_lines(tmp_path, claim_store):
    path = tmp_path / "rr.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n", encoding="utf-8")
    r = DiscourseRiskRegister(storage_path=path, claim_store=claim_store)
    assert r.list_open() == []


# --------- REQ-3 ---------


def test_unknown_affected_claim_raises(register: DiscourseRiskRegister):
    kwargs = _base_kwargs(affected_claims=["claim-A", "ghost"])
    with pytest.raises(UnknownClaimError):
        register.add_entry(**kwargs)


def test_multi_claim_link_succeeds(register: DiscourseRiskRegister):
    entry = register.add_entry(**_base_kwargs(affected_claims=["claim-A", "claim-B"]))
    assert entry.affected_claims == ["claim-A", "claim-B"]


# --------- REQ-4 ---------


def test_to_dashboard_dict_stable_keys(register: DiscourseRiskRegister):
    when = datetime(2026, 5, 17, 12, 0, tzinfo=timezone.utc)
    entry = register.add_entry(
        entry_id="dre_snapshot",
        created_at=when,
        **_base_kwargs(),
    )
    snapshot = entry.to_dashboard_dict()
    assert snapshot == {
        "entry_id": "dre_snapshot",
        "created_at": "2026-05-17T12:00:00+00:00",
        "loop_kind": "self_citation",
        "description": "AI tool cites our coverage claim",
        "evidence_refs": ["url://x", "ticket://wq"],
        "severity": "med",
        "affected_claims": ["claim-A"],
        "mitigation": "Add provenance receipt",
        "status": "open",
        "revision": 1,
        "revision_at": "2026-05-17T12:00:00+00:00",
    }


def test_to_dashboard_dict_reflects_status_revision(register: DiscourseRiskRegister):
    entry = register.add_entry(**_base_kwargs())
    updated = register.update_status(entry.entry_id, EntryStatus.MONITORING)
    snap = updated.to_dashboard_dict()
    assert snap["status"] == "monitoring"
    assert snap["revision"] == 2
