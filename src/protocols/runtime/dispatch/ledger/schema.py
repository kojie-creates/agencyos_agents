"""
Dispatch Invariant Ledger — entry schema (WQ-UNI-295.1).

Defines:
    DispatchInvariantLedgerEntry  — dataclass for ledger entries
    validate_entry(obj)           — JSON-schema validator
    SchemaError                   — raised on schema violation

Allowed enums:
    invariant_type ∈ {
        brief_format_structural, attestation_field, vocabulary_firewall,
        coverage_threshold, read_discipline, scope_fence,
        dispatch_completeness, meta
    }
    stratum ∈ {dispatch, runtime, witness}
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


# WQ-UNI-295.2 §5.1 — compiled regex constants for field-shape tightening.
INVARIANT_ID_PATTERN = re.compile(r"^G[0-9]+(\.[a-z0-9]+)?$|^G-meta$")
RATIONALE_LINK_PATTERN = re.compile(r"^(memory:|ticket:|artifact:)")
OPTIONAL_HEX64_PATTERN = re.compile(r"^[0-9a-f]{64}$|^$")
REQUIRED_HEX64_PATTERN = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_HEX128_PATTERN = re.compile(r"^[0-9a-f]{128}$")
ALLOWED_CREATED_BY_ROLES = frozenset({"product_steward", "architect"})


ALLOWED_INVARIANT_TYPES = frozenset(
    {
        "brief_format_structural",
        "attestation_field",
        "vocabulary_firewall",
        "coverage_threshold",
        "read_discipline",
        "scope_fence",
        "dispatch_completeness",
        "meta",
    }
)

ALLOWED_STRATA = frozenset({"dispatch", "runtime", "witness"})

# WQ-UNI-295.2 §2.5 — closed-enum of predicate kinds the Pre-Dispatch EVF
# Gate knows how to evaluate. Extending this set requires a schema bump +
# architect review + dispatch-table registration (see design §2.5).
ALLOWED_PREDICATE_KINDS = frozenset(
    {
        "must_contain_section",
        "must_contain_field",
        "must_not_contain_term",
        "must_equal_numeric",
        "must_enumerate",
    }
)

REQUIRED_FIELDS = (
    "invariant_id",
    "invariant_type",
    "stratum",
    "predicate",
    "violation_class",
    "rationale_link",
    "created_by",
    "created_at",
    "supersedes",
    "prev_hash",
    "entry_hash",
    "entry_signature",
    "public_key",
)


class SchemaError(ValueError):
    """Raised when a ledger entry fails schema validation."""


@dataclass(frozen=True)
class DispatchInvariantLedgerEntry:
    """Canonical dispatch-stratum ledger entry — immutable once constructed."""

    invariant_id: str
    invariant_type: str
    stratum: str
    predicate: Dict[str, Any]
    violation_class: str
    rationale_link: str
    created_by: Dict[str, Any]
    created_at: str
    supersedes: Optional[str] = None
    prev_hash: str = ""
    entry_hash: str = ""
    entry_signature: str = ""
    public_key: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Return a plain-dict representation suitable for JSON serialization."""
        return {
            "invariant_id": self.invariant_id,
            "invariant_type": self.invariant_type,
            "stratum": self.stratum,
            "predicate": self.predicate,
            "violation_class": self.violation_class,
            "rationale_link": self.rationale_link,
            "created_by": self.created_by,
            "created_at": self.created_at,
            "supersedes": self.supersedes,
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
            "entry_signature": self.entry_signature,
            "public_key": self.public_key,
        }


def validate_entry(obj: Dict[str, Any]) -> None:
    """
    Validate a ledger entry dict against the JSON schema.

    Raises SchemaError on any violation. Returns None on success.

    Field-shape tightening (WQ-UNI-295.2): The hex-pattern enforcement on
    ``prev_hash``, ``entry_hash``, ``entry_signature``, ``public_key``,
    and ``created_by.public_key``, plus the ``invariant_id`` /
    ``rationale_link`` patterns, was deferred from WQ-UNI-295.1 to permit
    the genesis chain to ship with unsigned placeholder bodies. That
    deferral is closed as of 295.2: entries presented to
    :func:`validate_entry` must now satisfy the full 295.1 §1.1 JSON
    schema regexes, and :meth:`DispatchLedgerStore.append_entry` refuses
    to persist any entry whose hash, signature, or public_key fields are
    empty.
    """
    if not isinstance(obj, dict):
        raise SchemaError(f"entry must be a dict, got {type(obj).__name__}")

    for fld in REQUIRED_FIELDS:
        if fld not in obj:
            raise SchemaError(f"missing required field: {fld!r}")

    invariant_id = obj["invariant_id"]
    if not isinstance(invariant_id, str) or not invariant_id:
        raise SchemaError("invariant_id must be a non-empty string")
    if not INVARIANT_ID_PATTERN.match(invariant_id):
        raise SchemaError(
            f"invariant_id {invariant_id!r} does not match required pattern "
            f"{INVARIANT_ID_PATTERN.pattern!r}"
        )

    invariant_type = obj["invariant_type"]
    if invariant_type not in ALLOWED_INVARIANT_TYPES:
        raise SchemaError(
            f"invariant_type {invariant_type!r} not in allowed set "
            f"{sorted(ALLOWED_INVARIANT_TYPES)}"
        )

    stratum = obj["stratum"]
    if stratum not in ALLOWED_STRATA:
        raise SchemaError(
            f"stratum {stratum!r} not in allowed set {sorted(ALLOWED_STRATA)}"
        )

    predicate = obj["predicate"]
    if not isinstance(predicate, dict):
        raise SchemaError("predicate must be a dict")
    if "kind" not in predicate:
        raise SchemaError("predicate must contain 'kind'")
    if "args" not in predicate:
        raise SchemaError("predicate must contain 'args'")

    if not isinstance(obj["violation_class"], str):
        raise SchemaError("violation_class must be a string")

    rationale_link = obj["rationale_link"]
    if not isinstance(rationale_link, str):
        raise SchemaError("rationale_link must be a string")
    if not RATIONALE_LINK_PATTERN.match(rationale_link):
        raise SchemaError(
            f"rationale_link {rationale_link!r} must start with one of "
            f"'memory:', 'ticket:', 'artifact:'"
        )

    created_by = obj["created_by"]
    if not isinstance(created_by, dict):
        raise SchemaError("created_by must be a dict")
    if "role" not in created_by:
        raise SchemaError("created_by must contain 'role'")
    if "public_key" not in created_by:
        raise SchemaError("created_by must contain 'public_key'")
    created_by_role = created_by["role"]
    if created_by_role not in ALLOWED_CREATED_BY_ROLES:
        raise SchemaError(
            f"created_by.role {created_by_role!r} not in allowed set "
            f"{sorted(ALLOWED_CREATED_BY_ROLES)}"
        )
    created_by_pk = created_by["public_key"]
    if not isinstance(created_by_pk, str):
        raise SchemaError("created_by.public_key must be a string")
    if not OPTIONAL_HEX64_PATTERN.match(created_by_pk):
        raise SchemaError(
            f"created_by.public_key must be 64 lowercase hex chars or empty; "
            f"got {created_by_pk!r}"
        )

    created_at = obj["created_at"]
    if not isinstance(created_at, str):
        raise SchemaError("created_at must be a string")
    try:
        datetime.fromisoformat(created_at)
    except ValueError as exc:
        raise SchemaError(
            f"created_at {created_at!r} is not ISO8601-parseable: {exc}"
        )

    supersedes = obj["supersedes"]
    if supersedes is not None:
        if not isinstance(supersedes, str):
            raise SchemaError("supersedes must be a string or None")
        if not INVARIANT_ID_PATTERN.match(supersedes):
            raise SchemaError(
                f"supersedes {supersedes!r} does not match invariant_id "
                f"pattern {INVARIANT_ID_PATTERN.pattern!r}"
            )

    for hash_field in ("prev_hash", "entry_hash", "entry_signature", "public_key"):
        if not isinstance(obj[hash_field], str):
            raise SchemaError(f"{hash_field} must be a string")

    prev_hash = obj["prev_hash"]
    if not OPTIONAL_HEX64_PATTERN.match(prev_hash):
        raise SchemaError(
            f"prev_hash must be 64 lowercase hex chars or empty; got {prev_hash!r}"
        )

    entry_hash = obj["entry_hash"]
    if not REQUIRED_HEX64_PATTERN.match(entry_hash):
        raise SchemaError(
            f"entry_hash must be 64 lowercase hex chars (non-empty); "
            f"got {entry_hash!r}"
        )

    entry_signature = obj["entry_signature"]
    if not REQUIRED_HEX128_PATTERN.match(entry_signature):
        raise SchemaError(
            f"entry_signature must be 128 lowercase hex chars (non-empty); "
            f"got {entry_signature!r}"
        )

    public_key = obj["public_key"]
    if not REQUIRED_HEX64_PATTERN.match(public_key):
        raise SchemaError(
            f"public_key must be 64 lowercase hex chars (non-empty); "
            f"got {public_key!r}"
        )
