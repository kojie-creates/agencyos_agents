"""WQ-UNI-3199: Witness chain backfill runner.

One-shot migration runner that retroactively constructs Witness
testimony for pre-2026-05-08 event submits. Re-anchor strategy is
**wipe + replay** (architect design §2 option (a)):

  1. Enumerate sources: completed evidence jobs ⨝ event_sessions →
     ordered list of submitted assessments with customer_id.
  2. Plan writes: build one eventSubmitTestimony per row, ordered by
     (customer_id ASC, submitted_at ASC). Compute chain_hash sequence
     per chain.
  3. Apply: wipe witness_event via SECURITY DEFINER function
     witness_event_admin_wipe (migration 008) + bulk insert all planned
     rows + verify_chain green for every chain touched.

CLI:
    backfill_event.py --dry-run [--customer-id <id>] [--cutoff <iso>]
    backfill_event.py --apply  [--customer-id <id>] [--cutoff <iso>]
                             --audit-freeze-confirmed

--apply REFUSES without --audit-freeze-confirmed (operator must
confirm Vercel write freeze is active).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from typing import IO, Any, Iterable

import requests

from src.protocols.runtime.witness.event_emitter import (
    eventSubmitTestimony,
    WITNESS_GENESIS_HASH,
    chain_hash,
)
from src.protocols.runtime.witness.supabase_persistence import SupabaseWitnessPersistence

_log = logging.getLogger("tools.witness.backfill_event")


EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_USAGE = 2
EXIT_FAILED = 3


# ---------------------------------------------------------------------------
# Source-row model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceRow:
    """Subset of event_sessions ⨝ event_evidence_pipeline_jobs needed to build a
    Witness testimony record."""

    session_id: str  # dashed UUID from event_sessions.id
    customer_id: str
    caller_org_id: str | None
    composite_key: tuple[str, str, str]
    schema_id: str
    submission_id: str  # using package_id as the submission id surrogate
    evidence_package_id: str | None
    submitted_at: str  # ISO-8601 with Z


# ---------------------------------------------------------------------------
# Source enumeration (Supabase via PostgREST RPC for SQL flexibility)
# ---------------------------------------------------------------------------


def _http(url: str, key: str) -> dict[str, str]:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def enumerate_source_rows(
    *,
    url: str,
    service_key: str,
    cutoff_iso: str,
    customer_id: str | None = None,
) -> list[SourceRow]:
    """Pull completed pre-cutoff submits with customer_id populated.

    Uses raw PostgREST endpoints — joins are not natively supported, so
    we fetch jobs + sessions separately and merge in-memory. Acceptable
    given current production scale (66 jobs / 38 sessions).
    """
    headers = _http(url, service_key)

    jobs_endpoint = (
        f"{url.rstrip('/')}/rest/v1/event_evidence_pipeline_jobs"
        f"?status=eq.completed"
        f"&completed_at=lt.{cutoff_iso}"
        f"&select=session_id,package_id,completed_at"
        f"&order=completed_at.asc&limit=10000"
    )
    sessions_endpoint = (
        f"{url.rstrip('/')}/rest/v1/event_sessions"
        f"?select=id,customer_id,assessment_type,session_reference,date_of_intake,assessed_at"
        f"&limit=10000"
    )
    jobs_resp = requests.get(jobs_endpoint, headers=headers, timeout=30)
    jobs_resp.raise_for_status()
    sessions_resp = requests.get(sessions_endpoint, headers=headers, timeout=30)
    sessions_resp.raise_for_status()

    sessions_by_compact_id: dict[str, dict[str, Any]] = {}
    for s in sessions_resp.json():
        compact = (s.get("id") or "").replace("-", "")
        sessions_by_compact_id[compact] = s

    rows: list[SourceRow] = []
    skipped_no_session = 0
    skipped_no_customer = 0
    for job in jobs_resp.json():
        session = sessions_by_compact_id.get(job.get("session_id") or "")
        if session is None:
            skipped_no_session += 1
            continue
        cid = session.get("customer_id")
        if not cid:
            skipped_no_customer += 1
            continue
        if customer_id is not None and cid != customer_id:
            continue
        composite = (
            str(session.get("session_reference") or ""),
            str(session.get("assessment_type") or ""),
            str(session.get("date_of_intake") or ""),
        )
        completed = str(job.get("completed_at") or "").replace(" ", "T")
        # Normalise to ISO-Z; PostgREST returns "+00:00" suffix
        if completed.endswith("+00:00"):
            completed = completed[:-6] + "Z"
        rows.append(
            SourceRow(
                session_id=str(session.get("id") or ""),
                customer_id=str(cid),
                caller_org_id=None,  # legacy submits — org not always recoverable
                composite_key=composite,
                schema_id="event-7-0",
                submission_id=str(job.get("package_id") or ""),
                evidence_package_id=str(job.get("package_id") or "") or None,
                submitted_at=completed,
            )
        )
    if skipped_no_session or skipped_no_customer:
        _log.info(
            "backfill.enumerate.skipped",
            extra={
                "skipped_no_session": skipped_no_session,
                "skipped_no_customer": skipped_no_customer,
            },
        )
    rows.sort(key=lambda r: (r.customer_id, r.submitted_at))
    return rows


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlannedWrite:
    chain_id: str
    sequence_no: int
    testimony: eventSubmitTestimony
    record_chain_hash: str


def plan_writes(rows: Iterable[SourceRow]) -> list[PlannedWrite]:
    """Build chained testimony records ordered by (customer_id, submitted_at)."""
    writes: list[PlannedWrite] = []
    chain_state: dict[str, tuple[int, str]] = {}  # chain_id -> (next_seq, prior_hash)
    for row in rows:
        chain_id = f"event:{row.customer_id}"
        seq, prior = chain_state.get(chain_id, (1, WITNESS_GENESIS_HASH))
        testimony = eventSubmitTestimony(
            session_id=row.session_id,
            submission_id=row.submission_id,
            customer_id=row.customer_id,
            caller_org_id=row.caller_org_id,
            composite_key=row.composite_key,
            schema_id=row.schema_id,
            evidence_package_id=row.evidence_package_id,
            submitted_at=row.submitted_at,
            prior_chain_hash=prior,
        )
        h = chain_hash(testimony)
        writes.append(
            PlannedWrite(
                chain_id=chain_id,
                sequence_no=seq,
                testimony=testimony,
                record_chain_hash=h,
            )
        )
        chain_state[chain_id] = (seq + 1, h)
    return writes


def summarise_plan(writes: list[PlannedWrite]) -> str:
    if not writes:
        return "0 rows planned"
    by_chain: dict[str, list[PlannedWrite]] = {}
    for w in writes:
        by_chain.setdefault(w.chain_id, []).append(w)
    lines = [f"{len(writes)} rows planned across {len(by_chain)} chain(s):"]
    for chain_id in sorted(by_chain):
        chain_writes = by_chain[chain_id]
        last3 = chain_writes[-3:]
        lines.append(
            f"  {chain_id}: {len(chain_writes)} record(s); last hashes: "
            + ", ".join(w.record_chain_hash[:8] + "..." for w in last3)
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------


def admin_wipe_all(*, url: str, service_key: str) -> int:
    """Call the SECURITY DEFINER witness_event_admin_wipe(NULL) RPC.

    Returns rows wiped. Raises requests.HTTPError on non-2xx.
    """
    endpoint = f"{url.rstrip('/')}/rest/v1/rpc/witness_event_admin_wipe"
    resp = requests.post(
        endpoint,
        headers=_http(url, service_key),
        json={"p_chain_id": None},
        timeout=30,
    )
    resp.raise_for_status()
    return int(resp.json())


def apply_writes(
    persistence: SupabaseWitnessPersistence, writes: list[PlannedWrite]
) -> None:
    """Bulk insert via the existing append_testimony adapter (one row at
    a time — current scale doesn't justify a bulk-insert path)."""
    for w in writes:
        persistence.append_testimony(
            chain_id=w.chain_id,
            sequence_no=w.sequence_no,
            testimony=w.testimony,
            record_chain_hash=w.record_chain_hash,
        )


def verify_chains(
    persistence: SupabaseWitnessPersistence, chain_ids: Iterable[str]
) -> dict[str, str]:
    """Return {chain_id: 'OK'} or {chain_id: 'BROKEN seq=N reason=X'}."""
    out: dict[str, str] = {}
    for chain_id in sorted(set(chain_ids)):
        r = persistence.verify_chain(chain_id)
        if r.first_break_index is None:
            out[chain_id] = f"OK ({r.verified_count} records)"
        else:
            out[chain_id] = f"BROKEN seq={r.first_break_index} reason={r.break_reason}"
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="backfill_event",
        description="Witness chain backfill runner (WQ-UNI-3199).",
    )
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", dest="dry_run", action="store_true")
    mode.add_argument("--apply", dest="apply_mode", action="store_true")
    p.add_argument("--customer-id", help="Optional scope to a single customer.")
    p.add_argument(
        "--cutoff",
        default="2026-05-08T00:00:00Z",
        help="ISO-8601 cutoff; only history before this is backfilled.",
    )
    p.add_argument(
        "--audit-freeze-confirmed",
        action="store_true",
        help="Required with --apply. Operator must confirm freeze is active.",
    )
    p.add_argument(
        "--supabase-url",
        default=os.environ.get("SUPABASE_URL"),
    )
    p.add_argument(
        "--service-key",
        default=os.environ.get("SUPABASE_SECRET_KEY")
        or os.environ.get("SUPABASE_SERVICE_KEY"),
    )
    return p


def cli_main(
    argv: list[str] | None = None,
    *,
    enumerate_fn=enumerate_source_rows,
    persistence: SupabaseWitnessPersistence | None = None,
    wipe_fn=admin_wipe_all,
    apply_fn=apply_writes,
    verify_fn=verify_chains,
    stdout: IO[str] | None = None,
    stderr: IO[str] | None = None,
) -> int:
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    parser = _build_parser()
    try:
        ns = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK

    if ns.apply_mode and not ns.audit_freeze_confirmed:
        print(
            "Refusing --apply without --audit-freeze-confirmed. "
            "Operator must confirm Vercel write freeze is active.",
            file=err,
        )
        return EXIT_REFUSED

    if not ns.supabase_url or not ns.service_key:
        print(
            "Missing Supabase credentials. Set SUPABASE_URL + "
            "SUPABASE_SECRET_KEY or pass --supabase-url + --service-key.",
            file=err,
        )
        return EXIT_USAGE

    try:
        rows = enumerate_fn(
            url=ns.supabase_url,
            service_key=ns.service_key,
            cutoff_iso=ns.cutoff,
            customer_id=ns.customer_id,
        )
    except requests.RequestException as exc:
        print(f"Source enumeration failed: {exc}", file=err)
        return EXIT_FAILED
    except Exception as exc:  # noqa: BLE001
        print(f"Source schema unexpected: {exc}", file=err)
        return EXIT_FAILED

    writes = plan_writes(rows)
    print(summarise_plan(writes), file=out)

    if ns.dry_run:
        print("\n--dry-run: no Supabase writes performed.", file=out)
        return EXIT_OK

    # Apply path
    if persistence is None:
        persistence = SupabaseWitnessPersistence(
            url=ns.supabase_url,
            service_key=ns.service_key,
            table="witness_event",
        )

    print("\n--apply: wiping witness_event via admin function...", file=out)
    try:
        wiped = wipe_fn(url=ns.supabase_url, service_key=ns.service_key)
    except Exception as exc:  # noqa: BLE001
        print(f"Wipe failed: {exc}", file=err)
        return EXIT_FAILED
    print(f"  {wiped} row(s) removed.", file=out)

    print("--apply: bulk inserting planned testimony rows...", file=out)
    try:
        apply_fn(persistence, writes)
    except Exception as exc:  # noqa: BLE001
        print(f"Apply failed mid-stream: {exc}", file=err)
        return EXIT_FAILED
    print(f"  {len(writes)} row(s) inserted.", file=out)

    chain_ids = {w.chain_id for w in writes}
    print(f"\n--apply: verifying {len(chain_ids)} chain(s)...", file=out)
    results = verify_fn(persistence, chain_ids)
    broken = {
        cid: status for cid, status in results.items() if not status.startswith("OK")
    }
    for chain_id in sorted(results):
        print(f"  {chain_id}: {results[chain_id]}", file=out)

    if broken:
        print(f"\nVerification failed on {len(broken)} chain(s).", file=err)
        return EXIT_FAILED
    print("\nAll chains verified. Backfill complete.", file=out)
    return EXIT_OK


def main() -> None:  # pragma: no cover
    sys.exit(cli_main())


if __name__ == "__main__":  # pragma: no cover
    main()
