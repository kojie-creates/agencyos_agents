"""
Pre-Dispatch EVF Gate — rejection + verdict types (WQ-UNI-295.2 §1.4, §2.1, §6.1).

Serialization note: every dataclass exposes ``to_dict()`` suitable for
audit-payload emission. ``GateVerdict`` is the ``Union[GatePass, GateReject]``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Literal, Optional, Tuple, Union


class LedgerUnavailable(Exception):
    """Raised by :class:`LedgerReader` when the ledger cannot be loaded
    or chain-verified — missing file, corrupt JSON, schema violation,
    broken chain, or public-key-registry mismatch."""


class LedgerUnsigned(Exception):
    """Raised by :class:`LedgerReader` when an entry carries an empty
    ``entry_signature`` or ``public_key``."""


@dataclass(frozen=True)
class Violation:
    """One predicate failure against a genesis invariant."""

    invariant_id: str
    predicate_kind: str
    violation_class: str
    violation_detail: str
    evidence_excerpt: Optional[str] = None
    violation_location: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "invariant_id": self.invariant_id,
            "predicate_kind": self.predicate_kind,
            "violation_class": self.violation_class,
            "violation_detail": self.violation_detail,
            "evidence_excerpt": self.evidence_excerpt,
            "violation_location": self.violation_location,
        }


@dataclass(frozen=True)
class GatePass:
    """Gate verdict — brief satisfied all evaluated invariants."""

    brief_id: str
    evaluated_invariants: Tuple[str, ...]
    audit_event_id: str
    evaluated_at: str
    decision: Literal["pass"] = "pass"
    violations: Tuple[Violation, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "brief_id": self.brief_id,
            "decision": self.decision,
            "evaluated_invariants": list(self.evaluated_invariants),
            "audit_event_id": self.audit_event_id,
            "evaluated_at": self.evaluated_at,
            "violations": [v.to_dict() for v in self.violations],
        }


@dataclass(frozen=True)
class GateReject:
    """Gate verdict — brief violated one or more evaluated invariants."""

    brief_id: str
    violations: Tuple[Violation, ...]
    evaluated_invariants: Tuple[str, ...]
    audit_event_id: str
    evaluated_at: str
    decision: Literal["reject"] = "reject"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "brief_id": self.brief_id,
            "decision": self.decision,
            "evaluated_invariants": list(self.evaluated_invariants),
            "audit_event_id": self.audit_event_id,
            "evaluated_at": self.evaluated_at,
            "violations": [v.to_dict() for v in self.violations],
        }


GateVerdict = Union[GatePass, GateReject]
