"""WQ-UNI-3381 tests: SMCR Senior Manager + UK GDPR Article 22 Coverage."""
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.governance.smcr_article22 import (
    SmcrDesignation, Article22Designation,
    SmcrCoverageGap, SmcrResolutionResult,
    SmcrArticle22Registry,
)


class TestSmcrDesignation:
    def test_to_dict(self):
        d = SmcrDesignation(
            actor_id="user-1",
            smf_function_code="SMF1",
            senior_manager_identity="Alice Smith",
            prescribed_responsibilities="Overall responsibility for AI governance",
            statement_of_responsibilities_ref="SoR-2026-001",
            org_id="org-fca-001",
        )
        data = d.to_dict()
        assert data["actor_id"] == "user-1"
        assert data["smf_function_code"] == "SMF1"
        assert data["senior_manager_identity"] == "Alice Smith"
        assert data["is_designated"] is True


class TestArticle22Designation:
    def test_to_dict(self):
        d = Article22Designation(
            reviewer_actor_id="reviewer-1",
            decision_system_id="ds-001",
            decision_system_name="Credit Scoring System",
            legal_or_similar_effect=True,
            human_intervention_authority="Alice Smith (SMF1)",
            transparency_notice_ref="TN-2026-001",
            data_subject_rights_path="https://org.example.com/dsr",
            org_id="org-fca-001",
        )
        data = d.to_dict()
        assert data["reviewer_actor_id"] == "reviewer-1"
        assert data["decision_system_id"] == "ds-001"
        assert data["human_intervention_authority"] == "Alice Smith (SMF1)"


class TestSmcrArticle22Registry:
    def setup_method(self):
        self.reg = SmcrArticle22Registry()

    def _now_fn(self):
        return datetime(2026, 5, 12, 12, 0, 0, tzinfo=timezone.utc)

    def test_register_smcr(self):
        d = self.reg.register_smcr(
            "user-1", "SMF1", "Alice Smith",
            prescribed_responsibilities="AI governance",
            org_id="org-fca-001",
        )
        assert d.actor_id == "user-1"
        assert d.smf_function_code == "SMF1"

    def test_register_article22(self):
        d = self.reg.register_article22(
            "reviewer-1", "ds-001", "Credit Scoring",
            legal_or_similar_effect=True,
            human_intervention_authority="Alice Smith",
            transparency_notice_ref="TN-001",
            data_subject_rights_path="/dsr",
            org_id="org-fca-001",
        )
        assert d.reviewer_actor_id == "reviewer-1"
        assert d.decision_system_id == "ds-001"

    def test_fca_pra_system_resolves_to_senior_manager(self):
        self.reg.register_smcr(
            "user-1", "SMF1", "Alice Smith",
            prescribed_responsibilities="AI governance",
            org_id="org-fca-001",
        )
        result = self.reg.resolve_smcr_for_system(
            "wf-credit-scoring", org_id="org-fca-001",
            now_fn=self._now_fn,
        )
        assert result.resolved is True
        assert result.actor_id == "user-1"
        assert "SMF1" in result.detail
        assert len(result.gaps) == 0

    def test_missing_senior_manager_creates_smcr_gap(self):
        result = self.reg.resolve_smcr_for_system(
            "wf-credit-scoring", org_id="org-fca-001",
            now_fn=self._now_fn,
        )
        assert result.resolved is False
        assert result.actor_id is None
        assert len(result.gaps) >= 1
        assert result.gaps[0].gap_type == "smcr"
        assert result.gaps[0].severity == "high"

    def test_article22_system_resolves_to_human_intervention_authority(self):
        self.reg.register_article22(
            "reviewer-1", "ds-001", "Credit Scoring",
            legal_or_similar_effect=True,
            human_intervention_authority="Alice Smith",
            transparency_notice_ref="TN-001",
            org_id="org-fca-001",
        )
        result = self.reg.resolve_article22_for_system(
            "ds-001", now_fn=self._now_fn,
        )
        assert result.resolved is True
        assert result.actor_id == "reviewer-1"

    def test_missing_transparency_notice_creates_gap(self):
        self.reg.register_article22(
            "reviewer-1", "ds-001", "Credit Scoring",
            legal_or_similar_effect=True,
            human_intervention_authority="Alice Smith",
            transparency_notice_ref="",
            data_subject_rights_path="/dsr",
            org_id="org-fca-001",
        )
        result = self.reg.resolve_article22_for_system(
            "ds-001", now_fn=self._now_fn,
        )
        assert result.resolved is True  # Designation exists
        # Should have a medium-severity gap for missing transparency notice
        gaps = [g for g in result.gaps if g.gap_type == "article22"]
        assert len(gaps) >= 1

    def test_missing_data_subject_rights_path_creates_gap(self):
        self.reg.register_article22(
            "reviewer-1", "ds-001", "Credit Scoring",
            legal_or_similar_effect=True,
            human_intervention_authority="Alice Smith",
            transparency_notice_ref="TN-001",
            data_subject_rights_path="",
            org_id="org-fca-001",
        )
        result = self.reg.resolve_article22_for_system(
            "ds-001", now_fn=self._now_fn,
        )
        gaps = [g for g in result.gaps if g.gap_type == "article22"]
        assert len(gaps) >= 1
        assert any("rights" in g.detail.lower() for g in gaps)

    def test_missing_human_intervention_authority_gap(self):
        self.reg.register_article22(
            "reviewer-1", "ds-001", "Credit Scoring",
            legal_or_similar_effect=True,
            human_intervention_authority="",
            org_id="org-fca-001",
        )
        result = self.reg.resolve_article22_for_system(
            "ds-001", now_fn=self._now_fn,
        )
        gaps = [g for g in result.gaps if g.gap_type == "article22"]
        assert len(gaps) >= 1
        assert any("intervention" in g.detail.lower() for g in gaps)

    def test_article22_no_designation_creates_gap(self):
        """Missing Article 22 designation creates UK GDPR gap."""
        result = self.reg.resolve_article22_for_system(
            "ds-nonexistent", now_fn=self._now_fn,
        )
        assert result.resolved is False
        assert len(result.gaps) == 1
        assert result.gaps[0].severity == "high"

    def test_smf_code_free_form_not_locked(self):
        """SMF function codes are free-form — not enum locked."""
        d = self.reg.register_smcr(
            "user-1", "SMF17", "Bob Smith",
            org_id="org-fca-001",
        )
        assert d.smf_function_code == "SMF17"
        # Non-standard SMF should also work
        d2 = self.reg.register_smcr(
            "user-2", "SMF-CUSTOM-001", "Carol Smith",
            org_id="org-fca-001",
        )
        assert d2.smf_function_code == "SMF-CUSTOM-001"

    def test_get_article22(self):
        self.reg.register_article22(
            "reviewer-1", "ds-001", "Credit Scoring",
            org_id="org-fca-001",
        )
        d = self.reg.get_article22("reviewer-1")
        assert d is not None
        assert d.decision_system_id == "ds-001"

    def test_get_all_smcr(self):
        self.reg.register_smcr("u1", "SMF1", "Alice", org_id="org-1")
        self.reg.register_smcr("u2", "SMF2", "Bob", org_id="org-1")
        all_smcr = self.reg.get_all_smcr()
        assert len(all_smcr) == 2

    def test_get_gaps(self):
        self.reg.resolve_smcr_for_system("wf-1", org_id="org-1",
                                          now_fn=self._now_fn)
        gaps = self.reg.get_gaps()
        assert len(gaps) == 1
        assert gaps[0].gap_type == "smcr"

    def test_article22_no_human_authority_creates_high_gap(self):
        self.reg.register_article22(
            "reviewer-1", "ds-001", "Credit Scoring",
            legal_or_similar_effect=True,
            human_intervention_authority="",
            transparency_notice_ref="TN-001",
            data_subject_rights_path="/dsr",
        )
        result = self.reg.resolve_article22_for_system(
            "ds-001", now_fn=self._now_fn,
        )
        high_gaps = [g for g in result.gaps if g.severity == "high"]
        assert len(high_gaps) >= 1

    def test_smcr_coverage_gap_to_dict(self):
        gap = SmcrCoverageGap(
            gap_type="smcr",
            system_id="wf-1",
            detail="Missing SMF designation.",
            severity="high",
            detected_at="2026-05-12T12:00:00+00:00",
        )
        d = gap.to_dict()
        assert d["gap_type"] == "smcr"
        assert d["system_id"] == "wf-1"
        assert d["severity"] == "high"

    def test_smcr_resolution_result_to_dict(self):
        gap = SmcrCoverageGap(
            gap_type="smcr",
            system_id="wf-1",
            detail="No SMCR designations.",
            severity="high",
            detected_at="2026-05-12T12:00:00+00:00",
        )
        result = SmcrResolutionResult(
            resolved=False,
            actor_id=None,
            designation_type="smcr",
            detail="No SMCR designations found.",
            gaps=[gap],
        )
        d = result.to_dict()
        assert d["resolved"] is False
        assert d["designation_type"] == "smcr"
        assert len(d["gaps"]) == 1
        assert d["gaps"][0]["gap_type"] == "smcr"

    def test_resolve_smcr_wrong_org_id(self):
        """Designation exists for org-A but system is in org-B -> gap."""
        self.reg.register_smcr(
            "user-1", "SMF1", "Alice Smith",
            org_id="org-a",
        )
        result = self.reg.resolve_smcr_for_system(
            "wf-1", org_id="org-b",
            now_fn=self._now_fn,
        )
        assert result.resolved is False
        assert len(result.gaps) >= 1
        assert any("org-b" in g.detail for g in result.gaps)

    def test_get_smcr(self):
        self.reg.register_smcr("user-1", "SMF1", "Alice", org_id="org-1")
        d = self.reg.get_smcr("user-1")
        assert d is not None
        assert d.actor_id == "user-1"
        assert d.smf_function_code == "SMF1"
        # Non-existent actor returns None
        assert self.reg.get_smcr("nonexistent") is None

    def test_get_all_article22(self):
        self.reg.register_article22("r1", "ds-1", "System 1", org_id="org-1")
        self.reg.register_article22("r2", "ds-2", "System 2", org_id="org-1")
        all_art22 = self.reg.get_all_article22()
        assert len(all_art22) == 2
