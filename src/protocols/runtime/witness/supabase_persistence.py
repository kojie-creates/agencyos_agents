"""WQ-UNI-3195: Supabase-backed Witness persistence adapter.

Implements ``WitnessPersistenceProtocol`` against the ``witness_evf``
table created by ``tools/ticketing/migrations/006_witness_evf.sql``.

Direct PostgREST calls — no supabase-py dependency, mirrors the
pattern in ``runtime/evf/intake/supabase_persistence.py``.
"""

from __future__ import annotations

import logging
from typing import Any

import requests

from src.protocols.runtime.witness.evf_emitter import (
    EVF_DRAFT_CHAIN_PREFIX,
    EVFDraftSavedTestimony,
    EVFSubmitTestimony,
    WITNESS_GENESIS_HASH,
    WitnessPersistenceProtocol,
    ChainVerificationResult,
    _draft_testimony_to_dict,
    _testimony_to_dict,
    chain_hash,
    chain_hash_for_draft,
)


logger = logging.getLogger(__name__)


class SupabaseWitnessPersistence(WitnessPersistenceProtocol):
    """
    Persist Witness testimony records to the live ``witness_evf`` table.

    Append-only: the table-level trigger
    ``witness_evf_block_mutation`` rejects UPDATE / DELETE.
    """

    def __init__(
        self,
        url: str,
        service_key: str,
        *,
        table: str = "witness_evf",
    ) -> None:
        """``table`` selects which witness table backs this adapter.

        WQ-UNI-3198: a single class serves both submit + draft chains.
        Pass ``table="witness_evf"`` (default) for submit, or
        ``table="witness_evf_draft"`` for drafts. ``get_default_app``
        constructs one adapter per table.
        """
        self._url = url.rstrip("/")
        self._key = service_key
        self._table = table

    # -- HTTP helpers -----------------------------------------------------

    def _headers(self, *, prefer: str = "return=representation") -> dict[str, str]:
        return {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "Prefer": prefer,
        }

    def _read_headers(self) -> dict[str, str]:
        return {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
        }

    # -- protocol methods -------------------------------------------------

    def get_chain_head(self, chain_id: str) -> tuple[int, str]:
        """
        Return ``(next_sequence_no, prior_chain_hash)`` for ``chain_id``.

        Empty chain returns ``(1, WITNESS_GENESIS_HASH)``.
        """
        endpoint = (
            f"{self._url}/rest/v1/{self._table}"
            f"?chain_id=eq.{chain_id}"
            f"&select=sequence_no,chain_hash"
            f"&order=sequence_no.desc&limit=1"
        )
        resp = requests.get(endpoint, headers=self._read_headers(), timeout=10)
        resp.raise_for_status()
        rows = resp.json()
        if not rows:
            return (1, WITNESS_GENESIS_HASH)
        head = rows[0]
        return (int(head["sequence_no"]) + 1, head["chain_hash"])

    def _is_draft_table(self) -> bool:
        return self._table == "witness_evf_draft"

    def _ts_column(self) -> str:
        return "saved_at" if self._is_draft_table() else "submitted_at"

    def append_testimony(
        self,
        *,
        chain_id: str,
        sequence_no: int,
        testimony: Any,
        record_chain_hash: str,
    ) -> None:
        """
        Insert a single testimony row. Raises ``requests.HTTPError`` on
        any non-2xx response (caller's failure-isolation wrapper logs).

        WQ-UNI-3198: handles both ``EVFSubmitTestimony`` (witness_evf
        table) and ``EVFDraftSavedTestimony`` (witness_evf_draft table)
        based on the testimony class.
        """
        is_draft = isinstance(testimony, EVFDraftSavedTestimony)
        ts_col = "saved_at" if is_draft else "submitted_at"
        ts_val = testimony.saved_at if is_draft else testimony.submitted_at
        payload_dict = (
            _draft_testimony_to_dict(testimony)
            if is_draft
            else _testimony_to_dict(testimony)
        )
        payload = {
            "chain_id": chain_id,
            "sequence_no": sequence_no,
            "prior_chain_hash": testimony.prior_chain_hash,
            "chain_hash": record_chain_hash,
            "payload": payload_dict,
            ts_col: ts_val,
        }
        endpoint = f"{self._url}/rest/v1/{self._table}"
        resp = requests.post(
            endpoint,
            headers=self._headers(),
            json=payload,
            timeout=10,
        )
        resp.raise_for_status()

    def get_chain_records(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return raw record payloads for ``chain_id`` (WQ-UNI-3197).

        Used by the Arbiter caller surface (CLI + REST) to render record
        tables without re-deriving them from ``verify_chain``. Sorted by
        ``sequence_no`` ascending — backfilled rows surface via their
        ``sequence_no``, not ``created_at`` (per design §7).
        """
        ts_col = self._ts_column()
        params = [
            f"chain_id=eq.{chain_id}",
            f"select=sequence_no,prior_chain_hash,chain_hash,payload,{ts_col}",
            "order=sequence_no.asc",
        ]
        if since is not None:
            params.append(f"{ts_col}=gte.{since}")
        endpoint = f"{self._url}/rest/v1/{self._table}?" + "&".join(params)
        resp = requests.get(endpoint, headers=self._read_headers(), timeout=20)
        resp.raise_for_status()
        rows = resp.json()
        out: list[dict[str, Any]] = []
        is_draft = self._is_draft_table()
        for row in rows:
            payload = row["payload"]
            base = {
                "sequence_no": int(row["sequence_no"]),
                "chain_hash": row["chain_hash"],
                "prior_chain_hash": row["prior_chain_hash"],
                "composite_key": list(payload["composite_key"]),
                "customer_id": payload["customer_id"],
                "caller_org_id": payload["caller_org_id"],
                "session_id": payload["session_id"],
                "schema_id": payload["schema_id"],
            }
            if is_draft:
                base["saved_at"] = row[ts_col]
                base["field_value_count"] = payload["field_value_count"]
            else:
                base["submitted_at"] = row[ts_col]
                base["submission_id"] = payload["submission_id"]
                base["prism_package_id"] = payload["prism_package_id"]
            out.append(base)
        return out

    def verify_chain(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> ChainVerificationResult:
        """
        Replay the chain and verify each ``prior_chain_hash`` matches
        the recomputed hash of the preceding payload.

        Implementation note: pulls the full chain ordered by
        ``sequence_no`` ascending. For very large chains a streaming
        replay is a follow-up optimisation.
        """
        ts_col = self._ts_column()
        is_draft = self._is_draft_table()
        params = [
            f"chain_id=eq.{chain_id}",
            f"select=sequence_no,prior_chain_hash,chain_hash,payload,{ts_col}",
            "order=sequence_no.asc",
        ]
        if since is not None:
            params.append(f"{ts_col}=gte.{since}")
        endpoint = f"{self._url}/rest/v1/{self._table}?" + "&".join(params)
        resp = requests.get(endpoint, headers=self._read_headers(), timeout=20)
        resp.raise_for_status()
        rows = resp.json()
        if not rows:
            return ChainVerificationResult(
                chain_id=chain_id,
                verified_count=0,
                first_break_index=None,
                break_reason=None,
            )

        prev_hash = WITNESS_GENESIS_HASH
        verified = 0
        expected_seq = 1
        for row in rows:
            seq = int(row["sequence_no"])
            if seq != expected_seq:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="sequence_gap",
                )
            payload = row["payload"]
            if is_draft:
                testimony: Any = EVFDraftSavedTestimony(
                    session_id=payload["session_id"],
                    customer_id=payload["customer_id"],
                    caller_org_id=payload["caller_org_id"],
                    composite_key=tuple(payload["composite_key"]),
                    schema_id=payload["schema_id"],
                    field_value_count=payload["field_value_count"],
                    saved_at=payload["saved_at"],
                    prior_chain_hash=payload["prior_chain_hash"],
                )
                recomputed = chain_hash_for_draft(testimony)
            else:
                testimony = EVFSubmitTestimony(
                    session_id=payload["session_id"],
                    submission_id=payload["submission_id"],
                    customer_id=payload["customer_id"],
                    caller_org_id=payload["caller_org_id"],
                    composite_key=tuple(payload["composite_key"]),
                    schema_id=payload["schema_id"],
                    prism_package_id=payload["prism_package_id"],
                    submitted_at=payload["submitted_at"],
                    prior_chain_hash=payload["prior_chain_hash"],
                )
                recomputed = chain_hash(testimony)
            if testimony.prior_chain_hash != prev_hash:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="hash_mismatch",
                )
            if recomputed != row["chain_hash"]:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="genesis_corrupt"
                    if seq == 1
                    else "hash_mismatch",
                )
            verified += 1
            prev_hash = row["chain_hash"]
            expected_seq += 1

        return ChainVerificationResult(
            chain_id=chain_id,
            verified_count=verified,
            first_break_index=None,
            break_reason=None,
        )
