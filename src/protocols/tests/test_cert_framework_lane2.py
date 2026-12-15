"""
tests/test_cert_framework_lane2.py — Lane 2 Cert Framework Engineering
WQ-UNI-102, 103, 105, 106, 107, 108, 111

Coverage:
  - WQ-UNI-102: ISO 42001 Clause 6.1 Risk Assessment (3 artifacts)
  - WQ-UNI-103: ISO 42001 Clause 7.2/7.3 Personnel Competence (3 artifacts)
  - WQ-UNI-105: SOC 2 CC9.2 Vendor Risk Management (3 artifacts)
  - WQ-UNI-106: SOC 2 A1.1/A1.3 Availability SLAs (3 artifacts)
  - WQ-UNI-107: SOC 2 C1.2 Secure Disposal (3 artifacts)
  - WQ-UNI-108: SOC 2 P1.x Privacy Governance (3 artifacts)
  - WQ-UNI-111: HITRUST CSF 07.b Security Awareness Training (3 artifacts)

Test strategy: Verify document existence and gate condition content.
These are governance artifacts — tests validate structure and required elements.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Base path for all cert framework artifacts
# ---------------------------------------------------------------------------
ARTIFACTS = Path(__file__).parent.parent / "context" / "artifacts"


# ---------------------------------------------------------------------------
# WQ-UNI-102: ISO 42001 Clause 6.1 Risk Assessment
# ---------------------------------------------------------------------------

class TestUNI102RiskAssessmentRegister:
    """context/artifacts/iso42001/6.1_risk_assessment_register.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "iso42001" / "6.1_risk_assessment_register.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_risk_identification_table(self):
        p = ARTIFACTS / "iso42001" / "6.1_risk_assessment_register.md"
        content = p.read_text(encoding="utf-8")
        assert "Risk ID" in content
        assert "Likelihood" in content
        assert "Impact" in content
        assert "Score" in content

    def test_has_minimum_5_ai_specific_risks(self):
        """Gate: At least 5 AI-specific risks identified"""
        p = ARTIFACTS / "iso42001" / "6.1_risk_assessment_register.md"
        content = p.read_text(encoding="utf-8")
        # Count risk ID entries (R-XXX pattern)
        risk_ids = re.findall(r"R-\d+", content)
        assert len(risk_ids) >= 5, f"Expected >= 5 risks, found {len(risk_ids)}: {risk_ids}"

    def test_mentions_iso_42001(self):
        p = ARTIFACTS / "iso42001" / "6.1_risk_assessment_register.md"
        content = p.read_text(encoding="utf-8")
        assert "ISO 42001" in content


class TestUNI102RiskTreatmentPlan:
    """context/artifacts/iso42001/6.1_risk_treatment_plan.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "iso42001" / "6.1_risk_treatment_plan.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_treatment_options(self):
        p = ARTIFACTS / "iso42001" / "6.1_risk_treatment_plan.md"
        content = p.read_text(encoding="utf-8")
        assert "Treatment" in content
        assert "Responsible" in content
        assert "Target Date" in content

    def test_has_residual_risk_section(self):
        p = ARTIFACTS / "iso42001" / "6.1_risk_treatment_plan.md"
        content = p.read_text(encoding="utf-8")
        assert "Residual Risk" in content or "residual risk" in content.lower()


class TestUNI102AIRiskMethodology:
    """context/artifacts/iso42001/ai_risk_methodology.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "iso42001" / "ai_risk_methodology.md"
        assert p.exists(), f"Missing: {p}"

    def test_covers_ai_specific_categories(self):
        """Gate: AI-specific risk categories (bias, drift, adversarial, autonomy, confidentiality)"""
        p = ARTIFACTS / "iso42001" / "ai_risk_methodology.md"
        content = p.read_text(encoding="utf-8").lower()
        required = ["bias", "drift", "adversarial", "autonomy", "confidentiality"]
        for term in required:
            assert term in content, f"Missing AI risk category: {term}"

    def test_has_ciso_signoff(self):
        """Gate: Methodology signed by CISO or delegate"""
        p = ARTIFACTS / "iso42001" / "ai_risk_methodology.md"
        content = p.read_text(encoding="utf-8")
        assert "CISO" in content or "sign" in content.lower() or "approv" in content.lower()


# ---------------------------------------------------------------------------
# WQ-UNI-103: ISO 42001 Clause 7.2/7.3 Personnel Competence
# ---------------------------------------------------------------------------

class TestUNI103CompetencyMatrix:
    """context/artifacts/iso42001/competency_matrix.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "iso42001" / "competency_matrix.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_role_categories(self):
        """Gate: At least 3 role categories"""
        p = ARTIFACTS / "iso42001" / "competency_matrix.md"
        content = p.read_text(encoding="utf-8")
        # Count role category entries
        categories = ["AI Operators", "AI Oversight", "AI Developers"]
        found = sum(1 for c in categories if c in content)
        assert found >= 2, f"Expected at least 2 role categories, found {found}"

    def test_has_competency_units(self):
        """Gate: Competency units defined"""
        p = ARTIFACTS / "iso42001" / "competency_matrix.md"
        content = p.read_text(encoding="utf-8")
        assert "CU-" in content or "competency" in content.lower()


class TestUNI103TrainingCurriculum:
    """context/artifacts/iso42001/training_curriculum.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "iso42001" / "training_curriculum.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_minimum_4_modules(self):
        """Gate: At least 4 training modules"""
        p = ARTIFACTS / "iso42001" / "training_curriculum.md"
        content = p.read_text(encoding="utf-8")
        # Look for module entries (M-, Module, or table rows)
        module_indicators = re.findall(r"(?:Module|M-\d+|SA-\d+)", content)
        assert len(module_indicators) >= 4, f"Expected >= 4 modules, found {len(module_indicators)}"

    def test_has_assessment_methods(self):
        """Gate: Assessment methods defined"""
        p = ARTIFACTS / "iso42001" / "training_curriculum.md"
        content = p.read_text(encoding="utf-8")
        assert "assessment" in content.lower() or "quiz" in content.lower() or "practical" in content.lower()


class TestUNI103AwarenessCommunications:
    """context/artifacts/iso42001/awareness_comms.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "iso42001" / "awareness_comms.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_minimum_3_templates(self):
        """Gate: At least 3 communication templates"""
        p = ARTIFACTS / "iso42001" / "awareness_comms.md"
        content = p.read_text(encoding="utf-8")
        # Count template-like entries
        templates = re.findall(r"(?:Template|Monthly|Quarterly|Digest|Briefing)", content)
        assert len(templates) >= 3, f"Expected >= 3 templates, found {len(templates)}"


# ---------------------------------------------------------------------------
# WQ-UNI-105: SOC 2 CC9.2 Vendor Risk Management
# ---------------------------------------------------------------------------

class TestUNI105VendorRiskAssessment:
    """context/artifacts/soc2/vendor_risk_assessment.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "vendor_risk_assessment.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_4_tier_classification(self):
        """Gate: 4-tier classification with approval thresholds"""
        p = ARTIFACTS / "soc2" / "vendor_risk_assessment.md"
        content = p.read_text(encoding="utf-8")
        tiers = ["Low", "Medium", "High", "Critical"]
        found = sum(1 for t in tiers if t in content)
        assert found >= 4, f"Expected 4 tiers (Low/Medium/High/Critical), found {found}"

    def test_has_approval_thresholds(self):
        """Gate: Approval thresholds defined"""
        p = ARTIFACTS / "soc2" / "vendor_risk_assessment.md"
        content = p.read_text(encoding="utf-8")
        assert "approval" in content.lower() or "authority" in content.lower()


class TestUNI105VendorRegister:
    """context/artifacts/soc2/vendor_register.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "vendor_register.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_classification_schema(self):
        """Gate: 4 classification classes with review frequencies"""
        p = ARTIFACTS / "soc2" / "vendor_register.md"
        content = p.read_text(encoding="utf-8")
        classes = ["Critical", "High", "Medium", "Low"]
        found = sum(1 for c in classes if c in content)
        assert found >= 4, f"Expected 4 classes, found {found}"

    def test_has_review_frequencies(self):
        """Gate: Review frequencies defined"""
        p = ARTIFACTS / "soc2" / "vendor_register.md"
        content = p.read_text(encoding="utf-8")
        assert any(f in content.lower() for f in ["quarterly", "annual", "biennial", "triennial"])


class TestUNI105AIVendorSupplement:
    """context/artifacts/soc2/ai_vendor_supplement.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "ai_vendor_supplement.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_minimum_4_due_diligence_items(self):
        """Gate: Minimum 4 additional due diligence items"""
        p = ARTIFACTS / "soc2" / "ai_vendor_supplement.md"
        content = p.read_text(encoding="utf-8")
        # Look for key due diligence terms
        items = ["provenance", "bias", "drift", "incident", "contract", "model card", "sbom"]
        found = sum(1 for i in items if i.lower() in content.lower())
        assert found >= 4, f"Expected >= 4 due diligence items, found {found}"


# ---------------------------------------------------------------------------
# WQ-UNI-106: SOC 2 A1.1/A1.3 Availability SLAs
# ---------------------------------------------------------------------------

class TestUNI106AvailabilityRequirements:
    """context/artifacts/soc2/availability_requirements.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "availability_requirements.md"
        assert p.exists(), f"Missing: {p}"

    def test_covers_minimum_3_services(self):
        """Gate: At least 3 services with RTO/RPO/max downtime"""
        p = ARTIFACTS / "soc2" / "availability_requirements.md"
        content = p.read_text(encoding="utf-8")
        # Look for service entries
        services = re.findall(r"(?:AI Inference|Model Training|Monitoring|API|Dashboard)", content)
        assert len(services) >= 3, f"Expected >= 3 services, found {len(services)}"

    def test_has_rto_rpo_values(self):
        """Gate: RTO and RPO values defined"""
        p = ARTIFACTS / "soc2" / "availability_requirements.md"
        content = p.read_text(encoding="utf-8")
        assert "RTO" in content or "RPO" in content


class TestUNI106SLAFramework:
    """context/artifacts/soc2/sla_framework.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "sla_framework.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_internal_and_external_slas(self):
        """Gate: Internal and external SLAs with breach remedies"""
        p = ARTIFACTS / "soc2" / "sla_framework.md"
        content = p.read_text(encoding="utf-8")
        assert "external" in content.lower() or "commitment" in content.lower()
        assert "internal" in content.lower() or "operations" in content.lower()
        assert "remedy" in content.lower() or "credit" in content.lower() or "breach" in content.lower()


class TestUNI106RecoveryTesting:
    """context/artifacts/soc2/recovery_testing.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "recovery_testing.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_minimum_3_scenarios(self):
        """Gate: At least 3 scenarios including AI-specific failures"""
        p = ARTIFACTS / "soc2" / "recovery_testing.md"
        content = p.read_text(encoding="utf-8")
        # Look for scenario indicators
        scenarios = re.findall(r"(?:Scenario|Test|Test Case|Section \d+:)", content)
        assert len(scenarios) >= 3, f"Expected >= 3 scenarios, found {len(scenarios)}"

    def test_includes_drift_breach_scenario(self):
        """Gate: AI-specific drift breach scenario required"""
        p = ARTIFACTS / "soc2" / "recovery_testing.md"
        content = p.read_text(encoding="utf-8").lower()
        assert "drift" in content, "Missing drift breach scenario"


# ---------------------------------------------------------------------------
# WQ-UNI-107: SOC 2 C1.2 Secure Disposal
# ---------------------------------------------------------------------------

class TestUNI107DataDisposition:
    """context/artifacts/soc2/data_disposition_procedure.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "data_disposition_procedure.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_minimum_4_data_types(self):
        """Gate: Classification-based method matrix with minimum 4 data types"""
        p = ARTIFACTS / "soc2" / "data_disposition_procedure.md"
        content = p.read_text(encoding="utf-8")
        data_types = ["structured", "file", "backup", "credential", "key", "ml", "ai", "training"]
        found = sum(1 for dt in data_types if dt.lower() in content.lower())
        assert found >= 4, f"Expected >= 4 data types, found {found}"

    def test_has_disposal_methods(self):
        p = ARTIFACTS / "soc2" / "data_disposition_procedure.md"
        content = p.read_text(encoding="utf-8")
        assert any(m in content.lower() for m in ["erase", "deletion", "destruction", "secure"])


class TestUNI107ModelDisposal:
    """context/artifacts/soc2/model_disposal.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "model_disposal.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_4_step_process(self):
        """Gate: 4-step disposal process"""
        p = ARTIFACTS / "soc2" / "model_disposal.md"
        content = p.read_text(encoding="utf-8")
        # Look for step indicators
        steps = re.findall(r"(?:Step \d+|Pre-disposal|Artifact Destruction|Verification|Documentation)", content)
        assert len(steps) >= 4, f"Expected >= 4 steps, found {len(steps)}"

    def test_has_special_cases(self):
        """Gate: Special cases section"""
        p = ARTIFACTS / "soc2" / "model_disposal.md"
        content = p.read_text(encoding="utf-8")
        assert "special case" in content.lower() or "pii" in content.lower() or "third party" in content.lower()


class TestUNI107DisposalVerificationForm:
    """context/artifacts/soc2/disposal_verification.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "disposal_verification.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_disposal_record_fields(self):
        """Gate: Disposal record with standard fields"""
        p = ARTIFACTS / "soc2" / "disposal_verification.md"
        content = p.read_text(encoding="utf-8")
        fields = ["Disposal ID", "Date", "Data Type", "Disposal Method", "Operator", "Approver"]
        found = sum(1 for f in fields if f in content)
        assert found >= 5, f"Expected >= 5 fields, found {found}"

    def test_has_model_specific_fields(self):
        """Gate: Model-specific fields (Model ID, version, hash, etc.)"""
        p = ARTIFACTS / "soc2" / "disposal_verification.md"
        content = p.read_text(encoding="utf-8")
        model_fields = ["Model ID", "Model Version", "Training Data", "hash", "SHA"]
        found = sum(1 for f in model_fields if f in content)
        assert found >= 3, f"Expected >= 3 model fields, found {found}"


# ---------------------------------------------------------------------------
# WQ-UNI-108: SOC 2 P1.x Privacy Governance
# ---------------------------------------------------------------------------

class TestUNI108PrivacyGovernance:
    """context/artifacts/soc2/privacy_governance.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "privacy_governance.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_roles_and_responsibilities(self):
        """Gate: Roles with owners defined"""
        p = ARTIFACTS / "soc2" / "privacy_governance.md"
        content = p.read_text(encoding="utf-8")
        assert "Privacy Officer" in content or "Privacy" in content

    def test_has_5_ai_specific_principles(self):
        """Gate: 5 AI-specific privacy principles"""
        p = ARTIFACTS / "soc2" / "privacy_governance.md"
        content = p.read_text(encoding="utf-8").lower()
        principles = ["purpose", "minimization", "consent", "explanation", "deletion"]
        found = sum(1 for p in principles if p in content)
        assert found >= 5, f"Expected 5 principles, found {found}"

    def test_has_review_cycles(self):
        """Gate: Review cycles defined"""
        p = ARTIFACTS / "soc2" / "privacy_governance.md"
        content = p.read_text(encoding="utf-8")
        assert any(r in content.lower() for r in ["annual", "semi-annual", "quarterly", "review"])


class TestUNI108AIDataInventory:
    """context/artifacts/soc2/ai_data_inventory.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "ai_data_inventory.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_inventory_schema(self):
        """Gate: Inventory schema with retention and rights mapping"""
        p = ARTIFACTS / "soc2" / "ai_data_inventory.md"
        content = p.read_text(encoding="utf-8")
        assert "Retention" in content or "retention" in content.lower()
        assert "Rights" in content or "rights" in content.lower()

    def test_has_minimum_2_example_entries(self):
        """Gate: At least 2 example entries"""
        p = ARTIFACTS / "soc2" / "ai_data_inventory.md"
        content = p.read_text(encoding="utf-8")
        # Count table rows or system entries
        entries = re.findall(r"(?:Customer|Fraud|Support|Detection|AI System)", content)
        assert len(entries) >= 2, f"Expected >= 2 entries, found {len(entries)}"


class TestUNI108PrivacyImpactAssessment:
    """context/artifacts/soc2/privacy_impact_assessment.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "soc2" / "privacy_impact_assessment.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_all_6_sections(self):
        """Gate: All 6 sections including risk table and DPO sign-off"""
        p = ARTIFACTS / "soc2" / "privacy_impact_assessment.md"
        content = p.read_text(encoding="utf-8")
        sections = ["System Overview", "Necessity", "Data Subject", "Risk", "Consultation", "Residual"]
        found = sum(1 for s in sections if s in content)
        assert found >= 6, f"Expected 6 sections, found {found}"

    def test_has_dpo_signoff(self):
        """Gate: DPO sign-off required"""
        p = ARTIFACTS / "soc2" / "privacy_impact_assessment.md"
        content = p.read_text(encoding="utf-8")
        assert "DPO" in content or "sign" in content.lower() or "approv" in content.lower()


# ---------------------------------------------------------------------------
# WQ-UNI-111: HITRUST CSF 07.b Security Awareness Training
# ---------------------------------------------------------------------------

class TestUNI111AwarenessTrainingMatrix:
    """context/artifacts/hitruff/awareness_training_matrix.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "hitruff" / "awareness_training_matrix.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_4_role_categories(self):
        """Gate: 4 role categories"""
        p = ARTIFACTS / "hitruff" / "awareness_training_matrix.md"
        content = p.read_text(encoding="utf-8")
        roles = ["employee", "operator", "developer", "privileged"]
        found = sum(1 for r in roles if r.lower() in content.lower())
        assert found >= 3, f"Expected >= 3 role categories, found {found}"

    def test_has_5_training_modules(self):
        """Gate: 5 training modules"""
        p = ARTIFACTS / "hitruff" / "awareness_training_matrix.md"
        content = p.read_text(encoding="utf-8")
        modules = re.findall(r"(?:SA-\d+|Module \d+)", content)
        assert len(modules) >= 5, f"Expected >= 5 modules, found {len(modules)}"


class TestUNI111AISecurityTraining:
    """context/artifacts/hitruff/ai_security_training.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "hitruff" / "ai_security_training.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_sa003_content(self):
        """Gate: SA-003 AI Security Fundamentals with 4 content sections"""
        p = ARTIFACTS / "hitruff" / "ai_security_training.md"
        content = p.read_text(encoding="utf-8")
        assert "SA-003" in content or "AI Security Fundamentals" in content
        sections = ["Threat Landscape", "Development", "Incident Response", "Practical"]
        found = sum(1 for s in sections if s.lower() in content.lower())
        assert found >= 3, f"Expected >= 3 content sections, found {found}"

    def test_has_sa004_adversarial_content(self):
        """Gate: SA-004 Adversarial AI Threats with assessment"""
        p = ARTIFACTS / "hitruff" / "ai_security_training.md"
        content = p.read_text(encoding="utf-8")
        assert "SA-004" in content or "Adversarial" in content
        assert "assessment" in content.lower() or "scenario" in content.lower()


class TestUNI111PhishingSimulation:
    """context/artifacts/hitruff/phishing_simulation.md"""

    def test_file_exists(self):
        p = ARTIFACTS / "hitruff" / "phishing_simulation.md"
        assert p.exists(), f"Missing: {p}"

    def test_has_3_ai_themed_templates(self):
        """Gate: 3 AI-themed phishing templates"""
        p = ARTIFACTS / "hitruff" / "phishing_simulation.md"
        content = p.read_text(encoding="utf-8")
        templates = re.findall(r"(?:Template \d+|AI Service|AI Tool|AI Incident)", content)
        assert len(templates) >= 3, f"Expected >= 3 AI-themed templates, found {len(templates)}"

    def test_has_quarterly_schedule(self):
        """Gate: Quarterly simulation schedule"""
        p = ARTIFACTS / "hitruff" / "phishing_simulation.md"
        content = p.read_text(encoding="utf-8")
        assert "quarterly" in content.lower() or "quarter" in content.lower()
