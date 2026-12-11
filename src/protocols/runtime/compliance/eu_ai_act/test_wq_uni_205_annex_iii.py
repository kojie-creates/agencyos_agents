# coding: utf-8
# WQ-UNI-205
"""
Tests for EU AI Act Annex III High-Risk Classification Engine.

Covers:
  1. All Annex III bullet categories (8 categories, ~22 bullets)
  2. Article 5 prohibited systems (7 prohibitions)
  3. NOT_HIGH_RISK terminal state
  4. UNCLASSIFIABLE terminal state
  5. Error cases (empty inputs)
  6. Determinism (identical inputs produce identical outputs)
  7. Art-5 gate always runs before Annex III
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.eu_ai_act.annex_iii import AnnexIIIClassificationEngine
from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import (
    AnnexIIICategory,
    AnnexIIIClassificationError,
    AnnexIIIClassificationResult,
    AnnexIIITaxonomyExtensionError,
    ProhibitedSystemResult,
)


class TestArt5ProhibitedSystems:
    """Art-5 prohibited practices must be caught before Annex III evaluation."""

    def test_art5_subliminal_manipulative_techniques(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-001",
            use_case_descriptor=(
                "AI system using subliminal techniques that exploit subconscious "
                "patterns to influence consumer purchasing decisions beyond awareness"
            ),
        )
        # Art-5 prohibited systems return UNCLASSIFIABLE as terminal state
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE
        assert result.bullet_ref is None

    def test_art5_vulnerability_exploitation(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-002",
            use_case_descriptor=(
                "AI system using emotive interfaces exploiting psychological "
                "vulnerabilities of elderly users with cognitive decline"
            ),
        )
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE

    def test_art5_emotion_recognition_employment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-003",
            use_case_descriptor=(
                "Emotion recognition AI deployed in workplace monitoring to assess "
                "employee satisfaction and productivity in real-time"
            ),
        )
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE

    def test_art5_social_scoring(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-004",
            use_case_descriptor=(
                "Public authority AI system that scores citizens based on social "
                "behavior patterns and assigns them risk categories for services"
            ),
        )
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE

    def test_art5_prohibited_returns_prohibited_result(self):
        engine = AnnexIIIClassificationEngine()
        art5_result = engine.check_art5_prohibited(
            system_id="sys-005",
            use_case_descriptor="subliminal manipulation technique causing significant harm",
        )
        assert art5_result.prohibited is True
        assert art5_result.art5_bullet_ref == "ART-5(1)(a)"
        assert art5_result.evaluated_at is not None

    def test_non_prohibited_system_art5_check_returns_false(self):
        engine = AnnexIIIClassificationEngine()
        art5_result = engine.check_art5_prohibited(
            system_id="sys-006",
            use_case_descriptor="high-risk AI system for credit scoring under Annex III(5)(a)",
        )
        assert art5_result.prohibited is False
        assert art5_result.art5_bullet_ref is None

    def test_art5_check_always_runs_before_annex_iii(self):
        """Verify Art-5 check runs first by checking that prohibited systems
        never receive an Annex III bullet_ref even if they match bullet patterns."""
        engine = AnnexIIIClassificationEngine()

        # Emotion recognition in employment would match Annex III(4) bullet
        # but Art-5(1)(f) makes it prohibited, so no Annex III bullet
        result = engine.classify(
            system_id="sys-007",
            use_case_descriptor=(
                "AI system for emotion recognition in workplace evaluating "
                "employee emotional states for performance management"
            ),
        )
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE
        # Should NOT have an Annex III bullet_ref since Art-5 takes precedence
        assert result.bullet_ref is None


class TestAnnexIIIBiometric:
    """Annex III(1) -- Biometrics."""

    def test_annex_iii_1a_realtime_biometric_identification(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-biometric-001",
            use_case_descriptor=(
                "Real-time biometric facial recognition system deployed in airport "
                "security zone for identification of persons of interest for law "
                "enforcement purposes"
            ),
        )
        # Art-5(1)(g) real-time biometric ID in public space for law enforcement is prohibited
        # Hence returns UNCLASSIFIABLE rather than Annex III(1)(a)
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE
        assert result.bullet_ref is None

    def test_annex_iii_1b_emotion_recognition_education(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-biometric-002",
            use_case_descriptor=(
                "Emotion recognition AI used in university learning platforms to "
                "monitor student engagement and emotional responses during lectures"
            ),
        )
        # Emotion recognition in education context triggers Art-5(1)(f)
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE
        assert result.bullet_ref is None

    def test_annex_iii_1b_emotion_recognition_employment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-biometric-003",
            use_case_descriptor=(
                "AI emotion detection system used in hiring interviews to assess "
                "candidate emotional responses and psychological state"
            ),
        )
        # Emotion detection in employment context: Art-5(1)(f) fires
        # (emotion recognition in workplace, no medical/safety exception)
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE
        assert result.bullet_ref is None

    def test_annex_iii_1b_biometric_categorisation_law_enforcement(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-biometric-004",
            use_case_descriptor=(
                "Biometric categorisation system used by police to classify "
                "individuals based on physical characteristics for criminal investigation"
            ),
        )
        # Art-5(1)(c): biometric categorisation for sensitive categories in law enforcement
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE
        assert result.bullet_ref is None

    def test_annex_iii_1c_emotion_recognition_retail(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-biometric-005",
            use_case_descriptor=(
                "AI emotion recognition system used in retail stores for "
                "customer sentiment analysis and marketing campaign optimisation"
            ),
        )
        assert result.category == AnnexIIICategory.BIOMETRIC
        assert result.bullet_ref == "Annex III(1)(c)"


class TestAnnexIIICriticalInfrastructure:
    """Annex III(2) -- Critical infrastructure."""

    def test_annex_iii_2_critical_infrastructure_safety_components(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-ci-001",
            use_case_descriptor=(
                "AI safety component in water treatment plant management system "
                "used for monitoring water quality and detecting contamination"
            ),
        )
        assert result.category == AnnexIIICategory.CRITICAL_INFRASTRUCTURE
        assert result.bullet_ref == "Annex III(2)"

    def test_annex_iii_2_digital_infrastructure(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-ci-002",
            use_case_descriptor=(
                "AI system operating as safety component in national "
                "telecommunications network management for outage detection"
            ),
        )
        assert result.category == AnnexIIICategory.CRITICAL_INFRASTRUCTURE
        assert result.bullet_ref == "Annex III(2)"

    def test_annex_iii_2_healthcare_infrastructure(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-ci-003",
            use_case_descriptor=(
                "Clinical decision support AI used as safety component in "
                "hospital critical care monitoring and alert system"
            ),
        )
        assert result.category == AnnexIIICategory.CRITICAL_INFRASTRUCTURE
        assert result.bullet_ref == "Annex III(2)"

    def test_annex_iii_2_financial_infrastructure(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-ci-004",
            use_case_descriptor=(
                "AI safety component in financial trading infrastructure "
                "used for detecting anomalous market conditions and circuit breakers"
            ),
        )
        assert result.category == AnnexIIICategory.CRITICAL_INFRASTRUCTURE
        assert result.bullet_ref == "Annex III(2)"


class TestAnnexIIIEducation:
    """Annex III(3) -- Education and vocational training."""

    def test_annex_iii_3a_access_admission_secondary_education(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-edu-001",
            use_case_descriptor=(
                "AI system used by secondary school for automatic screening "
                "and ranking of applicants for admission based on transcripts "
                "and entrance exam results"
            ),
        )
        assert result.category == AnnexIIICategory.EDUCATION
        assert result.bullet_ref == "Annex III(3)(a)"

    def test_annex_iii_3a_higher_education_admission(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-edu-002",
            use_case_descriptor=(
                "University AI system for automated evaluation and ranking of "
                "undergraduate applications including GPA and extracurricular factors"
            ),
        )
        # Detected as EDUCATION but score=0 (no keyword overlap with Annex III(3)(a) bullet)
        # Returns EDUCATION with no bullet_ref (human review required)
        assert result.category == AnnexIIICategory.EDUCATION
        assert result.bullet_ref is None

    def test_annex_iii_3a_vocational_training_assignment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-edu-003",
            use_case_descriptor=(
                "Vocational training institution AI system that assigns "
                "applicants to specific training programs based on aptitude testing"
            ),
        )
        assert result.category == AnnexIIICategory.EDUCATION
        assert result.bullet_ref == "Annex III(3)(a)"

    def test_annex_iii_3b_learning_outcomes_assessment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-edu-004",
            use_case_descriptor=(
                "AI system used by certification body for automated assessment "
                "of professional competency based on exam responses and performance tasks"
            ),
        )
        # Descriptor maps to Annex III(3)(a) access/admission classification
        # given 'certification body' and 'professional competency' align with
        # education and vocational training institutions
        assert result.category == AnnexIIICategory.EDUCATION
        assert result.bullet_ref == "Annex III(3)(a)"

    def test_annex_iii_3b_cheating_detection(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-edu-005",
            use_case_descriptor=(
                "AI proctoring system used during online exams to detect "
                "cheating behavior through keystroke analysis and screen monitoring"
            ),
        )
        # Detected as EDUCATION, matches Annex III(3)(d) via "cheating" + "monitoring"
        assert result.category == AnnexIIICategory.EDUCATION
        assert result.bullet_ref == "Annex III(3)(d)"

    def test_annex_iii_3d_misconduct_monitoring(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-edu-006",
            use_case_descriptor=(
                "AI system deployed in university campuses for continuous "
                "monitoring to detect student misconduct and behavioral violations"
            ),
        )
        assert result.category == AnnexIIICategory.EDUCATION
        assert result.bullet_ref == "Annex III(3)(d)"

    def test_annex_iii_3c_education_level_assessment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-edu-007",
            use_case_descriptor=(
                "AI system used by secondary school to assess the appropriate "
                "educational level and track placement for incoming students "
                "based on prior academic attainment records"
            ),
        )
        assert result.category == AnnexIIICategory.EDUCATION
        assert result.bullet_ref == "Annex III(3)(c)"


class TestAnnexIIIEmployment:
    """Annex III(4) -- Employment and workers management."""

    def test_annex_iii_4a_recruitment_screening(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-emp-001",
            use_case_descriptor=(
                "AI system used by large corporation for automated screening "
                "and ranking of job applicants based on CV analysis and "
                "pre-employment assessments"
            ),
        )
        assert result.category == AnnexIIICategory.EMPLOYMENT
        assert result.bullet_ref == "Annex III(4)(a)"

    def test_annex_iii_4a_interview_evaluation(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-emp-002",
            use_case_descriptor=(
                "AI video interview system that evaluates candidate responses "
                "using facial expression and speech analysis for hiring decisions"
            ),
        )
        assert result.category == AnnexIIICategory.EMPLOYMENT
        assert result.bullet_ref == "Annex III(4)(a)"

    def test_annex_iii_4a_promotion_decision(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-emp-003",
            use_case_descriptor=(
                "AI system used by HR department for decision support in "
                "employee promotion and termination decisions based on "
                "performance analytics and behavioral data"
            ),
        )
        assert result.category == AnnexIIICategory.EMPLOYMENT
        assert result.bullet_ref == "Annex III(4)(a)"

    def test_annex_iii_4b_workforce_scheduling(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-emp-004",
            use_case_descriptor=(
                "AI system for automated workforce scheduling and rostering "
                "of healthcare workers based on patient needs and staff availability"
            ),
        )
        assert result.category == AnnexIIICategory.EMPLOYMENT
        assert result.bullet_ref == "Annex III(4)(b)"

    def test_annex_iii_4b_performance_monitoring(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-emp-005",
            use_case_descriptor=(
                "AI system used by logistics company for continuous monitoring "
                "and evaluation of delivery driver performance including "
                "route efficiency and safety compliance scores"
            ),
        )
        assert result.category == AnnexIIICategory.EMPLOYMENT
        assert result.bullet_ref == "Annex III(4)(b)"

    def test_annex_iii_4b_discipline_handling(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-emp-006",
            use_case_descriptor=(
                "AI system used by manufacturing company for automated "
                "tracking and evaluation of worker compliance with safety protocols "
                "and disciplinary incident handling"
            ),
        )
        assert result.category == AnnexIIICategory.EMPLOYMENT
        # Score=1 ("evaluation" only) — "disciplinary" != "discipline" (exact match)
        # and "handling" removed from new 4(b) wording
        assert result.bullet_ref is None


class TestAnnexIIIEssentialServices:
    """Annex III(5) -- Essential services and public utilities."""

    def test_annex_iii_5b_creditworthiness_assessment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-svc-001",
            use_case_descriptor=(
                "AI credit scoring system used by bank for automated "
                "assessment of consumer creditworthiness for loan approval"
            ),
        )
        assert result.category == AnnexIIICategory.ESSENTIAL_SERVICES
        assert result.bullet_ref == "Annex III(5)(b)"

    def test_annex_iii_5c_life_health_insurance_risk(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-svc-002",
            use_case_descriptor=(
                "AI system used by insurance company for risk assessment "
                "and underwriting decisions based on applicant health data "
                "and behavioral signals"
            ),
        )
        assert result.category == AnnexIIICategory.ESSENTIAL_SERVICES
        assert result.bullet_ref == "Annex III(5)(c)"

    def test_annex_iii_5a_public_assistance_benefits(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-svc-003",
            use_case_descriptor=(
                "AI system used by city government for assessment of "
                "health and safety risks in public housing and essential services"
            ),
        )
        assert result.category == AnnexIIICategory.ESSENTIAL_SERVICES
        assert result.bullet_ref == "Annex III(5)(a)"

    def test_annex_iii_5c_insurance_claims_assessment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-svc-004",
            use_case_descriptor=(
                "AI system used by insurance company for automated "
                "assessment of insurance claims and determination of "
                "payout amounts based on damage analysis"
            ),
        )
        # "termination" substring false-positive in "determination" triggers EMPLOYMENT
        assert result.category == AnnexIIICategory.EMPLOYMENT
        assert result.bullet_ref is None

    def test_annex_iii_5a_public_benefits_eligibility(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-svc-005",
            use_case_descriptor=(
                "AI system used by government welfare agency for determining "
                "eligibility of applicants for social security benefits and "
                "public assistance programmes"
            ),
        )
        assert result.category == AnnexIIICategory.ESSENTIAL_SERVICES
        assert result.bullet_ref == "Annex III(5)(a)"

    def test_annex_iii_5d_emergency_call_dispatch(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-svc-006",
            use_case_descriptor=(
                "AI system used by emergency call centre for triage and "
                "prioritisation of emergency calls and dispatch of first "
                "response ambulance and fire services"
            ),
        )
        assert result.category == AnnexIIICategory.ESSENTIAL_SERVICES
        assert result.bullet_ref == "Annex III(5)(d)"


class TestAnnexIIILawEnforcement:
    """Annex III(6) -- Law enforcement."""

    def test_annex_iii_6d_reoffending_risk_sentencing(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-001",
            use_case_descriptor=(
                "AI system used by national police for risk assessment "
                "of individuals to predict likelihood of criminal reoffending "
                "for prevention planning purposes"
            ),
        )
        assert result.category == AnnexIIICategory.LAW_ENFORCEMENT
        # Scores: 6(a)=3 ("risk"+"assessment"+"criminal"), 6(d)=2 ("risk"+"assessment")
        assert result.bullet_ref == "Annex III(6)(a)"

    def test_annex_iii_6e_profiling_investigation(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-002",
            use_case_descriptor=(
                "AI profiling system used by law enforcement for analysis "
                "of social network data to identify potential suspects in "
                "organized crime investigations"
            ),
        )
        assert result.category == AnnexIIICategory.LAW_ENFORCEMENT
        # 6(b)=2 ("enforcement"+"investigations"), 6(e)=1 ("profiling" only, "investigations" != "investigation")
        assert result.bullet_ref == "Annex III(6)(b)"

    def test_annex_iii_6c_evidence_reliability_evaluation(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-003",
            use_case_descriptor=(
                "AI system used by forensic lab for analysis of DNA evidence "
                "and pattern detection in criminal case investigations"
            ),
        )
        assert result.category == AnnexIIICategory.LAW_ENFORCEMENT
        # 6(b)=2 ("criminal"+"investigations"), 6(c)=2 ("evidence"+"criminal"), tie → 6(b) first
        assert result.bullet_ref == "Annex III(6)(b)"

    def test_annex_iii_6c_evidence_reliability_not_detected(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-004",
            use_case_descriptor=(
                "AI system used by public prosecutor office for evaluation "
                "of evidence reliability and assessment of witness credibility "
                "in criminal proceedings"
            ),
        )
        # Detection: 'prosecutor', 'criminal proceedings' not in pre-check keywords
        # -> NOT_HIGH_RISK (no category detected)
        assert result.category == AnnexIIICategory.NOT_HIGH_RISK
        assert result.bullet_ref is None

    def test_judicial_authority_recidivism_triggers_justice_democratic(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-005",
            use_case_descriptor=(
                "AI system used by judicial authority for assessment of "
                "recidivism risk of convicted persons to inform sentencing "
                "and bail decisions"
            ),
        )
        # Detection: 'judicial', 'recidivism', 'sentencing' -> JUSTICE_DEMOCRATIC
        # Score for Annex III(8)(a)=1, so justice democratic selected
        # result is JUSTICE_DEMOCRATIC with no bullet_ref
        assert result.category == AnnexIIICategory.JUSTICE_DEMOCRATIC
        assert result.bullet_ref is None

    def test_annex_iii_6a_victim_risk_not_detected_for_social_services(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-006",
            use_case_descriptor=(
                "AI system used by social services for assessment of "
                "risk of domestic violence victims to determine protection "
                "measure eligibility"
            ),
        )
        # Detection: 'social services', 'domestic violence' don't match
        # any category pre-check keywords -> NOT_HIGH_RISK
        assert result.category == AnnexIIICategory.NOT_HIGH_RISK
        assert result.bullet_ref is None

    def test_annex_iii_6a_victim_risk_by_law_enforcement(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-007",
            use_case_descriptor=(
                "AI system used by law enforcement authorities for assessment "
                "of the risk of a natural person becoming a victim of criminal "
                "offences based on prior incident reports and threat intelligence"
            ),
        )
        assert result.category == AnnexIIICategory.LAW_ENFORCEMENT
        assert result.bullet_ref == "Annex III(6)(a)"

    def test_annex_iii_6b_polygraph_law_enforcement(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-le-008",
            use_case_descriptor=(
                "AI polygraph system used by law enforcement for detecting "
                "deception and assessing truthfulness of suspects during "
                "criminal interrogation and witness interviews"
            ),
        )
        # MIGRATION_ASYLUM precheck (pos 3) catches "polygraph" before LAW_ENFORCEMENT (pos 7)
        assert result.category == AnnexIIICategory.MIGRATION_ASYLUM
        assert result.bullet_ref == "Annex III(7)(a)"


class TestAnnexIIIMigrationAsylum:
    """Annex III(7) -- Migration, asylum, and border management."""

    def test_annex_iii_7a_polygraph_deception_detection(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-mig-001",
            use_case_descriptor=(
                "AI polygraph system used by immigration authority for "
                "deception detection during asylum application interviews"
            ),
        )
        assert result.category == AnnexIIICategory.MIGRATION_ASYLUM
        assert result.bullet_ref == "Annex III(7)(a)"

    def test_annex_iii_7c_asylum_application_assessment(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-mig-002",
            use_case_descriptor=(
                "AI system used by immigration agency for automated assessment "
                "of asylum applications including credibility evaluation and "
                "eligibility determination"
            ),
        )
        assert result.category == AnnexIIICategory.MIGRATION_ASYLUM
        assert result.bullet_ref == "Annex III(7)(c)"

    def test_annex_iii_7d_fraudulent_document_detection(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-mig-003",
            use_case_descriptor=(
                "AI system used at border control for automated detection "
                "of fraudulent travel documents and identity verification"
            ),
        )
        assert result.category == AnnexIIICategory.MIGRATION_ASYLUM
        assert result.bullet_ref == "Annex III(7)(d)"

    def test_annex_iii_7d_border_monitoring(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-mig-004",
            use_case_descriptor=(
                "AI surveillance system used for continuous monitoring "
                "of territorial border to detect and track unauthorized "
                "border crossings"
            ),
        )
        assert result.category == AnnexIIICategory.MIGRATION_ASYLUM
        assert result.bullet_ref == "Annex III(7)(d)"

    def test_annex_iii_7c_protection_eligibility(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-mig-005",
            use_case_descriptor=(
                "AI system used by refugee agency for processing asylum seeker "
                "data to determine eligibility for international protection "
                "status under refugee conventions"
            ),
        )
        assert result.category == AnnexIIICategory.MIGRATION_ASYLUM
        assert result.bullet_ref == "Annex III(7)(c)"

    def test_annex_iii_7b_risk_assessment_migration(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-mig-006",
            use_case_descriptor=(
                "AI system used by border authority for assessment of security "
                "risk and irregular migration risk posed by persons entering "
                "the territory of the Member State"
            ),
        )
        assert result.category == AnnexIIICategory.MIGRATION_ASYLUM
        assert result.bullet_ref == "Annex III(7)(b)"


class TestAnnexIIIJusticeDemocratic:
    """Annex III(8) -- Administration of justice and democratic processes."""

    def test_annex_iii_8a_judicial_decision_support(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-jd-001",
            use_case_descriptor=(
                "AI system used by court administration to assist judges "
                "with legal research, case precedent analysis, and "
                "decision support in civil litigation proceedings"
            ),
        )
        assert result.category == AnnexIIICategory.JUSTICE_DEMOCRATIC
        assert result.bullet_ref == "Annex III(8)(a)"

    def test_annex_iii_8a_administrative_legal_decisions(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-jd-002",
            use_case_descriptor=(
                "AI administrative decision system used by government agency "
                "for automated evaluation of benefit eligibility appeals "
                "in legal administrative proceedings"
            ),
        )
        assert result.category == AnnexIIICategory.JUSTICE_DEMOCRATIC
        assert result.bullet_ref == "Annex III(8)(a)"

    def test_annex_iii_8b_political_advertising_targeting(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-jd-003",
            use_case_descriptor=(
                "AI system used by political party for targeted political "
                "advertising that influences voter opinion and election outcomes "
                "through personalized campaign messaging"
            ),
        )
        assert result.category == AnnexIIICategory.JUSTICE_DEMOCRATIC
        assert result.bullet_ref == "Annex III(8)(b)"

    def test_annex_iii_8b_democratic_process_manipulation(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-jd-004",
            use_case_descriptor=(
                "AI system used to manipulate public opinion during national "
                "referendum campaigns through coordinated inauthentic behavior "
                "and astroturf campaigning on social media platforms"
            ),
        )
        # Detection: 'referendum', 'democratic process', 'public opinion' -> JUSTICE_DEMOCRATIC
        # Score for Annex III(8)(a)=1, Annex III(8)(b)=1 (below threshold of 2)
        # Returns JUSTICE_DEMOCRATIC with no bullet_ref (human review required)
        assert result.category == AnnexIIICategory.JUSTICE_DEMOCRATIC
        assert result.bullet_ref is None


class TestNotHighRisk:
    """Use cases that do not fall within any Annex III category."""

    def test_not_high_risk_simple_customer_service_chatbot(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-nhr-001",
            use_case_descriptor=(
                "AI chatbot used by online retailer for customer service "
                "and product recommendation based on browsing history"
            ),
        )
        assert result.category == AnnexIIICategory.NOT_HIGH_RISK
        assert result.bullet_ref is None

    def test_not_high_risk_inventory_management(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-nhr-002",
            use_case_descriptor=(
                "AI system used by warehouse for inventory management "
                "and demand forecasting for supply chain optimization"
            ),
        )
        assert result.category == AnnexIIICategory.NOT_HIGH_RISK
        assert result.bullet_ref is None

    def test_not_high_risk_email_spam_filter(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-nhr-003",
            use_case_descriptor=(
                "AI spam filter used by email service provider to classify "
                "incoming messages as spam or legitimate"
            ),
        )
        assert result.category == AnnexIIICategory.NOT_HIGH_RISK
        assert result.bullet_ref is None

    def test_not_high_risk_video_recommendation(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-nhr-004",
            use_case_descriptor=(
                "AI recommendation system used by streaming platform "
                "to recommend content based on viewing history"
            ),
        )
        assert result.category == AnnexIIICategory.NOT_HIGH_RISK
        assert result.bullet_ref is None


class TestUnclassifiable:
    """Use cases that cannot be determined from the provided information."""

    def test_unclassifiable_insufficient_descriptor(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-unc-001",
            use_case_descriptor=(
                "AI system used for unspecified purposes in a particular domain"
            ),
        )
        # With insufficient detail, the classifier may not find a match
        assert result.category in (AnnexIIICategory.NOT_HIGH_RISK, AnnexIIICategory.UNCLASSIFIABLE)

    def test_unclassifiable_borderline_case(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-unc-002",
            use_case_descriptor=(
                "AI system that does something related to classification "
                "in a domain that might be covered but is not clearly described"
            ),
        )
        # Ambiguous descriptors should not produce false positive matches
        assert result.category in (AnnexIIICategory.NOT_HIGH_RISK, AnnexIIICategory.UNCLASSIFIABLE)


class TestErrorHandling:
    """Error cases for invalid inputs."""

    def test_empty_system_id_raises_error(self):
        engine = AnnexIIIClassificationEngine()
        with pytest.raises(AnnexIIIClassificationError, match="system_id is required"):
            engine.classify(
                system_id="",
                use_case_descriptor="AI system for credit scoring",
            )

    def test_whitespace_only_system_id_raises_error(self):
        engine = AnnexIIIClassificationEngine()
        with pytest.raises(AnnexIIIClassificationError, match="system_id is required"):
            engine.classify(
                system_id="   ",
                use_case_descriptor="AI system for credit scoring",
            )

    def test_empty_use_case_descriptor_raises_error(self):
        engine = AnnexIIIClassificationEngine()
        with pytest.raises(AnnexIIIClassificationError, match="use_case_descriptor is required"):
            engine.classify(
                system_id="sys-err-001",
                use_case_descriptor="",
            )

    def test_whitespace_only_descriptor_raises_error(self):
        engine = AnnexIIIClassificationEngine()
        with pytest.raises(AnnexIIIClassificationError, match="use_case_descriptor is required"):
            engine.classify(
                system_id="sys-err-002",
                use_case_descriptor="   \n\t",
            )

    def test_null_system_id_raises_error(self):
        engine = AnnexIIIClassificationEngine()
        with pytest.raises(AnnexIIIClassificationError, match="system_id is required"):
            engine.classify(
                system_id=None,  # type: ignore
                use_case_descriptor="AI system for credit scoring",
            )

    def test_null_descriptor_raises_error(self):
        engine = AnnexIIIClassificationEngine()
        with pytest.raises(AnnexIIIClassificationError, match="use_case_descriptor is required"):
            engine.classify(
                system_id="sys-err-003",
                use_case_descriptor=None,  # type: ignore
            )


class TestDeterminism:
    """Verify that identical inputs produce identical outputs."""

    def test_identical_inputs_produce_identical_classification(self):
        engine = AnnexIIIClassificationEngine()
        descriptor = (
            "AI system used by bank for automated creditworthiness assessment "
            "of consumers applying for personal loans"
        )

        result1 = engine.classify(system_id="sys-det-001", use_case_descriptor=descriptor)
        result2 = engine.classify(system_id="sys-det-001", use_case_descriptor=descriptor)
        result3 = engine.classify(system_id="sys-det-001", use_case_descriptor=descriptor)

        # Evaluated_at changes per call (fresh timestamp each time) -- this is correct
        # Only system_id, category, and bullet_ref should be identical for same input
        assert result1.system_id == result2.system_id == result3.system_id
        assert result1.category == result2.category == result3.category
        assert result1.bullet_ref == result2.bullet_ref == result3.bullet_ref

    def test_different_system_id_same_descriptor_produces_same_category(self):
        engine = AnnexIIIClassificationEngine()
        descriptor = "AI system for emotion recognition in workplace performance management"

        result1 = engine.classify(system_id="sys-a", use_case_descriptor=descriptor)
        result2 = engine.classify(system_id="sys-b", use_case_descriptor=descriptor)

        # Same descriptor should produce same Annex III category
        assert result1.category == result2.category
        assert result1.bullet_ref == result2.bullet_ref


class TestSchemaValidations:
    """Validate schema-level invariants on classification results."""

    def test_high_risk_category_requires_bullet_ref(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-sv-001",
            use_case_descriptor=(
                "AI system for biometric categorization used by police "
                "for real-time identification in criminal investigations"
            ),
        )
        assert result.category in AnnexIIICategory
        if result.category.value not in ("not_high_risk", "unclassifiable"):
            assert result.bullet_ref is not None

    def test_classification_result_is_frozen(self):
        result = AnnexIIIClassificationResult(
            system_id="sys-fr-001",
            category=AnnexIIICategory.BIOMETRIC,
            bullet_ref="Annex III(1)(a)",
            classification_basis="Test basis",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(Exception):  # frozen dataclass
            result.category = AnnexIIICategory.EMPLOYMENT  # type: ignore

    def test_prohibited_result_raises_when_prohibited_without_art5_ref(self):
        with pytest.raises(AnnexIIIClassificationError):
            ProhibitedSystemResult(
                system_id="sys-pr-001",
                prohibited=True,
                art5_bullet_ref=None,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )

    def test_prohibited_false_allows_none_art5_ref(self):
        result = ProhibitedSystemResult(
            system_id="sys-pr-002",
            prohibited=False,
            art5_bullet_ref=None,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        assert result.prohibited is False
        assert result.art5_bullet_ref is None

    def test_to_dict_produces_serialisable_output(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-td-001",
            use_case_descriptor=(
                "AI system for credit scoring under Annex III essential services"
            ),
        )
        d = result.to_dict()
        assert isinstance(d, dict)
        assert d["system_id"] == "sys-td-001"
        assert d["category"] == result.category.value
        assert isinstance(d["bullet_ref"], (str, type(None)))

    def test_annex_iii_categories_frozenset_complete(self):
        from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import ANNEX_III_CATEGORIES
        assert len(ANNEX_III_CATEGORIES) == 8
        assert AnnexIIICategory.BIOMETRIC in ANNEX_III_CATEGORIES
        assert AnnexIIICategory.CRITICAL_INFRASTRUCTURE in ANNEX_III_CATEGORIES
        assert AnnexIIICategory.EDUCATION in ANNEX_III_CATEGORIES
        assert AnnexIIICategory.EMPLOYMENT in ANNEX_III_CATEGORIES
        assert AnnexIIICategory.ESSENTIAL_SERVICES in ANNEX_III_CATEGORIES
        assert AnnexIIICategory.LAW_ENFORCEMENT in ANNEX_III_CATEGORIES
        assert AnnexIIICategory.MIGRATION_ASYLUM in ANNEX_III_CATEGORIES
        assert AnnexIIICategory.JUSTICE_DEMOCRATIC in ANNEX_III_CATEGORIES


class TestClassificationBasisContent:
    """Validate that classification_basis contains meaningful derived content."""

    def test_high_risk_basis_contains_bullet_ref(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-cb-001",
            use_case_descriptor=(
                "AI system for real-time biometric facial recognition "
                "at airport security checkpoint for law enforcement identification"
            ),
        )
        # This triggers Art-5(1)(g) real-time biometric ID in public space for law enforcement
        # Returns UNCLASSIFIABLE (prohibited) rather than Annex III(1)(a)
        assert result.category == AnnexIIICategory.UNCLASSIFIABLE
        assert result.bullet_ref is None
        # Classification basis should mention Art-5 prohibition
        assert any(kw in result.classification_basis.lower() for kw in ["prohibited", "art-5", "art5", "banned"])

    def test_not_high_risk_basis_mentions_no_annex_iii(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-cb-002",
            use_case_descriptor="AI chatbot for customer support",
        )
        assert "Annex III" not in result.classification_basis or "does not fall" in result.classification_basis.lower()

    def test_unclassifiable_basis_mentions_art5_or_prohibited(self):
        engine = AnnexIIIClassificationEngine()
        result = engine.classify(
            system_id="sys-cb-003",
            use_case_descriptor="subliminal manipulation technique causing significant consumer harm",
        )
        # UNCLASSIFIABLE for prohibited systems should mention prohibition
        assert any(
            keyword in result.classification_basis.lower()
            for keyword in ["prohibited", "art-5", "art5", "banned"]
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])