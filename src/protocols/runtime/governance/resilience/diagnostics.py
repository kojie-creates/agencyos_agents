"""WQ-UNI-3294 — Governance self-diagnostics registry and seed checks.

REQs 3294-R4, R5, R7, R8, R10, R11, R12.

The registry holds ``DiagnosticCheck`` instances. ``run_all`` executes every
registered check over a single ``DiagnosticContext`` and returns a
``DiagnosticReport``. Exceptions raised inside ``evaluate`` are captured and
converted to ``FindingStatus.UNKNOWN`` findings (REQ 3294-R7) — the report
never crashes.

Seed checks (REQ 3294-R5):
    - stale_policy_pack
    - missing_policy_pack
    - overtrusted_adapter
    - weak_evidence_source
    - unsupported_dashboard_claim
    - unsupported_deployment_surface
    - coverage_honesty_gap
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .diagnostic_finding import (
    DiagnosticCheck,
    DiagnosticContext,
    DiagnosticFinding,
    FindingStatus,
)
from .store import ResilienceStore, get_default_store


# ---------------------------------------------------------------------------
# REQ 3294-R4 — DiagnosticRegistry
# ---------------------------------------------------------------------------


class DiagnosticRegistry:
    """Module-level registry; duplicate ``check_id`` registration rejected."""

    def __init__(self) -> None:
        self._checks: dict[str, DiagnosticCheck] = {}

    def register_check(self, check: DiagnosticCheck) -> None:
        if check.check_id in self._checks:
            raise ValueError(
                f"duplicate check_id registration: {check.check_id}"
            )
        self._checks[check.check_id] = check

    def list_checks(self) -> tuple[DiagnosticCheck, ...]:
        # Deterministic order: by check_id.
        return tuple(self._checks[k] for k in sorted(self._checks))

    def clear(self) -> None:
        """Test-only — drop all registered checks."""
        self._checks.clear()

    def __len__(self) -> int:
        return len(self._checks)


_REGISTRY = DiagnosticRegistry()


def register_check(check: DiagnosticCheck) -> None:
    _REGISTRY.register_check(check)


def list_checks() -> tuple[DiagnosticCheck, ...]:
    return _REGISTRY.list_checks()


def clear_registry() -> None:
    """Test-only — empty the module-level registry."""
    _REGISTRY.clear()


def get_registry() -> DiagnosticRegistry:
    return _REGISTRY


# ---------------------------------------------------------------------------
# REQ 3294-R5 — seed check implementations (pure)
# ---------------------------------------------------------------------------


def _parse_iso(s: str) -> datetime:
    # Accept both "...Z" and offset form.
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    return datetime.fromisoformat(s)


def _check_stale_policy_pack(ctx: DiagnosticContext) -> DiagnosticFinding:
    now = _parse_iso(ctx.now)
    stale: list[str] = []
    refs: list[str] = []
    for pack_id, meta in sorted(ctx.policy_versions.items()):
        updated_raw = meta.get("updated_at")
        if not updated_raw:
            stale.append(f"{pack_id}:no-updated_at")
            continue
        updated = _parse_iso(updated_raw)
        age = (now - updated).total_seconds()
        refs.append(f"policy_pack:{pack_id}")
        if age > ctx.staleness_budget_seconds:
            stale.append(f"{pack_id}:{int(age)}s")
    if not ctx.policy_versions:
        return DiagnosticFinding(
            check_id="stale_policy_pack",
            category="policy",
            status=FindingStatus.ABSENT,
            summary="no policy packs registered",
            evidence_refs=(),
            observed_at=ctx.now,
        )
    if stale:
        return DiagnosticFinding(
            check_id="stale_policy_pack",
            category="policy",
            status=FindingStatus.DEGRADED,
            summary=f"stale packs: {', '.join(stale)}",
            evidence_refs=tuple(refs),
            observed_at=ctx.now,
        )
    return DiagnosticFinding(
        check_id="stale_policy_pack",
        category="policy",
        status=FindingStatus.OK,
        summary=f"all {len(ctx.policy_versions)} packs within budget",
        evidence_refs=tuple(refs),
        observed_at=ctx.now,
    )


def _check_missing_policy_pack(ctx: DiagnosticContext) -> DiagnosticFinding:
    required = {"core", "eu_ai_act"}
    present = set(ctx.policy_versions.keys())
    missing = sorted(required - present)
    if not ctx.policy_versions:
        return DiagnosticFinding(
            check_id="missing_policy_pack",
            category="policy",
            status=FindingStatus.ABSENT,
            summary="no policy pack registry available",
            evidence_refs=(),
            observed_at=ctx.now,
        )
    if missing:
        return DiagnosticFinding(
            check_id="missing_policy_pack",
            category="policy",
            status=FindingStatus.DEGRADED,
            summary=f"missing required packs: {', '.join(missing)}",
            evidence_refs=tuple(f"required:{m}" for m in missing),
            observed_at=ctx.now,
        )
    return DiagnosticFinding(
        check_id="missing_policy_pack",
        category="policy",
        status=FindingStatus.OK,
        summary="all required packs present",
        evidence_refs=tuple(f"required:{r}" for r in sorted(required)),
        observed_at=ctx.now,
    )


_HIGH_TRUST_LEVELS = {"signed", "verified", "attested"}


def _check_overtrusted_adapter(ctx: DiagnosticContext) -> DiagnosticFinding:
    if not ctx.adapters:
        return DiagnosticFinding(
            check_id="overtrusted_adapter",
            category="adapter",
            status=FindingStatus.ABSENT,
            summary="no adapters registered",
            evidence_refs=(),
            observed_at=ctx.now,
        )
    over: list[str] = []
    refs: list[str] = []
    for adapter_id, meta in sorted(ctx.adapters.items()):
        refs.append(f"adapter:{adapter_id}")
        trust = meta.get("trust_level", "")
        verified = bool(meta.get("verified", False))
        if trust in _HIGH_TRUST_LEVELS and not verified:
            over.append(adapter_id)
    if over:
        return DiagnosticFinding(
            check_id="overtrusted_adapter",
            category="adapter",
            status=FindingStatus.DEGRADED,
            summary=f"high-trust unverified adapters: {', '.join(over)}",
            evidence_refs=tuple(refs),
            observed_at=ctx.now,
        )
    return DiagnosticFinding(
        check_id="overtrusted_adapter",
        category="adapter",
        status=FindingStatus.OK,
        summary=f"{len(ctx.adapters)} adapters checked, no over-trust",
        evidence_refs=tuple(refs),
        observed_at=ctx.now,
    )


_WEAK_STRENGTHS = {"unsigned", "self_reported", "anecdotal"}


def _check_weak_evidence_source(ctx: DiagnosticContext) -> DiagnosticFinding:
    if not ctx.evidence_sources:
        return DiagnosticFinding(
            check_id="weak_evidence_source",
            category="evidence",
            status=FindingStatus.ABSENT,
            summary="no evidence sources registered",
            evidence_refs=(),
            observed_at=ctx.now,
        )
    weak: list[str] = []
    refs: list[str] = []
    for src_id, meta in sorted(ctx.evidence_sources.items()):
        refs.append(f"evidence:{src_id}")
        if meta.get("strength", "") in _WEAK_STRENGTHS:
            weak.append(src_id)
    if weak:
        return DiagnosticFinding(
            check_id="weak_evidence_source",
            category="evidence",
            status=FindingStatus.DEGRADED,
            summary=f"weak evidence sources: {', '.join(weak)}",
            evidence_refs=tuple(refs),
            observed_at=ctx.now,
        )
    return DiagnosticFinding(
        check_id="weak_evidence_source",
        category="evidence",
        status=FindingStatus.OK,
        summary=f"{len(ctx.evidence_sources)} evidence sources, all strong",
        evidence_refs=tuple(refs),
        observed_at=ctx.now,
    )


def _check_unsupported_dashboard_claim(ctx: DiagnosticContext) -> DiagnosticFinding:
    if not ctx.dashboard_claims:
        return DiagnosticFinding(
            check_id="unsupported_dashboard_claim",
            category="dashboard",
            status=FindingStatus.ABSENT,
            summary="no dashboard claims registered",
            evidence_refs=(),
            observed_at=ctx.now,
        )
    unsupported: list[str] = []
    refs: list[str] = []
    for claim_id, meta in sorted(ctx.dashboard_claims.items()):
        backed = tuple(meta.get("backed_by", ()))
        if not backed:
            unsupported.append(claim_id)
        else:
            refs.append(f"claim:{claim_id}")
    if unsupported:
        return DiagnosticFinding(
            check_id="unsupported_dashboard_claim",
            category="dashboard",
            status=FindingStatus.DEGRADED,
            summary=f"unsupported claims: {', '.join(unsupported)}",
            evidence_refs=tuple(f"claim:{c}" for c in unsupported),
            observed_at=ctx.now,
        )
    return DiagnosticFinding(
        check_id="unsupported_dashboard_claim",
        category="dashboard",
        status=FindingStatus.OK,
        summary=f"{len(ctx.dashboard_claims)} claims all backed",
        evidence_refs=tuple(refs),
        observed_at=ctx.now,
    )


def _check_unsupported_deployment_surface(
    ctx: DiagnosticContext,
) -> DiagnosticFinding:
    if not ctx.deployment_surfaces:
        return DiagnosticFinding(
            check_id="unsupported_deployment_surface",
            category="deployment",
            status=FindingStatus.ABSENT,
            summary="no deployment surfaces declared",
            evidence_refs=(),
            observed_at=ctx.now,
        )
    unsupported: list[str] = []
    refs: list[str] = []
    for surf_id, meta in sorted(ctx.deployment_surfaces.items()):
        refs.append(f"surface:{surf_id}")
        if not bool(meta.get("supported", False)):
            unsupported.append(surf_id)
    if unsupported:
        return DiagnosticFinding(
            check_id="unsupported_deployment_surface",
            category="deployment",
            status=FindingStatus.DEGRADED,
            summary=f"unsupported surfaces: {', '.join(unsupported)}",
            evidence_refs=tuple(refs),
            observed_at=ctx.now,
        )
    return DiagnosticFinding(
        check_id="unsupported_deployment_surface",
        category="deployment",
        status=FindingStatus.OK,
        summary=f"{len(ctx.deployment_surfaces)} surfaces all supported",
        evidence_refs=tuple(refs),
        observed_at=ctx.now,
    )


def _check_coverage_honesty_gap(ctx: DiagnosticContext) -> DiagnosticFinding:
    """A surface is honestly covered when at least one check_id references it.

    Surfaces are the union of deployment_surfaces keys + dashboard_claims keys.
    Uncovered surfaces drive a ``DEGRADED`` finding so we never silently claim
    coverage we do not have.
    """
    surfaces = sorted(
        set(ctx.deployment_surfaces.keys()) | set(ctx.dashboard_claims.keys())
    )
    if not surfaces:
        return DiagnosticFinding(
            check_id="coverage_honesty_gap",
            category="meta",
            status=FindingStatus.ABSENT,
            summary="no surfaces declared to measure coverage against",
            evidence_refs=(),
            observed_at=ctx.now,
        )
    uncovered: list[str] = []
    refs: list[str] = []
    for surf in surfaces:
        covering = ctx.coverage_index.get(surf, ())
        if not covering:
            uncovered.append(surf)
        else:
            refs.append(f"coverage:{surf}={','.join(covering)}")
    if uncovered:
        return DiagnosticFinding(
            check_id="coverage_honesty_gap",
            category="meta",
            status=FindingStatus.DEGRADED,
            summary=f"surfaces with no diagnostic coverage: {', '.join(uncovered)}",
            evidence_refs=tuple(f"uncovered:{s}" for s in uncovered),
            observed_at=ctx.now,
        )
    return DiagnosticFinding(
        check_id="coverage_honesty_gap",
        category="meta",
        status=FindingStatus.OK,
        summary=f"all {len(surfaces)} declared surfaces have coverage",
        evidence_refs=tuple(refs),
        observed_at=ctx.now,
    )


SEED_CHECKS: tuple[DiagnosticCheck, ...] = (
    DiagnosticCheck(
        check_id="stale_policy_pack",
        category="policy",
        description="Policy packs older than staleness_budget_seconds.",
        evaluate=_check_stale_policy_pack,
    ),
    DiagnosticCheck(
        check_id="missing_policy_pack",
        category="policy",
        description="Required policy packs (core, eu_ai_act) absent.",
        evaluate=_check_missing_policy_pack,
    ),
    DiagnosticCheck(
        check_id="overtrusted_adapter",
        category="adapter",
        description="Adapter advertises high trust_level without verification.",
        evaluate=_check_overtrusted_adapter,
    ),
    DiagnosticCheck(
        check_id="weak_evidence_source",
        category="evidence",
        description="Evidence sources marked unsigned/self_reported/anecdotal.",
        evaluate=_check_weak_evidence_source,
    ),
    DiagnosticCheck(
        check_id="unsupported_dashboard_claim",
        category="dashboard",
        description="Dashboard claims with empty backed_by.",
        evaluate=_check_unsupported_dashboard_claim,
    ),
    DiagnosticCheck(
        check_id="unsupported_deployment_surface",
        category="deployment",
        description="Deployment surfaces declared but not supported in build.",
        evaluate=_check_unsupported_deployment_surface,
    ),
    DiagnosticCheck(
        check_id="coverage_honesty_gap",
        category="meta",
        description="Declared surfaces with no diagnostic coverage_index entry.",
        evaluate=_check_coverage_honesty_gap,
    ),
)


def register_seed_checks() -> None:
    """Idempotent registration of the 7 seed checks (REQ 3294-R5)."""
    existing = {c.check_id for c in _REGISTRY.list_checks()}
    for check in SEED_CHECKS:
        if check.check_id not in existing:
            _REGISTRY.register_check(check)


# ---------------------------------------------------------------------------
# REQ 3294-R8 — DiagnosticReport
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DiagnosticReport:
    findings: tuple[DiagnosticFinding, ...]
    generated_at: str

    @property
    def total(self) -> int:
        return len(self.findings)

    @property
    def absent_count(self) -> int:
        return sum(1 for f in self.findings if f.status is FindingStatus.ABSENT)

    @property
    def unknown_count(self) -> int:
        return sum(1 for f in self.findings if f.status is FindingStatus.UNKNOWN)

    @property
    def ok_count(self) -> int:
        return sum(1 for f in self.findings if f.status is FindingStatus.OK)

    @property
    def degraded_count(self) -> int:
        return sum(1 for f in self.findings if f.status is FindingStatus.DEGRADED)

    @property
    def coverage_ratio(self) -> float:
        """ok / total_non_unknown. Returns 0.0 when denominator is 0."""
        denom = self.total - self.unknown_count
        if denom <= 0:
            return 0.0
        return self.ok_count / denom


# ---------------------------------------------------------------------------
# REQ 3294-R7 + R12 — run_all with exception capture + optional persistence
# ---------------------------------------------------------------------------


def run_all(
    *,
    context: DiagnosticContext,
    registry: DiagnosticRegistry | None = None,
    persist: bool = False,
    store: ResilienceStore | None = None,
) -> DiagnosticReport:
    reg = registry if registry is not None else _REGISTRY
    findings: list[DiagnosticFinding] = []
    for check in reg.list_checks():
        try:
            finding = check.evaluate(context)
        except Exception as exc:  # REQ 3294-R7 — capture, never crash
            finding = DiagnosticFinding(
                check_id=check.check_id,
                category=check.category,
                status=FindingStatus.UNKNOWN,
                summary=f"{type(exc).__name__}: {exc}",
                evidence_refs=(),
                observed_at=context.now,
            )
        findings.append(finding)
    report = DiagnosticReport(
        findings=tuple(findings),
        generated_at=context.now,
    )
    if persist:
        target = store if store is not None else get_default_store()
        target.append_diagnostic_report(export_audit(report))
    return report


# ---------------------------------------------------------------------------
# REQ 3294-R10 — operator display contract
# ---------------------------------------------------------------------------


def format_display(report: DiagnosticReport) -> list[dict[str, Any]]:
    """One row per finding; absent/unknown rendered explicitly, never filtered."""
    rows: list[dict[str, Any]] = []
    for f in report.findings:
        rows.append(
            {
                "category": f.category,
                "check_id": f.check_id,
                "status": f.status.value,
                "summary": f.summary,
                "evidence_refs": list(f.evidence_refs),
            }
        )
    return rows


# ---------------------------------------------------------------------------
# REQ 3294-R11 — deterministic audit export
# ---------------------------------------------------------------------------


SCHEMA_VERSION = "1"


def export_audit(report: DiagnosticReport) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": report.generated_at,
        "findings": [f.to_dict() for f in report.findings],
    }


def export_audit_json(report: DiagnosticReport) -> str:
    """Deterministic JSON serialization (sort_keys=True)."""
    return json.dumps(export_audit(report), sort_keys=True, separators=(",", ":"))


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
