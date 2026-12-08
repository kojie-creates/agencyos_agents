"""Evidence bundle schema — WQ-UNI-3236 (MOCK-BR-002 §2).

EvidenceBundle is the primary audit-ready packaging unit. Each bundle carries:
  - A manifest snapshot (control attestations + requirement status)
  - Enforcement records (violations from ComplianceMonitor)
  - An executive summary (if available)
  - An audit trail of what was included and when
  - A SHA-256 hash chain for tamper evidence

Usage::

    bundle = EvidenceBundle(
        bundle_id="bundle-001",
        generated_at="2026-05-05T00:00:00Z",
        org_id="org-123",
        framework_id="SOC2_TSC",
        window_start="2026-02-04T00:00:00Z",
        window_end="2026-05-05T00:00:00Z",
        manifest={...},
        enforcement_records=[...],
        executive_summary={...},
        audit_trail=[...],
        hash_chain="...",
    )
    data = bundle.as_dict()
    assert bundle.verify_integrity()
"""
from __future__ import annotations

import hashlib

# REQ-3368-002: 7 evidence states, no silent coercion to "verified"
EVIDENCE_STATES: frozenset[str] = frozenset({
    "verified",
    "unavailable",
    "redacted",
    "stale",
    "disputed",
    "incomplete",
    "failed",
})
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvidenceBundle:
    """Audit-ready evidence bundle with tamper-evident hash chain.

    Attributes:
        bundle_id:          Unique bundle identifier.
        generated_at:       ISO8601 UTC generation timestamp.
        org_id:             Tenant organisation identifier.
        framework_id:       Compliance framework identifier (e.g. "SOC2_TSC").
        window_start:       ISO8601 UTC start of reporting window.
        window_end:         ISO8601 UTC end of reporting window.
        manifest:           EvidenceManifest.as_dict() snapshot.
        enforcement_records: List of violation summaries from ComplianceMonitor.
        executive_summary:  Optional ExecutiveSummaryReport dict.
        audit_trail:        Timestamped log of what was included in the bundle.
        hash_chain:         SHA-256 hex digest of all content for tamper evidence.
        schema_version:     Schema version string.
    """

    bundle_id: str
    generated_at: str
    org_id: str
    framework_id: str
    window_start: str
    window_end: str
    manifest: dict
    enforcement_records: list[dict]
    executive_summary: dict | None = None
    audit_trail: list[dict] = field(default_factory=list)
    trust_receipts: list[dict] = field(default_factory=list)
    # -- WQ-UNI-3334: integrity posture and T/C/A summary --
    integrity_posture: dict | None = None
    tca_summary: dict | None = None
    # -- WQ-UNI-3340: mode-split separation --
    evaluated_not_enforced: list[dict] = field(default_factory=list)
    warn_controls: list[dict] = field(default_factory=list)
    # -- WQ-VIO-101: remediation section --
    remediation_section: list[dict] = field(default_factory=list)
    hash_chain: str = ""
    schema_version: str = "1.1"

    def as_dict(self) -> dict[str, Any]:
        """Full serialisation to a JSON-compatible dict."""
        return {
            "bundle_id": self.bundle_id,
            "generated_at": self.generated_at,
            "org_id": self.org_id,
            "framework_id": self.framework_id,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "schema_version": self.schema_version,
            "manifest": self.manifest,
            "enforcement_records": self.enforcement_records,
            "executive_summary": self.executive_summary,
            "audit_trail": self.audit_trail,
            "trust_receipts": self.trust_receipts,
            "integrity_posture": self.integrity_posture,
            "tca_summary": self.tca_summary,
            "evaluated_not_enforced": self.evaluated_not_enforced,
            "warn_controls": self.warn_controls,
            "remediation_section": self.remediation_section,
            "hash_chain": self.hash_chain,
        }

    def verify_integrity(self) -> bool:
        """Recompute SHA-256 hash over content and compare to stored hash_chain.

        Returns True if the recomputed hash matches hash_chain, False otherwise.
        This detects any tampering with the bundle content after generation.
        """
        expected = _compute_bundle_hash(
            bundle_id=self.bundle_id,
            generated_at=self.generated_at,
            org_id=self.org_id,
            framework_id=self.framework_id,
            window_start=self.window_start,
            window_end=self.window_end,
            manifest=self.manifest,
            enforcement_records=self.enforcement_records,
            executive_summary=self.executive_summary,
            audit_trail=self.audit_trail,
            trust_receipts=self.trust_receipts,
            integrity_posture=self.integrity_posture,
            tca_summary=self.tca_summary,
            evaluated_not_enforced=self.evaluated_not_enforced,
            warn_controls=self.warn_controls,
            remediation_section=self.remediation_section,
        )
        return expected == self.hash_chain


def _compute_bundle_hash(
    bundle_id: str,
    generated_at: str,
    org_id: str,
    framework_id: str,
    window_start: str,
    window_end: str,
    manifest: dict,
    enforcement_records: list[dict],
    executive_summary: dict | None,
    audit_trail: list[dict],
    trust_receipts: list[dict] | None = None,
    integrity_posture: dict | None = None,
    tca_summary: dict | None = None,
    evaluated_not_enforced: list[dict] | None = None,
    warn_controls: list[dict] | None = None,
    remediation_section: list[dict] | None = None,
) -> str:
    """Compute SHA-256 hex digest of deterministic bundle content.

    Uses sorted keys and canonical JSON serialisation so the same content
    always produces the same hash regardless of dict insertion order.

    Posture fields (integrity_posture, tca_summary) are included in the hash
    when present, preserving backward compatibility for bundles without them.
    """
    payload = {
        "bundle_id": bundle_id,
        "generated_at": generated_at,
        "org_id": org_id,
        "framework_id": framework_id,
        "window_start": window_start,
        "window_end": window_end,
        "manifest": _sorted(manifest),
        "enforcement_records": [_sorted(r) for r in enforcement_records],
        "executive_summary": _sorted(executive_summary) if executive_summary else None,
        "audit_trail": [_sorted(e) for e in audit_trail],
    }
    # Only include trust_receipts when non-empty to preserve backward-compatible hash
    if trust_receipts:
        payload["trust_receipts"] = [_sorted(r) for r in trust_receipts]
    # Only include posture fields when present — backward compatible
    if integrity_posture is not None:
        payload["integrity_posture"] = _sorted(integrity_posture)
    if tca_summary is not None:
        payload["tca_summary"] = _sorted(tca_summary)
    # Only include mode-split fields when present — backward compatible
    if evaluated_not_enforced:
        payload["evaluated_not_enforced"] = [_sorted(r) for r in evaluated_not_enforced]
    if warn_controls:
        payload["warn_controls"] = [_sorted(r) for r in warn_controls]
    if remediation_section:
        payload["remediation_section"] = [_sorted(r) for r in remediation_section]
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_integrity_posture(
    trust_receipts: list[dict],
    audit_trail: list[dict],
) -> dict:
    """Build integrity posture summary for an evidence bundle.

    Summarises:
      - trust receipt inclusion/skip/fail counts
      - unknown and disputed provenance counts
      - observe / warn / gate mode counts
      - degraded coverage flags
      - unresolved gaps/conflicts
      - provider skipped/failed conditions

    Args:
        trust_receipts: List of trust receipt dicts (from for_export()).
        audit_trail: List of audit trail event dicts.

    Returns:
        Dict with posture summary fields.
    """
    total_receipts = len(trust_receipts)

    # Count by mode
    observe_count = sum(
        1 for r in trust_receipts if r.get("mode") == "observe"
    )
    warn_count = sum(
        1 for r in trust_receipts if r.get("mode") == "warn"
    )
    gate_count = sum(
        1 for r in trust_receipts if r.get("mode") == "gate"
    )

    # Count unknown/disputed origins
    unknown_origin = sum(
        1 for r in trust_receipts
        if r.get("boundary_state") == "unknown"
    )
    disputed_origin = sum(
        1 for r in trust_receipts
        if any(
            k in r for k in ("contestation_status",)
        ) and r.get("contestation_status") not in (None, "unknown")
    )

    # -- WQ-UNI-3347: unknown/insufficient outcome counts --
    outcome_reasons: dict[str, int] = {}
    for r in trust_receipts:
        reason = r.get("outcome_reason")
        if reason:
            outcome_reasons[reason] = outcome_reasons.get(reason, 0) + 1

    # Count overdue observe
    overdue_observe = sum(
        1 for r in trust_receipts if r.get("overdue_observe") is True
    )

    # Degraded coverage: any delivery_confirmed=False for warn mode
    degraded_warn = sum(
        1 for r in trust_receipts
        if r.get("mode") == "warn" and r.get("delivery_confirmed") is False
    )

    # Provider status from audit trail
    provider_skipped = 0
    provider_failed = 0
    for event in audit_trail:
        reason = event.get("reason", "")
        evt = event.get("event", "")
        if "skipped" in evt:
            provider_skipped += 1
        if "skipped" in evt and "failed" in reason:
            provider_failed += 1

    # -- WQ-UNI-3375: Reviewer calibration posture --
    calibration_stale = sum(
        1 for r in trust_receipts
        if r.get("reviewer_calibration_status") == "stale"
    )
    calibration_unknown = sum(
        1 for r in trust_receipts
        if r.get("reviewer_calibration_status") == "unknown"
    )
    calibration_out_of_scope = sum(
        1 for r in trust_receipts
        if r.get("reviewer_calibration_status") == "out_of_scope"
    )
    calibration_disputed = sum(
        1 for r in trust_receipts
        if r.get("reviewer_calibration_status") == "disputed"
    )
    calibration_recalibration = sum(
        1 for r in trust_receipts
        if r.get("reviewer_calibration_status") == "recalibration_required"
    )
    has_calibration_issue = (
        calibration_stale > 0
        or calibration_unknown > 0
        or calibration_out_of_scope > 0
        or calibration_disputed > 0
        or calibration_recalibration > 0
    )

    # -- WQ-UNI-3346: Provider visibility summary from trust receipts --
    provider_modes: dict[str, int] = {}
    provider_ceilings: dict[str, int] = {}
    providers_with_blind_spots = 0
    for r in trust_receipts:
        pv = r.get("provider_visibility") or {}
        if not pv.get("provider_id"):
            continue
        pid = pv["provider_id"]
        mode = pv.get("mode", "unknown")
        provider_modes[mode] = provider_modes.get(mode, 0) + 1
        ceiling = pv.get("visibility_ceiling", "unknown")
        provider_ceilings[ceiling] = provider_ceilings.get(ceiling, 0) + 1
        if pv.get("blind_spots"):
            providers_with_blind_spots += 1

    return {
        "total_trust_receipts": total_receipts,
        "mode_counts": {
            "observe": observe_count,
            "warn": warn_count,
            "gate": gate_count,
        },
        "unknown_origin_count": unknown_origin,
        "disputed_count": disputed_origin,
        "overdue_observe_count": overdue_observe,
        "degraded_warn_count": degraded_warn,
        "provider_events": {
            "skipped": provider_skipped,
            "failed": provider_failed,
        },
        "outcome_reasons": outcome_reasons,
        "provider_visibility_summary": {
            "provider_modes": provider_modes,
            "visibility_ceilings": provider_ceilings,
            "providers_with_blind_spots": providers_with_blind_spots,
        },
        "has_unknown_provenance": unknown_origin > 0,
        "has_disputed_provenance": disputed_origin > 0,
        "has_degraded_coverage": degraded_warn > 0 or overdue_observe > 0,
        "has_unknown_outcome": len(outcome_reasons) > 0,
        "reviewer_calibration": {
            "stale_count": calibration_stale,
            "unknown_count": calibration_unknown,
            "out_of_scope_count": calibration_out_of_scope,
            "disputed_count": calibration_disputed,
            "recalibration_required_count": calibration_recalibration,
            "has_calibration_issue": has_calibration_issue,
        },
    }


def build_tca_summary(
    trust_receipts: list[dict],
) -> dict:
    """Build truth/consent/accountability summary from trust receipts.

    Args:
        trust_receipts: List of trust receipt dicts (from for_export()).

    Returns:
        Dict with T/C/A summary counts.
    """
    total = len(trust_receipts)
    with_truth = sum(1 for r in trust_receipts if r.get("truth_record_hash"))
    with_consent = sum(1 for r in trust_receipts if r.get("consent_record_hash"))
    with_accountability = sum(
        1 for r in trust_receipts if r.get("accountability_hash")
    )
    with_evidence_bundle = sum(
        1 for r in trust_receipts if r.get("evidence_bundle_hash")
    )

    return {
        "total_receipts": total,
        "with_truth_record": with_truth,
        "with_consent_record": with_consent,
        "with_accountability_binding": with_accountability,
        "with_evidence_bundle_link": with_evidence_bundle,
        "truth_coverage_pct": round(with_truth / total * 100, 1) if total else 0.0,
        "consent_coverage_pct": round(with_consent / total * 100, 1) if total else 0.0,
        "accountability_coverage_pct": round(with_accountability / total * 100, 1) if total else 0.0,
    }


_ENFORCEMENT_ENTITLEMENTS = frozenset({
    "blocked", "prevented", "enforced", "compliant-by-enforcement",
})


def validate_mode_split(trust_receipts: list[dict]) -> None:
    """Validate that trust receipt modes are not collapsed.

    Raises ValueError if:
      - An observe-mode receipt claims enforcement entitlements.
      - A warn-mode receipt claims enforcement entitlements without
        delivery_confirmed.
      - Mixed observe+gate receipts exist for the same decision_id
        without explicit mode separation.

    This prevents bundles from presenting observe/warn controls as
    enforced when they were only evaluated.
    """
    for r in trust_receipts:
        mode = r.get("mode", "observe")
        entitlements = set(r.get("claim_entitlements") or [])
        enforcement_claims = entitlements & _ENFORCEMENT_ENTITLEMENTS

        if not enforcement_claims:
            continue

        if mode == "observe":
            raise ValueError(
                f"Observe-mode receipt {r.get('receipt_id', '?')} claims "
                f"enforcement entitlements: {sorted(enforcement_claims)}. "
                "Observe-only controls must go to evaluated_not_enforced."
            )

        if mode == "warn" and not r.get("delivery_confirmed"):
            raise ValueError(
                f"Warn-mode receipt {r.get('receipt_id', '?')} claims "
                f"enforcement entitlements {sorted(enforcement_claims)} "
                "but delivery_confirmed is False."
            )

    # Check for mixed-mode decisions (same decision_id has both observe + gate)
    decisions: dict[str, set[str]] = {}
    for r in trust_receipts:
        did = r.get("decision_id")
        if did:
            mode_set = decisions.setdefault(did, set())
            mode_set.add(r.get("mode", "observe"))

    for did, modes in decisions.items():
        if "observe" in modes and "gate" in modes:
            raise ValueError(
                f"Mixed observe+gate receipts for decision {did}. "
                "Controls backed by both observe and gate receipts must "
                "be explicitly separated into enforced and evaluated sections."
            )


def _categorize_receipts_by_mode(
    trust_receipts: list[dict],
) -> tuple[list[dict], list[dict], list[dict]]:
    """Split trust receipts into observe, warn, and gate lists.

    Returns:
        Tuple of (observe_receipts, warn_receipts, gate_receipts).
    """
    observe: list[dict] = []
    warn: list[dict] = []
    gate: list[dict] = []
    for r in trust_receipts:
        mode = r.get("mode", "observe")
        if mode == "gate":
            gate.append(r)
        elif mode == "warn":
            warn.append(r)
        else:
            observe.append(r)
    return observe, warn, gate


def _sorted(obj: Any) -> Any:
    """Recursively sort dict keys for deterministic serialisation."""
    if isinstance(obj, dict):
        return {k: _sorted(v) for k, v in sorted(obj.items())}
    if isinstance(obj, list):
        return [_sorted(item) for item in obj]
    return obj


# ===========================================================================
# WQ-UNI-3368: External review packet for independent auditor verification
# ===========================================================================


@dataclass
class ExternalReviewPacket:
    """Self-contained packet for independent auditor verification.

    Carries 8 required sections + tamper-evident hash chain.  Every field maps
    to an authoritative runtime source or carries an explicit ``"unavailable"``
    state (REQ-3368-005).

    Attributes:
        metadata:                  Export id, scope, schema/generator versions.
        receipts:                  Witness receipt references and verification status.
        evidence_refs:             Evidence references with provenance states and hashes.
        outcomes:                  Decision/action outcomes with pass/fail/inconclusive.
        gaps:                      Missing, incomplete, unavailable, stale evidence.
        disputes:                  Disputed evidence with reviewer-facing explanations.
        limitations:               Scope limits, redaction reasons, unavailable systems.
        verification_instructions: Deterministic steps for independent verification.
        hash_chain:                SHA-256 hex digest for tamper evidence.
    """

    metadata: dict
    receipts: list[dict]
    evidence_refs: list[dict]
    outcomes: list[dict]
    gaps: list[dict]
    disputes: list[dict]
    limitations: list[dict]
    verification_instructions: list[dict]
    hash_chain: str = ""
    schema_version: str = "2.0"

    def as_dict(self) -> dict[str, Any]:
        return {
            "metadata": self.metadata,
            "receipts": self.receipts,
            "evidence_refs": self.evidence_refs,
            "outcomes": self.outcomes,
            "gaps": self.gaps,
            "disputes": self.disputes,
            "limitations": self.limitations,
            "verification_instructions": self.verification_instructions,
            "hash_chain": self.hash_chain,
            "schema_version": self.schema_version,
        }

    def verify_integrity(self) -> bool:
        expected = _compute_packet_hash(
            metadata=self.metadata,
            receipts=self.receipts,
            evidence_refs=self.evidence_refs,
            outcomes=self.outcomes,
            gaps=self.gaps,
            disputes=self.disputes,
            limitations=self.limitations,
            verification_instructions=self.verification_instructions,
        )
        return expected == self.hash_chain


def _compute_packet_hash(
    metadata: dict,
    receipts: list[dict],
    evidence_refs: list[dict],
    outcomes: list[dict],
    gaps: list[dict],
    disputes: list[dict],
    limitations: list[dict],
    verification_instructions: list[dict],
) -> str:
    """Compute SHA-256 hex digest over all 8 packet sections."""
    payload = {
        "metadata": _sorted(metadata),
        "receipts": [_sorted(r) for r in receipts],
        "evidence_refs": [_sorted(r) for r in evidence_refs],
        "outcomes": [_sorted(r) for r in outcomes],
        "gaps": [_sorted(r) for r in gaps],
        "disputes": [_sorted(r) for r in disputes],
        "limitations": [_sorted(r) for r in limitations],
        "verification_instructions": [_sorted(r) for r in verification_instructions],
    }
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
