"""Derived query/index layer over the append-only trust-receipt store (WQ-PILOT-30).

The index is a *finding aid*, never evidence. It lives in its OWN SQLite file
(``receipt_index.sqlite``), separate from any ``evidence.sqlite``; it is built by
a watermark-driven batch read of already-committed ``trust_receipts`` rows AFTER
the source-of-truth ``commit()``/``close()`` — never inside the enforcement
per-row loop (``run.py:39-47``). The append-only store is never written here.

Every projected hot column is a pure, auditor-reproducible function of the
source ``receipt_json`` (see ``derive_hot_columns``). "Files win": a live index
disagreeing with the files is dropped and rebuilt — the evidence store is never
patched.

REQ map (architect design ``team/handoffs/WQ-PILOT-30_architect_design.md``):
REQ-3a (framework/rule_version/rule_misconfig derivation), REQ-3b (org promoted
to queryable by WQ-PILOT-31; NULL only for legacy pre-org receipts), REQ-1/2
(schema), REQ-4/6/7/8 (batch+watermark), REQ-9 (rebuild), REQ-10 (keyset query),
REQ-11 (aggregate), REQ-12 (streaming export), REQ-16 (single ``connect`` module
boundary).
"""

from __future__ import annotations

import base64
import csv
import io
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterator, Optional, Union

from src.protocols.runtime.pilot.integrity import _MISCONFIG_SENTINEL
from tools.pilot_proof import warehouse

_PathLike = Union[str, Path]

#: Sort columns allowed in ``query`` — prevents full scans / injection (REQ-10).
_SORT_WHITELIST = ("timestamp", "scenario", "enforcement_state", "framework", "org")

#: Canonical enforcement states reported by ``aggregate`` (REQ-11).
_ENFORCEMENT_STATES = ("Allow", "Warn", "Hold", "Block", "Escalate")

#: Hot-column pointer fields returned by ``query`` (receipt_json added iff blob).
_POINTER_COLUMNS = (
    "source_file", "source_table", "source_rowid", "action_id",
    "enforcement_state", "scenario", "timestamp", "framework",
    "rule_version", "rule_misconfig", "org", "evidence_hash",
)

_INDEX_DDL = """
CREATE TABLE IF NOT EXISTS receipt_index (
    source_file       TEXT    NOT NULL,
    source_table      TEXT    NOT NULL DEFAULT 'trust_receipts',
    source_rowid      INTEGER NOT NULL,
    action_id         TEXT    NOT NULL,
    enforcement_state TEXT    NOT NULL,
    scenario          INTEGER NOT NULL,
    timestamp         TEXT    NOT NULL,
    framework         TEXT    NOT NULL,   -- governing rule family from rule_invoked; NOT a regulatory taxonomy
    rule_version      TEXT,               -- @<version> suffix of rule_invoked, NULL if none
    rule_misconfig    INTEGER NOT NULL DEFAULT 0,  -- 1 iff rule_invoked contains @MISCONFIG
    org               TEXT,               -- tenant id; NULL for pre-WQ-PILOT-31 receipts
    receipt_json      TEXT    NOT NULL,
    evidence_hash     TEXT    NOT NULL,
    PRIMARY KEY (source_file, source_rowid)
);
CREATE INDEX IF NOT EXISTS ix_ri_state_ts   ON receipt_index (enforcement_state, timestamp);
CREATE INDEX IF NOT EXISTS ix_ri_scenario   ON receipt_index (scenario);
CREATE INDEX IF NOT EXISTS ix_ri_framework  ON receipt_index (framework);
CREATE INDEX IF NOT EXISTS ix_ri_action_id  ON receipt_index (action_id);
CREATE INDEX IF NOT EXISTS ix_ri_timestamp  ON receipt_index (timestamp);
CREATE INDEX IF NOT EXISTS ix_ri_org_state_ts ON receipt_index (org, enforcement_state, timestamp);
CREATE TABLE IF NOT EXISTS index_watermark (
    source_file   TEXT PRIMARY KEY,
    max_rowid     INTEGER NOT NULL
);
"""


# ---------------------------------------------------------------------------
# Group A — projection (REQ-3a / REQ-3b). Pure function of the receipt.
# ---------------------------------------------------------------------------

def derive_hot_columns(receipt: dict) -> dict:
    """Project the index hot columns from a source receipt (REQ-3a, REQ-3b).

    Pure, auditor-reproducible from ``receipt`` alone. ``framework`` is the
    ``rule_invoked`` body (``split("@",1)[0]``, e.g. ``"R-7"``); ``rule_version``
    is the ``@``-suffix (e.g. ``"v1"``) or ``None``; ``rule_misconfig`` is 1 iff
    ``rule_invoked`` carries the ``@MISCONFIG`` sentinel. ``org`` is the receipt's
    tenant id (``receipt.get("org")``) — a value for WQ-PILOT-31-era receipts,
    ``None`` for legacy pre-org receipts.
    """
    rule_invoked = receipt["rule_invoked"]
    parts = rule_invoked.split("@", 1)
    framework = parts[0]
    rule_version = parts[1] if len(parts) > 1 else None
    rule_misconfig = 1 if _MISCONFIG_SENTINEL in rule_invoked else 0
    return {
        "action_id": receipt["ai_action_id"],
        "enforcement_state": receipt["enforcement_state"],
        "scenario": receipt["scenario"],
        "timestamp": receipt["timestamp"],
        "framework": framework,
        "rule_version": rule_version,
        "rule_misconfig": rule_misconfig,
        "org": receipt.get("org"),  # value for new receipts, None for legacy
        "evidence_hash": receipt["evidence_hash"],
    }


# ---------------------------------------------------------------------------
# Module boundary — the single connection seam (REQ-16).
# ---------------------------------------------------------------------------

def connect(index_path: _PathLike) -> sqlite3.Connection:
    """Open the index DB and ensure its schema. The ONE module boundary (REQ-16);
    a SQLite↔Postgres swap is a change here only, DDL/queries above unchanged."""
    conn = sqlite3.connect(str(index_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(_INDEX_DDL)
    return conn


# ---------------------------------------------------------------------------
# Group B1 — batch index-on-write + watermark (REQ-1/2/4/6/7/8).
# ---------------------------------------------------------------------------

def _insert_rows(conn, source_file, rows) -> int:
    """INSERT projected rows for ``rows`` = iterable of (rowid, receipt_json).
    Returns the highest rowid seen (0 if none)."""
    max_rowid = 0
    for rowid, receipt_json in rows:
        receipt = json.loads(receipt_json)
        hot = derive_hot_columns(receipt)
        conn.execute(
            "INSERT INTO receipt_index (source_file, source_table, source_rowid, "
            "action_id, enforcement_state, scenario, timestamp, framework, "
            "rule_version, rule_misconfig, org, receipt_json, evidence_hash) "
            "VALUES (?, 'trust_receipts', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(source_file), rowid, hot["action_id"], hot["enforcement_state"],
                hot["scenario"], hot["timestamp"], hot["framework"],
                hot["rule_version"], hot["rule_misconfig"], hot["org"],
                receipt_json, hot["evidence_hash"],
            ),
        )
        if rowid > max_rowid:
            max_rowid = rowid
    return max_rowid


def index_batch(evidence_path: _PathLike, index_path: _PathLike) -> int:
    """Index ``trust_receipts`` rows above the watermark for ``evidence_path``.

    Watermark-driven (REQ-4/6/7): reads only ``rowid > max_rowid`` in append
    order, projects via ``derive_hot_columns``, and INSERTs + UPSERTs the
    watermark in ONE transaction (REQ-8 — a mid-batch crash rolls the whole
    batch back, leaving the index at the last good watermark). Idempotent: a
    re-run over the same evidence reads nothing above the watermark (REQ-6).
    Never touches the append-only store. Returns rows indexed this call.
    """
    source_file = str(evidence_path)
    idx = connect(index_path)
    try:
        wm_row = idx.execute(
            "SELECT max_rowid FROM index_watermark WHERE source_file = ?", (source_file,)
        ).fetchone()
        watermark = wm_row["max_rowid"] if wm_row else 0

        ev = warehouse.connect(evidence_path)
        try:
            src = ev.execute(
                "SELECT rowid, receipt_json FROM trust_receipts "
                "WHERE rowid > ? ORDER BY rowid",
                (watermark,),
            ).fetchall()
        finally:
            ev.close()

        if not src:
            return 0

        rows = [(r["rowid"], r["receipt_json"]) for r in src]
        new_max = _insert_rows(idx, source_file, rows)
        new_watermark = max(watermark, new_max)
        idx.execute(
            "INSERT INTO index_watermark (source_file, max_rowid) VALUES (?, ?) "
            "ON CONFLICT(source_file) DO UPDATE SET max_rowid = excluded.max_rowid",
            (source_file, new_watermark),
        )
        idx.commit()
        return len(rows)
    finally:
        idx.close()


# ---------------------------------------------------------------------------
# Group B2 — deterministic rebuild from files (REQ-9).
# ---------------------------------------------------------------------------

def rebuild(evidence_path_or_glob: _PathLike, index_path: _PathLike) -> int:
    """Drop+recreate the index purely from ``trust_receipts`` in rowid order (REQ-9).

    ``evidence_path_or_glob`` is a single path or a glob; files are replayed in
    sorted-path order, rows in ``rowid`` order — deterministic, byte-identical
    on the same inputs. Never writes back to any evidence store. Returns total
    rows indexed.
    """
    pattern = str(evidence_path_or_glob)
    if any(ch in pattern for ch in "*?[]"):
        paths = sorted(Path().glob(pattern))
    else:
        p = Path(pattern)
        paths = [p] if p.exists() else []

    idx_file = Path(index_path)
    if idx_file.exists():
        idx_file.unlink()

    idx = connect(index_path)
    total = 0
    try:
        for ev_path in sorted(paths, key=str):
            source_file = str(ev_path)
            ev = warehouse.connect(ev_path)
            try:
                src = ev.execute(
                    "SELECT rowid, receipt_json FROM trust_receipts ORDER BY rowid"
                ).fetchall()
            finally:
                ev.close()
            if not src:
                continue
            rows = [(r["rowid"], r["receipt_json"]) for r in src]
            new_max = _insert_rows(idx, source_file, rows)
            idx.execute(
                "INSERT INTO index_watermark (source_file, max_rowid) VALUES (?, ?) "
                "ON CONFLICT(source_file) DO UPDATE SET max_rowid = excluded.max_rowid",
                (source_file, new_max),
            )
            total += len(rows)
        idx.commit()
        return total
    finally:
        idx.close()


# ---------------------------------------------------------------------------
# Group B3 — query / aggregate / export (REQ-10/11/12/16).
# ---------------------------------------------------------------------------

class IndexQueryError(ValueError):
    """Validation error for a bad query (bad sort key, malformed cursor, bad fmt)."""


def _encode_cursor(timestamp: str, source_rowid: int) -> str:
    raw = json.dumps([timestamp, source_rowid]).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[str, int]:
    try:
        ts, rowid = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
        return str(ts), int(rowid)
    except Exception as exc:  # malformed opaque cursor
        raise IndexQueryError("invalid cursor") from exc


def _filter_sql(*, enforcement_state, scenario, framework, ts_from, ts_to, org):
    """Build the shared WHERE clause + params for filters. A non-null ``org``
    emits ``org = ?`` — by SQL three-valued logic this excludes NULL-org (legacy)
    rows, which is the honest tenant-isolation semantic (WQ-PILOT-31)."""
    clauses, params = [], []
    if enforcement_state is not None:
        clauses.append("enforcement_state = ?"); params.append(enforcement_state)
    if scenario is not None:
        clauses.append("scenario = ?"); params.append(scenario)
    if framework is not None:
        clauses.append("framework = ?"); params.append(framework)
    if org is not None:
        clauses.append("org = ?"); params.append(org)
    if ts_from is not None:
        clauses.append("timestamp >= ?"); params.append(ts_from)
    if ts_to is not None:
        clauses.append("timestamp <= ?"); params.append(ts_to)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def query(
    index_path: _PathLike, *,
    enforcement_state=None, scenario=None, framework=None, org=None,
    ts_from=None, ts_to=None,
    sort="timestamp", order="asc",
    limit=50, cursor=None,
    include_blob=False,
) -> dict:
    """Cross-scenario filter/sort/paginate over hot columns (REQ-10).

    Keyset pagination on ``(timestamp, source_rowid)`` — NO ``OFFSET`` (degrades
    at depth). Returns ``{"pointers": [...], "next_cursor": <opaque|None>}``.
    ``sort`` is whitelisted (incl. ``org``); an unlisted sort raises ``IndexQueryError``.
    A non-null ``org`` filter scopes to that tenant and excludes legacy NULL-org rows.
    """
    if sort not in _SORT_WHITELIST:
        raise IndexQueryError(f"sort must be one of {_SORT_WHITELIST}")
    direction = "ASC" if str(order).lower() != "desc" else "DESC"
    cmp = ">" if direction == "ASC" else "<"

    where, params = _filter_sql(
        enforcement_state=enforcement_state, scenario=scenario, framework=framework,
        ts_from=ts_from, ts_to=ts_to, org=org,
    )

    # Keyset: stable order is always (sort, source_rowid) so the cursor is unique.
    # When sort == timestamp we page on (timestamp, source_rowid) directly; for
    # other sort keys we still tie-break on source_rowid and carry it in the cursor.
    cursor_clause = ""
    if cursor is not None:
        c_sortval, c_rowid = _decode_cursor(cursor)
        cursor_clause = (
            f" {'AND' if where else 'WHERE'} "
            f"({sort} {cmp} ? OR ({sort} = ? AND source_rowid {cmp} ?))"
        )
        params = params + [c_sortval, c_sortval, c_rowid]

    cols = ", ".join(_POINTER_COLUMNS)
    if include_blob:
        cols += ", receipt_json"
    sql = (
        f"SELECT {cols} FROM receipt_index{where}{cursor_clause} "
        f"ORDER BY {sort} {direction}, source_rowid {direction} LIMIT ?"
    )
    params = params + [int(limit)]

    idx = connect(index_path)
    try:
        rows = idx.execute(sql, params).fetchall()
    finally:
        idx.close()

    pointers = [dict(r) for r in rows]
    next_cursor = None
    if len(pointers) == int(limit) and pointers:
        last = pointers[-1]
        next_cursor = _encode_cursor(str(last[sort]), int(last["source_rowid"]))
    return {"pointers": pointers, "next_cursor": next_cursor}


def aggregate(
    index_path: _PathLike, *,
    scenario=None, framework=None, org=None, ts_from=None, ts_to=None,
) -> dict:
    """Per-``enforcement_state`` counts via one GROUP BY over the filtered set (REQ-11).

    A non-null ``org`` scopes the counts to one tenant (legacy NULL-org rows excluded).
    """
    where, params = _filter_sql(
        enforcement_state=None, scenario=scenario, framework=framework,
        ts_from=ts_from, ts_to=ts_to, org=org,
    )
    sql = (
        f"SELECT enforcement_state, COUNT(*) AS c FROM receipt_index{where} "
        f"GROUP BY enforcement_state"
    )
    idx = connect(index_path)
    try:
        rows = idx.execute(sql, params).fetchall()
    finally:
        idx.close()
    out = {s: 0 for s in _ENFORCEMENT_STATES}
    for r in rows:
        out[r["enforcement_state"]] = r["c"]
    return out


def aggregate_by_org(
    index_path: _PathLike, *,
    scenario=None, framework=None, ts_from=None, ts_to=None,
) -> dict:
    """Per-tenant ``enforcement_state`` counts (WQ-PILOT-31).

    One ``GROUP BY org, enforcement_state`` over the filtered set. Returns a
    ``{org: {enforcement_state: count, ...}, ...}`` map. Legacy NULL-org rows
    group under a distinct ``"(unassigned)"`` bucket, never folded into a real
    tenant. ``org`` is NOT a filter here (the point is the per-tenant breakdown).
    """
    where, params = _filter_sql(
        enforcement_state=None, scenario=scenario, framework=framework,
        ts_from=ts_from, ts_to=ts_to, org=None,
    )
    sql = (
        f"SELECT org, enforcement_state, COUNT(*) AS c FROM receipt_index{where} "
        f"GROUP BY org, enforcement_state"
    )
    idx = connect(index_path)
    try:
        rows = idx.execute(sql, params).fetchall()
    finally:
        idx.close()
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        bucket = r["org"] if r["org"] is not None else "(unassigned)"
        out.setdefault(bucket, {s: 0 for s in _ENFORCEMENT_STATES})
        out[bucket][r["enforcement_state"]] = r["c"]
    return out


def export(index_path: _PathLike, *, fmt="json", **filters) -> Iterator[bytes]:
    """Stream the full receipt_json for the filtered set (REQ-12).

    Yields ``bytes`` chunks, never materializing the whole set — backed by a
    server-side cursor over ``receipt_index.receipt_json`` (the byte-identical
    blob). ``fmt`` in {json, csv}. Accepts the same filters as ``query``.
    """
    if fmt not in ("json", "csv"):
        raise IndexQueryError("fmt must be 'json' or 'csv'")
    where, params = _filter_sql(
        enforcement_state=filters.get("enforcement_state"),
        scenario=filters.get("scenario"),
        framework=filters.get("framework"),
        ts_from=filters.get("ts_from"),
        ts_to=filters.get("ts_to"),
        org=filters.get("org"),
    )
    sql = (
        f"SELECT receipt_json FROM receipt_index{where} "
        f"ORDER BY timestamp ASC, source_rowid ASC"
    )

    idx = connect(index_path)
    try:
        cur = idx.execute(sql, params)
        if fmt == "json":
            yield from _stream_json(cur)
        else:
            yield from _stream_csv(cur)
    finally:
        idx.close()


def _stream_json(cursor) -> Iterator[bytes]:
    yield b"["
    first = True
    for row in cursor:
        sep = b"" if first else b","
        first = False
        yield sep + row["receipt_json"].encode("utf-8")
    yield b"]"


def _stream_csv(cursor) -> Iterator[bytes]:
    from src.protocols.runtime.pilot.receipt import CANONICAL_FIELD_ORDER

    header_buf = io.StringIO()
    csv.writer(header_buf).writerow(CANONICAL_FIELD_ORDER)
    yield header_buf.getvalue().encode("utf-8")
    for row in cursor:
        receipt = json.loads(row["receipt_json"])
        buf = io.StringIO()
        csv.writer(buf).writerow([receipt.get(k) for k in CANONICAL_FIELD_ORDER])
        yield buf.getvalue().encode("utf-8")
