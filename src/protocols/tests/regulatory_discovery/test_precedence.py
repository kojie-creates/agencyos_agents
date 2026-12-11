"""Precedence resolver tests (design §7) — delegates to existing engine."""

import pytest

from src.protocols.runtime.compliance.compliance_schema import ComplianceLevel
from src.protocols.runtime.compliance.jurisdiction_compliance import JurisdictionComplianceState
from src.protocols.runtime.compliance.jurisdiction_conflict_engine import (
    JurisdictionConflict,
    JurisdictionConflictEngine,
)

from src.protocols.runtime.regulatory_discovery.pack import PackVersion, RegulatoryPack
from src.protocols.runtime.regulatory_discovery.precedence import PrecedenceResolver


def _pack(pack_id, jurisdiction, regime_family="ai"):
    return RegulatoryPack(
        pack_id=pack_id, pack_version=PackVersion.parse("1.0.0"),
        schema_version=PackVersion.parse("1.0.0"),
        jurisdiction=jurisdiction, regime_family=regime_family,
        effective_from="2026-04-23", effective_until=None,
        applicability_rules=(), precedence_hints={},
        controls_ref="x", signature="sig",
    )


def test_order_matched_packs_deterministic():
    r = PrecedenceResolver()
    packs = [_pack("p3", "UK"), _pack("p1", "EU"), _pack("p2", "EU")]
    out = r.order_matched_packs(packs)
    assert [p.pack_id for p in out] == ["p1", "p2", "p3"]


def test_resolve_conflict_delegates_to_engine_no_conflict():
    r = PrecedenceResolver()
    states = [
        JurisdictionComplianceState(
            jurisdiction="EU", framework_id="F", rule_id="R",
            compliance_level=ComplianceLevel.FULL, effective_date="2026-01-01",
        ),
        JurisdictionComplianceState(
            jurisdiction="UK", framework_id="F", rule_id="R",
            compliance_level=ComplianceLevel.FULL, effective_date="2026-01-01",
        ),
    ]
    assert r.resolve_conflict(states) is None


def test_resolve_conflict_delegates_to_engine_conflict_path():
    r = PrecedenceResolver()
    states = [
        JurisdictionComplianceState(
            jurisdiction="EU", framework_id="F", rule_id="R",
            compliance_level=ComplianceLevel.FULL, effective_date="2026-01-01",
        ),
        JurisdictionComplianceState(
            jurisdiction="UK", framework_id="F", rule_id="R",
            compliance_level=ComplianceLevel.NON_COMPLIANT,
            effective_date="2026-01-01",
        ),
    ]
    conflict = r.resolve_conflict(states)
    assert isinstance(conflict, JurisdictionConflict)
    assert conflict.resolved_level == ComplianceLevel.NON_COMPLIANT


def test_explicit_engine_injection_is_used():
    engine = JurisdictionConflictEngine()
    r = PrecedenceResolver(engine=engine)
    # private attribute access acceptable in unit-test scope
    assert r._engine is engine
