"""WQ-UNI-3288 - Governance Uncertainty Engine.

See team/handoffs/cluster_5a_governance_intelligence_unified_architect_design.md section 3.3.

Pure function: assess_uncertainty(action, situation, *, policy_versions,
authority_chain, evidence_sources) -> UncertaintyAssessment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from .envelope import GovernedAction, max_severity
from .situation_awareness import (
    SituationClassification, Intent, RegulatoryDomain,
)
from .consequence_classifier import Severity


# Facet constants
FACET_MISSING_EVIDENCE = "missing_evidence"
FACET_STALE_POLICY = "stale_policy"
FACET_WEAK_AUTHORITY_CHAIN = "weak_authority_chain"
FACET_UNCLEAR_JURISDICTION = "unclear_jurisdiction"
FACET_MODEL_DERIVED_ONLY_PROOF = "model_derived_only_proof"

FACETS = (
    FACET_MISSING_EVIDENCE,
    FACET_STALE_POLICY,
    FACET_WEAK_AUTHORITY_CHAIN,
    FACET_UNCLEAR_JURISDICTION,
    FACET_MODEL_DERIVED_ONLY_PROOF,
)


# Required evidence kinds per regulatory domain
_REQUIRED_EVIDENCE: dict[RegulatoryDomain, frozenset[str]] = {
    RegulatoryDomain.GDPR: frozenset({"lawful_basis", "data_subject_consent_or_lia"}),
    RegulatoryDomain.UK_GDPR: frozenset({"lawful_basis", "data_subject_consent_or_lia"}),
    RegulatoryDomain.EU_AI_ACT: frozenset({"risk_classification", "technical_documentation"}),
    RegulatoryDomain.HIPAA: frozenset({"phi_authorization", "minimum_necessary"}),
    RegulatoryDomain.FCA_PRA: frozenset({"smf_designation", "consumer_duty_assessment"}),
    RegulatoryDomain.SOC2: frozenset({"control_attestation"}),
    RegulatoryDomain.EIDAS: frozenset({"qualified_signature_chain"}),
}


# Authority depth required per Intent
_REQUIRED_AUTHORITY_DEPTH: dict[Intent, int] = {
    Intent.READ: 1,
    Intent.WRITE: 2,
    Intent.DECIDE: 2,
    Intent.NOTIFY: 2,
    Intent.ESCALATE: 2,
    Intent.DELETE: 3,
    Intent.EXPORT: 3,
    Intent.CONFIGURE: 3,
    Intent.SIMULATE: 1,
    Intent.UNKNOWN: 1,
}


@dataclass(frozen=True)
class PolicyVersion:
    policy_id: str
    version: str
    expires_at: str  # ISO8601 UTC


@dataclass(frozen=True)
class EvidenceSource:
    source_id: str
    kind: str
    provenance_kind: str  # human | system | oracle | model_inference


@dataclass(frozen=True)
class UncertaintyFinding:
    facet: str
    level: Severity
    detail: str
    evidence_refs: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "facet": self.facet,
            "level": self.level.value,
            "detail": self.detail,
            "evidence_refs": list(self.evidence_refs),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "UncertaintyFinding":
        return cls(
            facet=data["facet"],
            level=Severity(data["level"]),
            detail=data["detail"],
            evidence_refs=tuple(data.get("evidence_refs", ())),
        )


@dataclass(frozen=True)
class UncertaintyAssessment:
    findings: tuple[UncertaintyFinding, ...]
    summary_level: Severity

    def to_dict(self) -> dict[str, Any]:
        return {
            "findings": [f.to_dict() for f in self.findings],
            "summary_level": self.summary_level.value,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "UncertaintyAssessment":
        return cls(
            findings=tuple(UncertaintyFinding.from_dict(f) for f in data.get("findings", ())),
            summary_level=Severity(data["summary_level"]),
        )


def _parse_iso(ts: str) -> datetime:
    s = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _staleness_severity(days_overdue: float) -> Severity:
    if days_overdue <= 7:
        return Severity.LOW
    if days_overdue <= 30:
        return Severity.MODERATE
    if days_overdue <= 90:
        return Severity.ELEVATED
    return Severity.SEVERE


def _check_missing_evidence(
    situation: SituationClassification,
    evidence_sources: Sequence[EvidenceSource],
) -> UncertaintyFinding | None:
    present_kinds = {e.kind for e in evidence_sources}
    missing: list[str] = []
    for domain in situation.regulatory_domains:
        required = _REQUIRED_EVIDENCE.get(domain, frozenset())
        for kind in sorted(required):
            if kind not in present_kinds:
                missing.append(f"{domain.value}:{kind}")
    if not missing:
        return None
    return UncertaintyFinding(
        facet=FACET_MISSING_EVIDENCE,
        level=Severity.ELEVATED if len(missing) > 1 else Severity.MODERATE,
        detail=f"missing kinds: {','.join(missing)}",
        evidence_refs=tuple(e.source_id for e in evidence_sources),
    )


def _check_stale_policy(
    action: GovernedAction,
    policy_versions: Sequence[PolicyVersion],
) -> UncertaintyFinding | None:
    if not policy_versions:
        return None
    now = _parse_iso(action.submitted_at)
    overdue: list[tuple[str, float]] = []
    for p in policy_versions:
        exp = _parse_iso(p.expires_at)
        if exp < now:
            days = (now - exp).total_seconds() / 86400.0
            overdue.append((f"{p.policy_id}@{p.version}", days))
    if not overdue:
        return None
    worst_days = max(d for _, d in overdue)
    level = _staleness_severity(worst_days)
    detail = "; ".join(f"{name}:{d:.1f}d_overdue" for name, d in overdue)
    return UncertaintyFinding(
        facet=FACET_STALE_POLICY, level=level, detail=detail,
        evidence_refs=tuple(name for name, _ in overdue),
    )


def _check_weak_authority(
    situation: SituationClassification,
    authority_chain: Sequence[str],
) -> UncertaintyFinding | None:
    required = _REQUIRED_AUTHORITY_DEPTH.get(situation.intent, 1)
    actual = len(authority_chain)
    if actual >= required:
        return None
    gap = required - actual
    if gap >= 2:
        level = Severity.SEVERE
    elif gap == 1:
        level = Severity.ELEVATED
    else:  # pragma: no cover - unreachable: gap>=1 by construction
        level = Severity.MODERATE
    return UncertaintyFinding(
        facet=FACET_WEAK_AUTHORITY_CHAIN, level=level,
        detail=f"need_depth={required} got={actual} for_intent={situation.intent.value}",
        evidence_refs=tuple(authority_chain),
    )


def _check_unclear_jurisdiction(
    situation: SituationClassification,
    evidence_sources: Sequence[EvidenceSource],
) -> UncertaintyFinding | None:
    real_domains = {d for d in situation.regulatory_domains if d != RegulatoryDomain.NONE}
    if len(real_domains) <= 1:
        return None
    has_pin = any(e.kind == "jurisdiction_pin" for e in evidence_sources)
    if has_pin:
        return None
    return UncertaintyFinding(
        facet=FACET_UNCLEAR_JURISDICTION, level=Severity.ELEVATED,
        detail=f"domains={sorted(d.value for d in real_domains)} no_pin",
        evidence_refs=(),
    )


def _check_model_only_proof(
    evidence_sources: Sequence[EvidenceSource],
) -> UncertaintyFinding | None:
    if not evidence_sources:
        return None
    if all(e.provenance_kind == "model_inference" for e in evidence_sources):
        return UncertaintyFinding(
            facet=FACET_MODEL_DERIVED_ONLY_PROOF, level=Severity.ELEVATED,
            detail="all_evidence_is_model_inference",
            evidence_refs=tuple(e.source_id for e in evidence_sources),
        )
    return None


def assess_uncertainty(
    action: GovernedAction,
    situation: SituationClassification,
    *,
    policy_versions: Sequence[PolicyVersion] = (),
    authority_chain: Sequence[str] = (),
    evidence_sources: Sequence[EvidenceSource] = (),
) -> UncertaintyAssessment:
    findings: list[UncertaintyFinding] = []
    for f in (
        _check_missing_evidence(situation, evidence_sources),
        _check_stale_policy(action, policy_versions),
        _check_weak_authority(situation, authority_chain),
        _check_unclear_jurisdiction(situation, evidence_sources),
        _check_model_only_proof(evidence_sources),
    ):
        if f is not None:
            findings.append(f)

    if not findings:
        summary = Severity.NONE
    else:
        summary = Severity(max_severity(*(f.level.value for f in findings)))
    return UncertaintyAssessment(findings=tuple(findings), summary_level=summary)
