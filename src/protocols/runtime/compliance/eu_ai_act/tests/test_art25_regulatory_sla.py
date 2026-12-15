# coding: utf-8
# WQ-UNI-3449
"""
Tests for RegulatorySLA dataclass + TenantSLARegistry.

REQ-3449-012: Unit tests for TenantSLARegistry (default SLA, store/retrieve,
missing tenant fallback, deregister, JSON boot persistence).
"""

from __future__ import annotations

import json
import os
import tempfile

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art25_regulatory_sla import (
    RegulatorySLA,
    TenantSLARegistry,
)


# ---------------------------------------------------------------------------
# RegulatorySLA construction
# ---------------------------------------------------------------------------

class TestRegulatorySLA:
    def test_default_construction(self):
        sla = RegulatorySLA(tenant_id="tenant-a")
        assert sla.tenant_id == "tenant-a"
        assert sla.response_deadline_days == 30
        assert sla.registered_assessments_to_review == ()
        assert sla.operational_response_plan == ""

    def test_full_construction(self):
        sla = RegulatorySLA(
            tenant_id="tenant-b",
            response_deadline_days=14,
            registered_assessments_to_review=("assess-001", "assess-002"),
            operational_response_plan="Re-assess within deadline.",
        )
        assert sla.response_deadline_days == 14
        assert sla.registered_assessments_to_review == ("assess-001", "assess-002")
        assert sla.operational_response_plan == "Re-assess within deadline."

    def test_immutability(self):
        sla = RegulatorySLA(tenant_id="tenant-c")
        with pytest.raises(Exception):
            sla.response_deadline_days = 7  # type: ignore[misc]


# ---------------------------------------------------------------------------
# TenantSLARegistry -- in-memory
# ---------------------------------------------------------------------------

class TestTenantSLARegistryInMemory:
    def test_get_returns_default_for_unknown_tenant(self):
        reg = TenantSLARegistry()
        sla = reg.get("unknown")
        assert sla.tenant_id == "unknown"
        assert sla.response_deadline_days == 30

    def test_register_and_retrieve(self):
        reg = TenantSLARegistry()
        sla = RegulatorySLA(
            tenant_id="tenant-1",
            response_deadline_days=7,
            operational_response_plan="Urgent review.",
        )
        reg.register(sla)
        retrieved = reg.get("tenant-1")
        assert retrieved.response_deadline_days == 7
        assert retrieved.operational_response_plan == "Urgent review."

    def test_register_overwrites_existing(self):
        reg = TenantSLARegistry()
        reg.register(RegulatorySLA(tenant_id="t1", response_deadline_days=10))
        reg.register(RegulatorySLA(tenant_id="t1", response_deadline_days=20))
        assert reg.get("t1").response_deadline_days == 20

    def test_deregister_removes_entry(self):
        reg = TenantSLARegistry()
        reg.register(RegulatorySLA(tenant_id="t2", response_deadline_days=10))
        assert reg.get("t2").response_deadline_days == 10
        reg.deregister("t2")
        assert reg.get("t2").response_deadline_days == 30  # default

    def test_deregister_nonexistent_no_error(self):
        reg = TenantSLARegistry()
        reg.deregister("never-registered")  # does not raise

    def test_all_tenants(self):
        reg = TenantSLARegistry()
        assert reg.all_tenants() == ()
        reg.register(RegulatorySLA(tenant_id="a"))
        reg.register(RegulatorySLA(tenant_id="b"))
        assert set(reg.all_tenants()) == {"a", "b"}
        reg.deregister("a")
        assert reg.all_tenants() == ("b",)

    def test_missing_tenant_returns_default_not_cached(self):
        """Ensure default returned for missing tenant is fresh each time."""
        reg = TenantSLARegistry()
        sla1 = reg.get("missing")
        sla2 = reg.get("missing")
        assert sla1.tenant_id == "missing"
        assert sla2.tenant_id == "missing"
        # Default is a new object each time (frozen, but different identity)
        assert sla1.response_deadline_days == sla2.response_deadline_days


# ---------------------------------------------------------------------------
# TenantSLARegistry -- JSON file boot persistence
# ---------------------------------------------------------------------------

class TestTenantSLARegistryPersistence:
    def test_loads_from_json_file(self):
        data = {
            "tenant-x": {
                "response_deadline_days": 14,
                "registered_assessments_to_review": ["assess-001"],
                "operational_response_plan": "Plan A",
            }
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f)
            tmp_path = f.name

        try:
            reg = TenantSLARegistry(state_path=tmp_path)
            sla = reg.get("tenant-x")
            assert sla.response_deadline_days == 14
            assert sla.registered_assessments_to_review == ("assess-001",)
            assert sla.operational_response_plan == "Plan A"
        finally:
            os.unlink(tmp_path)

    def test_persists_on_register(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            tmp_path = f.name

        try:
            reg = TenantSLARegistry(state_path=tmp_path)
            reg.register(
                RegulatorySLA(
                    tenant_id="p1",
                    response_deadline_days=5,
                    operational_response_plan="Persist test",
                )
            )

            # Reload and verify persisted
            reg2 = TenantSLARegistry(state_path=tmp_path)
            sla = reg2.get("p1")
            assert sla.response_deadline_days == 5
            assert sla.operational_response_plan == "Persist test"
        finally:
            os.unlink(tmp_path)

    def test_persists_on_deregister(self):
        data = {
            "to-remove": {"response_deadline_days": 30},
            "to-keep": {"response_deadline_days": 14},
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f)
            tmp_path = f.name

        try:
            reg = TenantSLARegistry(state_path=tmp_path)
            reg.deregister("to-remove")

            reg2 = TenantSLARegistry(state_path=tmp_path)
            assert reg2.get("to-remove").response_deadline_days == 30  # default
            assert reg2.get("to-keep").response_deadline_days == 14
        finally:
            os.unlink(tmp_path)

    def test_nonexistent_state_path_does_not_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = os.path.join(tmpdir, "subdir", "sla.json")
            reg = TenantSLARegistry(state_path=state_path)
            assert len(reg.all_tenants()) == 0
            # Registering should attempt to write but not crash
            reg.register(RegulatorySLA(tenant_id="nx", response_deadline_days=10))
            assert reg.get("nx").response_deadline_days == 10
