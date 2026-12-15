"""Tests for cluster 5c Receipt Archival and Retention Policy (WQ-UNI-3297).

Covers REQ 3297-R1 .. R14 per docs/architecture/cluster_5c_memory_archival.md §3.2.
"""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.governance.infrastructure import receipt_archival as ra
from src.protocols.runtime.governance.infrastructure.archive_manifest import (
    SCHEMA_VERSION,
    ArchiveIndexEntry,
    ArchiveManifest,
)
from src.protocols.runtime.governance.infrastructure.receipt_archival import (
    RestoreReceipt,
    RestoreResult,
    archive_window,
    export_index,
    iter_expiring,
    parse_iso_duration,
    payload_to_receipt,
    receipt_to_payload,
    restore_from_archive,
)
from src.protocols.runtime.governance.infrastructure.retention_policy import (
    ArchiveNotFoundError,
    ArchiveTamperError,
    ReceiptArchivalError,
    RetentionPolicy,
    RetentionRegressionError,
    UnsyncedReceiptError,
)
from src.protocols.runtime.governance.infrastructure.store import InfrastructureStore


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@dataclass
class FakeReceipt:
    """Minimal duck-typed trust-receipt fixture.

    Production TrustReceipt does not yet expose ``is_synced`` / ``is_acknowledged``
    / ``recorded_at`` / ``kind`` fields directly; the archival module reads them
    via duck typing. This fixture exercises that shape.
    """

    receipt_id: str
    recorded_at: str
    is_synced: bool = True
    is_acknowledged: bool = True
    kind: str = "action"
    jurisdiction: str | None = None

    def to_dict(self) -> dict:
        return {
            "receipt_id": self.receipt_id,
            "recorded_at": self.recorded_at,
            "kind": self.kind,
            "jurisdiction": self.jurisdiction,
        }


def _ts(offset_days: int = 0) -> str:
    return (
        datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=offset_days)
    ).isoformat()


def _make_receipts(n: int, *, kind: str = "action") -> list[FakeReceipt]:
    return [
        FakeReceipt(receipt_id=f"r-{i:04d}", recorded_at=_ts(i), kind=kind)
        for i in range(n)
    ]


@pytest.fixture
def store(tmp_path):
    return InfrastructureStore(base_path=tmp_path)


# ===========================================================================
# REQ 3297-R1 — RetentionPolicy additive-only invariant
# ===========================================================================


def test_retention_policy_defaults_construct():
    p = RetentionPolicy()
    assert p.default_days == 90
    assert p.void_retention_days == 365
    assert p.dispute_extension_days == 365
    assert dict(p.jurisdiction_overrides) == {}


def test_retention_policy_override_below_default_raises():
    with pytest.raises(RetentionRegressionError, match="below default_days"):
        RetentionPolicy(jurisdiction_overrides={"EU": 30})


def test_retention_policy_override_equal_default_allowed():
    p = RetentionPolicy(jurisdiction_overrides={"EU": 90})
    assert p.retention_days_for("EU") == 90


def test_retention_policy_override_above_default_allowed():
    p = RetentionPolicy(jurisdiction_overrides={"EU": 365, "BR": 180})
    assert p.retention_days_for("EU") == 365
    assert p.retention_days_for("BR") == 180
    assert p.retention_days_for("US") == 90
    assert p.retention_days_for(None) == 90


def test_retention_policy_void_below_default_raises():
    with pytest.raises(RetentionRegressionError, match="void_retention_days"):
        RetentionPolicy(void_retention_days=30)


def test_retention_policy_dispute_below_default_raises():
    with pytest.raises(RetentionRegressionError, match="dispute_extension_days"):
        RetentionPolicy(dispute_extension_days=30)


def test_retention_policy_default_days_non_positive_raises():
    with pytest.raises(RetentionRegressionError, match="default_days must be positive"):
        RetentionPolicy(default_days=0)


def test_retention_policy_snapshot_is_serializable():
    p = RetentionPolicy(jurisdiction_overrides={"EU": 365})
    snap = p.to_snapshot()
    json.dumps(snap)  # must not raise
    assert snap["default_days"] == 90
    assert snap["jurisdiction_overrides"] == {"EU": 365}


def test_retention_policy_overrides_frozen():
    overrides = {"EU": 365}
    p = RetentionPolicy(jurisdiction_overrides=overrides)
    # Underlying mapping is wrapped; mutating the source must NOT alter the policy.
    overrides["EU"] = 30
    assert p.retention_days_for("EU") == 365
    with pytest.raises(TypeError):
        p.jurisdiction_overrides["NEW"] = 100  # type: ignore[index]


# ===========================================================================
# REQ 3297-R2 — ArchiveManifest schema + round-trip
# ===========================================================================


def test_archive_manifest_round_trip():
    m = ArchiveManifest(
        window_key="2026-04",
        created_at=_ts(0),
        record_count=3,
        archive_path="a/b/2026-04.jsonl.gz",
        manifest_path="a/b/2026-04.manifest.json",
        sha256="abc",
        policy_snapshot={"default_days": 90, "jurisdiction_overrides": {},
                         "void_retention_days": 365, "dispute_extension_days": 365},
        first_receipt_id="r-0",
        last_receipt_id="r-2",
    )
    d = m.to_dict()
    m2 = ArchiveManifest.from_dict(d)
    assert m == m2
    assert d["schema_version"] == SCHEMA_VERSION


# ===========================================================================
# REQ 3297-R3 — ArchiveIndexEntry append-only / round-trip
# ===========================================================================


def test_archive_index_entry_round_trip():
    e = ArchiveIndexEntry(
        window_key="2026-04",
        archive_path="a/b/2026-04.jsonl.gz",
        created_at=_ts(0),
        expires_at=_ts(90),
        manifest_sha256="abc",
        record_count=3,
    )
    d = e.to_dict()
    e2 = ArchiveIndexEntry.from_dict(d)
    assert e == e2


def test_archive_window_appends_index_entry(store):
    receipts = _make_receipts(2)
    policy = RetentionPolicy()
    archive_window(receipts, window_key="2026-04", policy=policy, store=store)
    entries = list(store.iter_archive_index())
    assert len(entries) == 1
    assert entries[0]["window_key"] == "2026-04"
    assert entries[0]["record_count"] == 2


# ===========================================================================
# REQ 3297-R4 — archive_window happy path + idempotency
# ===========================================================================


def test_archive_window_happy_path(store):
    receipts = _make_receipts(50)
    policy = RetentionPolicy()
    m = archive_window(
        receipts, window_key="2026-04", policy=policy, store=store, now=_ts(0)
    )
    assert isinstance(m, ArchiveManifest)
    assert m.window_key == "2026-04"
    assert m.record_count == 50
    assert m.first_receipt_id == "r-0000"
    assert m.last_receipt_id == "r-0049"
    archive_path = store.archive_path_for("2026-04")
    manifest_path = store.manifest_path_for("2026-04")
    assert archive_path.exists()
    assert manifest_path.exists()
    # Manifest file content matches returned manifest.
    with manifest_path.open("r", encoding="utf-8") as f:
        on_disk = json.load(f)
    assert on_disk == m.to_dict()


def test_archive_window_idempotent_returns_existing_manifest_without_rewrite(store):
    receipts = _make_receipts(5)
    policy = RetentionPolicy()
    m1 = archive_window(
        receipts, window_key="2026-04", policy=policy, store=store, now=_ts(0)
    )
    archive_path = store.archive_path_for("2026-04")
    mtime1 = archive_path.stat().st_mtime_ns
    size1 = archive_path.stat().st_size
    # Re-invoke with different receipts; existing manifest must come back unchanged.
    different = _make_receipts(99)
    m2 = archive_window(
        different, window_key="2026-04", policy=policy, store=store, now=_ts(10)
    )
    assert m2 == m1
    mtime2 = archive_path.stat().st_mtime_ns
    size2 = archive_path.stat().st_size
    assert mtime1 == mtime2, "archive must not be rewritten on idempotent re-invocation"
    assert size1 == size2
    # No second index entry appended either.
    entries = list(store.iter_archive_index())
    assert len(entries) == 1


def test_archive_window_empty_receipts_writes_empty_archive(store):
    policy = RetentionPolicy()
    m = archive_window([], window_key="2026-empty", policy=policy, store=store,
                       now=_ts(0))
    assert m.record_count == 0
    assert m.first_receipt_id is None
    assert m.last_receipt_id is None


def test_archive_window_rejects_empty_window_key(store):
    with pytest.raises(ValueError, match="window_key"):
        archive_window([], window_key="", policy=RetentionPolicy(), store=store)


def test_archive_window_default_store(tmp_path, monkeypatch):
    # Drive the no-store branch by chdir into tmp_path so the default
    # InfrastructureStore writes under tmp_path/runtime_state/...
    monkeypatch.chdir(tmp_path)
    receipts = _make_receipts(1)
    m = archive_window(receipts, window_key="w1", policy=RetentionPolicy())
    assert m.record_count == 1
    assert (tmp_path / m.archive_path).exists()


# ===========================================================================
# REQ 3297-R5 — Sync + ack precondition
# ===========================================================================


def test_archive_window_rejects_unsynced(store):
    receipts = _make_receipts(2)
    receipts[1].is_synced = False
    with pytest.raises(UnsyncedReceiptError, match="not synced"):
        archive_window(receipts, window_key="2026-04",
                       policy=RetentionPolicy(), store=store)
    # Pre-write: nothing must have been written.
    assert not store.archive_path_for("2026-04").exists()
    assert not store.manifest_path_for("2026-04").exists()
    assert list(store.iter_archive_index()) == []


def test_archive_window_rejects_unacked(store):
    receipts = _make_receipts(2)
    receipts[0].is_acknowledged = False
    with pytest.raises(UnsyncedReceiptError, match="not acknowledged"):
        archive_window(receipts, window_key="2026-04",
                       policy=RetentionPolicy(), store=store)
    assert not store.archive_path_for("2026-04").exists()


# ===========================================================================
# REQ 3297-R6 — Void/deletion preservation via dispute lookup
# ===========================================================================


def test_void_open_dispute_uses_dispute_extension(store):
    receipts = [FakeReceipt(receipt_id="v-1", recorded_at=_ts(0), kind="void")]
    policy = RetentionPolicy(dispute_extension_days=730, void_retention_days=365)
    archive_window(
        receipts,
        window_key="w1",
        policy=policy,
        store=store,
        now=_ts(0),
        dispute_lookup=lambda rid: rid == "v-1",
    )
    [idx] = list(store.iter_archive_index())
    expires_dt = datetime.fromisoformat(idx["expires_at"])
    created_dt = datetime.fromisoformat(idx["created_at"])
    assert (expires_dt - created_dt).days == 730


def test_void_closed_dispute_uses_void_retention(store):
    receipts = [FakeReceipt(receipt_id="v-2", recorded_at=_ts(0), kind="deletion")]
    policy = RetentionPolicy(dispute_extension_days=730, void_retention_days=365)
    archive_window(
        receipts,
        window_key="w2",
        policy=policy,
        store=store,
        now=_ts(0),
        dispute_lookup=lambda rid: False,
    )
    [idx] = list(store.iter_archive_index())
    expires_dt = datetime.fromisoformat(idx["expires_at"])
    created_dt = datetime.fromisoformat(idx["created_at"])
    assert (expires_dt - created_dt).days == 365


def test_void_no_dispute_lookup_uses_void_retention(store):
    receipts = [FakeReceipt(receipt_id="v-3", recorded_at=_ts(0), kind="void")]
    policy = RetentionPolicy()
    archive_window(receipts, window_key="w3", policy=policy, store=store, now=_ts(0))
    [idx] = list(store.iter_archive_index())
    created_dt = datetime.fromisoformat(idx["created_at"])
    expires_dt = datetime.fromisoformat(idx["expires_at"])
    assert (expires_dt - created_dt).days == 365


def test_non_void_with_jurisdiction_override(store):
    receipts = [FakeReceipt(receipt_id="r", recorded_at=_ts(0), jurisdiction="EU")]
    policy = RetentionPolicy(jurisdiction_overrides={"EU": 365})
    archive_window(receipts, window_key="w-eu", policy=policy, store=store, now=_ts(0))
    [idx] = list(store.iter_archive_index())
    created_dt = datetime.fromisoformat(idx["created_at"])
    expires_dt = datetime.fromisoformat(idx["expires_at"])
    assert (expires_dt - created_dt).days == 365


# ===========================================================================
# REQ 3297-R7 — sha256 over gzip bytes (determinism + tamper detection)
# ===========================================================================


def test_sha256_is_deterministic(tmp_path):
    s1 = InfrastructureStore(base_path=tmp_path / "a")
    s2 = InfrastructureStore(base_path=tmp_path / "b")
    receipts = _make_receipts(5)
    policy = RetentionPolicy()
    m1 = archive_window(receipts, window_key="w", policy=policy, store=s1, now=_ts(0))
    m2 = archive_window(receipts, window_key="w", policy=policy, store=s2, now=_ts(0))
    # sha256 computed over gzip bytes; deterministic input -> identical hash.
    assert m1.sha256 == m2.sha256


def test_sha256_matches_disk_gzip(store):
    receipts = _make_receipts(3)
    m = archive_window(receipts, window_key="w", policy=RetentionPolicy(),
                       store=store, now=_ts(0))
    raw = store.read_gzip_bytes(store.archive_path_for("w"))
    import hashlib
    assert m.sha256 == hashlib.sha256(raw).hexdigest()


# ===========================================================================
# REQ 3297-R8 — restore_from_archive: tamper detection + happy path
# ===========================================================================


def test_restore_round_trip_preserves_original_ids(store):
    receipts = _make_receipts(50)
    policy = RetentionPolicy()
    archive_window(receipts, window_key="w", policy=policy, store=store, now=_ts(0))
    archive_path = store.archive_path_for("w")
    result = restore_from_archive(archive_path, restorer_id="op-1", store=store)
    assert isinstance(result, RestoreResult)
    assert len(result.receipts) == 50
    ids_in = [r.receipt_id for r in receipts]
    ids_out = [p["receipt_id"] for p in result.receipts]
    assert ids_in == ids_out
    recorded_in = [r.recorded_at for r in receipts]
    recorded_out = [p["recorded_at"] for p in result.receipts]
    assert recorded_in == recorded_out


def test_restore_detects_tamper(store):
    receipts = _make_receipts(5)
    archive_window(receipts, window_key="w", policy=RetentionPolicy(),
                   store=store, now=_ts(0))
    archive_path = store.archive_path_for("w")
    # Mutate a single byte in the gzip blob.
    raw = archive_path.read_bytes()
    mutated = bytearray(raw)
    mutated[-1] = mutated[-1] ^ 0xFF
    archive_path.write_bytes(bytes(mutated))
    with pytest.raises(ArchiveTamperError, match="sha256 mismatch"):
        restore_from_archive(archive_path, restorer_id="op-1", store=store)
    # No restore receipt appended on failure.
    assert list(store.iter_restore_receipts()) == []


def test_restore_missing_archive_raises(store, tmp_path):
    with pytest.raises(ArchiveNotFoundError, match="archive not found"):
        restore_from_archive(tmp_path / "nope.jsonl.gz",
                             restorer_id="op-1", store=store)


def test_restore_missing_manifest_raises(store):
    receipts = _make_receipts(1)
    archive_window(receipts, window_key="w", policy=RetentionPolicy(),
                   store=store, now=_ts(0))
    store.manifest_path_for("w").unlink()
    with pytest.raises(ArchiveNotFoundError, match="manifest not found"):
        restore_from_archive(store.archive_path_for("w"),
                             restorer_id="op-1", store=store)


def test_restore_rejects_non_gzip_suffix(store, tmp_path):
    bad = tmp_path / "weird.tar"
    bad.write_bytes(b"")
    with pytest.raises(ArchiveNotFoundError, match="does not end with"):
        restore_from_archive(bad, restorer_id="op-1", store=store)


def test_restore_rejects_empty_restorer_id(store):
    receipts = _make_receipts(1)
    archive_window(receipts, window_key="w", policy=RetentionPolicy(),
                   store=store, now=_ts(0))
    with pytest.raises(ValueError, match="restorer_id"):
        restore_from_archive(store.archive_path_for("w"),
                             restorer_id="", store=store)


# ===========================================================================
# REQ 3297-R9 — RestoreReceipt emission
# ===========================================================================


def test_restore_appends_restore_receipt(store):
    receipts = _make_receipts(3)
    archive_window(receipts, window_key="w", policy=RetentionPolicy(),
                   store=store, now=_ts(0))
    result = restore_from_archive(
        store.archive_path_for("w"),
        restorer_id="op-7",
        store=store,
        now=_ts(1),
    )
    rows = list(store.iter_restore_receipts())
    assert len(rows) == 1
    assert rows[0]["restorer_id"] == "op-7"
    assert rows[0]["restored_count"] == 3
    assert rows[0]["recorded_at"] == _ts(1)
    assert rows[0]["restore_id"] == result.restore_receipt.restore_id
    assert rows[0]["schema_version"] == SCHEMA_VERSION
    assert isinstance(result.restore_receipt, RestoreReceipt)


def test_restore_default_now_is_iso_string(store):
    receipts = _make_receipts(1)
    archive_window(receipts, window_key="w", policy=RetentionPolicy(),
                   store=store, now=_ts(0))
    result = restore_from_archive(store.archive_path_for("w"),
                                  restorer_id="op", store=store)
    # If a default is generated, it must be a parseable ISO 8601 string.
    datetime.fromisoformat(result.restore_receipt.recorded_at)


# ===========================================================================
# REQ 3297-R10 — iter_expiring with default lead P7D
# ===========================================================================


def test_iter_expiring_default_lead_p7d(store):
    # Two archives: one expiring in 3 days, one in 30.
    entries = [
        ArchiveIndexEntry(
            window_key="soon",
            archive_path="a", created_at=_ts(0), expires_at=_ts(3),
            manifest_sha256="x", record_count=1,
        ),
        ArchiveIndexEntry(
            window_key="later",
            archive_path="b", created_at=_ts(0), expires_at=_ts(30),
            manifest_sha256="y", record_count=1,
        ),
    ]
    out = list(iter_expiring(entries, now=_ts(0)))
    assert [e.window_key for e in out] == ["soon"]


def test_iter_expiring_custom_lead():
    entries = [
        ArchiveIndexEntry(
            window_key="w",
            archive_path="a", created_at=_ts(0), expires_at=_ts(20),
            manifest_sha256="x", record_count=1,
        ),
    ]
    # 30-day lead should pick this up; P7D should not.
    assert [e.window_key for e in iter_expiring(entries, now=_ts(0), lead="P30D")] == ["w"]
    assert list(iter_expiring(entries, now=_ts(0), lead="P7D")) == []


def test_iter_expiring_accepts_dict_payloads():
    entries = [
        ArchiveIndexEntry(
            window_key="d",
            archive_path="a", created_at=_ts(0), expires_at=_ts(1),
            manifest_sha256="x", record_count=1,
        ).to_dict()
    ]
    out = list(iter_expiring(entries, now=_ts(0)))
    assert out[0].window_key == "d"


# ===========================================================================
# REQ 3297-R11 — No deletion API in module surface
# ===========================================================================


def test_module_exposes_no_delete_api():
    assert not hasattr(ra, "delete_archive")
    assert "delete_archive" not in ra.__all__
    # Belt + braces: scan exported symbols.
    public = [n for n in dir(ra) if not n.startswith("_")]
    assert all("delete" not in n for n in public), \
        f"unexpected delete-related symbols: {[n for n in public if 'delete' in n]}"


# ===========================================================================
# REQ 3297-R12 — Audit export determinism
# ===========================================================================


def test_export_index_deterministic_and_sorted(store):
    policy = RetentionPolicy()
    # Insert in non-chronological order.
    archive_window(_make_receipts(1), window_key="w-late",
                   policy=policy, store=store, now=_ts(10))
    archive_window(_make_receipts(1), window_key="w-mid",
                   policy=policy, store=store, now=_ts(5))
    archive_window(_make_receipts(1), window_key="w-early",
                   policy=policy, store=store, now=_ts(0))
    e1 = export_index(store=store, now=_ts(100))
    e2 = export_index(store=store, now=_ts(100))
    assert json.dumps(e1, sort_keys=True) == json.dumps(e2, sort_keys=True)
    keys = [e["window_key"] for e in e1["entries"]]
    assert keys == ["w-early", "w-mid", "w-late"]
    assert e1["schema_version"] == SCHEMA_VERSION


def test_export_index_since_filter(store):
    policy = RetentionPolicy()
    archive_window(_make_receipts(1), window_key="a",
                   policy=policy, store=store, now=_ts(0))
    archive_window(_make_receipts(1), window_key="b",
                   policy=policy, store=store, now=_ts(10))
    exported = export_index(since=_ts(5), store=store, now=_ts(100))
    assert [e["window_key"] for e in exported["entries"]] == ["b"]


def test_export_index_default_store(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    archive_window(_make_receipts(1), window_key="x", policy=RetentionPolicy())
    exported = export_index()
    assert len(exported["entries"]) == 1
    datetime.fromisoformat(exported["generated_at"])


# ===========================================================================
# REQ 3297-R13 — Exception hierarchy
# ===========================================================================


def test_exception_hierarchy():
    assert issubclass(RetentionRegressionError, ReceiptArchivalError)
    assert issubclass(UnsyncedReceiptError, ReceiptArchivalError)
    assert issubclass(ArchiveTamperError, ReceiptArchivalError)
    assert issubclass(ArchiveNotFoundError, ReceiptArchivalError)


# ===========================================================================
# Adapter / helper coverage (parse_iso_duration, receipt_to_payload, etc.)
# ===========================================================================


def test_parse_iso_duration_supports_components():
    assert parse_iso_duration("P7D") == timedelta(days=7)
    assert parse_iso_duration("P2W") == timedelta(weeks=2)
    assert parse_iso_duration("PT1H30M") == timedelta(hours=1, minutes=30)
    assert parse_iso_duration("PT45S") == timedelta(seconds=45)


def test_parse_iso_duration_rejects_bad_input():
    with pytest.raises(ValueError, match="non-empty"):
        parse_iso_duration("")
    with pytest.raises(ValueError, match="non-empty"):
        parse_iso_duration(None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="unsupported"):
        parse_iso_duration("1Y")
    with pytest.raises(ValueError, match="no components"):
        parse_iso_duration("P")


def test_receipt_to_payload_supports_for_export():
    class R:
        receipt_id = "rid"
        recorded_at = _ts(0)
        is_synced = True
        is_acknowledged = True
        kind = "action"

        def for_export(self) -> dict:
            return {"receipt_id": "rid", "recorded_at": _ts(0), "kind": "action",
                    "extra": 1}

    p = receipt_to_payload(R())
    assert p["extra"] == 1
    assert p["receipt_id"] == "rid"


def test_receipt_to_payload_supports_dict_input():
    p = receipt_to_payload(
        {"receipt_id": "x", "recorded_at": _ts(0), "kind": "action"}
    )
    assert p["receipt_id"] == "x"


def test_receipt_to_payload_rejects_opaque_object():
    class Opaque:
        pass

    with pytest.raises(TypeError, match="not serializable"):
        receipt_to_payload(Opaque())


def test_receipt_to_payload_coerces_from_generated_at():
    class R:
        receipt_id = "rid"
        generated_at = _ts(0)
        kind = "action"

        def to_dict(self) -> dict:
            return {"generated_at": _ts(0)}

    p = receipt_to_payload(R())
    assert p["recorded_at"] == _ts(0)
    assert p["receipt_id"] == "rid"
    assert p["kind"] == "action"


def test_archive_window_accepts_dict_receipts(store):
    """Exercises _attr dict-branch + receipt_to_payload dict branch."""
    receipts = [
        {
            "receipt_id": "d-1",
            "recorded_at": _ts(0),
            "kind": "action",
            "is_synced": True,
            "is_acknowledged": True,
            "jurisdiction": None,
        }
    ]
    m = archive_window(receipts, window_key="dictw", policy=RetentionPolicy(),
                       store=store, now=_ts(0))
    assert m.record_count == 1
    assert m.first_receipt_id == "d-1"


def test_archive_window_unsynced_dict_receipt_raises(store):
    """Hits _attr dict-branch on the validation path."""
    receipts = [
        {"receipt_id": "d-2", "recorded_at": _ts(0), "kind": "action",
         "is_synced": False, "is_acknowledged": True}
    ]
    with pytest.raises(UnsyncedReceiptError):
        archive_window(receipts, window_key="dw2",
                       policy=RetentionPolicy(), store=store)


def test_iter_expiring_accepts_naive_datetime_strings():
    """Hits _parse_iso_dt naive-datetime branch (no tzinfo)."""
    entries = [
        ArchiveIndexEntry(
            window_key="naive",
            archive_path="a",
            created_at="2026-01-01T00:00:00",
            expires_at="2026-01-02T00:00:00",
            manifest_sha256="x",
            record_count=1,
        )
    ]
    out = list(iter_expiring(entries, now="2026-01-05T00:00:00"))
    assert [e.window_key for e in out] == ["naive"]


def test_payload_to_receipt_returns_copy():
    src = {"a": 1}
    out = payload_to_receipt(src)
    assert out == src
    assert out is not src


# ===========================================================================
# Integration smoke: pipeline through 50-receipt cycle (cross-ticket §6 step 3-5)
# ===========================================================================


def test_50_receipt_pipeline_and_tamper(store):
    receipts = _make_receipts(50)
    policy = RetentionPolicy()
    m = archive_window(receipts, window_key="w", policy=policy, store=store, now=_ts(0))
    assert m.record_count == 50
    result = restore_from_archive(store.archive_path_for("w"),
                                  restorer_id="op-1", store=store)
    assert len(result.receipts) == 50
    # Tamper second restore.
    p = store.archive_path_for("w")
    raw = bytearray(p.read_bytes())
    raw[10] ^= 0xAA
    p.write_bytes(bytes(raw))
    with pytest.raises(ArchiveTamperError):
        restore_from_archive(p, restorer_id="op-1", store=store)
