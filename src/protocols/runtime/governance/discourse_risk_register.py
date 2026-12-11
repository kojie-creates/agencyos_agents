"""WQ-UNI-3350 — Discourse Feedback Loop Risk Register.

Structured risk register covering AI-mediated public-discourse feedback
loops (e.g., AI tools citing our claims; our claims later citing AI
summaries that cited us). Entries are manually authored in v1; the
register is the read-side surface for dashboard ingestion.

Design (see ``cluster_4b_claim_honesty_unified_architect_design.md``
§3, WQ-UNI-3350, REQs 1-4):

- REQ-1: ``DiscourseRiskEntry`` dataclass with validated enums.
- REQ-2: Append-only revision store; ``update_status`` writes a NEW
  revision row, older rows immutable.
- REQ-3: ``affected_claims[]`` are cross-linked against the project's
  ``ClaimStore``; unknown ids raise ``UnknownClaimError``.
- REQ-4: ``to_dashboard_dict()`` returns a stable-key projection.

Append-only pattern mirrors
``runtime/governance/failure_log_store.py``; JSONL revision rows are
written under ``runtime_state/governance/discourse_risk_register.jsonl``
by default. The storage path is constructor-injectable for test
isolation.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from src.protocols.runtime.claims.store import (
    ClaimStore,
    UnknownClaimError,
    claim_store as _default_claim_store,
)


# ---------------------------------------------------------------------------
# Enums (REQ-1)
# ---------------------------------------------------------------------------


class LoopKind(str, Enum):
    SELF_CITATION = "self_citation"
    AI_SUMMARY_RECYCLE = "ai_summary_recycle"
    ASTROTURF_AMPLIFICATION = "astroturf_amplification"
    REGULATOR_ECHO = "regulator_echo"
    INTERNAL_BRIEFING_RECYCLE = "internal_briefing_recycle"


class Severity(str, Enum):
    LOW = "low"
    MED = "med"
    HIGH = "high"
    CRITICAL = "critical"


class EntryStatus(str, Enum):
    OPEN = "open"
    MONITORING = "monitoring"
    CLOSED = "closed"


def _coerce(enum_cls: type, value: Any) -> Any:
    """Return ``value`` as ``enum_cls`` member or raise ``ValueError``.

    The dataclass schema accepts either enum members or their string
    values for ergonomics; unknown strings raise ``ValueError`` (REQ-1).
    """
    if isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except ValueError as exc:
        allowed = ", ".join(m.value for m in enum_cls)
        raise ValueError(
            f"{enum_cls.__name__}: unknown value {value!r}; allowed: {allowed}"
        ) from exc


# ---------------------------------------------------------------------------
# Schema (REQ-1)
# ---------------------------------------------------------------------------


@dataclass
class DiscourseRiskEntry:
    entry_id: str
    created_at: datetime
    loop_kind: LoopKind
    description: str
    evidence_refs: List[str]
    severity: Severity
    affected_claims: List[str]
    mitigation: str
    status: EntryStatus
    revision: int = 1
    revision_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.entry_id:
            raise ValueError("entry_id must be non-empty")
        if not isinstance(self.created_at, datetime):
            raise ValueError("created_at must be a datetime")
        if not self.description:
            raise ValueError("description must be non-empty")
        if not self.mitigation:
            raise ValueError("mitigation must be non-empty")
        if not isinstance(self.evidence_refs, list):
            raise ValueError("evidence_refs must be a list")
        if not isinstance(self.affected_claims, list):
            raise ValueError("affected_claims must be a list")
        self.loop_kind = _coerce(LoopKind, self.loop_kind)
        self.severity = _coerce(Severity, self.severity)
        self.status = _coerce(EntryStatus, self.status)
        if self.revision_at is None:
            self.revision_at = self.created_at

    # REQ-4
    def to_dashboard_dict(self) -> Dict[str, Any]:
        """Return a stable-key projection for dashboard ingestion."""
        return {
            "entry_id": self.entry_id,
            "created_at": self.created_at.isoformat(),
            "loop_kind": self.loop_kind.value,
            "description": self.description,
            "evidence_refs": list(self.evidence_refs),
            "severity": self.severity.value,
            "affected_claims": list(self.affected_claims),
            "mitigation": self.mitigation,
            "status": self.status.value,
            "revision": self.revision,
            "revision_at": (self.revision_at or self.created_at).isoformat(),
        }

    def to_jsonl_dict(self) -> Dict[str, Any]:
        # Same shape as dashboard projection in v1; isolated method so a
        # future divergence (e.g., extra audit fields) is one edit.
        return self.to_dashboard_dict()

    @classmethod
    def from_jsonl_dict(cls, raw: Dict[str, Any]) -> "DiscourseRiskEntry":
        return cls(
            entry_id=raw["entry_id"],
            created_at=datetime.fromisoformat(raw["created_at"]),
            loop_kind=raw["loop_kind"],
            description=raw["description"],
            evidence_refs=list(raw.get("evidence_refs", [])),
            severity=raw["severity"],
            affected_claims=list(raw.get("affected_claims", [])),
            mitigation=raw["mitigation"],
            status=raw["status"],
            revision=int(raw.get("revision", 1)),
            revision_at=datetime.fromisoformat(raw["revision_at"])
            if raw.get("revision_at")
            else None,
        )


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class EntryNotFoundError(KeyError):
    """Raised when an entry_id is not present in the register."""


# ---------------------------------------------------------------------------
# Store (REQ-2, REQ-3)
# ---------------------------------------------------------------------------


_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_PATH = (
    _PROJECT_ROOT / "runtime_state" / "governance" / "discourse_risk_register.jsonl"
)


class DiscourseRiskRegister:
    """Append-only revision store for discourse risk entries."""

    def __init__(
        self,
        storage_path: Path = _DEFAULT_PATH,
        claim_store: ClaimStore = _default_claim_store,
    ) -> None:
        self._path = Path(storage_path)
        self._claim_store = claim_store
        self._lock = threading.Lock()
        self._revisions: List[DiscourseRiskEntry] = []
        self._load()

    # ---- persistence ----

    def _load(self) -> None:
        if not self._path.exists():
            return
        with open(self._path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                raw = json.loads(line)
                self._revisions.append(DiscourseRiskEntry.from_jsonl_dict(raw))

    def _append_row(self, entry: DiscourseRiskEntry) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry.to_jsonl_dict()) + "\n")

    # ---- helpers ----

    def _validate_claims(self, affected_claims: Iterable[str]) -> None:
        for cid in affected_claims:
            if cid not in self._claim_store:
                raise UnknownClaimError(cid)

    def _latest_index(self, entry_id: str) -> int:
        for idx in range(len(self._revisions) - 1, -1, -1):
            if self._revisions[idx].entry_id == entry_id:
                return idx
        raise EntryNotFoundError(entry_id)

    # ---- public API ----

    def add_entry(
        self,
        loop_kind: Any,
        description: str,
        evidence_refs: List[str],
        severity: Any,
        affected_claims: List[str],
        mitigation: str,
        status: Any = EntryStatus.OPEN,
        entry_id: Optional[str] = None,
        created_at: Optional[datetime] = None,
    ) -> DiscourseRiskEntry:
        """Create a new entry as revision 1.

        Raises ``UnknownClaimError`` if any ``affected_claims`` id is not
        registered in the bound claim store (REQ-3).
        """
        with self._lock:
            self._validate_claims(affected_claims)
            entry = DiscourseRiskEntry(
                entry_id=entry_id or f"dre_{uuid.uuid4().hex[:16]}",
                created_at=created_at or datetime.now(timezone.utc),
                loop_kind=loop_kind,
                description=description,
                evidence_refs=list(evidence_refs),
                severity=severity,
                affected_claims=list(affected_claims),
                mitigation=mitigation,
                status=status,
                revision=1,
            )
            # Disallow re-adding an existing entry_id (would corrupt
            # revision monotonicity).
            try:
                self._latest_index(entry.entry_id)
            except EntryNotFoundError:
                pass
            else:
                raise ValueError(f"entry_id already exists: {entry.entry_id!r}")
            self._revisions.append(entry)
            self._append_row(entry)
            return entry

    def get_entry(self, entry_id: str) -> DiscourseRiskEntry:
        """Return the latest revision for ``entry_id``."""
        with self._lock:
            idx = self._latest_index(entry_id)
            return self._revisions[idx]

    def list_open(self) -> List[DiscourseRiskEntry]:
        """Return latest revisions whose status is ``open``."""
        with self._lock:
            seen: Dict[str, DiscourseRiskEntry] = {}
            for entry in self._revisions:
                seen[entry.entry_id] = entry
            return [e for e in seen.values() if e.status == EntryStatus.OPEN]

    def update_status(
        self,
        entry_id: str,
        new_status: Any,
        revision_at: Optional[datetime] = None,
    ) -> DiscourseRiskEntry:
        """Append a NEW revision with the updated status (REQ-2).

        The prior row is untouched on disk and in memory.
        """
        with self._lock:
            idx = self._latest_index(entry_id)
            prior = self._revisions[idx]
            new_entry = DiscourseRiskEntry(
                entry_id=prior.entry_id,
                created_at=prior.created_at,
                loop_kind=prior.loop_kind,
                description=prior.description,
                evidence_refs=list(prior.evidence_refs),
                severity=prior.severity,
                affected_claims=list(prior.affected_claims),
                mitigation=prior.mitigation,
                status=new_status,
                revision=prior.revision + 1,
                revision_at=revision_at or datetime.now(timezone.utc),
            )
            self._revisions.append(new_entry)
            self._append_row(new_entry)
            return new_entry

    def all_revisions(self, entry_id: str) -> List[DiscourseRiskEntry]:
        """Return every recorded revision for an entry, oldest first."""
        with self._lock:
            rows = [e for e in self._revisions if e.entry_id == entry_id]
            if not rows:
                raise EntryNotFoundError(entry_id)
            return rows
