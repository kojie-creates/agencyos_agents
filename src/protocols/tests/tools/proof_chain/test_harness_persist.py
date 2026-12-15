"""Tests for the optional ``persist_to`` hook on ``run_chain`` — WQ-PROOF-05.

PROOF-05 adds a keyword-only ``persist_to: Optional[Path] = None`` to
``tools.proof_chain.harness.run_chain``. The change is ADDITIVE and
DEFAULT-PRESERVING: with ``persist_to`` unset behavior is bit-for-bit today's
(ephemeral TemporaryDirectory). These tests cover ONLY the new/changed lines:

- REQ-PROOF-05-004: with ``persist_to`` set, the ``custody/`` + ``advisory/``
  receipt tree (§1.3) SURVIVES the call; ``refusal_chain.json`` still lands in
  ``out_dir``, not ``persist_to``.
- REQ-PROOF-05-005: persisted ``receipts_*.sqlite`` are UNLOCKED after return
  (re-openable via ``LocalReceiptStore`` and deletable).
- REQ-PROOF-05-003: the transcript is byte-identical with vs without
  ``persist_to`` for the same ``timestamp`` (the determinism guarantee) and no
  persist-derived path leaks into the transcript.
- REQ-PROOF-05-002: ``persist_to=None`` leaves no workspace dir behind.

The existing PROOF-01 test file is NOT touched.
"""

from __future__ import annotations

from pathlib import Path

from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore
from tools.proof_chain.harness import DEFAULT_TIMESTAMP, run_chain


# ---------------------------------------------------------------------------
# REQ-PROOF-05-004 — persisted tree survives; transcript stays in out_dir
# ---------------------------------------------------------------------------


def test_req004_persisted_tree_survives_after_return(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    persist_to = tmp_path / "persist"

    transcript = run_chain(out_dir, persist_to=persist_to)

    # The §1.3 receipt tree exists on disk after run_chain returns.
    assert (persist_to / "custody" / "receipts_custody.sqlite").exists()
    assert (persist_to / "custody" / "evlog_custody.sqlite").exists()
    assert (persist_to / "advisory" / "receipts_advisory.sqlite").exists()
    assert (persist_to / "advisory" / "evlog_advisory.sqlite").exists()
    # Counterfactual attestation fixtures persisted too.
    assert (persist_to / "custody" / "cf" / "attestations").is_dir()
    assert (persist_to / "advisory" / "cf_advisory" / "attestations").is_dir()

    # The transcript is written to out_dir, NOT persist_to (REQ-PROOF-05-004).
    assert transcript.path == out_dir / "refusal_chain.json"
    assert transcript.path.exists()
    assert not (persist_to / "refusal_chain.json").exists()


def test_req004_persist_to_accepts_string_path(tmp_path: Path) -> None:
    # run_chain wraps persist_to in Path(...); a str must work and survive.
    out_dir = tmp_path / "out"
    persist_to = tmp_path / "persist_str"

    run_chain(out_dir, persist_to=str(persist_to))

    assert (persist_to / "custody" / "receipts_custody.sqlite").exists()


def test_req004_persist_to_existing_dir_does_not_error(tmp_path: Path) -> None:
    # mkdir(exist_ok=True): a pre-existing persist_to dir is fine.
    out_dir = tmp_path / "out"
    persist_to = tmp_path / "persist"
    persist_to.mkdir()

    run_chain(out_dir, persist_to=persist_to)

    assert (persist_to / "advisory" / "receipts_advisory.sqlite").exists()


# ---------------------------------------------------------------------------
# REQ-PROOF-05-005 — persisted SQLite files are unlocked after return
# ---------------------------------------------------------------------------


def test_req005_persisted_receipts_reopenable_after_return(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    persist_to = tmp_path / "persist"

    run_chain(out_dir, persist_to=persist_to)

    # No lingering handle: the receipt store re-opens and verifies cleanly.
    for sub, fname in (
        ("custody", "receipts_custody.sqlite"),
        ("advisory", "receipts_advisory.sqlite"),
    ):
        with LocalReceiptStore(persist_to / sub / fname) as store:
            assert store.verify_chain() is not None


def test_req005_persisted_sqlite_deletable_after_return(tmp_path: Path) -> None:
    # On Windows a lingering handle blocks unlink; deletion proves it's unlocked.
    out_dir = tmp_path / "out"
    persist_to = tmp_path / "persist"

    run_chain(out_dir, persist_to=persist_to)

    receipt_file = persist_to / "custody" / "receipts_custody.sqlite"
    evlog_file = persist_to / "custody" / "evlog_custody.sqlite"
    receipt_file.unlink()
    evlog_file.unlink()
    assert not receipt_file.exists()
    assert not evlog_file.exists()


# ---------------------------------------------------------------------------
# REQ-PROOF-05-003 — transcript byte-identical with vs without persist_to
# ---------------------------------------------------------------------------


def test_req003_transcript_byte_identical_with_and_without_persist(
    tmp_path: Path,
) -> None:
    ephemeral = run_chain(
        tmp_path / "a", timestamp=DEFAULT_TIMESTAMP
    ).path.read_bytes()
    persisted = run_chain(
        tmp_path / "b",
        timestamp=DEFAULT_TIMESTAMP,
        persist_to=tmp_path / "persist",
    ).path.read_bytes()
    assert ephemeral == persisted


def test_req003_no_persist_path_in_transcript(tmp_path: Path) -> None:
    persist_to = tmp_path / "unique_persist_marker_dir"
    raw = run_chain(
        tmp_path / "out", persist_to=persist_to
    ).path.read_text(encoding="utf-8")
    # The persist path (and its leaf segment) must NOT appear in the transcript.
    assert "unique_persist_marker_dir" not in raw
    assert str(persist_to) not in raw


# ---------------------------------------------------------------------------
# REQ-PROOF-05-002 — persist_to=None remains ephemeral (no leftover dir)
# ---------------------------------------------------------------------------


def test_req002_default_leaves_no_workspace_dir(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    run_chain(out_dir, persist_to=None)
    # Only the transcript lands in out_dir; no receipt workspace persisted.
    assert (out_dir / "refusal_chain.json").exists()
    assert not (out_dir / "custody").exists()
    assert not (out_dir / "advisory").exists()
    # No proof_chain_* temp dir survives anywhere under tmp_path.
    leftovers = list(tmp_path.glob("**/proof_chain_*"))
    assert leftovers == []
