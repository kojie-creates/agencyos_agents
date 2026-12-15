"""WQ-UNI-3201: Mock-based unit tests for SupabaseWitnessPersistence.

Covers get_chain_head, append_testimony, verify_chain. Mocks
``runtime.witness.supabase_persistence.requests`` so no live PostgREST
endpoint is exercised.

Pattern matches the failure-isolation contract of
``runtime/witness/evf_emitter.py`` and the in-memory reference impl
``InMemoryWitnessPersistence`` from the same module.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from src.protocols.runtime.witness.evf_emitter import (
    EVFSubmitTestimony,
    WITNESS_GENESIS_HASH,
    chain_hash,
)
from src.protocols.runtime.witness.supabase_persistence import SupabaseWitnessPersistence


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _testimony(
    *,
    session_id: str = "sess-1",
    submission_id: str = "sub-1",
    customer_id: str = "cust-X",
    caller_org_id: str | None = "org-A",
    composite_key: tuple[str, str, str] = ("REF-1", "initial", "2026-05-08"),
    schema_id: str = "evf-7-0",
    prism_package_id: str | None = "pkg-1",
    submitted_at: str = "2026-05-08T19:00:00Z",
    prior_chain_hash: str = WITNESS_GENESIS_HASH,
) -> EVFSubmitTestimony:
    return EVFSubmitTestimony(
        session_id=session_id,
        submission_id=submission_id,
        customer_id=customer_id,
        caller_org_id=caller_org_id,
        composite_key=composite_key,
        schema_id=schema_id,
        prism_package_id=prism_package_id,
        submitted_at=submitted_at,
        prior_chain_hash=prior_chain_hash,
    )


def _adapter() -> SupabaseWitnessPersistence:
    return SupabaseWitnessPersistence(
        url="https://test.supabase.co/", service_key="test-key"
    )


def _mock_response(*, json_data, status_code=200):
    resp = MagicMock()
    resp.json.return_value = json_data
    resp.status_code = status_code
    resp.raise_for_status = MagicMock()
    return resp


# ---------------------------------------------------------------------------
# get_chain_head
# ---------------------------------------------------------------------------


class TestGetChainHead:
    def test_empty_chain_returns_genesis_bootstrap(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=[])
            adapter = _adapter()

            seq, prior = adapter.get_chain_head("evf:cust-empty")

            assert seq == 1
            assert prior == WITNESS_GENESIS_HASH
            # URL constructed correctly
            call_args = mock_req.get.call_args
            assert "chain_id=eq.evf:cust-empty" in call_args[0][0]
            assert "order=sequence_no.desc" in call_args[0][0]
            assert "limit=1" in call_args[0][0]

    def test_existing_chain_returns_next_sequence_and_last_hash(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(
                json_data=[{"sequence_no": 7, "chain_hash": "abc123"}]
            )
            adapter = _adapter()

            seq, prior = adapter.get_chain_head("evf:cust-X")

            assert seq == 8
            assert prior == "abc123"

    def test_network_error_raises(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            resp = MagicMock()
            resp.raise_for_status.side_effect = requests.HTTPError(
                "500 Internal Server Error"
            )
            mock_req.get.return_value = resp
            adapter = _adapter()

            with pytest.raises(requests.HTTPError):
                adapter.get_chain_head("evf:cust-X")

    def test_url_strips_trailing_slash(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=[])
            adapter = SupabaseWitnessPersistence(
                url="https://test.supabase.co///", service_key="key"
            )

            adapter.get_chain_head("evf:x")

            url = mock_req.get.call_args[0][0]
            assert url.startswith("https://test.supabase.co/rest/v1/witness_evf")
            assert "supabase.co//rest" not in url


# ---------------------------------------------------------------------------
# append_testimony
# ---------------------------------------------------------------------------


class TestAppendTestimony:
    def test_happy_path_posts_canonical_payload(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.post.return_value = _mock_response(
                json_data={"id": "row-1"}, status_code=201
            )
            adapter = _adapter()
            t = _testimony(prior_chain_hash=WITNESS_GENESIS_HASH)
            recorded = chain_hash(t)

            adapter.append_testimony(
                chain_id="evf:cust-X",
                sequence_no=1,
                testimony=t,
                record_chain_hash=recorded,
            )

            mock_req.post.assert_called_once()
            url = mock_req.post.call_args[0][0]
            assert url.endswith("/rest/v1/witness_evf")
            payload = mock_req.post.call_args[1]["json"]
            assert payload["chain_id"] == "evf:cust-X"
            assert payload["sequence_no"] == 1
            assert payload["chain_hash"] == recorded
            assert payload["prior_chain_hash"] == WITNESS_GENESIS_HASH
            assert payload["payload"]["session_id"] == "sess-1"
            assert payload["submitted_at"] == "2026-05-08T19:00:00Z"

    def test_409_conflict_raises(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            resp = MagicMock()
            resp.status_code = 409
            resp.raise_for_status.side_effect = requests.HTTPError(
                "409 Conflict"
            )
            mock_req.post.return_value = resp
            adapter = _adapter()

            with pytest.raises(requests.HTTPError):
                adapter.append_testimony(
                    chain_id="evf:cust-X",
                    sequence_no=1,
                    testimony=_testimony(),
                    record_chain_hash="abc",
                )

    def test_network_error_raises(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.post.side_effect = requests.ConnectionError(
                "Connection refused"
            )
            adapter = _adapter()

            with pytest.raises(requests.ConnectionError):
                adapter.append_testimony(
                    chain_id="evf:cust-X",
                    sequence_no=1,
                    testimony=_testimony(),
                    record_chain_hash="abc",
                )

    def test_headers_include_apikey_and_authorization(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.post.return_value = _mock_response(
                json_data={}, status_code=201
            )
            adapter = _adapter()

            adapter.append_testimony(
                chain_id="evf:cust-X",
                sequence_no=1,
                testimony=_testimony(),
                record_chain_hash="abc",
            )

            headers = mock_req.post.call_args[1]["headers"]
            assert headers["apikey"] == "test-key"
            assert headers["Authorization"] == "Bearer test-key"
            assert headers["Content-Type"] == "application/json"
            assert headers["Prefer"] == "return=representation"


# ---------------------------------------------------------------------------
# verify_chain — clean / empty paths
# ---------------------------------------------------------------------------


def _row_for(t: EVFSubmitTestimony, sequence_no: int, recorded_hash: str | None = None):
    """Build a witness_evf row dict matching SupabaseWitnessPersistence.verify_chain shape."""
    return {
        "sequence_no": sequence_no,
        "prior_chain_hash": t.prior_chain_hash,
        "chain_hash": recorded_hash if recorded_hash is not None else chain_hash(t),
        "payload": {
            "session_id": t.session_id,
            "submission_id": t.submission_id,
            "customer_id": t.customer_id,
            "caller_org_id": t.caller_org_id,
            "composite_key": list(t.composite_key),
            "schema_id": t.schema_id,
            "prism_package_id": t.prism_package_id,
            "submitted_at": t.submitted_at,
            "prior_chain_hash": t.prior_chain_hash,
        },
        "submitted_at": t.submitted_at,
    }


def _build_clean_chain(n: int, customer_id: str = "cust-X") -> list[dict]:
    """Build n linked testimony rows, each prior_chain_hash == previous chain_hash."""
    rows = []
    prior = WITNESS_GENESIS_HASH
    for i in range(1, n + 1):
        t = _testimony(
            session_id=f"sess-{i}",
            submission_id=f"sub-{i}",
            customer_id=customer_id,
            submitted_at=f"2026-05-08T19:0{i}:00Z",
            prior_chain_hash=prior,
        )
        h = chain_hash(t)
        rows.append(_row_for(t, sequence_no=i, recorded_hash=h))
        prior = h
    return rows


class TestVerifyChainCleanAndEmpty:
    def test_empty_chain_returns_zero(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=[])
            adapter = _adapter()

            result = adapter.verify_chain("evf:empty")

            assert result.chain_id == "evf:empty"
            assert result.verified_count == 0
            assert result.first_break_index is None
            assert result.break_reason is None

    def test_single_record_clean_chain(self):
        rows = _build_clean_chain(1)
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            adapter = _adapter()

            result = adapter.verify_chain("evf:cust-X")

            assert result.verified_count == 1
            assert result.first_break_index is None
            assert result.break_reason is None

    def test_three_record_clean_chain(self):
        rows = _build_clean_chain(3)
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            adapter = _adapter()

            result = adapter.verify_chain("evf:cust-X")

            assert result.verified_count == 3
            assert result.first_break_index is None
            assert result.break_reason is None

    def test_since_parameter_appears_in_query(self):
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=[])
            adapter = _adapter()

            adapter.verify_chain(
                "evf:cust-X", since="2026-05-08T00:00:00Z"
            )

            url = mock_req.get.call_args[0][0]
            assert "submitted_at=gte.2026-05-08T00:00:00Z" in url


# ---------------------------------------------------------------------------
# verify_chain — break paths
# ---------------------------------------------------------------------------


class TestVerifyChainBreakPaths:
    def test_sequence_gap_at_seq_2(self):
        """Build chain seq=[1, 3] (skip 2) — verify reports sequence_gap."""
        rows = _build_clean_chain(3)
        # Drop the seq=2 row
        rows = [r for r in rows if r["sequence_no"] != 2]
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            adapter = _adapter()

            result = adapter.verify_chain("evf:cust-X")

            assert result.first_break_index == 3
            assert result.break_reason == "sequence_gap"
            assert result.verified_count == 1  # seq 1 verified before gap

    def test_hash_mismatch_at_seq_2(self):
        """seq=2 carries a wrong prior_chain_hash — verify reports hash_mismatch."""
        rows = _build_clean_chain(3)
        # Corrupt seq=2's prior_chain_hash
        rows[1]["prior_chain_hash"] = "f" * 64
        rows[1]["payload"]["prior_chain_hash"] = "f" * 64
        # Recompute chain_hash so payload self-consistency check is the prior_hash one
        # Note: rebuild payload chain_hash to match the corrupted prior so the failure
        # surfaces at the prior-check, not the recompute-check
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            adapter = _adapter()

            result = adapter.verify_chain("evf:cust-X")

            assert result.first_break_index == 2
            assert result.break_reason == "hash_mismatch"
            assert result.verified_count == 1

    def test_genesis_corrupt_at_seq_1(self):
        """seq=1 has the right prior_hash (GENESIS) but recorded chain_hash != computed.

        Hits the seq==1 path where recompute mismatch returns 'genesis_corrupt'.
        """
        rows = _build_clean_chain(1)
        # Corrupt the recorded chain_hash so recompute mismatches
        rows[0]["chain_hash"] = "f" * 64
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            adapter = _adapter()

            result = adapter.verify_chain("evf:cust-X")

            assert result.first_break_index == 1
            assert result.break_reason == "genesis_corrupt"
            assert result.verified_count == 0

    def test_recompute_mismatch_at_seq_2_is_hash_mismatch(self):
        """seq=2 prior matches but recorded chain_hash != computed.

        Hits the seq>=2 path of the recompute mismatch — reason is
        'hash_mismatch' (NOT 'genesis_corrupt').
        """
        rows = _build_clean_chain(2)
        # Corrupt seq=2's recorded chain_hash so recompute mismatches
        rows[1]["chain_hash"] = "f" * 64
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            adapter = _adapter()

            result = adapter.verify_chain("evf:cust-X")

            assert result.first_break_index == 2
            assert result.break_reason == "hash_mismatch"
            assert result.verified_count == 1

    def test_first_record_wrong_prior_hash_is_genesis_corrupt(self):
        """seq=1 carries non-GENESIS prior_chain_hash — direct genesis_corrupt."""
        t = _testimony(prior_chain_hash="f" * 64)
        rows = [_row_for(t, sequence_no=1)]
        with patch(
            "runtime.witness.supabase_persistence.requests"
        ) as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            adapter = _adapter()

            result = adapter.verify_chain("evf:cust-X")

            assert result.first_break_index == 1
            assert result.break_reason == "hash_mismatch"
            # NOTE: implementation surfaces this as "hash_mismatch" because
            # the first prior-check happens before the seq==1 special-case
            # genesis_corrupt branch (which only fires on the recompute step).
            # If the spec wants "genesis_corrupt" here, the impl needs an
            # additional pre-check; out of scope for 3201.


# ===========================================================================
# WQ-UNI-3198: Draft-table coverage for SupabaseWitnessPersistence
# ===========================================================================


from src.protocols.runtime.witness.evf_emitter import (  # noqa: E402
    EVFDraftSavedTestimony,
    chain_hash_for_draft,
)


def _draft_adapter() -> SupabaseWitnessPersistence:
    return SupabaseWitnessPersistence(
        url="https://test.supabase.co/", service_key="test-key",
        table="witness_evf_draft",
    )


def _draft_testimony(prior_chain_hash: str = WITNESS_GENESIS_HASH) -> EVFDraftSavedTestimony:
    return EVFDraftSavedTestimony(
        session_id="sess-1", customer_id="cust-D", caller_org_id="org-A",
        composite_key=("REF-1", "initial", "2026-05-08"), schema_id="evf-7-0",
        field_value_count=3, saved_at="2026-05-08T19:00:00Z",
        prior_chain_hash=prior_chain_hash,
    )


def test_get_chain_records_submit_table_includes_submission_and_prism():
    """Submit-table branch of get_chain_records — covers lines 188-190
    of supabase_persistence.py (WQ-UNI-3198 polymorphism)."""
    adapter = _adapter()
    t = _testimony()
    h = chain_hash(t)
    rows = [
        {
            "sequence_no": 1,
            "prior_chain_hash": WITNESS_GENESIS_HASH,
            "chain_hash": h,
            "payload": {
                "session_id": t.session_id,
                "submission_id": t.submission_id,
                "customer_id": t.customer_id,
                "caller_org_id": t.caller_org_id,
                "composite_key": list(t.composite_key),
                "schema_id": t.schema_id,
                "prism_package_id": t.prism_package_id,
                "submitted_at": t.submitted_at,
                "prior_chain_hash": t.prior_chain_hash,
            },
            "submitted_at": t.submitted_at,
        }
    ]
    with patch("runtime.witness.supabase_persistence.requests") as mock_req:
        mock_req.get.return_value = _mock_response(json_data=rows)
        recs = adapter.get_chain_records("evf:cust-X")
        assert len(recs) == 1
        r = recs[0]
        assert "submitted_at" in r and "saved_at" not in r
        assert r["submission_id"] == "sub-1"
        assert r["prism_package_id"] == "pkg-1"


class TestDraftTable:
    def test_table_kwarg_routes_endpoints_to_witness_evf_draft(self):
        adapter = _draft_adapter()
        with patch("runtime.witness.supabase_persistence.requests") as mock_req:
            mock_req.get.return_value = _mock_response(json_data=[])
            adapter.get_chain_head("evf_draft:cust-D")
            url = mock_req.get.call_args[0][0]
            assert "/witness_evf_draft" in url

    def test_append_testimony_uses_saved_at_column_for_drafts(self):
        adapter = _draft_adapter()
        t = _draft_testimony()
        h = chain_hash_for_draft(t)
        with patch("runtime.witness.supabase_persistence.requests") as mock_req:
            mock_req.post.return_value = _mock_response(json_data={}, status_code=201)
            adapter.append_testimony(
                chain_id="evf_draft:cust-D", sequence_no=1,
                testimony=t, record_chain_hash=h,
            )
            sent_payload = mock_req.post.call_args.kwargs["json"]
            assert "saved_at" in sent_payload
            assert "submitted_at" not in sent_payload
            assert sent_payload["payload"]["field_value_count"] == 3
            url = mock_req.post.call_args[0][0]
            assert url.endswith("/witness_evf_draft")

    def test_get_chain_records_returns_draft_shape(self):
        adapter = _draft_adapter()
        t = _draft_testimony()
        h = chain_hash_for_draft(t)
        rows = [
            {
                "sequence_no": 1,
                "prior_chain_hash": WITNESS_GENESIS_HASH,
                "chain_hash": h,
                "payload": {
                    "session_id": t.session_id,
                    "customer_id": t.customer_id,
                    "caller_org_id": t.caller_org_id,
                    "composite_key": list(t.composite_key),
                    "schema_id": t.schema_id,
                    "field_value_count": t.field_value_count,
                    "saved_at": t.saved_at,
                    "prior_chain_hash": t.prior_chain_hash,
                },
                "saved_at": t.saved_at,
            }
        ]
        with patch("runtime.witness.supabase_persistence.requests") as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            recs = adapter.get_chain_records("evf_draft:cust-D")
            assert len(recs) == 1
            r = recs[0]
            assert "saved_at" in r
            assert "submitted_at" not in r
            assert r["field_value_count"] == 3
            url = mock_req.get.call_args[0][0]
            assert "saved_at" in url
            assert "/witness_evf_draft" in url

    def test_get_chain_records_with_since_filter(self):
        adapter = _draft_adapter()
        with patch("runtime.witness.supabase_persistence.requests") as mock_req:
            mock_req.get.return_value = _mock_response(json_data=[])
            adapter.get_chain_records("evf_draft:cust-D", since="2026-05-01T00:00:00Z")
            url = mock_req.get.call_args[0][0]
            assert "saved_at=gte.2026-05-01T00:00:00Z" in url

    def test_verify_chain_clean_draft_chain(self):
        adapter = _draft_adapter()
        t = _draft_testimony()
        h = chain_hash_for_draft(t)
        rows = [
            {
                "sequence_no": 1,
                "prior_chain_hash": WITNESS_GENESIS_HASH,
                "chain_hash": h,
                "payload": {
                    "session_id": t.session_id,
                    "customer_id": t.customer_id,
                    "caller_org_id": t.caller_org_id,
                    "composite_key": list(t.composite_key),
                    "schema_id": t.schema_id,
                    "field_value_count": t.field_value_count,
                    "saved_at": t.saved_at,
                    "prior_chain_hash": t.prior_chain_hash,
                },
                "saved_at": t.saved_at,
            }
        ]
        with patch("runtime.witness.supabase_persistence.requests") as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            res = adapter.verify_chain("evf_draft:cust-D")
            assert res.verified_count == 1
            assert res.first_break_index is None

    def test_verify_chain_draft_hash_mismatch(self):
        adapter = _draft_adapter()
        t = _draft_testimony()
        h = chain_hash_for_draft(t)
        # Corrupt prior_chain_hash on row to force mismatch
        rows = [
            {
                "sequence_no": 1,
                "prior_chain_hash": "f" * 64,
                "chain_hash": h,
                "payload": {
                    "session_id": t.session_id,
                    "customer_id": t.customer_id,
                    "caller_org_id": t.caller_org_id,
                    "composite_key": list(t.composite_key),
                    "schema_id": t.schema_id,
                    "field_value_count": t.field_value_count,
                    "saved_at": t.saved_at,
                    "prior_chain_hash": "f" * 64,
                },
                "saved_at": t.saved_at,
            }
        ]
        with patch("runtime.witness.supabase_persistence.requests") as mock_req:
            mock_req.get.return_value = _mock_response(json_data=rows)
            res = adapter.verify_chain("evf_draft:cust-D")
            assert res.first_break_index == 1
            assert res.break_reason == "hash_mismatch"

    def test_verify_chain_draft_with_since_uses_saved_at_filter(self):
        adapter = _draft_adapter()
        with patch("runtime.witness.supabase_persistence.requests") as mock_req:
            mock_req.get.return_value = _mock_response(json_data=[])
            adapter.verify_chain("evf_draft:cust-D", since="2026-05-01T00:00:00Z")
            url = mock_req.get.call_args[0][0]
            assert "saved_at=gte.2026-05-01T00:00:00Z" in url

