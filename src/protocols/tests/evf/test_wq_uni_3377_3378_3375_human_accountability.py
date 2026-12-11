"""
Tests for WQ-UNI-3377, WQ-UNI-3378, WQ-UNI-3375 baseline.

Covers:
  - Information Provider captured for material EVF answer.           (3377-01)
  - Accountable Decision Maker differs from provider.                (3377-02)
  - Same provider/decision-maker explicitly recorded.                (3377-03)
  - Missing decision maker creates high-severity finding.            (3377-04)
  - Regulated-control-path answer requires per-item capture.         (3377-05)
  - AI user inventory keyed by workflow with tool details.           (3378-01)
  - Missing user/workflow binding creates EVF coverage gap.          (3378-02)
  - Reviewer baseline created for governed action class.             (3375-01)
  - Stale/out_of_scope reviewer detected at baseline.                (3375-02)
  - EVF report distinguishes systems coverage from reviewer coverage.(3375-03)
"""

from __future__ import annotations

from src.protocols.runtime.evf.human_accountability import (
    InformationProvider,
    AccountableDecisionMaker,
    MaterialAnswerAttribution,
    SectionAccountability,
    HumanAccountabilityFindings,
    UNKNOWN_DECISION_MAKER,
)
from src.protocols.runtime.evf.ai_user_inventory import (
    AIUserEntry,
    WorkflowEntry,
    AIUserInventory,
    UsageRiskClassification,
    UsageType,
)
from src.protocols.runtime.evf.reviewer_baseline import (
    EVFReviewerBaselineEntry,
    EVFReviewerBaseline,
    CadenceConfig,
    resolve_cadence,
    DEFAULT_CADENCE_MAP,
)
from src.protocols.runtime.evf.human_layer_bridge import EVFHumanLayerReport
from src.protocols.runtime.governance.reviewer_calibration import CalibrationState, DecisionClass


# ===================================================================
# WQ-UNI-3377: Human Role and Accountability Mapping
# ===================================================================


class TestInformationProvider:
    """3377-01: Information Provider captured for material EVF answer."""

    def test_create_information_provider(self) -> None:
        provider = InformationProvider(
            person_id="user-001",
            name="Alice Zhang",
            role="system_owner",
            team="AI Governance",
            authority_basis="system_owner",
        )
        assert provider.person_id == "user-001"
        assert provider.name == "Alice Zhang"

    def test_information_provider_optional_fields(self) -> None:
        provider = InformationProvider(person_id="svc-bot-1")
        assert provider.person_id == "svc-bot-1"
        assert provider.name is None
        assert provider.role is None

    def test_information_provider_as_dict(self) -> None:
        provider = InformationProvider(
            person_id="user-001", name="Alice", role="owner",
            team="AI Gov", authority_basis="system_owner",
        )
        d = provider.as_dict()
        assert d["person_id"] == "user-001"
        assert d["name"] == "Alice"
        assert d["authority_basis"] == "system_owner"
        assert d["role"] == "owner"
        assert d["team"] == "AI Gov"


class TestAccountableDecisionMaker:
    """3377-02: Accountable Decision Maker differs from provider."""

    def test_different_persons(self) -> None:
        provider = InformationProvider(
            person_id="user-001", name="Alice Zhang",
            role="data_steward",
        )
        dm = AccountableDecisionMaker(
            person_id="user-002", name="Bob Chen",
            role="compliance_officer",
        )
        assert provider.person_id != dm.person_id

        attr = MaterialAnswerAttribution(
            domain_key="execution_boundary_ownership",
            question_id="ebo-01",
            information_provider=provider,
            accountable_decision_maker=dm,
        )
        assert attr.same_provider_decision_maker is False

    def test_decision_maker_as_dict(self) -> None:
        dm = AccountableDecisionMaker(
            person_id="user-002", name="Bob Chen",
            role="compliance_officer", team="Legal",
            authority_basis="board_minute_2026-01",
        )
        d = dm.as_dict()
        assert d["person_id"] == "user-002"
        assert d["authority_basis"] == "board_minute_2026-01"


class TestSameProviderDecisionMaker:
    """3377-03: Same provider/decision-maker explicitly recorded."""

    def test_same_person_explicit(self) -> None:
        provider = InformationProvider(
            person_id="user-001", name="Alice Zhang",
            role="system_owner",
        )
        dm = AccountableDecisionMaker(
            person_id="user-001",  # same person
            name="Alice Zhang",
            role="system_owner",
            authority_basis="dual_role_delegation",
        )
        assert provider.person_id == dm.person_id

        attr = MaterialAnswerAttribution(
            domain_key="adoption_pathway",
            question_id="ap-01",
            information_provider=provider,
            accountable_decision_maker=dm,
        )
        assert attr.same_provider_decision_maker is True

    def test_same_person_requires_explicit_authorization(self) -> None:
        """Same person must be explicit authorization, not implicit."""
        findings = HumanAccountabilityFindings(
            material_attributions=(
                MaterialAnswerAttribution(
                    domain_key="adoption_pathway",
                    question_id="ap-01",
                    information_provider=InformationProvider(
                        person_id="user-001", name="Alice"
                    ),
                    accountable_decision_maker=AccountableDecisionMaker(
                        person_id="user-001",
                        authority_basis="dual_role_delegation",
                    ),
                ),
            ),
        )
        same_findings = findings.same_provider_decision_maker_findings()
        assert len(same_findings) == 1
        assert same_findings[0]["finding"] == "same_provider_and_decision_maker"
        assert same_findings[0]["severity"] == "info"


class TestMissingDecisionMaker:
    """3377-04: Missing decision maker creates high-severity finding."""

    def test_missing_decision_maker_high_severity(self) -> None:
        provider = InformationProvider(
            person_id="user-001", name="Alice Zhang",
        )
        attr = MaterialAnswerAttribution(
            domain_key="incentive_alignment",
            question_id="ia-01",
            information_provider=provider,
            accountable_decision_maker=None,  # missing
        )
        assert attr.has_decision_maker is False

        findings = HumanAccountabilityFindings(
            material_attributions=(attr,),
        )
        missing = findings.missing_decision_maker_findings()
        assert len(missing) == 1
        assert missing[0]["finding"] == "missing_accountable_decision_maker"
        assert missing[0]["severity"] == "high"
        assert missing[0]["domain_key"] == "incentive_alignment"

    def test_unknown_decision_maker_never_silent(self) -> None:
        """Unknown accountability must never be silently empty."""
        findings = HumanAccountabilityFindings(
            section_accountabilities=(
                SectionAccountability(
                    domain_key="legal_and_liability_exposure",
                    information_provider=InformationProvider(
                        person_id="user-003", name="Carol"
                    ),
                    accountable_decision_maker=None,
                ),
            ),
        )
        missing = findings.missing_decision_maker_findings()
        assert len(missing) >= 1, (
            "Unknown accountability must surface as explicit risk, "
            "not silently empty"
        )
        assert missing[0]["severity"] == "high"

    def test_as_dict_shows_risk_when_missing(self) -> None:
        provider = InformationProvider(person_id="user-001")
        attr = MaterialAnswerAttribution(
            domain_key="system_complexity",
            question_id="sc-01",
            information_provider=provider,
            accountable_decision_maker=None,
        )
        d = attr.as_dict()
        assert d["accountable_decision_maker"] is None
        assert d["_risk"] == "missing_accountable_decision_maker"

    def test_as_dict_shows_assigned_when_present(self) -> None:
        provider = InformationProvider(person_id="user-001")
        dm = AccountableDecisionMaker(person_id="user-002")
        attr = MaterialAnswerAttribution(
            domain_key="system_complexity",
            question_id="sc-01",
            information_provider=provider,
            accountable_decision_maker=dm,
        )
        d = attr.as_dict()
        assert d["accountable_decision_maker"] is not None
        assert d["_risk"] == "explicitly_assigned"
        assert d["same_provider_decision_maker"] is False

    def test_section_accountability_missing_dm_high_severity(self) -> None:
        sec = SectionAccountability(
            domain_key="evidence_quality",
            accountable_decision_maker=None,
        )
        assert sec.has_decision_maker is False
        d = sec.as_dict()
        assert d["_risk"] == "missing_accountable_decision_maker"

    def test_section_accountability_assigned(self) -> None:
        sec = SectionAccountability(
            domain_key="adversarial_robustness",
            accountable_decision_maker=AccountableDecisionMaker(
                person_id="user-004", name="Diana"
            ),
        )
        assert sec.has_decision_maker is True
        d = sec.as_dict()
        assert d["_risk"] == "assigned"

    def test_findings_report_shape(self) -> None:
        findings = HumanAccountabilityFindings()
        report = findings.as_report_dict()
        assert "material_attributions" in report
        assert "findings" in report
        assert "has_unknown_accountability" in report
        assert report["has_unknown_accountability"] is False

    def test_findings_as_dict_matches_report(self) -> None:
        f1 = HumanAccountabilityFindings()
        assert f1.as_dict() == f1.as_report_dict()


class TestRegulatedControlPathCapture:
    """3377-05: Regulated-control-path answer requires per-item capture."""

    def test_per_item_capture(self) -> None:
        provider = InformationProvider(
            person_id="user-001", name="Alice",
        )
        dm = AccountableDecisionMaker(
            person_id="user-002", name="Bob",
        )
        attr = MaterialAnswerAttribution(
            domain_key="gate_integrity_under_pressure",
            question_id="gi-01",
            information_provider=provider,
            accountable_decision_maker=dm,
        )
        assert attr.question_id == "gi-01"
        assert attr.information_provider.person_id == "user-001"
        assert attr.accountable_decision_maker is not None

    def test_per_item_shows_risk_flag(self) -> None:
        """Per-item attribution shows risk flag when DM missing."""
        provider = InformationProvider(person_id="user-001")
        attr = MaterialAnswerAttribution(
            domain_key="navigation_architecture",
            question_id="na-01",
            information_provider=provider,
            accountable_decision_maker=None,
        )
        assert attr.as_dict()["_risk"] == "missing_accountable_decision_maker"


class TestHumanAccountabilityFindings:
    """Aggregate findings behavior."""

    def test_all_findings_combined(self) -> None:
        provider = InformationProvider(person_id="user-001")
        findings = HumanAccountabilityFindings(
            material_attributions=(
                MaterialAnswerAttribution(
                    domain_key="execution_boundary_ownership",
                    question_id="ebo-01",
                    information_provider=provider,
                    accountable_decision_maker=None,
                ),
            ),
            section_accountabilities=(
                SectionAccountability(
                    domain_key="incentive_alignment",
                    accountable_decision_maker=None,
                ),
            ),
        )
        all_f = findings.all_findings()
        assert len(all_f) == 2, "Should include both material + section findings"

    def test_unknown_decision_maker_sentinel(self) -> None:
        """UNKNOWN_DECISION_MAKER sentinel exists and has predictable ID."""
        assert UNKNOWN_DECISION_MAKER.person_id == "UNKNOWN"
        assert UNKNOWN_DECISION_MAKER.name == "Unknown/Unassigned"

    def test_empty_findings_report(self) -> None:
        """Empty findings = no unknown accountability."""
        findings = HumanAccountabilityFindings()
        report = findings.as_report_dict()
        assert report["missing_decision_maker_count"] == 0
        assert report["has_unknown_accountability"] is False


# ===================================================================
# WQ-UNI-3378: AI User Scope and Activity Inventory
# ===================================================================


class TestAIUserEntry:
    """Core AI user entry."""

    def test_create_ai_user(self) -> None:
        user = AIUserEntry(
            user_id="u-001",
            name="Alice Zhang",
            team="AI Governance",
            department="Compliance",
            iam_binding="alice@corp:iam",
            usage_type=UsageType.INDIVIDUAL,
            risk_classification=UsageRiskClassification.REGULATED,
        )
        assert user.user_id == "u-001"
        assert user.risk_classification == "regulated"

    def test_user_without_workflows(self) -> None:
        user = AIUserEntry(user_id="u-002", name="Bob")
        assert user.has_workflows is False

    def test_user_with_workflows(self) -> None:
        user = AIUserEntry(
            user_id="u-003", name="Carol",
            workflows=(
                WorkflowEntry(
                    workflow_id="wf-001",
                    workflow_name="Regulatory Report Drafting",
                    purpose="Draft and review regulatory filings",
                ),
            ),
        )
        assert user.has_workflows is True

    def test_iam_binding_optional(self) -> None:
        user = AIUserEntry(user_id="u-004", name="Dave")
        assert user.has_iam_binding is False

    def test_as_dict_serialization(self) -> None:
        user = AIUserEntry(
            user_id="u-001", name="Alice",
            team="AI Gov", department="Compliance",
            usage_type=UsageType.INDIVIDUAL,
            risk_classification=UsageRiskClassification.REGULATED,
        )
        d = user.as_dict()
        assert d["user_id"] == "u-001"
        assert d["risk_classification"] == "regulated"
        assert d["usage_type"] == "individual"
        assert d["has_workflows"] is False


class TestWorkflowEntry:
    """3378-01: AI user inventory keyed by workflow with tool details."""

    def test_workflow_first_tool_second(self) -> None:
        workflow = WorkflowEntry(
            workflow_id="wf-001",
            workflow_name="Customer Support Triage",
            purpose="Triage customer support tickets using AI",
            data_classes=("pii", "support_tickets"),
            action_classes=("classify", "route", "escalate"),
            tool_name="GPT-Support-Engine",
            frequency="daily",
            business_impact="Customer response time",
        )
        assert workflow.workflow_id == "wf-001"
        assert workflow.tool_name == "GPT-Support-Engine"
        assert workflow.frequency == "daily"

    def test_workflow_as_dict(self) -> None:
        wf = WorkflowEntry(
            workflow_id="wf-002", workflow_name="Doc Review",
            purpose="Review legal documents",
            data_classes=("legal",),
            action_classes=("review",),
            tool_name="DocAI",
        )
        d = wf.as_dict()
        assert d["workflow_id"] == "wf-002"
        assert d["tool_name"] == "DocAI"
        assert d["data_classes"] == ["legal"]

    def test_user_with_workflow_inventory(self) -> None:
        user = AIUserEntry(
            user_id="u-010",
            name="Eve",
            team="Legal",
            risk_classification=UsageRiskClassification.REGULATED,
            workflows=(
                WorkflowEntry(
                    workflow_id="wf-003",
                    workflow_name="Contract Analysis",
                    purpose="Analyze contracts for risk",
                    tool_name="LegalAI",
                    data_classes=("legal", "pii"),
                    action_classes=("analyze", "flag"),
                    frequency="daily",
                ),
            ),
        )
        assert user.has_workflows is True
        assert len(user.workflows) == 1
        assert user.workflows[0].tool_name == "LegalAI"
        assert "pii" in user.workflows[0].data_classes


class TestUsageType:
    """Individual, team, and service-account usage."""

    def test_individual(self) -> None:
        user = AIUserEntry(
            user_id="u-100", name="Alice",
            usage_type=UsageType.INDIVIDUAL,
        )
        assert user.usage_type == "individual"

    def test_team(self) -> None:
        user = AIUserEntry(
            user_id="team-eng-1", name="Engineering Team",
            usage_type=UsageType.TEAM,
        )
        assert user.usage_type == "team"

    def test_service_account(self) -> None:
        user = AIUserEntry(
            user_id="svc-ci-pipeline",
            name="CI Pipeline",
            usage_type=UsageType.SERVICE_ACCOUNT,
        )
        assert user.usage_type == "service_account"


class TestRiskClassification:
    """Risk classification enum values."""

    def test_all_values_present(self) -> None:
        values = {e.value for e in UsageRiskClassification}
        expected = {
            "low_risk_productivity", "regulated", "sensitive_data",
            "operational", "consequential",
        }
        assert values == expected


class TestAIUserInventory:
    """3378-02: Missing user/workflow binding creates EVF coverage gap."""

    def test_empty_inventory_has_coverage_gap(self) -> None:
        inventory = AIUserInventory()
        gaps = inventory.coverage_gaps()
        assert len(gaps) == 1
        assert gaps[0]["gap"] == "no_ai_user_inventory"
        assert gaps[0]["severity"] == "high"

    def test_user_without_workflow_is_coverage_gap(self) -> None:
        inventory = AIUserInventory(
            entries=(
                AIUserEntry(
                    user_id="u-001", name="Alice",
                    team="Engineering",
                    risk_classification=UsageRiskClassification.LOW_RISK_PRODUCTIVITY,
                ),
            ),
        )
        gaps = inventory.coverage_gaps()
        workflow_gaps = [g for g in gaps if g["gap"] == "missing_workflow_binding"]
        assert len(workflow_gaps) == 1
        assert workflow_gaps[0]["user_id"] == "u-001"

    def test_user_with_workflow_no_gap(self) -> None:
        inventory = AIUserInventory(
            entries=(
                AIUserEntry(
                    user_id="u-002", name="Bob",
                    team="Engineering",
                    risk_classification=UsageRiskClassification.OPERATIONAL,
                    workflows=(
                        WorkflowEntry(
                            workflow_id="wf-001",
                            workflow_name="Code Review",
                            purpose="Review AI-generated code",
                        ),
                    ),
                ),
            ),
        )
        gaps = inventory.coverage_gaps()
        workflow_gaps = [g for g in gaps if g["gap"] == "missing_workflow_binding"]
        assert len(workflow_gaps) == 0

    def test_user_without_iam_gap(self) -> None:
        inventory = AIUserInventory(
            entries=(
                AIUserEntry(
                    user_id="u-003", name="Carol",
                    team="Engineering",
                    risk_classification=UsageRiskClassification.SENSITIVE_DATA,
                    iam_binding=None,
                    workflows=(
                        WorkflowEntry(
                            workflow_id="wf-002",
                            workflow_name="Data Analysis",
                            purpose="Analyze sensitive data",
                        ),
                    ),
                ),
            ),
        )
        gaps = inventory.coverage_gaps()
        iam_gaps = [g for g in gaps if g["gap"] == "missing_iam_binding"]
        assert len(iam_gaps) == 1
        assert iam_gaps[0]["severity"] == "medium"

    def test_service_account_without_iam_no_gap(self) -> None:
        """Service accounts don't require IAM binding."""
        inventory = AIUserInventory(
            entries=(
                AIUserEntry(
                    user_id="svc-bot",
                    name="Deploy Bot",
                    usage_type=UsageType.SERVICE_ACCOUNT,
                    risk_classification=UsageRiskClassification.LOW_RISK_PRODUCTIVITY,
                    workflows=(
                        WorkflowEntry(
                            workflow_id="wf-ci",
                            workflow_name="CI Pipeline",
                            purpose="Automated deployment checks",
                        ),
                    ),
                ),
            ),
        )
        gaps = inventory.coverage_gaps()
        iam_gaps = [g for g in gaps if g["gap"] == "missing_iam_binding"]
        assert len(iam_gaps) == 0, "Service accounts should not require IAM"

    def test_as_report_dict_shape(self) -> None:
        inventory = AIUserInventory()
        report = inventory.as_report_dict()
        assert "total_users" in report
        assert "entries" in report
        assert "coverage_gaps" in report
        assert "has_coverage_gap" in report
        assert report["has_coverage_gap"] is True

    def test_users_without_workflows_property(self) -> None:
        inventory = AIUserInventory(
            entries=(
                AIUserEntry(user_id="u-001", name="No Workflows",
                             risk_classification=UsageRiskClassification.LOW_RISK_PRODUCTIVITY),
                AIUserEntry(user_id="u-002", name="Has WF",
                             workflows=(WorkflowEntry(workflow_id="wf-01",
                                                       workflow_name="Test",
                                                       purpose="Testing"),),
                             risk_classification=UsageRiskClassification.LOW_RISK_PRODUCTIVITY),
            ),
        )
        assert len(inventory.users_without_workflows) == 1
        assert inventory.users_without_workflows[0].user_id == "u-001"


# ===================================================================
# WQ-UNI-3375 baseline: Reviewer Calibration at EVF Intake
# ===================================================================


class TestEVFReviewerBaselineEntry:
    """3375-01: Reviewer baseline created for governed action class."""

    def test_create_reviewer_baseline_entry(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-001",
            name="Alice Zhang",
            role="senior_reviewer",
            governed_action_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibration_status=CalibrationState.CURRENT.value,
            last_calibration_date="2026-01-15",
            recalibration_cadence_days=180,
            calibration_basis="exam",
            domain_scope=("execution_boundary_ownership", "adversarial_robustness"),
            evidence_types=("audit_log", "system_output"),
        )
        assert entry.reviewer_id == "rev-001"
        assert entry.governed_action_class == "high_risk_automated"
        assert entry.recalibration_cadence_days == 180

    def test_entry_as_dict(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-001",
            governed_action_class="rights_impacting",
            calibration_status=CalibrationState.CURRENT.value,
        )
        d = entry.as_dict()
        assert d["reviewer_id"] == "rev-001"
        assert d["calibration_status"] == "current"
        assert d["is_stale_or_out_of_scope"] is False

    def test_cadence_default(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-002",
            governed_action_class="consumer_facing",
        )
        assert entry.recalibration_cadence_days == 365

    def test_cadence_org_override(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-003",
            governed_action_class="high_risk_automated",
            recalibration_cadence_days=180,
            organization_override_days=90,
        )
        assert entry.effective_cadence_days == 90


class TestStaleReviewerDetection:
    """3375-02: Stale/out_of_scope reviewer detected at baseline."""

    def test_stale_reviewer(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-stale",
            governed_action_class="rights_impacting",
            calibration_status=CalibrationState.STALE.value,
        )
        assert entry.is_stale_or_out_of_scope is True

    def test_out_of_scope_reviewer(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-oos",
            governed_action_class="high_risk_automated",
            calibration_status=CalibrationState.OUT_OF_SCOPE.value,
        )
        assert entry.is_stale_or_out_of_scope is True

    def test_unknown_reviewer_stale(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-unknown",
            governed_action_class="regulatory_exception",
            calibration_status=CalibrationState.UNKNOWN.value,
        )
        assert entry.is_stale_or_out_of_scope is True

    def test_current_reviewer_not_stale(self) -> None:
        entry = EVFReviewerBaselineEntry(
            reviewer_id="rev-current",
            governed_action_class="internal_governance",
            calibration_status=CalibrationState.CURRENT.value,
        )
        assert entry.is_stale_or_out_of_scope is False


class TestEVFReviewerBaseline:
    """Aggregate reviewer baseline."""

    def test_empty_baseline(self) -> None:
        baseline = EVFReviewerBaseline()
        assert baseline.total_reviewers == 0
        coverage = baseline.coverage_summary()
        assert coverage["reviewer_coverage_indicator"] == "not_captured"

    def test_stale_reviewers_property(self) -> None:
        baseline = EVFReviewerBaseline(
            entries=(
                EVFReviewerBaselineEntry(
                    reviewer_id="rev-001",
                    governed_action_class="high_risk_automated",
                    calibration_status=CalibrationState.CURRENT.value,
                ),
                EVFReviewerBaselineEntry(
                    reviewer_id="rev-002",
                    governed_action_class="rights_impacting",
                    calibration_status=CalibrationState.STALE.value,
                ),
                EVFReviewerBaselineEntry(
                    reviewer_id="rev-003",
                    governed_action_class="regulatory_exception",
                    calibration_status=CalibrationState.OUT_OF_SCOPE.value,
                ),
            ),
        )
        assert baseline.total_reviewers == 3
        assert len(baseline.current_reviewers) == 1
        assert len(baseline.stale_or_out_of_scope_reviewers) == 2
        stale_ids = [e.reviewer_id for e in baseline.stale_or_out_of_scope_reviewers]
        assert "rev-002" in stale_ids
        assert "rev-003" in stale_ids

    def test_coverage_summary_shape(self) -> None:
        baseline = EVFReviewerBaseline(
            entries=(
                EVFReviewerBaselineEntry(
                    reviewer_id="rev-001",
                    governed_action_class="high_risk_automated",
                    calibration_status=CalibrationState.CURRENT.value,
                ),
            ),
        )
        summary = baseline.coverage_summary()
        assert "total_reviewers" in summary
        assert "current_reviewers" in summary
        assert "stale_or_out_of_scope_reviewers" in summary
        assert "governed_action_classes_covered" in summary
        assert "systems_coverage_indicator" in summary
        assert "reviewer_coverage_indicator" in summary
        assert summary["reviewer_coverage_indicator"] == "complete"


class TestCadenceResolution:
    """Cadence config and resolve_cadence."""

    def test_resolve_default(self) -> None:
        days = resolve_cadence("high_risk_automated")
        assert days == 180

    def test_resolve_with_org_override(self) -> None:
        days = resolve_cadence(
            "high_risk_automated",
            org_overrides={"high_risk_automated": 90},
        )
        assert days == 90

    def test_resolve_unknown_class(self) -> None:
        days = resolve_cadence("unknown_class")
        assert days == 365  # default fallback

    def test_cadence_config_effective(self) -> None:
        cfg = CadenceConfig(
            decision_class="high_risk_automated",
            default_days=180,
            org_override_days=90,
        )
        assert cfg.effective_days == 90

    def test_cadence_config_no_override(self) -> None:
        cfg = CadenceConfig(
            decision_class="high_risk_automated",
            default_days=180,
        )
        assert cfg.effective_days == 180

    def test_cadence_config_as_dict(self) -> None:
        cfg = CadenceConfig(
            decision_class="high_risk_automated",
            default_days=180,
            org_override_days=90,
        )
        d = cfg.as_dict()
        assert d["decision_class"] == "high_risk_automated"
        assert d["effective_days"] == 90


# ===================================================================
# EVF Human Layer Bridge — combined report
# ===================================================================


class TestEVFHumanLayerReport:
    """3375-03: Combined report + systems vs reviewer coverage."""

    def test_empty_report(self) -> None:
        report = EVFHumanLayerReport()
        assert report.has_findings() is False
        d = report.as_dict()
        assert d["human_accountability"] is None
        assert d["ai_user_inventory"] is None
        assert d["reviewer_baseline"] is None

    def test_with_accountability(self) -> None:
        findings = HumanAccountabilityFindings(
            material_attributions=(
                MaterialAnswerAttribution(
                    domain_key="adoption_pathway",
                    question_id="ap-01",
                    information_provider=InformationProvider(
                        person_id="user-001",
                    ),
                    accountable_decision_maker=None,
                ),
            ),
        )
        report = EVFHumanLayerReport(
            human_accountability=findings,
        )
        assert report.has_findings() is True
        d = report.as_dict()
        assert d["human_accountability"] is not None
        assert len(d["human_accountability"]["findings"]) == 1

    def test_with_ai_user_inventory(self) -> None:
        inventory = AIUserInventory(
            entries=(
                AIUserEntry(
                    user_id="u-001",
                    risk_classification=UsageRiskClassification.LOW_RISK_PRODUCTIVITY,
                ),
            ),
        )
        report = EVFHumanLayerReport(ai_user_inventory=inventory)
        d = report.as_dict()
        assert d["ai_user_inventory"] is not None
        assert d["ai_user_inventory"]["total_users"] == 1

    def test_with_reviewer_baseline(self) -> None:
        baseline = EVFReviewerBaseline(
            entries=(
                EVFReviewerBaselineEntry(
                    reviewer_id="rev-001",
                    governed_action_class="high_risk_automated",
                    calibration_status=CalibrationState.CURRENT.value,
                ),
            ),
        )
        report = EVFHumanLayerReport(reviewer_baseline=baseline)
        d = report.as_dict()
        assert d["reviewer_baseline"] is not None
        assert d["coverage_distinction"] is not None
        assert "systems_coverage" in d["coverage_distinction"]
        assert "reviewer_coverage" in d["coverage_distinction"]

    def test_systems_vs_reviewer_coverage(self) -> None:
        """3375-03: EVF report distinguishes systems from reviewer coverage."""
        baseline = EVFReviewerBaseline(
            entries=(
                EVFReviewerBaselineEntry(
                    reviewer_id="rev-001",
                    governed_action_class="high_risk_automated",
                    calibration_status=CalibrationState.CURRENT.value,
                ),
            ),
        )
        report = EVFHumanLayerReport(reviewer_baseline=baseline)
        d = report.as_dict()
        cd = d["coverage_distinction"]
        assert cd["systems_coverage"] == "assessed"
        assert cd["reviewer_coverage"] in (
            "complete", "partial", "not_captured"
        )
        # Single current reviewer = complete coverage
        assert cd["reviewer_coverage"] == "complete"

    def test_no_reviewer_baseline_coverage(self) -> None:
        report = EVFHumanLayerReport()
        d = report.as_dict()
        assert d["coverage_distinction"]["reviewer_coverage"] == "not_captured"

    def test_findings_with_user_inventory_gap(self) -> None:
        inventory = AIUserInventory()
        report = EVFHumanLayerReport(ai_user_inventory=inventory)
        assert report.has_findings() is True
        d = report.as_dict()
        assert d["has_human_accountability_findings"] is True
