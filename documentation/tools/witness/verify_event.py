"""WQ-UNI-3197: Witness chain verification CLI (Arbiter caller surface).

Replays an event Witness chain end-to-end via
``WitnessPersistenceProtocol.verify_chain`` and prints either a
human-readable summary or a JSON payload matching the §4 schema in the
WQ-UNI-3197 architect design.

Tetrad authority: this CLI is the Arbiter for chains the event submit
handler authored. Author cannot self-verify — CLI runs out-of-band
under Supabase service-role credentials and never touches any
chain-replay logic itself.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import IO, Any

import requests

from src.protocols.runtime.witness.event_emitter import (
    event_CHAIN_PREFIX,
    WitnessPersistenceProtocol,
)
from src.protocols.runtime.witness.supabase_persistence import SupabaseWitnessPersistence

_log = logging.getLogger("tools.witness.verify_event")


EXIT_OK = 0
EXIT_BREAK = 1
EXIT_USAGE = 2
EXIT_NETWORK = 3


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="verify_event",
        description="Verify a Witness chain (WQ-UNI-3197).",
    )
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--customer-id",
        help="Customer id; resolves to chain_id 'event:<customer_id>'.",
    )
    target.add_argument(
        "--chain-id",
        help="Verbatim chain id (e.g. 'event:cust-REST-A').",
    )
    p.add_argument(
        "--since",
        help="ISO-8601 lower bound on submitted_at; trims older records.",
    )
    p.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="Emit machine-readable JSON to stdout.",
    )
    p.add_argument(
        "--supabase-url",
        default=os.environ.get("SUPABASE_URL"),
        help="Supabase project URL (default: $SUPABASE_URL).",
    )
    p.add_argument(
        "--service-key",
        default=os.environ.get("SUPABASE_SERVICE_KEY"),
        help="Supabase service-role key (default: $SUPABASE_SERVICE_KEY).",
    )
    return p


def _resolve_chain_id(ns: argparse.Namespace) -> str:
    if ns.chain_id is not None:
        return ns.chain_id
    return f"{event_CHAIN_PREFIX}{ns.customer_id}"


def _validate_since(value: str | None) -> bool:
    if value is None:
        return True
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _build_persistence(
    ns: argparse.Namespace,
    *,
    factory=SupabaseWitnessPersistence,
) -> WitnessPersistenceProtocol:
    return factory(url=ns.supabase_url, service_key=ns.service_key)


def _build_response(
    *, chain_id: str, records: list[dict[str, Any]], result, since: str | None
) -> dict[str, Any]:
    return {
        "chain_id": chain_id,
        "verified_count": result.verified_count,
        "first_break_index": result.first_break_index,
        "break_reason": result.break_reason,
        "since": since,
        "records": records,
    }


def _format_text(payload: dict[str, Any]) -> str:
    lines = [
        f"Witness chain verification — chain_id={payload['chain_id']}",
        f"  records:        {len(payload['records'])}",
        f"  verified_count: {payload['verified_count']}",
    ]
    if not payload["records"]:
        lines.append("  status:         EMPTY")
    elif payload["first_break_index"] is None:
        lines.append("  status:         OK")
    else:
        lines.append(
            f"  status:         BROKEN at seq={payload['first_break_index']} "
            f"({payload['break_reason']})"
        )
    lines.append("")
    for rec in payload["records"]:
        lines.append(
            f"  seq={rec['sequence_no']} "
            f"prior={rec['prior_chain_hash'][:8]}... "
            f"hash={rec['chain_hash'][:8]}... "
            f"submitted={rec['submitted_at']}"
        )
    return "\n".join(lines)


def _format_break_stderr(payload: dict[str, Any]) -> str:
    seq = payload["first_break_index"]
    reason = payload["break_reason"]
    expected = "(see prior record)"
    recorded = "(see broken record)"
    for rec in payload["records"]:
        if rec["sequence_no"] == seq:
            recorded = rec["prior_chain_hash"]
        if rec["sequence_no"] == seq - 1:
            expected = rec["chain_hash"]
    return (
        f"CHAIN BREAK chain_id={payload['chain_id']} seq={seq} reason={reason}\n"
        f"  expected_prior={expected}\n"
        f"  recorded_prior={recorded}\n"
        f"Suggested action: forensic-only — do NOT continue writing to this chain.\n"
        f"See runbook docs/runbooks/witness-break.md."
    )


def _emit_break_audit_event(payload: dict[str, Any]) -> None:
    _log.warning(
        "witness.event.chain.break_detected",
        extra={
            "event_kind": "witness.event.chain.break_detected",
            "chain_id": payload["chain_id"],
            "first_break_index": payload["first_break_index"],
            "break_reason": payload["break_reason"],
            "verified_count_before_break": payload["verified_count"],
            "detected_via": "cli",
            "detected_at": datetime.now(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
        },
    )


def cli_main(
    argv: list[str] | None = None,
    *,
    persistence: WitnessPersistenceProtocol | None = None,
    stdout: IO[str] | None = None,
    stderr: IO[str] | None = None,
) -> int:
    """CLI entrypoint. Returns the exit code (no ``sys.exit`` inside).

    Tests pass ``persistence`` directly to bypass the Supabase factory.
    """
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    parser = _build_parser()
    try:
        ns = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK
    if not _validate_since(ns.since):
        print(f"Invalid --since value: {ns.since!r} (expected ISO-8601).", file=err)
        return EXIT_USAGE
    if persistence is None:
        if not ns.supabase_url or not ns.service_key:
            print(
                "Missing service key. Set SUPABASE_SERVICE_KEY or pass --service-key.",
                file=err,
            )
            return EXIT_USAGE
        try:
            persistence = _build_persistence(ns)
        except Exception as exc:  # noqa: BLE001
            print(f"Failed to construct Supabase adapter: {exc}", file=err)
            return EXIT_NETWORK
    chain_id = _resolve_chain_id(ns)
    try:
        records = persistence.get_chain_records(chain_id, since=ns.since)
        result = persistence.verify_chain(chain_id, since=ns.since)
    except requests.RequestException as exc:
        print(f"Network error contacting Supabase: {exc}", file=err)
        return EXIT_NETWORK
    except Exception as exc:  # noqa: BLE001
        print(f"Verification failed: {exc}", file=err)
        return EXIT_NETWORK
    payload = _build_response(
        chain_id=chain_id, records=records, result=result, since=ns.since
    )
    if ns.json_output:
        print(json.dumps(payload, sort_keys=True), file=out)
    else:
        print(_format_text(payload), file=out)
    if result.first_break_index is not None:
        if not ns.json_output:
            print(_format_break_stderr(payload), file=err)
        _emit_break_audit_event(payload)
        return EXIT_BREAK
    return EXIT_OK


def main() -> None:  # pragma: no cover - thin shell
    sys.exit(cli_main())


if __name__ == "__main__":  # pragma: no cover
    main()
