"""
WQ-UNI-3464 — NIST AI RMF Per-Tenant Profiles.

Provides MaturityLevel/SubcategoryState/NistAiRmfProfile data model, gap
analysis between CURRENT and TARGET profiles, a pluggable storage adapter
(InMemoryProfileStore / SupabaseProfileStore), and audit-gap violation
emission for tenants holding a TARGET profile without a CURRENT profile
for more than 30 days.

Architect design: team/handoffs/WQ-UNI-3464_architect_design.md
"""

from __future__ import annotations

import enum
import threading
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover - import guard
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class MaturityLevel(int, enum.Enum):
    """CMMI-style maturity levels for NIST AI RMF subcategories."""

    NOT_IMPLEMENTED = 0
    PARTIAL = 1
    MANAGED = 2
    MEASURED = 3
    OPTIMIZED = 4


class ProfileType(str, enum.Enum):
    CURRENT = "CURRENT"
    TARGET = "TARGET"


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SubcategoryState:
    subcategory_id: str
    maturity: MaturityLevel
    evidence_refs: tuple[str, ...]
    owner: str
    last_assessed: datetime  # tz-aware UTC

    def to_dict(self) -> dict:
        return {
            "subcategory_id": self.subcategory_id,
            "maturity": int(self.maturity),
            "evidence_refs": list(self.evidence_refs),
            "owner": self.owner,
            "last_assessed": self.last_assessed.isoformat(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "SubcategoryState":
        return cls(
            subcategory_id=d["subcategory_id"],
            maturity=MaturityLevel(d["maturity"]),
            evidence_refs=tuple(d["evidence_refs"]),
            owner=d["owner"],
            last_assessed=datetime.fromisoformat(d["last_assessed"]),
        )


@dataclass(frozen=True)
class NistAiRmfProfile:
    profile_id: str
    tenant_id: str
    profile_type: ProfileType
    states: tuple[SubcategoryState, ...]
    author: str
    created_at: datetime
    updated_at: datetime

    def get_state(self, subcategory_id: str) -> Optional[SubcategoryState]:
        for state in self.states:
            if state.subcategory_id == subcategory_id:
                return state
        return None

    def to_dict(self) -> dict:
        return {
            "profile_id": self.profile_id,
            "tenant_id": self.tenant_id,
            "profile_type": self.profile_type.value,
            "states": [s.to_dict() for s in self.states],
            "author": self.author,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "NistAiRmfProfile":
        return cls(
            profile_id=d["profile_id"],
            tenant_id=d["tenant_id"],
            profile_type=ProfileType(d["profile_type"]),
            states=tuple(SubcategoryState.from_dict(s) for s in d["states"]),
            author=d["author"],
            created_at=datetime.fromisoformat(d["created_at"]),
            updated_at=datetime.fromisoformat(d["updated_at"]),
        )


@dataclass(frozen=True)
class Gap:
    subcategory_id: str
    current_maturity: MaturityLevel
    target_maturity: MaturityLevel
    delta: int  # target - current; positive = improvement needed


@dataclass(frozen=True)
class GapReport:
    tenant_id: str
    gaps: tuple[Gap, ...]
    computed_at: datetime


# ---------------------------------------------------------------------------
# Gap computation
# ---------------------------------------------------------------------------


def compute_gap(
    current: NistAiRmfProfile, target: NistAiRmfProfile
) -> GapReport:
    """Return ordered GapReport for subcategories in target vs current.

    Subcategories present in target but absent in current are treated as
    NOT_IMPLEMENTED. Subcategories present in current but not target are
    ignored. Only nonzero deltas are emitted. Gaps are sorted by
    subcategory_id for determinism.
    """
    if current.tenant_id != target.tenant_id:
        raise ValueError(
            f"tenant_id mismatch: current={current.tenant_id!r}, "
            f"target={target.tenant_id!r}"
        )
    if current.profile_type != ProfileType.CURRENT:
        raise ValueError(
            f"current.profile_type must be CURRENT, got {current.profile_type!r}"
        )
    if target.profile_type != ProfileType.TARGET:
        raise ValueError(
            f"target.profile_type must be TARGET, got {target.profile_type!r}"
        )

    current_map = {s.subcategory_id: s for s in current.states}
    gaps: list[Gap] = []
    for t_state in target.states:
        c_state = current_map.get(t_state.subcategory_id)
        c_maturity = (
            c_state.maturity if c_state is not None else MaturityLevel.NOT_IMPLEMENTED
        )
        delta = int(t_state.maturity) - int(c_maturity)
        if delta != 0:
            gaps.append(
                Gap(
                    subcategory_id=t_state.subcategory_id,
                    current_maturity=c_maturity,
                    target_maturity=t_state.maturity,
                    delta=delta,
                )
            )
    gaps.sort(key=lambda g: g.subcategory_id)
    return GapReport(
        tenant_id=target.tenant_id,
        gaps=tuple(gaps),
        computed_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Storage adapters
# ---------------------------------------------------------------------------


class NistProfileStore(ABC):
    @abstractmethod
    def save_profile(self, profile: NistAiRmfProfile) -> None: ...

    @abstractmethod
    def get_profile(
        self, tenant_id: str, profile_type: ProfileType
    ) -> Optional[NistAiRmfProfile]: ...

    @abstractmethod
    def list_profiles(self, tenant_id: str) -> list[NistAiRmfProfile]: ...


class InMemoryProfileStore(NistProfileStore):
    """Thread-safe in-memory store keyed by (tenant_id, profile_type)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._store: dict[tuple[str, ProfileType], NistAiRmfProfile] = {}

    def save_profile(self, profile: NistAiRmfProfile) -> None:
        with self._lock:
            self._store[(profile.tenant_id, profile.profile_type)] = profile

    def get_profile(
        self, tenant_id: str, profile_type: ProfileType
    ) -> Optional[NistAiRmfProfile]:
        with self._lock:
            return self._store.get((tenant_id, profile_type))

    def list_profiles(self, tenant_id: str) -> list[NistAiRmfProfile]:
        with self._lock:
            return [p for (t, _), p in self._store.items() if t == tenant_id]


class SupabaseProfileStore(NistProfileStore):  # pragma: no cover - requires live client
    """Supabase-backed store. Client is dependency-injected.

    Persists into `nist_ai_rmf_profiles` table (migration 012) with UPSERT
    on (tenant_id, profile_type).
    """

    TABLE = "nist_ai_rmf_profiles"

    def __init__(self, client) -> None:
        self._client = client

    def save_profile(self, profile: NistAiRmfProfile) -> None:
        row = {
            "profile_id": profile.profile_id,
            "tenant_id": profile.tenant_id,
            "profile_type": profile.profile_type.value,
            "payload": profile.to_dict(),
            "author": profile.author,
            "created_at": profile.created_at.isoformat(),
            "updated_at": profile.updated_at.isoformat(),
        }
        (
            self._client.table(self.TABLE)
            .upsert(row, on_conflict="tenant_id,profile_type")
            .execute()
        )

    def get_profile(
        self, tenant_id: str, profile_type: ProfileType
    ) -> Optional[NistAiRmfProfile]:
        resp = (
            self._client.table(self.TABLE)
            .select("payload")
            .eq("tenant_id", tenant_id)
            .eq("profile_type", profile_type.value)
            .limit(1)
            .execute()
        )
        rows = getattr(resp, "data", None) or []
        if not rows:
            return None
        return NistAiRmfProfile.from_dict(rows[0]["payload"])

    def list_profiles(self, tenant_id: str) -> list[NistAiRmfProfile]:
        resp = (
            self._client.table(self.TABLE)
            .select("payload")
            .eq("tenant_id", tenant_id)
            .execute()
        )
        rows = getattr(resp, "data", None) or []
        return [NistAiRmfProfile.from_dict(r["payload"]) for r in rows]


# ---------------------------------------------------------------------------
# Audit-gap violation
# ---------------------------------------------------------------------------


def check_audit_gap(
    store: NistProfileStore,
    tenant_id: str,
    now: datetime,
    writer: Optional["ControlViolationWriter"] = None,
) -> Optional["ControlViolationRecord"]:
    """Return ControlViolationRecord if tenant has TARGET but no CURRENT for >30d.

    Caller is responsible for invoking writer.write(...) semantics; this
    function returns the record (or None) so callers may decide how to
    persist it.
    """
    if not _CONTROL_VIOLATION_AVAILABLE:  # pragma: no cover - guarded import
        return None

    target = store.get_profile(tenant_id, ProfileType.TARGET)
    if target is None:
        return None
    current = store.get_profile(tenant_id, ProfileType.CURRENT)
    if current is not None:
        return None
    if now - target.created_at <= timedelta(days=30):
        return None

    return ControlViolationRecord(
        control_id="UCL-045",
        rule_id="nist-rmf-profile-audit-gap",
        actor_id=tenant_id,
        violation_type="nist_rmf_profile_audit_gap",
        detected_at=now.isoformat(),
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="WQ-UNI-3464 architect design §Violation Conditions",
    )


def new_profile_id() -> str:
    """Helper: generate a new profile_id (uuid4 hex)."""
    return uuid.uuid4().hex
