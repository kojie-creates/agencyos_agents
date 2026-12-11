"""SQLite stores for the proof harness (WQ-PILOT-14).

Three stores = three files; the file boundary is the independence boundary.
Append-only: INSERT helpers only, no UPDATE/DELETE path.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Union

from src.protocols.runtime.pilot.contract import _OPTIONAL, _REQUIRED

#: Contract columns in a fixed order (required first, then optional incl. lineage_hash).
_INPUT_COLUMNS: tuple[str, ...] = tuple(_REQUIRED) + tuple(_OPTIONAL)

_INPUTS_DDL = (
    "CREATE TABLE IF NOT EXISTS governance_inputs ("
    + ", ".join(
        f"{c} INTEGER" if c == "scenario" else f"{c} TEXT" for c in _INPUT_COLUMNS
    )
    + ", PRIMARY KEY (ai_action_id))"
)
_ANSWER_KEY_DDL = (
    "CREATE TABLE IF NOT EXISTS answer_key ("
    "ai_action_id TEXT PRIMARY KEY, governance_test_type TEXT, "
    "expected_enforcement_state TEXT)"
)
_DECISIONS_DDL = (
    "CREATE TABLE IF NOT EXISTS governance_decisions ("
    "ai_action_id TEXT PRIMARY KEY, scenario INTEGER, "
    "enforcement_state TEXT, evidence_hash TEXT)"
)
_RECEIPTS_DDL = (
    "CREATE TABLE IF NOT EXISTS trust_receipts ("
    "ai_action_id TEXT PRIMARY KEY, receipt_json TEXT)"
)


def connect(path: Union[str, Path]) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_inputs(conn: sqlite3.Connection) -> None:
    conn.execute(_INPUTS_DDL)


def init_answer_key(conn: sqlite3.Connection) -> None:
    conn.execute(_ANSWER_KEY_DDL)


def init_evidence(conn: sqlite3.Connection) -> None:
    conn.execute(_DECISIONS_DDL)
    conn.execute(_RECEIPTS_DDL)


def insert_input(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    cols = ", ".join(_INPUT_COLUMNS)
    placeholders = ", ".join("?" for _ in _INPUT_COLUMNS)
    values = [row.get(c) for c in _INPUT_COLUMNS]
    conn.execute(
        f"INSERT INTO governance_inputs ({cols}) VALUES ({placeholders})", values
    )


def insert_answer(
    conn: sqlite3.Connection, ai_action_id: str, test_type: str, expected: str
) -> None:
    conn.execute(
        "INSERT INTO answer_key VALUES (?, ?, ?)", (ai_action_id, test_type, expected)
    )


def insert_decision(
    conn: sqlite3.Connection,
    ai_action_id: str,
    scenario: int,
    enforcement_state: str,
    evidence_hash: str,
) -> None:
    conn.execute(
        "INSERT INTO governance_decisions VALUES (?, ?, ?, ?)",
        (ai_action_id, scenario, enforcement_state, evidence_hash),
    )


def insert_receipt(
    conn: sqlite3.Connection, ai_action_id: str, receipt_json: str
) -> None:
    conn.execute(
        "INSERT INTO trust_receipts VALUES (?, ?)", (ai_action_id, receipt_json)
    )


def read_inputs(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    cols = ", ".join(_INPUT_COLUMNS)
    rows = conn.execute(
        f"SELECT {cols} FROM governance_inputs ORDER BY rowid"
    ).fetchall()
    return [{c: r[c] for c in _INPUT_COLUMNS} for r in rows]


def read_decisions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT ai_action_id, scenario, enforcement_state, evidence_hash "
        "FROM governance_decisions ORDER BY rowid"
    ).fetchall()
    return [dict(r) for r in rows]


def read_answer_key(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute(
        "SELECT ai_action_id, expected_enforcement_state FROM answer_key"
    ).fetchall()
    return {r["ai_action_id"]: r["expected_enforcement_state"] for r in rows}
