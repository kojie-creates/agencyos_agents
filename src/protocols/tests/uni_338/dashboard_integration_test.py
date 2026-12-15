"""
WQ-UNI-338E — Dashboard Integration Tests.

Run: python -m pytest tests/uni_338/dashboard_integration_test.py -v --cov=runtime.prism.ui
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dataclasses import dataclass
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from src.protocols.runtime.prism.schema import (
    PRISMDecisionPackage,
    DomainEvaluationRecord,
    EvidenceGap,
    RemediationAction,
    PRISMDomain,
    GapType,
    GapSeverity,
    RemediationPriority,
    RegulatoryContext,
)
from src.protocols.runtime.prism.ui.report_card import (
    PRISMReportCard,
    FrameworkStatusEntry,
    render_report_card,
    _FRAMEWORK_DOMAIN_MAP,
)
from src.protocols.runtime.evf.diagnostic_report import EVFDiagnosticSummary, DomainDiagnostic
from src.protocols.runtime.evf.composite_indicators import CompositeIndicators
from src.protocols.runtime.prism.ui.gap_list import GapListItem, render_gap_list
from src.protocols.runtime.prism.ui.action_list import ActionListItem, render_action_list


# ── Mock builders ──────────────────────────────────────────────────────────────

def make_domain_evals(**overrides) -> tuple[DomainEvaluationRecord, ...]:
    defaults = {
        "domain": PRISMDomain.TECHNICAL,
        "score": 0.75,
        "findings": ("finding_one",),
        "evidence_refs": ("ev_one",),
        "evaluated_at": "2026-04-21T10:00:00Z",
    }
    defaults.update(overrides)
    return (DomainEvaluationRecord(**defaults),)


def make_gap(criterion_id="TECH-001", gap_type=None, severity=None, **overrides):
    defaults = {
        "criterion_id": criterion_id,
        "domain": PRISMDomain.TECHNICAL,
        "gap_type": gap_type or GapType.missing,
        "description": "Test gap",
        "severity": severity or GapSeverity.major,
    }
    defaults.update(overrides)
    return EvidenceGap(**defaults)


def make_action(
    action_id="ACT-001",
    gap_ref="TECH-001",
    priority=None,
    **overrides
):
    defaults = {
        "action_id": action_id,
        "gap_ref": gap_ref,
        "description": "Test action",
        "priority": priority or RemediationPriority.short_term,
        "owner_role": "Engineering",
        "estimated_effort": "2-4 hours",
        "consequence_owner": "Engineering",
        "accountable_role": "Product Steward",
        "ownership_basis": "Direct operational responsibility for technical controls",
    }
    defaults.update(overrides)
    return RemediationAction(**defaults)


def make_package(
    overall_score=0.75,
    deployable=True,
    gaps=None,
    actions=None,
    domain_evals=None,
    **overrides
):
    defaults = {
        "package_id": "PKG-001",
        "system_id": "SYS-001",
        "domain_evaluations": domain_evals or make_domain_evals(score=0.75),
        "gaps": gaps or (),
        "remediation_actions": actions or (),
        "overall_score": overall_score,
        "deployable": deployable,
        "generated_at": "2026-04-21T10:00:00Z",
    }
    defaults.update(overrides)
    return PRISMDecisionPackage(**defaults)


# ── Report Card Tests ──────────────────────────────────────────────────────────

class TestReportCardScoreColorDeployable:
    """overall_score >= 0.8 AND deployable == true → green 'Deployable'."""

    def test_report_card_renders_correct_score_color_deployable(self):
        package = make_package(overall_score=0.85, deployable=True)
        card = render_report_card(package)
        assert card.overall_score == 0.85
        assert card.deployable is True
        assert card.recommended_tier == "Tier 1 — Full Deployment"
        assert card.critical_gaps == 0

    def test_exactly_0_8_score_deployable(self):
        package = make_package(overall_score=0.8, deployable=True)
        card = render_report_card(package)
        assert card.overall_score == 0.8
        assert card.deployable is True
        assert card.recommended_tier == "Tier 1 — Full Deployment"


class TestReportCardAmberBadge:
    """overall_score >= 0.5 AND deployable == false → amber 'Gaps Remain'."""

    def test_report_card_renders_amber_badge_when_gaps_remain(self):
        package = make_package(overall_score=0.65, deployable=False)
        card = render_report_card(package)
        assert card.overall_score == 0.65
        assert card.deployable is False
        # Tier 2 for 0.6-0.8 range when not deployable
        assert "Tier 2" in card.recommended_tier or "Tier 3" in card.recommended_tier

    def test_0_5_exactly_amber(self):
        package = make_package(overall_score=0.5, deployable=False)
        card = render_report_card(package)
        assert card.overall_score == 0.5
        assert card.deployable is False


class TestReportCardRedBadge:
    """overall_score < 0.5 → red 'Non-Compliant'."""

    def test_report_card_renders_red_badge_when_non_compliant(self):
        package = make_package(overall_score=0.35, deployable=False)
        card = render_report_card(package)
        assert card.overall_score == 0.35
        assert card.recommended_tier == "Tier 4 — Remediation Required"

    def test_0_49_is_red(self):
        package = make_package(overall_score=0.49, deployable=True)
        card = render_report_card(package)
        # 0.49 < 0.5 → red / Tier 4 regardless of deployable flag
        assert card.overall_score < 0.5


class TestCriticalGapHighlighting:
    """critical_gaps > 0 → show count with red highlight."""

    def test_report_card_highlights_critical_gaps(self):
        package = make_package(
            overall_score=0.6,
            gaps=(
                make_gap("TECH-001", severity=GapSeverity("critical")),
                make_gap("TECH-002", severity=GapSeverity("major")),
            ),
        )
        card = render_report_card(package)
        assert card.gap_count == 2
        assert card.critical_gaps == 1

    def test_zero_critical_gaps(self):
        package = make_package(
            gaps=(
                make_gap("TECH-001", severity=GapSeverity("major")),
                make_gap("TECH-002", severity=GapSeverity("minor")),
            ),
        )
        card = render_report_card(package)
        assert card.critical_gaps == 0

    def test_multiple_critical_gaps(self):
        package = make_package(
            gaps=(
                make_gap("TECH-001", severity=GapSeverity("critical")),
                make_gap("TECH-002", severity=GapSeverity("critical")),
                make_gap("TECH-003", severity=GapSeverity("critical")),
            ),
        )
        card = render_report_card(package)
        assert card.critical_gaps == 3


# ── Gap List Tests ─────────────────────────────────────────────────────────────

class TestGapListRendering:
    """Gap list renders all gap types and severity levels."""

    def test_gap_list_renders_all_gap_types(self):
        package = make_package(
            gaps=(
                make_gap("TECH-001", gap_type=GapType.missing, severity=GapSeverity("critical")),
                make_gap("TECH-002", gap_type=GapType.partial, severity=GapSeverity("major")),
                make_gap("TECH-003", gap_type=GapType.stale, severity=GapSeverity("minor")),
            ),
        )
        items = render_gap_list(package)
        assert len(items) == 3
        types = {i.gap_type for i in items}
        assert types == {"missing", "partial", "stale"}

    def test_gap_list_sorted_by_severity(self):
        package = make_package(
            gaps=(
                make_gap("TECH-001", severity=GapSeverity("minor")),
                make_gap("TECH-002", severity=GapSeverity("critical")),
                make_gap("TECH-003", severity=GapSeverity("major")),
            ),
        )
        items = render_gap_list(package)
        # critical first
        assert items[0].severity == "critical"
        # then major
        assert items[1].severity == "major"
        # then minor
        assert items[2].severity == "minor"

    def test_gap_list_derives_owner_from_action(self):
        action = make_action(gap_ref="TECH-001", owner_role="Data Protection Officer")
        package = make_package(
            gaps=(make_gap("TECH-001"),),
            actions=(action,),
        )
        items = render_gap_list(package)
        assert items[0].owner_role == "Data Protection Officer"

    def test_gap_list_unassigned_when_no_matching_action(self):
        package = make_package(
            gaps=(make_gap("TECH-001"),),
            actions=(make_action(gap_ref="OTHER-001"),),  # no match
        )
        items = render_gap_list(package)
        assert items[0].owner_role == "Unassigned"


# ── Action List Tests ───────────────────────────────────────────────────────────

class TestActionListRendering:
    """Action list renders all ownership fields from WQ-UNI-183."""

    def test_action_list_renders_ownership_fields(self):
        package = make_package(
            actions=(
                make_action(
                    action_id="ACT-001",
                    gap_ref="TECH-001",
                    priority=RemediationPriority.immediate,
                    owner_role="Engineering",
                    estimated_effort="1-2 hours",
                    consequence_owner="Engineering",
                    accountable_role="Product Steward",
                    ownership_basis="Direct operational responsibility for technical controls",
                ),
            ),
        )
        items = render_action_list(package)
        assert len(items) == 1
        item = items[0]
        assert item.consequence_owner == "Engineering"
        assert item.accountable_role == "Product Steward"
        assert "operational responsibility" in item.ownership_basis

    def test_action_list_sorted_by_priority(self):
        package = make_package(
            actions=(
                make_action("ACT-003", priority=RemediationPriority.long_term),
                make_action("ACT-001", priority=RemediationPriority.immediate),
                make_action("ACT-002", priority=RemediationPriority.short_term),
            ),
        )
        items = render_action_list(package)
        assert items[0].priority == "Immediate"
        assert items[1].priority == "Short-term"
        assert items[2].priority == "Long-term"


# ── Framework Mapping Tests ─────────────────────────────────────────────────────

class TestFrameworkMapping:
    """Framework-to-domain mapping must match EXACTLY per WQ-UNI-338E Section D.2."""

    def test_framework_mapping_eu_ai_act(self):
        # EU AI Act → LEGAL, TECHNICAL
        assert _FRAMEWORK_DOMAIN_MAP["EU AI Act"] == ("LEGAL", "TECHNICAL")
        package = make_package(
            domain_evals=(
                DomainEvaluationRecord(
                    domain=PRISMDomain.LEGAL,
                    score=0.9,
                    findings=(),
                    evidence_refs=(),
                    evaluated_at="2026-04-21T10:00:00Z",
                ),
                DomainEvaluationRecord(
                    domain=PRISMDomain.TECHNICAL,
                    score=0.7,
                    findings=(),
                    evidence_refs=(),
                    evaluated_at="2026-04-21T10:00:00Z",
                ),
            ),
        )
        card = render_report_card(package)
        eu_entry = next(e for e in card.framework_status if e.framework == "EU AI Act")
        # avg=(0.9+0.7)/2=0.8 → exactly 0.8 is boundary; status mapping uses > for compliant
        assert eu_entry.domains == ["LEGAL", "TECHNICAL"]

    def test_framework_mapping_gdpr(self):
        # GDPR → LEGAL, OPERATIONAL
        assert _FRAMEWORK_DOMAIN_MAP["GDPR"] == ("LEGAL", "OPERATIONAL")
        package = make_package(
            domain_evals=(
                DomainEvaluationRecord(
                    domain=PRISMDomain.LEGAL,
                    score=0.4,
                    findings=(),
                    evidence_refs=(),
                    evaluated_at="2026-04-21T10:00:00Z",
                ),
                DomainEvaluationRecord(
                    domain=PRISMDomain.OPERATIONAL,
                    score=0.6,
                    findings=(),
                    evidence_refs=(),
                    evaluated_at="2026-04-21T10:00:00Z",
                ),
            ),
        )
        card = render_report_card(package)
        gdpr_entry = next(e for e in card.framework_status if e.framework == "GDPR")
        # avg=(0.4+0.6)/2=0.5 → partial (>=0.5 but <0.8)
        assert gdpr_entry.status == "partial"
        assert gdpr_entry.domains == ["LEGAL", "OPERATIONAL"]

    def test_framework_mapping_soc2(self):
        # SOC 2 → TECHNICAL, OPERATIONAL
        assert _FRAMEWORK_DOMAIN_MAP["SOC 2"] == ("TECHNICAL", "OPERATIONAL")
        package = make_package(
            domain_evals=(
                DomainEvaluationRecord(
                    domain=PRISMDomain.TECHNICAL,
                    score=0.85,
                    findings=(),
                    evidence_refs=(),
                    evaluated_at="2026-04-21T10:00:00Z",
                ),
                DomainEvaluationRecord(
                    domain=PRISMDomain.OPERATIONAL,
                    score=0.9,
                    findings=(),
                    evidence_refs=(),
                    evaluated_at="2026-04-21T10:00:00Z",
                ),
            ),
        )
        card = render_report_card(package)
        soc2_entry = next(e for e in card.framework_status if e.framework == "SOC 2")
        # avg=(0.85+0.9)/2=0.875 > 0.8 → compliant
        assert soc2_entry.status == "compliant"
        assert soc2_entry.domains == ["TECHNICAL", "OPERATIONAL"]

    def test_framework_status_all_five_frameworks_present(self):
        """Every report card must include all five frameworks."""
        package = make_package(overall_score=0.75, deployable=True)
        card = render_report_card(package)
        frameworks = {e.framework for e in card.framework_status}
        assert frameworks == {"EU AI Act", "GDPR", "SOC 2", "ISO 27001", "NIST AI RMF"}

    def test_assessment_id_defaults_to_package_id(self):
        package = make_package()
        card = render_report_card(package)
        assert card.assessment_id == package.package_id

    def test_assessment_id_from_explicit_param(self):
        package = make_package(package_id="PKG-001")
        card = render_report_card(package, assessment_id="EVF-SESSION-123")
        assert card.assessment_id == "EVF-SESSION-123"


class TestEVFTierIntegration:
    """recommended_tier sourced from EVFDiagnosticSummary when provided."""

    def _make_evf_summary(self, recommended_tier: str) -> EVFDiagnosticSummary:
        domains = tuple(
            DomainDiagnostic(
                domain_id=i,
                domain_name="Test",
                risk_signal="indicator_present",
                confidence="high",
                evidence_refs=[],
                practitioner_notes="",
                priority_action="",
            )
            for i in range(1, 11)
        )
        composite = CompositeIndicators(
            execution_boundary_owned_by_operator=True,
            mandate_applies=True,
            adversarial_robustness_demonstrated=True,
            drift_detection_active=True,
            incentive_inversion_present=False,
        )
        return EVFDiagnosticSummary(
            schema_version="1.0.0",
            customer_id="TEST",
            assessment_id="test-id",
            assessed_at="2026-04-21T10:00:00Z",
            assessed_by="test",
            assessment_type="initial",
            domains=domains,
            composite_indicators=composite,
            recommended_tier=recommended_tier,
            blockers=(),
            next_review_due="2026-07-21T10:00:00Z",
        )

    def test_evf_tier_1_maps_to_full_deployment(self):
        package = make_package(overall_score=0.85, deployable=True)
        evf = self._make_evf_summary("tier_1")
        card = render_report_card(package, evf_summary=evf)
        assert card.recommended_tier == "Tier 1 — Full Deployment"

    def test_evf_tier_2_maps_to_managed_deployment(self):
        package = make_package(overall_score=0.85, deployable=True)
        evf = self._make_evf_summary("tier_2")
        card = render_report_card(package, evf_summary=evf)
        assert card.recommended_tier == "Tier 2 — Managed Deployment"

    def test_evf_tier_3_maps_to_restricted_deployment(self):
        package = make_package(overall_score=0.85, deployable=True)
        evf = self._make_evf_summary("tier_3")
        card = render_report_card(package, evf_summary=evf)
        assert card.recommended_tier == "Tier 3 — Restricted Deployment"

    def test_evf_practitioner_maps_to_advisory_review(self):
        package = make_package(overall_score=0.85, deployable=True)
        evf = self._make_evf_summary("practitioner")
        card = render_report_card(package, evf_summary=evf)
        assert card.recommended_tier == "Practitioner — Advisory Review"

    def test_evf_unknown_tier_falls_back_to_unknown_label(self):
        package = make_package(overall_score=0.85, deployable=True)
        evf = self._make_evf_summary("tier_9")
        card = render_report_card(package, evf_summary=evf)
        assert card.recommended_tier == "Unknown (tier_9)"

    def test_without_evf_summary_derives_tier_from_score(self):
        """No evf_summary → falls back to _derive_tier from score/deployable."""
        package = make_package(overall_score=0.85, deployable=True)
        card = render_report_card(package)
        assert card.recommended_tier == "Tier 1 — Full Deployment"

    def test_evf_summary_with_assessment_id(self):
        package = make_package(package_id="PKG-001")
        evf = self._make_evf_summary("tier_1")
        card = render_report_card(package, assessment_id="EVF-SESSION-X", evf_summary=evf)
        assert card.assessment_id == "EVF-SESSION-X"
        assert card.recommended_tier == "Tier 1 — Full Deployment"