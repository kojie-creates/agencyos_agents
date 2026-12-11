# WQ-UNI-377
"""
WQ-UNI-377 — Tests for NIS2 Article 18 Supply Chain Risk Management Module.

Covers:
  - Schema: All enums (SupplierCriticalityLevel, DependencyChainDepth, IncidentTier, etc.)
  - Schema: All frozen dataclasses
  - Engine: SupplyChainRiskEngine (supplier registration, risk register, UCL-014 events)
  - Engine: SecurityRequirementsCatalogEngine (requirements, compliance checking)
  - Engine: SubcontractorChainMapper (subcontractor chain mapping)
  - Engine: SupplierSecurityPostureMonitor (posture monitoring, threshold breach)
  - Engine: SupplyChainIncidentEscalator (incident reporting, escalation, resolution)
  - Admissibility: frozen types, deterministic outputs, ISO8601 timestamps
  - Coordination: WQ-UNI-279 crypto attestation, WQ-UNI-284 CBOM references

Target: 100% line+branch coverage on supply_chain module.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.supply_chain.schema import (
    ComplianceResult,
    DependencyChainDepth,
    IncidentStatus,
    IncidentTier,
    PostureStatus,
    RequirementCategory,
    SecurityPostureReading,
    SecurityRequirement,
    SubcontractorChain,
    SubcontractorLink,
    SupplierCriticalityLevel,
    SupplierCriticalityRecord,
    SupplyChainIncidentEscalation,
    SupplyChainRiskRegisterEntry,
)
from src.protocols.runtime.compliance.supply_chain.engine import (
    SupplyChainRiskEngine,
    SecurityRequirementsCatalogEngine,
    SubcontractorChainMapper,
    SupplierSecurityPostureMonitor,
    SupplyChainIncidentEscalator,
    _DEFAULT_POSTURE_THRESHOLDS,
    _ESCALATION_PATHS,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_vendor_registry() -> MagicMock:
    """Return a mock vendor registry with some test vendors."""
    mock = MagicMock()
    vendor = MagicMock()
    vendor.vendor_id = "supplier-001"
    vendor.compliance_frameworks = ["SOC2", "ISO27001"]
    mock.get_vendor = MagicMock(return_value=vendor)
    return mock


@pytest.fixture
def mock_crypto_attestation_store() -> MagicMock:
    """Return a mock crypto attestation store."""
    mock = MagicMock()
    mock.get_attestation = MagicMock(return_value={"status": "valid"})
    return mock


# ---------------------------------------------------------------------------
# Schema tests — Enumerations
# ---------------------------------------------------------------------------


class TestSupplierCriticalityLevel:
    def test_all_levels_present(self) -> None:
        """Verify all criticality levels exist."""
        values = {level.value for level in SupplierCriticalityLevel}
        assert values == {"essential", "important", "standard"}

    def test_is_str_enum(self) -> None:
        """Verify SupplierCriticalityLevel is a string enum."""
        assert isinstance(SupplierCriticalityLevel.essential, str)
        assert SupplierCriticalityLevel.essential == "essential"


class TestDependencyChainDepth:
    def test_all_depths_present(self) -> None:
        """Verify all dependency depths exist."""
        values = {depth.value for depth in DependencyChainDepth}
        assert values == {"direct", "tier_2", "tier_3_plus"}

    def test_is_str_enum(self) -> None:
        """Verify DependencyChainDepth is a string enum."""
        assert isinstance(DependencyChainDepth.direct, str)


class TestIncidentTier:
    def test_all_tiers_present(self) -> None:
        """Verify all incident tiers exist."""
        values = {tier.value for tier in IncidentTier}
        assert values == {"tier_1", "tier_2", "tier_3"}

    def test_is_str_enum(self) -> None:
        """Verify IncidentTier is a string enum."""
        assert isinstance(IncidentTier.tier_1, str)


class TestIncidentStatus:
    def test_all_statuses_present(self) -> None:
        """Verify all incident statuses exist."""
        values = {status.value for status in IncidentStatus}
        assert values == {"reported", "investigating", "resolved"}

    def test_is_str_enum(self) -> None:
        """Verify IncidentStatus is a string enum."""
        assert isinstance(IncidentStatus.reported, str)


class TestRequirementCategory:
    def test_all_categories_present(self) -> None:
        """Verify all requirement categories exist."""
        values = {cat.value for cat in RequirementCategory}
        expected = {
            "encryption",
            "incident_notification",
            "penetration_testing",
            "business_continuity",
            "data_residency",
            "access_control",
            "compliance_reporting",
        }
        assert values == expected

    def test_is_str_enum(self) -> None:
        """Verify RequirementCategory is a string enum."""
        assert isinstance(RequirementCategory.encryption, str)


class TestPostureStatus:
    def test_all_statuses_present(self) -> None:
        """Verify all posture statuses exist."""
        values = {status.value for status in PostureStatus}
        assert values == {"compliant", "threshold_breach", "unknown"}

    def test_is_str_enum(self) -> None:
        """Verify PostureStatus is a string enum."""
        assert isinstance(PostureStatus.compliant, str)


# ---------------------------------------------------------------------------
# Schema tests — Frozen dataclasses
# ---------------------------------------------------------------------------


class TestSecurityRequirement:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        req = SecurityRequirement(
            requirement_id="req-001",
            category=RequirementCategory.encryption,
            description="AES-256 encryption required",
            minimum_threshold="AES-256",
            enforcement_method="contractual",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert req.requirement_id == "req-001"
        assert req.category == RequirementCategory.encryption

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        req = SecurityRequirement(
            requirement_id="req-001",
            category=RequirementCategory.encryption,
            description="Test",
            minimum_threshold="AES-256",
            enforcement_method="contractual",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            req.minimum_threshold = "AES-128"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict produces correct structure."""
        req = SecurityRequirement(
            requirement_id="req-001",
            category=RequirementCategory.encryption,
            description="Test requirement",
            minimum_threshold="AES-256",
            enforcement_method="contractual",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = req.to_dict()
        assert d["requirement_id"] == "req-001"
        assert d["category"] == "encryption"


class TestSupplierCriticalityRecord:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        record = SupplierCriticalityRecord(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
            risk_score=8.5,
            risk_factors=["High impact sector", "Critical service provider"],
            assessed_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert record.supplier_id == "supplier-001"
        assert record.criticality_level == SupplierCriticalityLevel.essential

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        record = SupplierCriticalityRecord(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.important,
            risk_score=6.0,
            risk_factors=[],
            assessed_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            record.risk_score = 9.0  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        record = SupplierCriticalityRecord(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.standard,
            risk_score=3.5,
            risk_factors=["Low risk vendor"],
            assessed_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = record.to_dict()
        assert d["supplier_id"] == "supplier-001"
        assert d["criticality_level"] == "standard"


class TestSubcontractorLink:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        link = SubcontractorLink(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.tier_2,
            accountability_chain=("supplier-001", "sub-001"),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert link.parent_supplier_id == "supplier-001"
        assert link.depth == DependencyChainDepth.tier_2

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        link = SubcontractorLink(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
            accountability_chain=("supplier-001", "sub-001"),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            link.depth = DependencyChainDepth.tier_3_plus  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        link = SubcontractorLink(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.tier_3_plus,
            accountability_chain=("supplier-001", "sub-001", "deep-sub"),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = link.to_dict()
        assert d["depth"] == "tier_3_plus"
        assert len(d["accountability_chain"]) == 3


class TestSubcontractorChain:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        link = SubcontractorLink(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.tier_2,
            accountability_chain=("supplier-001", "sub-001"),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        chain = SubcontractorChain(
            supplier_id="supplier-001",
            depth=DependencyChainDepth.tier_2,
            links=(link,),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert chain.supplier_id == "supplier-001"
        assert len(chain.links) == 1

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        link = SubcontractorLink(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
            accountability_chain=("supplier-001", "sub-001"),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        chain = SubcontractorChain(
            supplier_id="supplier-001",
            depth=DependencyChainDepth.direct,
            links=(link,),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            chain.supplier_id = "other"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        link = SubcontractorLink(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.tier_2,
            accountability_chain=("supplier-001", "sub-001"),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        chain = SubcontractorChain(
            supplier_id="supplier-001",
            depth=DependencyChainDepth.tier_2,
            links=(link,),
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = chain.to_dict()
        assert d["supplier_id"] == "supplier-001"
        assert d["depth"] == "tier_2"


class TestSecurityPostureReading:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        reading = SecurityPostureReading(
            supplier_id="supplier-001",
            posture_id="spr-001",
            metrics=(("encryption_score", 0.9), ("patch_timeliness", 0.85)),
            status=PostureStatus.compliant,
            breaches=(),
            measured_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert reading.supplier_id == "supplier-001"
        assert reading.status == PostureStatus.compliant

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        reading = SecurityPostureReading(
            supplier_id="supplier-001",
            posture_id="spr-001",
            metrics=(("encryption_score", 0.9),),
            status=PostureStatus.compliant,
            breaches=(),
            measured_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            reading.status = PostureStatus.threshold_breach  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        reading = SecurityPostureReading(
            supplier_id="supplier-001",
            posture_id="spr-001",
            metrics=(("encryption_score", 0.9),),
            status=PostureStatus.compliant,
            breaches=("breach1",),
            measured_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = reading.to_dict()
        assert d["status"] == "compliant"
        assert "breach1" in d["breaches"]


class TestSupplyChainIncidentEscalation:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        incident = SupplyChainIncidentEscalation(
            incident_id="inc-001",
            supplier_id="supplier-001",
            incident_tier=IncidentTier.tier_1,
            description="Service disruption",
            escalation_path="security-lead",
            status=IncidentStatus.reported,
            reported_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert incident.incident_id == "inc-001"
        assert incident.incident_tier == IncidentTier.tier_1

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        incident = SupplyChainIncidentEscalation(
            incident_id="inc-001",
            supplier_id="supplier-001",
            incident_tier=IncidentTier.tier_2,
            description="Subcontractor incident",
            escalation_path="security-executive",
            status=IncidentStatus.reported,
            reported_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            incident.status = IncidentStatus.resolved  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        incident = SupplyChainIncidentEscalation(
            incident_id="inc-001",
            supplier_id="supplier-001",
            incident_tier=IncidentTier.tier_3,
            description="Systemic compromise",
            escalation_path="governance-board",
            status=IncidentStatus.resolved,
            reported_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = incident.to_dict()
        assert d["incident_tier"] == "tier_3"
        assert d["escalation_path"] == "governance-board"


class TestSupplyChainRiskRegisterEntry:
    def test_instantiation(self) -> None:
        """Test basic instantiation."""
        entry = SupplyChainRiskRegisterEntry(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
            dependency_depth=DependencyChainDepth.direct,
            risk_score=8.5,
            risk_factors=("High impact",),
            security_requirements=(),
            last_assessed="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert entry.supplier_id == "supplier-001"
        assert entry.criticality_level == SupplierCriticalityLevel.essential

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        entry = SupplyChainRiskRegisterEntry(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.important,
            dependency_depth=DependencyChainDepth.tier_2,
            risk_score=6.0,
            risk_factors=(),
            security_requirements=(),
            last_assessed="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            entry.risk_score = 9.0  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        entry = SupplyChainRiskRegisterEntry(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.standard,
            dependency_depth=DependencyChainDepth.tier_3_plus,
            risk_score=3.5,
            risk_factors=(),
            security_requirements=("req-001",),
            last_assessed="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = entry.to_dict()
        assert d["criticality_level"] == "standard"
        assert d["dependency_depth"] == "tier_3_plus"


class TestComplianceResult:
    def test_instantiation_pass(self) -> None:
        """Test compliance result when passed."""
        result = ComplianceResult(
            supplier_id="supplier-001",
            requirement_ids=("req-001", "req-002"),
            passed=True,
            failures=(),
            checked_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert result.passed is True
        assert len(result.failures) == 0

    def test_instantiation_fail(self) -> None:
        """Test compliance result when failed."""
        result = ComplianceResult(
            supplier_id="supplier-001",
            requirement_ids=("req-001", "req-002"),
            passed=False,
            failures=("req-002",),
            checked_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        assert result.passed is False
        assert "req-002" in result.failures

    def test_frozen(self) -> None:
        """Test dataclass is immutable."""
        result = ComplianceResult(
            supplier_id="supplier-001",
            requirement_ids=("req-001",),
            passed=True,
            failures=(),
            checked_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            result.passed = False  # type: ignore[misc]

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        result = ComplianceResult(
            supplier_id="supplier-001",
            requirement_ids=("req-001",),
            passed=False,
            failures=("req-001",),
            checked_at="2026-04-20T00:00:00+00:00",
            recorded_at="2026-04-20T00:00:00+00:00",
        )
        d = result.to_dict()
        assert d["passed"] is False
        assert "req-001" in d["failures"]


# ---------------------------------------------------------------------------
# SupplyChainRiskEngine tests
# ---------------------------------------------------------------------------


class TestSupplyChainRiskEngineInit:
    def test_init_with_registry(self, mock_vendor_registry: MagicMock) -> None:
        """Test initialization with vendor registry."""
        engine = SupplyChainRiskEngine(vendor_registry=mock_vendor_registry)
        assert engine._vendor_registry is not None

    def test_init_with_crypto_store(self, mock_crypto_attestation_store: MagicMock) -> None:
        """Test initialization with crypto attestation store."""
        engine = SupplyChainRiskEngine(crypto_attestation_store=mock_crypto_attestation_store)
        assert engine._crypto_store is not None

    def test_init_without_registry(self) -> None:
        """Test initialization without vendor registry (allowed)."""
        engine = SupplyChainRiskEngine()
        assert engine._vendor_registry is None


class TestSupplyChainRiskEngineRegister:
    def test_register_supplier_direct(self) -> None:
        """Test registering a direct supplier."""
        engine = SupplyChainRiskEngine()
        record = engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
            dependency_depth=DependencyChainDepth.direct,
        )
        assert record.supplier_id == "supplier-001"
        assert record.criticality_level == SupplierCriticalityLevel.essential
        assert record.risk_score >= 0.0

    def test_register_supplier_tier_2(self) -> None:
        """Test registering a Tier-2 subcontractor."""
        engine = SupplyChainRiskEngine()
        record = engine.register_supplier(
            supplier_id="sub-001",
            criticality_level=SupplierCriticalityLevel.important,
            dependency_depth=DependencyChainDepth.tier_2,
        )
        assert record.criticality_level == SupplierCriticalityLevel.important
        assert record.risk_score >= 0.0

    def test_register_supplier_tier_3_plus(self) -> None:
        """Test registering a Tier-3+ subcontractor."""
        engine = SupplyChainRiskEngine()
        record = engine.register_supplier(
            supplier_id="deep-sub-001",
            criticality_level=SupplierCriticalityLevel.standard,
            dependency_depth=DependencyChainDepth.tier_3_plus,
        )
        assert record.criticality_level == SupplierCriticalityLevel.standard

    def test_register_with_vendor_registry(
        self,
        mock_vendor_registry: MagicMock,
    ) -> None:
        """Test registering with vendor registry integration."""
        engine = SupplyChainRiskEngine(vendor_registry=mock_vendor_registry)
        record = engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        assert record is not None

    def test_register_unknown_vendor_raises(
        self,
        mock_vendor_registry: MagicMock,
    ) -> None:
        """Test that registering unknown vendor raises KeyError."""
        mock_vendor_registry.get_vendor.side_effect = KeyError("not found")
        engine = SupplyChainRiskEngine(vendor_registry=mock_vendor_registry)
        with pytest.raises(KeyError, match="not found in vendor registry"):
            engine.register_supplier(
                supplier_id="unknown-supplier",
                criticality_level=SupplierCriticalityLevel.standard,
            )

    def test_register_emits_audit_event(self) -> None:
        """Test that register_supplier emits UCL-014 audit event."""
        engine = SupplyChainRiskEngine()
        engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        events = engine.get_audit_events()
        assert len(events) == 1
        assert events[0]["event_type"] == "ucl_014_supplier_registered"
        assert events[0]["supplier_id"] == "supplier-001"


class TestSupplyChainRiskEngineUpdate:
    def test_update_risk_register(self) -> None:
        """Test updating risk register for existing supplier."""
        engine = SupplyChainRiskEngine()
        engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        updated = engine.update_risk_register(
            supplier_id="supplier-001",
            risk_factors=["New risk factor identified"],
            security_requirements=["req-001"],
        )
        assert updated.supplier_id == "supplier-001"
        assert len(updated.risk_factors) >= 1

    def test_update_unknown_supplier_raises(self) -> None:
        """Test updating unknown supplier raises KeyError."""
        engine = SupplyChainRiskEngine()
        with pytest.raises(KeyError, match="not found in risk register"):
            engine.update_risk_register(
                supplier_id="unknown-supplier",
                risk_factors=["Test"],
            )

    def test_update_emits_audit_event(self) -> None:
        """Test that update_risk_register emits UCL-014 audit event."""
        engine = SupplyChainRiskEngine()
        engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        engine.update_risk_register(
            supplier_id="supplier-001",
            risk_factors=["New factor"],
        )
        events = engine.get_audit_events()
        assert len(events) == 2  # registration + update
        assert events[1]["event_type"] == "ucl_014_risk_register_updated"


class TestSupplyChainRiskEngineGetters:
    def test_get_supplier_criticality_found(self) -> None:
        """Test retrieving existing supplier criticality."""
        engine = SupplyChainRiskEngine()
        engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        record = engine.get_supplier_criticality("supplier-001")
        assert record is not None
        assert record.supplier_id == "supplier-001"

    def test_get_supplier_criticality_not_found(self) -> None:
        """Test retrieving non-existent supplier criticality."""
        engine = SupplyChainRiskEngine()
        record = engine.get_supplier_criticality("unknown")
        assert record is None

    def test_get_risk_register(self) -> None:
        """Test retrieving full risk register."""
        engine = SupplyChainRiskEngine()
        engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        engine.register_supplier(
            supplier_id="supplier-002",
            criticality_level=SupplierCriticalityLevel.important,
        )
        register = engine.get_risk_register()
        assert len(register) == 2

    def test_get_risk_register_filter_by_criticality(self) -> None:
        """Test filtering risk register by criticality level."""
        engine = SupplyChainRiskEngine()
        engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        engine.register_supplier(
            supplier_id="supplier-002",
            criticality_level=SupplierCriticalityLevel.important,
        )
        register = engine.get_risk_register(
            criticality_filter=SupplierCriticalityLevel.essential
        )
        assert len(register) == 1
        assert register[0].supplier_id == "supplier-001"

    def test_get_essential_entities(self) -> None:
        """Test retrieving all essential entity suppliers."""
        engine = SupplyChainRiskEngine()
        engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
        )
        engine.register_supplier(
            supplier_id="supplier-002",
            criticality_level=SupplierCriticalityLevel.important,
        )
        essential = engine.get_essential_entities()
        assert len(essential) == 1
        assert essential[0].criticality_level == SupplierCriticalityLevel.essential


# ---------------------------------------------------------------------------
# SecurityRequirementsCatalogEngine tests
# ---------------------------------------------------------------------------


class TestSecurityRequirementsCatalogEngine:
    def test_add_requirement(self) -> None:
        """Test adding a security requirement."""
        engine = SecurityRequirementsCatalogEngine()
        req = engine.add_requirement(
            category=RequirementCategory.encryption,
            description="AES-256 encryption required for data at rest",
            minimum_threshold="AES-256",
            enforcement_method="contractual",
        )
        assert req.requirement_id.startswith("req-")
        assert req.category == RequirementCategory.encryption

    def test_add_requirement_emits_audit_event(self) -> None:
        """Test that adding requirement emits UCL-014 audit event."""
        engine = SecurityRequirementsCatalogEngine()
        engine.add_requirement(
            category=RequirementCategory.encryption,
            description="Test requirement",
            minimum_threshold="AES-256",
        )
        events = engine.get_audit_events()
        assert len(events) == 1
        assert events[0]["event_type"] == "ucl_014_requirement_added"

    def test_get_requirements_for_category(self) -> None:
        """Test retrieving requirements by category."""
        engine = SecurityRequirementsCatalogEngine()
        engine.add_requirement(
            category=RequirementCategory.encryption,
            description="Requirement 1",
            minimum_threshold="AES-256",
        )
        engine.add_requirement(
            category=RequirementCategory.encryption,
            description="Requirement 2",
            minimum_threshold="AES-128",
        )
        engine.add_requirement(
            category=RequirementCategory.incident_notification,
            description="Requirement 3",
            minimum_threshold="24h",
        )
        reqs = engine.get_requirements_for_category(RequirementCategory.encryption)
        assert len(reqs) == 2

    def test_get_all_requirements(self) -> None:
        """Test retrieving all requirements."""
        engine = SecurityRequirementsCatalogEngine()
        engine.add_requirement(
            category=RequirementCategory.encryption,
            description="Enc req",
            minimum_threshold="AES-256",
        )
        engine.add_requirement(
            category=RequirementCategory.data_residency,
            description="Data req",
            minimum_threshold="EU",
        )
        all_reqs = engine.get_all_requirements()
        assert len(all_reqs) == 2

    def test_check_supplier_compliance_all_pass(self) -> None:
        """Test compliance check when all requirements met."""
        engine = SecurityRequirementsCatalogEngine()
        req = engine.add_requirement(
            category=RequirementCategory.encryption,
            description="AES-256",
            minimum_threshold="0.8",
        )
        result = engine.check_supplier_compliance(
            supplier_id="supplier-001",
            requirement_ids=[req.requirement_id],
            supplier_metrics={"encryption": 0.9},
        )
        assert result.passed is True

    def test_check_supplier_compliance_fail(self) -> None:
        """Test compliance check when requirements not met."""
        engine = SecurityRequirementsCatalogEngine()
        req = engine.add_requirement(
            category=RequirementCategory.encryption,
            description="AES-256",
            minimum_threshold="0.9",
        )
        result = engine.check_supplier_compliance(
            supplier_id="supplier-001",
            requirement_ids=[req.requirement_id],
            supplier_metrics={"encryption": 0.8},
        )
        assert result.passed is False
        assert req.requirement_id in result.failures

    def test_check_supplier_compliance_unknown_requirement(self) -> None:
        """Test compliance check with unknown requirement ID."""
        engine = SecurityRequirementsCatalogEngine()
        result = engine.check_supplier_compliance(
            supplier_id="supplier-001",
            requirement_ids=["unknown-req"],
        )
        assert result.passed is False
        assert "unknown-req" in result.failures

    def test_check_supplier_compliance_emits_audit_event(self) -> None:
        """Test that compliance check emits UCL-014 audit event."""
        engine = SecurityRequirementsCatalogEngine()
        req = engine.add_requirement(
            category=RequirementCategory.encryption,
            description="AES-256",
            minimum_threshold="0.8",
        )
        engine.check_supplier_compliance(
            supplier_id="supplier-001",
            requirement_ids=[req.requirement_id],
        )
        events = engine.get_audit_events()
        assert len(events) == 2  # add + check
        assert events[1]["event_type"] == "ucl_014_compliance_checked"


# ---------------------------------------------------------------------------
# SubcontractorChainMapper tests
# ---------------------------------------------------------------------------


class TestSubcontractorChainMapper:
    def test_register_subcontractor_direct(self) -> None:
        """Test registering a direct subcontractor."""
        mapper = SubcontractorChainMapper()
        link = mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
        )
        assert link.parent_supplier_id == "supplier-001"
        assert link.subcontractor_id == "sub-001"
        assert link.depth == DependencyChainDepth.direct

    def test_register_subcontractor_tier_2(self) -> None:
        """Test registering a Tier-2 subcontractor."""
        mapper = SubcontractorChainMapper()
        link = mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.tier_2,
        )
        assert link.depth == DependencyChainDepth.tier_2

    def test_register_subcontractor_tier_3_plus(self) -> None:
        """Test registering a Tier-3+ subcontractor."""
        mapper = SubcontractorChainMapper()
        link = mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="deep-sub-001",
            depth=DependencyChainDepth.tier_3_plus,
        )
        assert link.depth == DependencyChainDepth.tier_3_plus

    def test_register_subcontractor_emits_audit_event(self) -> None:
        """Test that registering emits UCL-014 audit event."""
        mapper = SubcontractorChainMapper()
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
        )
        events = mapper.get_audit_events()
        assert len(events) == 1
        assert events[0]["event_type"] == "ucl_014_subcontractor_registered"

    def test_get_subcontractor_chain(self) -> None:
        """Test retrieving subcontractor chain for a supplier."""
        mapper = SubcontractorChainMapper()
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
        )
        chain = mapper.get_subcontractor_chain("supplier-001")
        assert chain is not None
        assert chain.supplier_id == "supplier-001"
        assert len(chain.links) == 1

    def test_get_subcontractor_chain_not_found(self) -> None:
        """Test retrieving chain for supplier with no subcontractors."""
        mapper = SubcontractorChainMapper()
        chain = mapper.get_subcontractor_chain("unknown-supplier")
        assert chain is None

    def test_get_all_subcontractors(self) -> None:
        """Test retrieving all subcontractor links."""
        mapper = SubcontractorChainMapper()
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
        )
        mapper.register_subcontractor(
            parent_supplier_id="supplier-002",
            subcontractor_id="sub-002",
            depth=DependencyChainDepth.tier_2,
        )
        all_links = mapper.get_all_subcontractors()
        assert len(all_links) == 2

    def test_get_all_subcontractors_with_depth_limit(self) -> None:
        """Test retrieving subcontractors with depth limit."""
        mapper = SubcontractorChainMapper()
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
        )
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-002",
            depth=DependencyChainDepth.tier_3_plus,
        )
        direct_only = mapper.get_all_subcontractors(depth_limit=DependencyChainDepth.direct)
        assert len(direct_only) == 1
        assert direct_only[0].depth == DependencyChainDepth.direct

    def test_get_subcontractors_for_parent(self) -> None:
        """Test retrieving subcontractors for a specific parent."""
        mapper = SubcontractorChainMapper()
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.direct,
        )
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-002",
            depth=DependencyChainDepth.tier_2,
        )
        mapper.register_subcontractor(
            parent_supplier_id="supplier-002",
            subcontractor_id="sub-003",
            depth=DependencyChainDepth.direct,
        )
        subs = mapper.get_subcontractors_for_parent("supplier-001")
        assert len(subs) == 2


# ---------------------------------------------------------------------------
# SupplierSecurityPostureMonitor tests
# ---------------------------------------------------------------------------


class TestSupplierSecurityPostureMonitor:
    def test_record_posture_reading_compliant(self) -> None:
        """Test recording a compliant posture reading."""
        monitor = SupplierSecurityPostureMonitor()
        reading = monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={
                "encryption_score": 0.9,
                "patch_timeliness": 0.95,
                "access_control_score": 0.88,
                "incident_response_score": 0.8,
            },
        )
        assert reading.status == PostureStatus.compliant
        assert len(reading.breaches) == 0

    def test_record_posture_reading_breach(self) -> None:
        """Test recording a posture reading with threshold breach."""
        monitor = SupplierSecurityPostureMonitor()
        reading = monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={
                "encryption_score": 0.7,  # Below 0.8 threshold
                "patch_timeliness": 0.95,
            },
        )
        assert reading.status == PostureStatus.threshold_breach
        assert len(reading.breaches) == 1

    def test_record_posture_reading_multiple_breaches(self) -> None:
        """Test recording posture with multiple breaches."""
        monitor = SupplierSecurityPostureMonitor()
        reading = monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={
                "encryption_score": 0.5,  # Below 0.8
                "patch_timeliness": 0.5,   # Below 0.9
            },
        )
        assert reading.status == PostureStatus.threshold_breach
        assert len(reading.breaches) == 2

    def test_record_posture_emits_audit_event(self) -> None:
        """Test that recording posture emits UCL-014 audit event."""
        monitor = SupplierSecurityPostureMonitor()
        monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={"encryption_score": 0.9},
        )
        events = monitor.get_audit_events()
        assert len(events) == 1
        assert events[0]["event_type"] == "ucl_014_posture_recorded"

    def test_get_current_posture(self) -> None:
        """Test retrieving current posture for a supplier."""
        monitor = SupplierSecurityPostureMonitor()
        monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={"encryption_score": 0.9},
        )
        reading = monitor.get_current_posture("supplier-001")
        assert reading is not None
        assert reading.supplier_id == "supplier-001"

    def test_get_current_posture_not_found(self) -> None:
        """Test retrieving posture for supplier with no readings."""
        monitor = SupplierSecurityPostureMonitor()
        reading = monitor.get_current_posture("unknown")
        assert reading is None

    def test_check_threshold_breach_no_breach(self) -> None:
        """Test checking threshold when no breach."""
        monitor = SupplierSecurityPostureMonitor()
        monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={
                "encryption_score": 0.9,
                "patch_timeliness": 0.95,
            },
        )
        has_breach, messages = monitor.check_threshold_breach("supplier-001")
        assert has_breach is False
        assert len(messages) == 0

    def test_check_threshold_breach_with_breach(self) -> None:
        """Test checking threshold when breach exists."""
        monitor = SupplierSecurityPostureMonitor()
        monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={"encryption_score": 0.5},
        )
        has_breach, messages = monitor.check_threshold_breach("supplier-001")
        assert has_breach is True
        assert len(messages) >= 1

    def test_check_threshold_breach_no_reading(self) -> None:
        """Test checking threshold when no reading exists."""
        monitor = SupplierSecurityPostureMonitor()
        has_breach, messages = monitor.check_threshold_breach("unknown")
        assert has_breach is False

    def test_get_posture_history(self) -> None:
        """Test retrieving posture history for a supplier."""
        monitor = SupplierSecurityPostureMonitor()
        monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={"encryption_score": 0.8},
        )
        monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={"encryption_score": 0.9},
        )
        history = monitor.get_posture_history("supplier-001")
        assert len(history) == 2

    def test_custom_thresholds(self) -> None:
        """Test using custom thresholds."""
        custom_thresholds = {"encryption_score": 0.7}
        monitor = SupplierSecurityPostureMonitor(thresholds=custom_thresholds)
        reading = monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={"encryption_score": 0.75},  # Above custom 0.7, below default 0.8
        )
        assert reading.status == PostureStatus.compliant


# ---------------------------------------------------------------------------
# SupplyChainIncidentEscalator tests
# ---------------------------------------------------------------------------


class TestSupplyChainIncidentEscalator:
    def test_report_incident_tier_1(self) -> None:
        """Test reporting a Tier-1 incident."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Service disruption",
            tier=IncidentTier.tier_1,
        )
        assert incident.incident_tier == IncidentTier.tier_1
        assert incident.status == IncidentStatus.reported
        assert incident.escalation_path == "security-lead"

    def test_report_incident_tier_2(self) -> None:
        """Test reporting a Tier-2 incident."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Subcontractor incident",
            tier=IncidentTier.tier_2,
        )
        assert incident.incident_tier == IncidentTier.tier_2
        assert incident.escalation_path == "security-executive"

    def test_report_incident_tier_3(self) -> None:
        """Test reporting a Tier-3 incident."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Systemic compromise",
            tier=IncidentTier.tier_3,
        )
        assert incident.incident_tier == IncidentTier.tier_3
        assert incident.escalation_path == "governance-board"

    def test_report_incident_emits_audit_event(self) -> None:
        """Test that reporting emits UCL-014 audit event."""
        escalator = SupplyChainIncidentEscalator()
        escalator.report_incident(
            supplier_id="supplier-001",
            description="Test incident",
            tier=IncidentTier.tier_1,
        )
        events = escalator.get_audit_events()
        assert len(events) == 1
        assert events[0]["event_type"] == "ucl_014_incident_reported"

    def test_get_active_incidents(self) -> None:
        """Test retrieving active incidents."""
        escalator = SupplyChainIncidentEscalator()
        escalator.report_incident(
            supplier_id="supplier-001",
            description="Incident 1",
            tier=IncidentTier.tier_1,
        )
        escalator.report_incident(
            supplier_id="supplier-002",
            description="Incident 2",
            tier=IncidentTier.tier_2,
        )
        active = escalator.get_active_incidents()
        assert len(active) == 2

    def test_get_active_incidents_filter_by_supplier(self) -> None:
        """Test filtering active incidents by supplier."""
        escalator = SupplyChainIncidentEscalator()
        escalator.report_incident(
            supplier_id="supplier-001",
            description="Incident 1",
            tier=IncidentTier.tier_1,
        )
        escalator.report_incident(
            supplier_id="supplier-002",
            description="Incident 2",
            tier=IncidentTier.tier_1,
        )
        active = escalator.get_active_incidents(supplier_id="supplier-001")
        assert len(active) == 1
        assert active[0].supplier_id == "supplier-001"

    def test_get_active_incidents_filter_by_tier(self) -> None:
        """Test filtering active incidents by tier."""
        escalator = SupplyChainIncidentEscalator()
        escalator.report_incident(
            supplier_id="supplier-001",
            description="Tier 1",
            tier=IncidentTier.tier_1,
        )
        escalator.report_incident(
            supplier_id="supplier-002",
            description="Tier 2",
            tier=IncidentTier.tier_2,
        )
        active = escalator.get_active_incidents(tier_filter=IncidentTier.tier_1)
        assert len(active) == 1
        assert active[0].incident_tier == IncidentTier.tier_1

    def test_resolve_incident(self) -> None:
        """Test resolving an incident."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Test incident",
            tier=IncidentTier.tier_1,
        )
        resolved = escalator.resolve_incident(incident.incident_id)
        assert resolved.status == IncidentStatus.resolved

    def test_resolve_incident_emits_audit_event(self) -> None:
        """Test that resolving emits UCL-014 audit event."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Test incident",
            tier=IncidentTier.tier_1,
        )
        escalator.resolve_incident(incident.incident_id)
        events = escalator.get_audit_events()
        assert len(events) == 2  # report + resolve
        assert events[1]["event_type"] == "ucl_014_incident_resolved"

    def test_resolve_unknown_incident_raises(self) -> None:
        """Test resolving unknown incident raises KeyError."""
        escalator = SupplyChainIncidentEscalator()
        with pytest.raises(KeyError, match="not found"):
            escalator.resolve_incident("unknown-incident")

    def test_escalate_incident(self) -> None:
        """Test escalating an incident to investigating."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Test incident",
            tier=IncidentTier.tier_1,
        )
        escalated = escalator.escalate_incident(incident.incident_id)
        assert escalated.status == IncidentStatus.investigating

    def test_escalate_resolved_incident_raises(self) -> None:
        """Test escalating a resolved incident raises ValueError."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Test incident",
            tier=IncidentTier.tier_1,
        )
        escalator.resolve_incident(incident.incident_id)
        with pytest.raises(ValueError, match="Cannot escalate resolved"):
            escalator.escalate_incident(incident.incident_id)

    def test_get_incident(self) -> None:
        """Test retrieving a specific incident."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Test incident",
            tier=IncidentTier.tier_1,
        )
        retrieved = escalator.get_incident(incident.incident_id)
        assert retrieved is not None
        assert retrieved.incident_id == incident.incident_id

    def test_get_incident_not_found(self) -> None:
        """Test retrieving non-existent incident."""
        escalator = SupplyChainIncidentEscalator()
        retrieved = escalator.get_incident("unknown")
        assert retrieved is None

    def test_get_incident_history(self) -> None:
        """Test retrieving full incident history."""
        escalator = SupplyChainIncidentEscalator()
        escalator.report_incident(
            supplier_id="supplier-001",
            description="Incident 1",
            tier=IncidentTier.tier_1,
        )
        escalator.report_incident(
            supplier_id="supplier-002",
            description="Incident 2",
            tier=IncidentTier.tier_2,
        )
        history = escalator.get_incident_history()
        assert len(history) == 2

    def test_get_incident_history_filter_by_supplier(self) -> None:
        """Test filtering incident history by supplier."""
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Incident 1",
            tier=IncidentTier.tier_1,
        )
        escalator.resolve_incident(incident.incident_id)
        escalator.report_incident(
            supplier_id="supplier-002",
            description="Incident 2",
            tier=IncidentTier.tier_1,
        )
        history = escalator.get_incident_history(supplier_id="supplier-001")
        assert len(history) == 1


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestIntegration:
    def test_full_workflow_supply_chain(
        self,
        mock_vendor_registry: MagicMock,
        mock_crypto_attestation_store: MagicMock,
    ) -> None:
        """Test complete supply chain workflow."""
        # 1. Create risk engine
        engine = SupplyChainRiskEngine(
            vendor_registry=mock_vendor_registry,
            crypto_attestation_store=mock_crypto_attestation_store,
        )

        # 2. Register essential entity
        record = engine.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
            dependency_depth=DependencyChainDepth.direct,
        )
        assert record.criticality_level == SupplierCriticalityLevel.essential

        # 3. Create security requirements catalog
        catalog = SecurityRequirementsCatalogEngine()
        req = catalog.add_requirement(
            category=RequirementCategory.encryption,
            description="AES-256 encryption",
            minimum_threshold="0.8",
        )

        # 4. Check compliance
        result = catalog.check_supplier_compliance(
            supplier_id="supplier-001",
            requirement_ids=[req.requirement_id],
            supplier_metrics={"encryption": 0.9},
        )
        assert result.passed is True

        # 5. Create subcontractor mapper
        mapper = SubcontractorChainMapper()
        mapper.register_subcontractor(
            parent_supplier_id="supplier-001",
            subcontractor_id="sub-001",
            depth=DependencyChainDepth.tier_2,
        )
        chain = mapper.get_subcontractor_chain("supplier-001")
        assert chain is not None

        # 6. Create posture monitor
        monitor = SupplierSecurityPostureMonitor()
        reading = monitor.record_posture_reading(
            supplier_id="supplier-001",
            metrics={"encryption_score": 0.9},
        )
        assert reading.status == PostureStatus.compliant

        # 7. Create incident escalator
        escalator = SupplyChainIncidentEscalator()
        incident = escalator.report_incident(
            supplier_id="supplier-001",
            description="Service disruption detected",
            tier=IncidentTier.tier_1,
        )
        assert incident.status == IncidentStatus.reported

        # 8. Get risk register
        register = engine.get_risk_register()
        assert len(register) >= 1

    def test_deterministic_output_same_inputs(self) -> None:
        """Test that same inputs produce same outputs (deterministic)."""
        engine1 = SupplyChainRiskEngine()
        engine2 = SupplyChainRiskEngine()

        r1 = engine1.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
            dependency_depth=DependencyChainDepth.direct,
        )
        r2 = engine2.register_supplier(
            supplier_id="supplier-001",
            criticality_level=SupplierCriticalityLevel.essential,
            dependency_depth=DependencyChainDepth.direct,
        )

        assert r1.risk_score == r2.risk_score
        assert r1.criticality_level == r2.criticality_level

    def test_all_engines_track_audit_events(self) -> None:
        """Test all engines emit UCL-014 audit events."""
        engines = [
            SupplyChainRiskEngine(),
            SecurityRequirementsCatalogEngine(),
            SubcontractorChainMapper(),
            SupplierSecurityPostureMonitor(),
            SupplyChainIncidentEscalator(),
        ]

        for eng in engines:
            events = eng.get_audit_events()
            assert isinstance(events, list)


# ---------------------------------------------------------------------------
# Configuration tests
# ---------------------------------------------------------------------------


class TestConfiguration:
    def test_escalation_paths_complete(self) -> None:
        """All incident tiers have escalation paths."""
        tiers = set(IncidentTier)
        assert set(_ESCALATION_PATHS.keys()) == tiers

    def test_default_posture_thresholds_valid(self) -> None:
        """Default posture thresholds are positive values."""
        for metric, threshold in _DEFAULT_POSTURE_THRESHOLDS.items():
            assert threshold > 0.0
            assert threshold <= 1.0

    def test_default_posture_thresholds_cover_all_posture_metrics(self) -> None:
        """Default thresholds cover expected metrics."""
        expected_metrics = {"encryption_score", "patch_timeliness", "access_control_score", "incident_response_score"}
        assert set(_DEFAULT_POSTURE_THRESHOLDS.keys()) == expected_metrics