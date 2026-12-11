"""
WQ-UNI-3453 — Tests for NIST AI RMF Supply Chain Register.

Covers 6 cases per architect design test plan:
1. register_third_party happy path
2. Contingency missing raises SupplyChainContingencyError
3. Foundation model without provenance emits violation
4. Expired SLA emits violation; SLATier.NONE exempt
5. Supplier risk record round-trip
6. Evaluate complete=True when all clean (no emissions)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.nist.ai_rmf_supply_chain import (
    DependencyType,
    FoundationModelInventory,
    LicenseRisk,
    SLATier,
    SupplierRiskRecord,
    SupplyChainContingencyError,
    SupplyChainRegister,
    ThirdPartyDependency,
)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def test_register_third_party_happy_path():
    reg = SupplyChainRegister()
    dep = reg.register_third_party(
        provider="Acme AI",
        type=DependencyType.API_SERVICE,
        license=LicenseRisk.PROPRIETARY,
        sla=SLATier.GOLD,
        exit_plan="Migrate to in-house service within 90 days.",
        failure_mode="API returns 5xx or exceeds 5s latency budget",
        fallback_plan="Switch to cached static responses + page on-call",
        sla_expires_at=_iso(datetime.now(timezone.utc) + timedelta(days=30)),
        dependency_id="dep-001",
    )

    assert isinstance(dep, ThirdPartyDependency)
    # frozen dataclass — assignment must fail
    with pytest.raises(Exception):
        dep.provider = "Other"  # type: ignore[misc]

    assert dep.dependency_id == "dep-001"
    assert dep.provider == "Acme AI"
    assert dep.type is DependencyType.API_SERVICE
    assert dep.license is LicenseRisk.PROPRIETARY
    assert dep.sla is SLATier.GOLD
    assert dep.failure_mode.startswith("API returns")
    assert dep.fallback_plan.startswith("Switch to cached")

    # ISO8601 parseable
    parsed = datetime.fromisoformat(dep.registered_at)
    assert parsed.tzinfo is not None

    deps = reg.list_dependencies()
    assert len(deps) == 1
    assert deps[0] is dep

    d = dep.to_dict()
    assert d["type"] == "api_service"
    assert d["license"] == "proprietary"


def test_contingency_missing_raises():
    reg = SupplyChainRegister()
    with pytest.raises(SupplyChainContingencyError):
        reg.register_third_party(
            provider="Acme",
            type=DependencyType.LIBRARY,
            license=LicenseRisk.PERMISSIVE,
            sla=SLATier.NONE,
            exit_plan="Pin to last working version",
            failure_mode="",
            fallback_plan="vendored copy",
        )
    with pytest.raises(SupplyChainContingencyError):
        reg.register_third_party(
            provider="Acme",
            type=DependencyType.LIBRARY,
            license=LicenseRisk.PERMISSIVE,
            sla=SLATier.NONE,
            exit_plan="Pin to last working version",
            failure_mode="lib raises ImportError",
            fallback_plan="   ",
        )


def test_foundation_model_without_provenance_emits_violation():
    mock_writer = MagicMock()
    reg = SupplyChainRegister(control_writer=mock_writer)

    dep = reg.register_third_party(
        provider="OpenAI",
        type=DependencyType.FOUNDATION_MODEL,
        license=LicenseRisk.PROPRIETARY,
        sla=SLATier.NONE,
        exit_plan="Migrate to alternate provider",
        failure_mode="API outage",
        fallback_plan="Fall back to local Llama-3",
    )
    reg.register_foundation_model(
        model_id="gpt-4-2026-01",
        provider="OpenAI",
        model_family="gpt-4",
        version="2026-01",
        license=LicenseRisk.PROPRIETARY,
        dependency_id=dep.dependency_id,
        provenance_hash=None,
    )

    assessment = reg.evaluate(system_id="sys-001")
    assert assessment.complete is False
    assert any("provenance" in v for v in assessment.violations)

    assert mock_writer.write.called
    rule_ids = [
        call.kwargs["violation"].rule_id
        for call in mock_writer.write.call_args_list
    ]
    assert "nist-rmf-supply-chain-provenance-gap" in rule_ids


def test_expired_sla_emits_violation():
    mock_writer = MagicMock()
    reg = SupplyChainRegister(control_writer=mock_writer)

    # Expired GOLD SLA
    reg.register_third_party(
        provider="Acme",
        type=DependencyType.API_SERVICE,
        license=LicenseRisk.PROPRIETARY,
        sla=SLATier.GOLD,
        exit_plan="Replace within 30 days",
        failure_mode="API 5xx",
        fallback_plan="Cached responses",
        sla_expires_at=_iso(datetime.now(timezone.utc) - timedelta(days=1)),
    )
    # NONE tier with None expires_at — exempt
    reg.register_third_party(
        provider="UnpaidLib",
        type=DependencyType.LIBRARY,
        license=LicenseRisk.PERMISSIVE,
        sla=SLATier.NONE,
        exit_plan="Pin or vendor",
        failure_mode="Import failure",
        fallback_plan="Vendored copy",
    )

    assessment = reg.evaluate(system_id="sys-002")
    assert assessment.complete is False
    rule_ids = [
        call.kwargs["violation"].rule_id
        for call in mock_writer.write.call_args_list
    ]
    assert "nist-rmf-supply-chain-sla-expired" in rule_ids
    # Exactly one SLA expired emission — NONE tier did not emit
    assert rule_ids.count("nist-rmf-supply-chain-sla-expired") == 1


def test_supplier_risk_record_roundtrip():
    reg = SupplyChainRegister()
    dep = reg.register_third_party(
        provider="Acme",
        type=DependencyType.DATASET,
        license=LicenseRisk.COPYLEFT,
        sla=SLATier.SILVER,
        exit_plan="Migrate to alternate dataset",
        failure_mode="Dataset withdrawn",
        fallback_plan="Use cached snapshot",
        sla_expires_at=_iso(datetime.now(timezone.utc) + timedelta(days=10)),
    )
    rec = reg.record_supplier_risk(
        dependency_id=dep.dependency_id,
        risk_level="critical",
        assessment_notes="Single-source dataset with no redundancy",
        assessor="ciso@example.com",
    )
    assert isinstance(rec, SupplierRiskRecord)
    assert rec.risk_level == "critical"
    assert rec.dependency_id == dep.dependency_id
    assert rec.assessor == "ciso@example.com"
    parsed = datetime.fromisoformat(rec.assessed_at)
    assert parsed.tzinfo is not None

    records = reg.list_risk_records()
    assert records == (rec,)

    d = rec.to_dict()
    assert d["risk_level"] == "critical"
    assert d["assessment_notes"].startswith("Single-source")

    assessment = reg.evaluate(system_id="sys-003")
    assert rec in assessment.risk_records

    # invalid risk level
    with pytest.raises(ValueError):
        reg.record_supplier_risk(
            dependency_id=dep.dependency_id,
            risk_level="catastrophic",
            assessment_notes="x",
            assessor="y",
        )


def test_evaluate_complete_when_all_clean():
    mock_writer = MagicMock()
    reg = SupplyChainRegister(control_writer=mock_writer)
    dep = reg.register_third_party(
        provider="Anthropic",
        type=DependencyType.FOUNDATION_MODEL,
        license=LicenseRisk.PROPRIETARY,
        sla=SLATier.GOLD,
        exit_plan="Migrate to alt provider in 60 days",
        failure_mode="API outage > 1 hour",
        fallback_plan="Fallback to local model",
        sla_expires_at=_iso(datetime.now(timezone.utc) + timedelta(days=90)),
    )
    reg.register_foundation_model(
        model_id="claude-opus-4-7",
        provider="Anthropic",
        model_family="claude-opus",
        version="4.7",
        license=LicenseRisk.PROPRIETARY,
        dependency_id=dep.dependency_id,
        provenance_hash="a" * 64,
    )
    assessment = reg.evaluate(system_id="sys-clean")
    assert assessment.complete is True
    assert assessment.violations == ()
    mock_writer.write.assert_not_called()
