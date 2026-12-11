"""WQ-UNI-3548-CHILD-09b: Supabase-backed governed-action Witness persistence.

Implements ``WitnessGovernedActionPersistenceProtocol`` against the
``witness_governed_action`` table created by migration 015.

Direct PostgREST calls — mirrors ``SupabaseWitnessPersistence`` pattern.
"""
from __future__ import annotations

import logging
from typing import Any

import requests

from src.protocols.runtime.witness.evf_emitter import (
    WITNESS_GENESIS_HASH,
    ChainVerificationResult,
)
from src.protocols.runtime.witness.governed_action_emitter import (
    GovernedActionTestimony,
    WitnessGovernedActionPersistenceProtocol,
    _testimony_to_dict,
    chain_hash,
)


logger = logging.getLogger(__name__)


class SupabaseWitnessGovernedActionPersistence(
    WitnessGovernedActionPersistenceProtocol
):
    """Persist governed-action testimony to the live
    ``witness_governed_action`` table. Append-only at the table level."""

    def __init__(
        self,
        url: str,
        service_key: str,
        *,
        table: str = "witness_governed_action",
    ) -> None:
        self._url = url.rstrip("/")
        self._key = service_key
        self._table = table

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

    def get_chain_head(self, chain_id: str) -> tuple[int, str]:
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

    def append_testimony(
        self,
        *,
        chain_id: str,
        sequence_no: int,
        testimony: GovernedActionTestimony,
        record_chain_hash: str,
    ) -> None:
        payload = {
            "chain_id": chain_id,
            "sequence_no": sequence_no,
            "prior_chain_hash": testimony.prior_chain_hash,
            "chain_hash": record_chain_hash,
            "payload": _testimony_to_dict(testimony),
            "decided_at": testimony.decided_at,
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
        params = [
            f"chain_id=eq.{chain_id}",
            "select=sequence_no,prior_chain_hash,chain_hash,payload,decided_at",
            "order=sequence_no.asc",
        ]
        if since is not None:
            params.append(f"decided_at=gte.{since}")
        endpoint = f"{self._url}/rest/v1/{self._table}?" + "&".join(params)
        resp = requests.get(endpoint, headers=self._read_headers(), timeout=20)
        resp.raise_for_status()
        rows = resp.json()
        out: list[dict[str, Any]] = []
        for row in rows:
            p = row["payload"]
            out.append({
                "sequence_no": int(row["sequence_no"]),
                "chain_hash": row["chain_hash"],
                "prior_chain_hash": row["prior_chain_hash"],
                "trace_id": p["trace_id"],
                "decision_id": p.get("decision_id"),
                "tenant_id": p["tenant_id"],
                "turn_number": p["turn_number"],
                "sequence": p["sequence"],
                "overall_state": p["overall_state"],
                "selected_framework_ids": list(p.get("selected_framework_ids", ())),
                "region": p.get("region"),
                "jurisdiction": p.get("jurisdiction"),
                "decided_at": row["decided_at"],
            })
        return out

    def verify_chain(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> ChainVerificationResult:
        params = [
            f"chain_id=eq.{chain_id}",
            "select=sequence_no,prior_chain_hash,chain_hash,payload,decided_at",
            "order=sequence_no.asc",
        ]
        if since is not None:
            params.append(f"decided_at=gte.{since}")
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
            p = row["payload"]
            testimony = GovernedActionTestimony(
                trace_id=p["trace_id"],
                decision_id=p.get("decision_id"),
                tenant_id=p["tenant_id"],
                turn_number=p["turn_number"],
                sequence=p["sequence"],
                overall_state=p["overall_state"],
                selected_framework_ids=list(p.get("selected_framework_ids", ())),
                region=p.get("region"),
                jurisdiction=p.get("jurisdiction"),
                decided_at=p["decided_at"],
                prior_chain_hash=p["prior_chain_hash"],
            )
            if testimony.prior_chain_hash != prev_hash:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="hash_mismatch",
                )
            recomputed = chain_hash(testimony)
            if recomputed != row["chain_hash"]:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason=(
                        "genesis_corrupt" if seq == 1 else "hash_mismatch"
                    ),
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

    def find_chain_by_trace(
        self,
        trace_id: str,
    ) -> tuple[str | None, list[dict[str, Any]]]:
        # PostgREST: payload->>trace_id=eq.{trace_id}
        params = [
            f"payload->>trace_id=eq.{trace_id}",
            "select=chain_id",
            "order=sequence_no.asc",
            "limit=2",
        ]
        endpoint = f"{self._url}/rest/v1/{self._table}?" + "&".join(params)
        resp = requests.get(endpoint, headers=self._read_headers(), timeout=20)
        resp.raise_for_status()
        rows = resp.json()
        if not rows:
            return (None, [])
        chain_id = rows[0]["chain_id"]
        if len(rows) > 1 and rows[1]["chain_id"] != chain_id:
            logger.warning(
                "find_chain_by_trace.multiple_chains_match trace_id=%s "
                "chain_a=%s chain_b=%s",
                trace_id,
                chain_id,
                rows[1]["chain_id"],
            )
        return (chain_id, self.get_chain_records(chain_id))
