"""Finding-Verification Gate (WQ-HARNESS-03).

Anti-fabrication spine of the governance harness. Every AI-reasoned finding
must pass this gate before it can enter a report. Verification re-derives the
claim from the cited evidence via injected resolvers — an independent path,
never by re-asking the producing agent.

Admissibility rules (mirroring runtime/discovery/schema.py):
  1. All dataclasses are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All timestamps are ISO8601 UTC.
  4. Fail-loud: a probe that cannot positively assert its marker returns
     COULD_NOT_CHECK — it never silently passes.

Verdict aggregation (architect design):
  any ref refuted        -> REFUTED
  else any ref unchecked -> COULD_NOT_CHECK
  all refs confirmed (>=1) -> CONFIRMED
  zero evidence refs     -> COULD_NOT_CHECK
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping


_VALID_SEVERITIES = frozenset({"critical", "high", "medium", "low"})


class VerificationVerdict(str, enum.Enum):
    """Outcome of independently re-deriving a finding's evidence.

    Values:
        confirmed       -- every cited evidence ref re-derived and matched.
        refuted         -- at least one cited evidence ref contradicts the claim.
        could_not_check -- evidence could not be independently re-derived;
                           never presented as fact, only as unconfirmed.
    """
    confirmed = "confirmed"
    refuted = "refuted"
    could_not_check = "could_not_check"


@dataclass(frozen=True)
class EvidenceRef:
    """A single re-derivable evidence citation attached to a finding.

    Fields:
        source_type    -- resolver routing key (e.g. "file", "scan", "cloud").
        source         -- where the evidence lives (path / endpoint / scan_id).
        locator        -- position within the source (line / key / hash).
        observed_value -- the value the producing agent claims to have observed.
    """
    source_type: str
    source: str
    locator: str
    observed_value: Any

    def __post_init__(self) -> None:
        for field_name in ("source_type", "source", "locator"):
            if not getattr(self, field_name):
                raise ValueError(f"{field_name} must be non-empty")

    def to_dict(self) -> dict:
        return {
            "source_type": self.source_type,
            "source": self.source,
            "locator": self.locator,
            "observed_value": self.observed_value,
        }


@dataclass(frozen=True)
class Finding:
    """An AI-reasoned governance finding awaiting verification.

    Fields:
        finding_id      -- unique identifier for this finding.
        claim           -- what the producing agent asserts.
        severity        -- one of critical/high/medium/low.
        evidence_refs   -- re-derivable citations backing the claim.
        reproduction    -- how an independent party re-derives the finding.
        producing_agent -- which agent produced it (never used to verify).
    """
    finding_id: str
    claim: str
    severity: str
    evidence_refs: tuple[EvidenceRef, ...]
    reproduction: str
    producing_agent: str

    def __post_init__(self) -> None:
        for field_name in ("finding_id", "claim", "reproduction", "producing_agent"):
            if not getattr(self, field_name):
                raise ValueError(f"{field_name} must be non-empty")
        if self.severity not in _VALID_SEVERITIES:
            raise ValueError(
                f"severity must be one of {sorted(_VALID_SEVERITIES)}, "
                f"got {self.severity!r}"
            )

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "claim": self.claim,
            "severity": self.severity,
            "evidence_refs": [r.to_dict() for r in self.evidence_refs],
            "reproduction": self.reproduction,
            "producing_agent": self.producing_agent,
        }


@dataclass(frozen=True)
class VerificationResult:
    """Outcome of verifying one finding through the gate.

    Fields:
        finding_id -- the verified finding.
        verdict    -- confirmed / refuted / could_not_check.
        check_path -- per-ref resolution outcomes (the independent method used).
        checked_at -- ISO8601 UTC timestamp of the check.
        notes      -- failure details (exception names, missing resolvers).
    """
    finding_id: str
    verdict: VerificationVerdict
    check_path: str
    checked_at: str
    notes: str

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "verdict": self.verdict.value,
            "check_path": self.check_path,
            "checked_at": self.checked_at,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class TriageResult:
    """Drop/flag partition of verified findings.

    confirmed       -- may enter the report as fact.
    refuted_dropped -- dropped from the report; retained here for logging.
    unconfirmed     -- COULD_NOT_CHECK; may appear only labelled unconfirmed.
    """
    confirmed: tuple[Finding, ...]
    refuted_dropped: tuple[Finding, ...]
    unconfirmed: tuple[Finding, ...]

    def to_dict(self) -> dict:
        return {
            "confirmed": [f.to_dict() for f in self.confirmed],
            "refuted_dropped": [f.to_dict() for f in self.refuted_dropped],
            "unconfirmed": [f.to_dict() for f in self.unconfirmed],
        }


Resolver = Callable[[EvidenceRef], Any]


def verify_finding(
    finding: Finding,
    *,
    resolvers: Mapping[str, Resolver],
) -> VerificationResult:
    """Independently re-derive a finding's evidence and return a verdict.

    For each evidence ref, the resolver registered for its source_type
    re-reads the cited source. The re-derived value is compared against the
    agent's observed_value. The producing agent is never consulted.

    A ref with no registered resolver, or whose resolver raises, is
    *unchecked* — recorded loudly in notes, never treated as confirmation.
    """
    checked_at = datetime.now(timezone.utc).isoformat()

    if not finding.evidence_refs:
        return VerificationResult(
            finding_id=finding.finding_id,
            verdict=VerificationVerdict.could_not_check,
            check_path="",
            checked_at=checked_at,
            notes="no evidence refs attached; cannot verify",
        )

    refuted = 0
    unchecked = 0
    path_parts: list[str] = []
    note_parts: list[str] = []

    for ref in finding.evidence_refs:
        label = f"{ref.source_type}:{ref.locator}"
        resolver = resolvers.get(ref.source_type)
        if resolver is None:
            unchecked += 1
            path_parts.append(f"{label} unchecked")
            note_parts.append(f"no resolver for source_type={ref.source_type!r}")
            continue
        try:
            rederived = resolver(ref)
        except Exception as exc:
            unchecked += 1
            path_parts.append(f"{label} unchecked")
            note_parts.append(f"resolver raised {type(exc).__name__}: {exc}")
            continue
        if rederived == ref.observed_value:
            path_parts.append(f"{label} confirmed")
        else:
            refuted += 1
            path_parts.append(f"{label} refuted")
            note_parts.append(
                f"{label}: re-derived value differs from observed_value"
            )

    if refuted:
        verdict = VerificationVerdict.refuted
    elif unchecked:
        verdict = VerificationVerdict.could_not_check
    else:
        verdict = VerificationVerdict.confirmed

    return VerificationResult(
        finding_id=finding.finding_id,
        verdict=verdict,
        check_path="; ".join(path_parts),
        checked_at=checked_at,
        notes="; ".join(note_parts),
    )


def triage_findings(
    *,
    findings: tuple[Finding, ...],
    results: tuple[VerificationResult, ...],
) -> TriageResult:
    """Partition verified findings per the drop/flag policy.

    CONFIRMED enters the report as fact. REFUTED is dropped (returned for
    logging). COULD_NOT_CHECK may appear only labelled unconfirmed.
    """
    if len(findings) != len(results):
        raise ValueError(
            f"findings/results length mismatch: {len(findings)} != {len(results)}"
        )
    confirmed: list[Finding] = []
    refuted: list[Finding] = []
    unconfirmed: list[Finding] = []
    for finding, result in zip(findings, results):
        if finding.finding_id != result.finding_id:
            raise ValueError(
                f"finding_id mismatch: {finding.finding_id!r} != "
                f"{result.finding_id!r}"
            )
        if result.verdict == VerificationVerdict.confirmed:
            confirmed.append(finding)
        elif result.verdict == VerificationVerdict.refuted:
            refuted.append(finding)
        else:
            unconfirmed.append(finding)
    return TriageResult(
        confirmed=tuple(confirmed),
        refuted_dropped=tuple(refuted),
        unconfirmed=tuple(unconfirmed),
    )
