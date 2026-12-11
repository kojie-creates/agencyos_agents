"""
Tests for PolicyPackContract schema types - WQ-UNI-3257.

Covers:
  - REQ-3257-001: PolicyPackContract frozen dataclass with all required fields
  - REQ-3257-002: FrameworkReference frozen dataclass
  - REQ-3257-003: RuleIdentifier frozen dataclass
  - REQ-3257-004: BoundaryStateRecommendation frozen dataclass
  - REQ-3257-005: EvidenceRequirement frozen dataclass
  - REQ-3257-006: AuthorityConsentAccountability frozen dataclass
  - REQ-3257-007: Industry enum covers all ground-set industries + UNKNOWN
  - REQ-3257-008: ActionType enum covers expected action types + UNKNOWN
  - REQ-3257-009: Industry-agnostic behaviour (UNKNOWN sentinel)
  - REQ-3257-010: Serialization round-trip via to_dict()
"""

from __future__ import annotations

import json
import pytest

from src.protocols.runtime.policy_pack.schema import (
    Industry,
    ActionType,
    BoundaryStateKind,
    EvidenceCategory,
    AuthorityExpectation,
    ConsentExpectation,
    AccountabilityExpectation,
    FrameworkReference,
    RuleIdentifier,
    BoundaryStateRecommendation,
    EvidenceRequirement,
    AuthorityConsentAccountability,
    PolicyPackContract,
)


# ---------------------------------------------------------------------------
# REQ-3257-001: PolicyPackContract
# ---------------------------------------------------------------------------


class TestPolicyPackContract:
    """REQ-3257-001: PolicyPackContract is a frozen dataclass."""

    @staticmethod
    def _make_minimal_contract(**overrides) -> PolicyPackContract:
        kwargs = dict(
            policy_pack_id="pp-healthcare-1.0",
            name="Healthcare Baseline Pack",
            version="1.0.0",
            industry=Industry.HEALTHCARE,
            framework_refs=(
                FrameworkReference(
                    framework_id="HIPAA",
                    jurisdiction="US",
                    clause_ref="164.312",
                    description="Security and Privacy Controls",
                ),
            ),
            rules=(
                RuleIdentifier(
                    rule_id="HIPAA-164-312-a-1",
                    name="Access Control",
                    description="Implement access control measures",
                ),
            ),
            applicable_action_types=(ActionType.ACCESS, ActionType.PROCESS),
            boundary_recommendations=(),
            evidence_requirements=(),
            authority_consent_acct=(),
            metadata={"maintainer": "orin-system"},
        )
        kwargs.update(overrides)
        return PolicyPackContract(**kwargs)

    def test_all_fields_present(self) -> None:
        contract = self._make_minimal_contract()
        assert contract.policy_pack_id == "pp-healthcare-1.0"
        assert contract.name == "Healthcare Baseline Pack"
        assert contract.version == "1.0.0"
        assert contract.industry == Industry.HEALTHCARE
        assert len(contract.framework_refs) == 1
        assert len(contract.rules) == 1
        assert len(contract.applicable_action_types) == 2
        assert contract.boundary_recommendations == ()
        assert contract.evidence_requirements == ()
        assert contract.authority_consent_acct == ()
        assert contract.metadata == {"maintainer": "orin-system"}

    def test_frozen(self) -> None:
        contract = self._make_minimal_contract()
        with pytest.raises(AttributeError):
            contract.policy_pack_id = "different-id"  # type: ignore[misc]

    def test_to_dict_round_trip(self) -> None:
        contract = self._make_minimal_contract()
        d = contract.to_dict()
        assert d["policy_pack_id"] == "pp-healthcare-1.0"
        assert d["name"] == "Healthcare Baseline Pack"
        assert d["version"] == "1.0.0"
        assert d["industry"] == "healthcare"
        assert len(d["framework_refs"]) == 1
        assert len(d["rules"]) == 1
        assert d["applicable_action_types"] == ["access", "process"]
        assert d["metadata"] == {"maintainer": "orin-system"}

    def test_json_serializable(self) -> None:
        contract = self._make_minimal_contract()
        d = contract.to_dict()
        # Must not raise
        json.dumps(d)

    def test_empty_collections_default(self) -> None:
        contract = PolicyPackContract(
            policy_pack_id="pp-test",
            name="Test",
            version="0.1.0",
            industry=Industry.UNKNOWN,
            framework_refs=(),
            rules=(),
            applicable_action_types=(),
        )
        assert contract.boundary_recommendations == ()
        assert contract.evidence_requirements == ()
        assert contract.authority_consent_acct == ()


# ---------------------------------------------------------------------------
# REQ-3257-002: FrameworkReference
# ---------------------------------------------------------------------------


class TestFrameworkReference:
    """REQ-3257-002: FrameworkReference is a frozen dataclass."""

    def test_all_fields_present(self) -> None:
        ref = FrameworkReference(
            framework_id="EU_GDPR",
            jurisdiction="EU",
            clause_ref="Art. 9",
            description="Processing of special categories of data",
        )
        assert ref.framework_id == "EU_GDPR"
        assert ref.jurisdiction == "EU"
        assert ref.clause_ref == "Art. 9"
        assert ref.description == "Processing of special categories of data"

    def test_frozen(self) -> None:
        ref = FrameworkReference(
            framework_id="ISO_27001",
            jurisdiction="GLOBAL",
        )
        with pytest.raises(AttributeError):
            ref.framework_id = "PCI_DSS"  # type: ignore[misc]

    def test_minimal(self) -> None:
        ref = FrameworkReference(
            framework_id="PCI_DSS",
            jurisdiction="GLOBAL",
        )
        assert ref.clause_ref is None
        assert ref.description is None

    def test_to_dict(self) -> None:
        ref = FrameworkReference(
            framework_id="SOC_2",
            jurisdiction="US",
            clause_ref="CC6.1",
            description="Logical and physical access controls",
        )
        d = ref.to_dict()
        assert d["framework_id"] == "SOC_2"
        assert d["jurisdiction"] == "US"
        assert d["clause_ref"] == "CC6.1"


# ---------------------------------------------------------------------------
# REQ-3257-003: RuleIdentifier
# ---------------------------------------------------------------------------


class TestRuleIdentifier:
    """REQ-3257-003: RuleIdentifier is a frozen dataclass."""

    def test_all_fields_present(self) -> None:
        rule = RuleIdentifier(
            rule_id="GOV-R001",
            name="Access Control Rule",
            description="Controls access to sensitive data",
        )
        assert rule.rule_id == "GOV-R001"
        assert rule.name == "Access Control Rule"
        assert rule.description == "Controls access to sensitive data"

    def test_frozen(self) -> None:
        rule = RuleIdentifier(rule_id="R001", name="Test Rule")
        with pytest.raises(AttributeError):
            rule.rule_id = "R002"  # type: ignore[misc]

    def test_minimal(self) -> None:
        rule = RuleIdentifier(rule_id="R001", name="Test Rule")
        assert rule.description is None

    def test_to_dict(self) -> None:
        rule = RuleIdentifier(
            rule_id="HIPAA-164-312",
            name="Access Control",
        )
        d = rule.to_dict()
        assert d["rule_id"] == "HIPAA-164-312"
        assert d["name"] == "Access Control"


# ---------------------------------------------------------------------------
# REQ-3257-004: BoundaryStateRecommendation
# ---------------------------------------------------------------------------


class TestBoundaryStateRecommendation:
    """REQ-3257-004: BoundaryStateRecommendation is a frozen dataclass."""

    def test_all_fields_present(self) -> None:
        rec = BoundaryStateRecommendation(
            action_type=ActionType.ACCESS,
            state="approve",
            kind=BoundaryStateKind.RECOMMENDED,
            reason="Standard access for authorized actors",
        )
        assert rec.action_type == ActionType.ACCESS
        assert rec.state == "approve"
        assert rec.kind == BoundaryStateKind.RECOMMENDED
        assert rec.reason == "Standard access for authorized actors"

    def test_frozen(self) -> None:
        rec = BoundaryStateRecommendation(
            action_type=ActionType.PROCESS,
            state="block",
            kind=BoundaryStateKind.REQUIRED,
        )
        with pytest.raises(AttributeError):
            rec.state = "approve"  # type: ignore[misc]

    def test_required_kind(self) -> None:
        rec = BoundaryStateRecommendation(
            action_type=ActionType.DEPLOY,
            state="block",
            kind=BoundaryStateKind.REQUIRED,
        )
        assert rec.kind == BoundaryStateKind.REQUIRED

    def test_to_dict(self) -> None:
        rec = BoundaryStateRecommendation(
            action_type=ActionType.TRANSFER,
            state="hold",
            kind=BoundaryStateKind.RECOMMENDED,
        )
        d = rec.to_dict()
        assert d["action_type"] == "transfer"
        assert d["state"] == "hold"
        assert d["kind"] == "recommended"


# ---------------------------------------------------------------------------
# REQ-3257-005: EvidenceRequirement
# ---------------------------------------------------------------------------


class TestEvidenceRequirement:
    """REQ-3257-005: EvidenceRequirement is a frozen dataclass."""

    def test_all_fields_present(self) -> None:
        ev = EvidenceRequirement(
            category=EvidenceCategory.LOG,
            description="System audit log for access events",
            required=True,
            rule_refs=("HIPAA-164-312-a-1",),
        )
        assert ev.category == EvidenceCategory.LOG
        assert ev.description == "System audit log for access events"
        assert ev.required is True
        assert ev.rule_refs == ("HIPAA-164-312-a-1",)

    def test_frozen(self) -> None:
        ev = EvidenceRequirement(
            category=EvidenceCategory.REPORT,
            description="Quarterly compliance report",
        )
        with pytest.raises(AttributeError):
            ev.category = EvidenceCategory.CERTIFICATE  # type: ignore[misc]

    def test_defaults(self) -> None:
        ev = EvidenceRequirement(
            category=EvidenceCategory.ASSESSMENT,
            description="Risk assessment",
        )
        assert ev.required is True
        assert ev.rule_refs == ()

    def test_optional_evidence(self) -> None:
        ev = EvidenceRequirement(
            category=EvidenceCategory.CERTIFICATE,
            description="Optional SOC 2 certificate",
            required=False,
        )
        assert ev.required is False

    def test_to_dict(self) -> None:
        ev = EvidenceRequirement(
            category=EvidenceCategory.CONSENT_RECORD,
            description="Record of data subject consent",
            required=True,
            rule_refs=("GOV-R001",),
        )
        d = ev.to_dict()
        assert d["category"] == "consent_record"
        assert d["required"] is True
        assert d["rule_refs"] == ("GOV-R001",)


# ---------------------------------------------------------------------------
# REQ-3257-006: AuthorityConsentAccountability
# ---------------------------------------------------------------------------


class TestAuthorityConsentAccountability:
    """REQ-3257-006: AuthorityConsentAccountability is a frozen dataclass."""

    def test_all_fields_present(self) -> None:
        aca = AuthorityConsentAccountability(
            rule_id="GOV-R001",
            authority=AuthorityExpectation.INDEPENDENT,
            consent=ConsentExpectation.REQUIRED,
            accountability=AccountabilityExpectation.FULL_TRACE,
            description="Independent authority required with full audit trail",
        )
        assert aca.rule_id == "GOV-R001"
        assert aca.authority == AuthorityExpectation.INDEPENDENT
        assert aca.consent == ConsentExpectation.REQUIRED
        assert aca.accountability == AccountabilityExpectation.FULL_TRACE

    def test_frozen(self) -> None:
        aca = AuthorityConsentAccountability(
            rule_id="R001",
            authority=AuthorityExpectation.SELF,
            consent=ConsentExpectation.NOTIFIED,
            accountability=AccountabilityExpectation.DECISION_LOG,
        )
        with pytest.raises(AttributeError):
            aca.rule_id = "R002"  # type: ignore[misc]

    def test_not_specified_defaults(self) -> None:
        aca = AuthorityConsentAccountability(
            rule_id="R001",
            authority=AuthorityExpectation.NOT_SPECIFIED,
            consent=ConsentExpectation.NOT_SPECIFIED,
            accountability=AccountabilityExpectation.NOT_SPECIFIED,
        )
        assert aca.authority == AuthorityExpectation.NOT_SPECIFIED
        assert aca.consent == ConsentExpectation.NOT_SPECIFIED
        assert aca.accountability == AccountabilityExpectation.NOT_SPECIFIED

    def test_to_dict(self) -> None:
        aca = AuthorityConsentAccountability(
            rule_id="HIPAA-164-312",
            authority=AuthorityExpectation.SEGREGATED,
            consent=ConsentExpectation.OPT_IN,
            accountability=AccountabilityExpectation.FULL_TRACE,
        )
        d = aca.to_dict()
        assert d["rule_id"] == "HIPAA-164-312"
        assert d["authority"] == "segregated"
        assert d["consent"] == "opt_in"
        assert d["accountability"] == "full_trace"


# ---------------------------------------------------------------------------
# REQ-3257-007 / 008: Enum coverage
# ---------------------------------------------------------------------------


class TestIndustryEnum:
    """REQ-3257-007: Industry enum covers all ground-set industries + UNKNOWN."""

    def test_all_ground_set_industries_present(self) -> None:
        expected = {
            "healthcare",
            "finance",
            "hr",
            "public_sector",
            "cybersecurity",
            "insurance",
            "infrastructure",
            "enterprise_automation",
            "unknown",
        }
        actual = {m.value for m in Industry}
        assert actual == expected, f"Missing: {expected - actual}"

    def test_unknown_sentinel(self) -> None:
        assert Industry.UNKNOWN.value == "unknown"

    def test_unknown_allows_unsupported_industry(self) -> None:
        """Industry-agnostic: UNKNOWN sentinel for unsupported industries."""
        contract = PolicyPackContract(
            policy_pack_id="pp-custom-1.0",
            name="Custom Industry Pack",
            version="0.1.0",
            industry=Industry.UNKNOWN,
            framework_refs=(),
            rules=(),
            applicable_action_types=(),
        )
        assert contract.industry == Industry.UNKNOWN
        assert contract.industry.value == "unknown"


class TestActionTypeEnum:
    """REQ-3257-008: ActionType enum covers expected action types."""

    def test_expected_types_present(self) -> None:
        expected = {
            "access", "process", "store", "transfer", "share",
            "deploy", "train", "infer", "audit", "override",
            "escalate", "consent", "unknown",
        }
        actual = {m.value for m in ActionType}
        assert actual == expected, f"Missing: {expected - actual}"

    def test_unknown_sentinel(self) -> None:
        assert ActionType.UNKNOWN.value == "unknown"


# ---------------------------------------------------------------------------
# REQ-3257-009: Industry-agnostic behaviour
# ---------------------------------------------------------------------------


class TestIndustryAgnostic:
    """REQ-3257-009: Policy packs work with any or no specific industry."""

    def test_unknown_industry_contract(self) -> None:
        """Contract with UNKNOWN industry is valid - industry-agnostic."""
        contract = PolicyPackContract(
            policy_pack_id="pp-agnostic-1.0",
            name="Agnostic Governance Pack",
            version="1.0.0",
            industry=Industry.UNKNOWN,
            framework_refs=(
                FrameworkReference(
                    framework_id="ISO_27001",
                    jurisdiction="GLOBAL",
                ),
            ),
            rules=(
                RuleIdentifier(rule_id="BASE-001", name="Baseline Rule"),
            ),
            applicable_action_types=(ActionType.ACCESS,),
        )
        assert contract.industry == Industry.UNKNOWN

    def test_all_industries_creatable(self) -> None:
        """Each Industry value can be used to create a valid contract."""
        for industry in Industry:
            contract = PolicyPackContract(
                policy_pack_id=f"pp-{industry.value}-1.0",
                name=f"{industry.value.title()} Pack",
                version="1.0.0",
                industry=industry,
                framework_refs=(),
                rules=(),
                applicable_action_types=(),
            )
            assert contract.industry == industry


# ---------------------------------------------------------------------------
# REQ-3257-010: Serialization
# ---------------------------------------------------------------------------


class TestSerialization:
    """REQ-3257-010: Full contract serialization and deserialization."""

    def test_full_contract_to_dict(self) -> None:
        contract = PolicyPackContract(
            policy_pack_id="pp-finance-1.0",
            name="Finance Governance Pack",
            version="2.1.0",
            industry=Industry.FINANCE,
            framework_refs=(
                FrameworkReference("PCI_DSS", "GLOBAL", "3.4", "Cardholder data"),
                FrameworkReference("SOX", "US", "404", "Internal controls"),
            ),
            rules=(
                RuleIdentifier("FIN-001", "Transaction Monitoring"),
                RuleIdentifier("FIN-002", "Access Control"),
            ),
            applicable_action_types=(
                ActionType.ACCESS, ActionType.PROCESS, ActionType.TRANSFER,
            ),
            boundary_recommendations=(
                BoundaryStateRecommendation(
                    ActionType.ACCESS, "approve", BoundaryStateKind.RECOMMENDED,
                ),
                BoundaryStateRecommendation(
                    ActionType.TRANSFER, "block", BoundaryStateKind.REQUIRED,
                ),
            ),
            evidence_requirements=(
                EvidenceRequirement(
                    EvidenceCategory.LOG, "Transaction log", True,
                    ("FIN-001",),
                ),
                EvidenceRequirement(
                    EvidenceCategory.REPORT, "Quarterly audit report", True,
                ),
            ),
            authority_consent_acct=(
                AuthorityConsentAccountability(
                    "FIN-001",
                    AuthorityExpectation.SEGREGATED,
                    ConsentExpectation.NOT_SPECIFIED,
                    AccountabilityExpectation.FULL_TRACE,
                    "Segregation of duties for transaction monitoring",
                ),
            ),
            metadata={"maintainer": "orin-system", "doc_url": "https://docs.example.com/finance"},
        )

        d = contract.to_dict()

        # Top-level fields
        assert d["policy_pack_id"] == "pp-finance-1.0"
        assert d["name"] == "Finance Governance Pack"
        assert d["version"] == "2.1.0"
        assert d["industry"] == "finance"

        # Nested collections
        assert len(d["framework_refs"]) == 2
        assert d["framework_refs"][0]["framework_id"] == "PCI_DSS"
        assert d["framework_refs"][1]["jurisdiction"] == "US"

        assert len(d["rules"]) == 2
        assert d["rules"][0]["rule_id"] == "FIN-001"
        assert d["rules"][1]["rule_id"] == "FIN-002"

        assert d["applicable_action_types"] == ["access", "process", "transfer"]

        assert len(d["boundary_recommendations"]) == 2
        assert d["boundary_recommendations"][0]["action_type"] == "access"
        assert d["boundary_recommendations"][1]["kind"] == "required"

        assert len(d["evidence_requirements"]) == 2
        assert d["evidence_requirements"][0]["category"] == "log"

        assert len(d["authority_consent_acct"]) == 1
        assert d["authority_consent_acct"][0]["authority"] == "segregated"

        assert d["metadata"] == {
            "maintainer": "orin-system",
            "doc_url": "https://docs.example.com/finance",
        }

    def test_json_round_trip(self) -> None:
        contract = PolicyPackContract(
            policy_pack_id="pp-roundtrip",
            name="Round Trip Test",
            version="1.0.0",
            industry=Industry.CYBERSECURITY,
            framework_refs=(
                FrameworkReference("NIST_CSF", "US", "ID.AM", "Asset management"),
            ),
            rules=(
                RuleIdentifier("CS-001", "Asset Inventory"),
            ),
            applicable_action_types=(ActionType.ACCESS,),
        )
        d = contract.to_dict()
        blob = json.dumps(d, sort_keys=True)
        restored = json.loads(blob)
        assert restored["policy_pack_id"] == "pp-roundtrip"
        assert restored["industry"] == "cybersecurity"
        assert restored["framework_refs"][0]["framework_id"] == "NIST_CSF"
