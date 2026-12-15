"""WQ-UNI-3294 — Diagnostic finding schema.

REQs 3294-R1..R3, R6, R9.

Frozen dataclasses with deterministic dict round-trips.

``FindingStatus`` distinguishes:
- ``ok``       — surface checked and healthy (REQUIRES evidence_refs).
- ``degraded`` — surface checked, problem found.
- ``absent``   — surface MISSING (not checked because it does not exist).
- ``unknown``  — check could not be evaluated (e.g., raised an exception).

``absent`` and ``unknown`` are NEVER collapsed. The display contract in
``diagnostics.format_display`` renders both explicitly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class FindingStatus(str, Enum):
    """REQ 3294-R1 — 4 distinct values, never collapsed."""

    OK = "ok"
    DEGRADED = "degraded"
    ABSENT = "absent"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class DiagnosticFinding:
    """REQ 3294-R2 — single check outcome.

    REQ 3294-R9 — coverage-honesty rule: ``status == ok`` requires at least
    one entry in ``evidence_refs``. Empty evidence with ``ok`` raises
    ``ValueError`` at construction.
    """

    check_id: str
    category: str
    status: FindingStatus
    summary: str
    evidence_refs: tuple[str, ...]
    observed_at: str

    def __post_init__(self) -> None:
        if not self.check_id:
            raise ValueError("check_id required")
        if not self.category:
            raise ValueError("category required")
        if not isinstance(self.status, FindingStatus):
            raise TypeError(
                f"status must be FindingStatus, got {type(self.status).__name__}"
            )
        if not self.observed_at:
            raise ValueError("observed_at required")
        if not isinstance(self.evidence_refs, tuple):
            raise TypeError("evidence_refs must be a tuple")
        if self.status is FindingStatus.OK and len(self.evidence_refs) == 0:
            raise ValueError(
                "coverage-honesty rule (REQ 3294-R9): status=ok requires "
                "at least one evidence_refs entry"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "category": self.category,
            "status": self.status.value,
            "summary": self.summary,
            "evidence_refs": list(self.evidence_refs),
            "observed_at": self.observed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DiagnosticFinding":
        return cls(
            check_id=data["check_id"],
            category=data["category"],
            status=FindingStatus(data["status"]),
            summary=data["summary"],
            evidence_refs=tuple(data["evidence_refs"]),
            observed_at=data["observed_at"],
        )


@dataclass(frozen=True)
class DiagnosticContext:
    """REQ 3294-R6 — injectable inputs for pure checks.

    All check evaluation reads from this context. No global state, no I/O
    inside ``evaluate``.

    Field shapes (all opaque to the framework, interpreted only by checks):

    - ``policy_versions``      — Mapping[pack_id, {"version": str, "updated_at": ISO8601}]
    - ``adapters``             — Mapping[adapter_id, {"trust_level": str, "verified": bool}]
    - ``evidence_sources``     — Mapping[source_id, {"strength": str}]
    - ``dashboard_claims``     — Mapping[claim_id, {"backed_by": tuple[str, ...]}]
    - ``deployment_surfaces``  — Mapping[surface_id, {"supported": bool}]
    - ``coverage_index``       — Mapping[surface_id, tuple[str, ...]]  (which checks cover it)
    - ``now``                  — ISO8601 UTC string for observed_at stamping
    - ``staleness_budget_seconds`` — int; pack older than this counts as stale
    """

    policy_versions: dict[str, dict[str, Any]] = field(default_factory=dict)
    adapters: dict[str, dict[str, Any]] = field(default_factory=dict)
    evidence_sources: dict[str, dict[str, Any]] = field(default_factory=dict)
    dashboard_claims: dict[str, dict[str, Any]] = field(default_factory=dict)
    deployment_surfaces: dict[str, dict[str, Any]] = field(default_factory=dict)
    coverage_index: dict[str, tuple[str, ...]] = field(default_factory=dict)
    now: str = ""
    staleness_budget_seconds: int = 30 * 24 * 3600  # 30 days

    def __post_init__(self) -> None:
        if not self.now:
            raise ValueError("now required (ISO8601 UTC)")


@dataclass(frozen=True)
class DiagnosticCheck:
    """REQ 3294-R3 — pure callable shape.

    ``evaluate`` must be pure over the supplied ``DiagnosticContext`` and
    perform no I/O. The registry catches exceptions and converts them to
    ``FindingStatus.UNKNOWN`` findings (REQ 3294-R7).
    """

    check_id: str
    category: str
    description: str
    evaluate: Callable[[DiagnosticContext], DiagnosticFinding]

    def __post_init__(self) -> None:
        if not self.check_id:
            raise ValueError("check_id required")
        if not self.category:
            raise ValueError("category required")
        if not callable(self.evaluate):
            raise TypeError("evaluate must be callable")
