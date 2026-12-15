"""WQ-UNI-3198: Tests for the EVF draft_saved Witness primitive.

Covers the 8 §8 scenarios from the architect design:
  1. Single draft save → 1-record draft chain
  2. 3 sequential drafts same customer → continuous chain
  3. 2 drafts, 2 different customers → independent chains
  4. Draft persistence failure → emit returns None + structured log
  5. None persistence → no-op, returns None
  6. Draft + submit chains coexist for same customer
  7. verify_chain over clean draft chain
  8. Trigger blocks UPDATE on witness_evf_draft (DB-level — covered
     by direct trigger SQL test in 006-style integration; smoke
     captured live)

Scenario 8 is exercised at smoke time against the live Supabase
witness_evf_draft table; in-process tests cover scenarios 1-7.
"""

from __future__ import annotations

import logging

from src.protocols.runtime.witness.evf_emitter import (
    EVFDraftSavedTestimony,
    EVFSubmitTestimony,
    EVF_DRAFT_CHAIN_PREFIX,
    InMemoryWitnessPersistence,
    WITNESS_GENESIS_HASH,
    chain_hash,
    chain_hash_for_draft,
    emit_evf_draft_testimony,
    emit_evf_submit_testimony,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _draft_kwargs(customer_id: str = "cust-A", session_id: str = "sess-1"):
    return dict(
        session_id=session_id,
        customer_id=customer_id,
        caller_org_id="org-A",
        composite_key=("REF", "initial", "2026-05-08"),
        schema_id="evf-7-0",
        field_value_count=5,
    )


# ---------------------------------------------------------------------------
# Scenario 1: single draft → 1-record draft chain
# ---------------------------------------------------------------------------


def test_scenario_1_single_draft_creates_one_record_chain():
    p = InMemoryWitnessPersistence()
    h = emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-1"))
    assert h is not None
    chain_id = f"{EVF_DRAFT_CHAIN_PREFIX}cust-1"
    records = p.get_chain_records(chain_id)
    assert len(records) == 1
    rec = records[0]
    assert rec["sequence_no"] == 1
    assert rec["prior_chain_hash"] == WITNESS_GENESIS_HASH
    assert rec["chain_hash"] == h
    assert rec["field_value_count"] == 5


# ---------------------------------------------------------------------------
# Scenario 2: 3 sequential drafts, same customer
# ---------------------------------------------------------------------------


def test_scenario_2_three_sequential_drafts_form_continuous_chain():
    p = InMemoryWitnessPersistence()
    hashes: list[str] = []
    for i in range(3):
        h = emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-2", f"sess-{i}"))
        hashes.append(h)
    chain_id = f"{EVF_DRAFT_CHAIN_PREFIX}cust-2"
    recs = p.get_chain_records(chain_id)
    assert [r["sequence_no"] for r in recs] == [1, 2, 3]
    assert recs[0]["prior_chain_hash"] == WITNESS_GENESIS_HASH
    assert recs[1]["prior_chain_hash"] == hashes[0]
    assert recs[2]["prior_chain_hash"] == hashes[1]
    result = p.verify_chain(chain_id)
    assert result.verified_count == 3
    assert result.first_break_index is None


# ---------------------------------------------------------------------------
# Scenario 3: 2 drafts, 2 customers → independent chains
# ---------------------------------------------------------------------------


def test_scenario_3_drafts_for_different_customers_create_independent_chains():
    p = InMemoryWitnessPersistence()
    emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-X"))
    emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-Y"))
    rx = p.get_chain_records(f"{EVF_DRAFT_CHAIN_PREFIX}cust-X")
    ry = p.get_chain_records(f"{EVF_DRAFT_CHAIN_PREFIX}cust-Y")
    assert len(rx) == 1 and rx[0]["sequence_no"] == 1
    assert len(ry) == 1 and ry[0]["sequence_no"] == 1
    assert rx[0]["customer_id"] == "cust-X"
    assert ry[0]["customer_id"] == "cust-Y"


# ---------------------------------------------------------------------------
# Scenario 4: persistence failure → emit returns None + structured log
# ---------------------------------------------------------------------------


class _ExplodingPersistence:
    def get_chain_head(self, chain_id):
        raise RuntimeError("backend exploded")

    def append_testimony(self, **kwargs):  # pragma: no cover - never reached
        raise AssertionError("should not be called")


def test_scenario_4_persistence_failure_returns_none_and_logs(caplog):
    with caplog.at_level(logging.ERROR, logger="runtime.witness.evf_emitter"):
        h = emit_evf_draft_testimony(persistence=_ExplodingPersistence(), **_draft_kwargs())
    assert h is None
    matched = [r for r in caplog.records if "draft.emit_failed" in r.getMessage()]
    assert matched, "no emit_failed log emitted"
    rec = matched[0]
    assert getattr(rec, "exception_class") == "RuntimeError"


# ---------------------------------------------------------------------------
# Scenario 5: None persistence → no-op
# ---------------------------------------------------------------------------


def test_scenario_5_none_persistence_returns_none_silently(caplog):
    with caplog.at_level(logging.DEBUG, logger="runtime.witness.evf_emitter"):
        h = emit_evf_draft_testimony(persistence=None, **_draft_kwargs())
    assert h is None
    assert not [r for r in caplog.records if "emit" in r.getMessage()]


# ---------------------------------------------------------------------------
# Scenario 6: draft + submit chains coexist for same customer
# ---------------------------------------------------------------------------


def test_scenario_6_draft_and_submit_chains_coexist_independently():
    p = InMemoryWitnessPersistence()
    emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-Z"))
    emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-Z", "sess-2"))
    emit_evf_submit_testimony(
        persistence=p,
        session_id="sub-sess",
        submission_id="sub-1",
        customer_id="cust-Z",
        caller_org_id="org-A",
        composite_key=("R", "i", "2026-05-08"),
        schema_id="evf-7-0",
        prism_package_id=None,
    )
    draft_recs = p.get_chain_records(f"{EVF_DRAFT_CHAIN_PREFIX}cust-Z")
    submit_recs = p.get_chain_records("evf:cust-Z")
    assert len(draft_recs) == 2
    assert len(submit_recs) == 1
    # Independent — no cross-contamination
    assert all("submission_id" not in r for r in draft_recs)
    assert all("field_value_count" not in r for r in submit_recs)


# ---------------------------------------------------------------------------
# Scenario 7: verify_chain over clean draft chain
# ---------------------------------------------------------------------------


def test_scenario_7_verify_chain_over_clean_draft_chain():
    p = InMemoryWitnessPersistence()
    for i in range(4):
        emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-V", f"sess-{i}"))
    res = p.verify_chain(f"{EVF_DRAFT_CHAIN_PREFIX}cust-V")
    assert res.verified_count == 4
    assert res.first_break_index is None
    assert res.break_reason is None


# ---------------------------------------------------------------------------
# Hash determinism + canonicalisation
# ---------------------------------------------------------------------------


def test_chain_hash_for_draft_is_deterministic():
    t = EVFDraftSavedTestimony(
        session_id="s", customer_id="c", caller_org_id="o",
        composite_key=("R", "i", "d"), schema_id="evf-7-0",
        field_value_count=3, saved_at="2026-05-08T00:00:00Z",
        prior_chain_hash=WITNESS_GENESIS_HASH,
    )
    assert chain_hash_for_draft(t) == chain_hash_for_draft(t)
    assert len(chain_hash_for_draft(t)) == 64


def test_draft_and_submit_hashes_differ_for_same_customer():
    """Different testimony classes MUST produce different hashes even
    when the overlapping fields agree — defense against accidental
    cross-chain hash collision."""
    saved_at = "2026-05-08T00:00:00Z"
    draft = EVFDraftSavedTestimony(
        session_id="s", customer_id="c", caller_org_id="o",
        composite_key=("R", "i", "d"), schema_id="evf-7-0",
        field_value_count=1, saved_at=saved_at,
        prior_chain_hash=WITNESS_GENESIS_HASH,
    )
    submit = EVFSubmitTestimony(
        session_id="s", submission_id="sub", customer_id="c", caller_org_id="o",
        composite_key=("R", "i", "d"), schema_id="evf-7-0",
        prism_package_id=None, submitted_at=saved_at,
        prior_chain_hash=WITNESS_GENESIS_HASH,
    )
    assert chain_hash_for_draft(draft) != chain_hash(submit)


# ---------------------------------------------------------------------------
# Polymorphic verify_chain — submit + draft testimonies in one persistence
# ---------------------------------------------------------------------------


def test_verify_chain_dispatches_correct_hash_for_draft_records():
    """InMemoryWitnessPersistence.verify_chain must use chain_hash_for_draft
    when records on the chain are draft testimonies."""
    p = InMemoryWitnessPersistence()
    for i in range(2):
        emit_evf_draft_testimony(persistence=p, **_draft_kwargs("cust-PP", f"s-{i}"))
    res = p.verify_chain(f"{EVF_DRAFT_CHAIN_PREFIX}cust-PP")
    # If verify dispatched the wrong hash function, recomputed != recorded
    # and we'd see first_break_index=1, break_reason='genesis_corrupt'.
    assert res.first_break_index is None, f"verify failed: {res}"


# ---------------------------------------------------------------------------
# Saved-at since filter
# ---------------------------------------------------------------------------


def test_get_chain_records_since_filter_uses_saved_at_for_drafts():
    p = InMemoryWitnessPersistence()
    chain_id = f"{EVF_DRAFT_CHAIN_PREFIX}cust-S"
    for i in range(3):
        prior = (
            p.get_chain_head(chain_id)[1]
            if p.get_chain_records(chain_id)
            else WITNESS_GENESIS_HASH
        )
        seq = p.get_chain_head(chain_id)[0]
        t = EVFDraftSavedTestimony(
            session_id=f"s-{i}", customer_id="cust-S", caller_org_id="o",
            composite_key=("R", "i", "d"), schema_id="evf-7-0",
            field_value_count=i + 1, saved_at=f"2026-05-0{i+1}T00:00:00Z",
            prior_chain_hash=prior,
        )
        p.append_testimony(
            chain_id=chain_id, sequence_no=seq, testimony=t,
            record_chain_hash=chain_hash_for_draft(t),
        )
    trimmed = p.get_chain_records(chain_id, since="2026-05-02T00:00:00Z")
    assert len(trimmed) == 2  # records 2 + 3 only
    assert all(r["saved_at"] >= "2026-05-02T00:00:00Z" for r in trimmed)
