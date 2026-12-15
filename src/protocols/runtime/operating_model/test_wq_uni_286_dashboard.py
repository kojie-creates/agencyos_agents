"""
WQ-UNI-286 — Operating Model Dashboard Tests
=============================================
100% coverage via mocks — no dependency on live runtime state.
"""
from __future__ import annotations

import types
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.operating_model.dashboard import (
    _cryptographic_agility,
    _discovery_operations,
    _incident_response,
    _lifecycle_management,
    _monitoring_telemetry,
    _risk_control,
    get_operating_model_status,
)


# ---------------------------------------------------------------------------
# _discovery_operations
# ---------------------------------------------------------------------------

class TestDiscoveryOperations:
    def _make_gate_class(self, name: str):
        return type(name, (), {})

    def test_returns_active_with_count(self):
        GateA = self._make_gate_class("AlphaGate")
        GateB = self._make_gate_class("BetaGate")

        fake_cg = types.ModuleType("runtime.admissibility.construction_gates")
        fake_cg.AlphaGate = GateA
        fake_cg.BetaGate = GateB
        fake_cg.some_var = "string_attr"

        with patch("importlib.import_module", return_value=fake_cg):
            result = _discovery_operations()

        assert result["status"] == "active"
        # 2 Gate classes + 1 for AdmissibilityGate itself
        assert result["count"] == 3

    def test_error_on_import_failure(self):
        with patch("importlib.import_module", side_effect=ImportError("no module")):
            result = _discovery_operations()

        assert result["status"] == "error"
        assert "no module" in result["reason"]

    def test_no_gate_classes(self):
        fake_cg = types.ModuleType("runtime.admissibility.construction_gates")
        fake_cg.some_int = 42

        with patch("importlib.import_module", return_value=fake_cg):
            result = _discovery_operations()

        assert result["status"] == "active"
        assert result["count"] == 1  # only AdmissibilityGate


# ---------------------------------------------------------------------------
# _risk_control
# ---------------------------------------------------------------------------

class FakeTier:
    def __init__(self, value):
        self.value = value


class FakeEntry:
    def __init__(self, tier_value):
        self.tier = FakeTier(tier_value)


class TestRiskControl:
    def test_returns_tier_counts(self):
        fake_registry = (FakeEntry("T1"), FakeEntry("T1"), FakeEntry("T2"), FakeEntry("T3"))

        with patch(
            "runtime.operating_model.dashboard.UCL_CRITICALITY_REGISTRY",
            fake_registry,
            create=True,
        ):
            with patch.dict(
                "sys.modules",
                {
                    "runtime.compliance.invariant.ucl_criticality_registry": MagicMock(
                        UCL_CRITICALITY_REGISTRY=fake_registry,
                        CriticalityTier=MagicMock(),
                    )
                },
            ):
                result = _risk_control()

        assert result["status"] == "active"
        assert result["count"] == 4
        assert result["tiers"]["T1"] == 2
        assert result["tiers"]["T2"] == 1
        assert result["tiers"]["T3"] == 1

    def test_error_on_import(self):
        import sys
        saved = sys.modules.pop("runtime.compliance.invariant.ucl_criticality_registry", None)
        try:
            with patch("builtins.__import__", side_effect=ImportError("registry missing")):
                result = _risk_control()
            assert result["status"] == "error"
            assert "registry missing" in result["reason"]
        finally:
            if saved is not None:
                sys.modules["runtime.compliance.invariant.ucl_criticality_registry"] = saved


# ---------------------------------------------------------------------------
# _lifecycle_management
# ---------------------------------------------------------------------------

class FakeEnforcementMode:
    SHADOW = MagicMock(value="shadow")
    CANDIDATE = MagicMock(value="candidate")
    ENFORCED = MagicMock(value="enforced")
    RETIRED = MagicMock(value="retired")

    def __iter__(self):
        return iter([self.SHADOW, self.CANDIDATE, self.ENFORCED, self.RETIRED])


class FakeShadowEntry:
    def __init__(self, mode_value: str):
        self.mode = MagicMock(value=mode_value)


class TestLifecycleManagement:
    def _make_registry(self, entries):
        import threading
        reg = MagicMock()
        reg._lock = threading.Lock()
        reg._entries = {f"UCL-{i:03d}": e for i, e in enumerate(entries)}

        shadow_entries = tuple(e for e in entries if e.mode.value == "shadow")
        reg.get_all_shadow_controls.return_value = shadow_entries
        return reg

    def test_counts_modes(self):
        entries = [
            FakeShadowEntry("shadow"),
            FakeShadowEntry("shadow"),
            FakeShadowEntry("enforced"),
            FakeShadowEntry("candidate"),
        ]
        registry = self._make_registry(entries)

        from unittest.mock import MagicMock as MM

        modes_enum = [MM(value="shadow"), MM(value="candidate"), MM(value="enforced"), MM(value="retired")]

        mock_module = MagicMock()
        mock_module.get_shadow_registry.return_value = registry
        mock_module.EnforcementMode = modes_enum

        with patch.dict(
            "sys.modules",
            {"runtime.compliance.invariant.shadow_control_registry": mock_module},
        ):
            result = _lifecycle_management()

        assert result["status"] == "active"
        assert result["count"] == 4
        assert result["modes"]["shadow"] == 2
        assert result["modes"]["enforced"] == 1
        assert result["modes"]["candidate"] == 1

    def test_error_on_import(self):
        import sys
        saved = sys.modules.pop("runtime.compliance.invariant.shadow_control_registry", None)
        try:
            with patch("builtins.__import__", side_effect=ImportError("shadow reg missing")):
                result = _lifecycle_management()
            assert result["status"] == "error"
        finally:
            if saved is not None:
                sys.modules["runtime.compliance.invariant.shadow_control_registry"] = saved


# ---------------------------------------------------------------------------
# _cryptographic_agility
# ---------------------------------------------------------------------------

class TestCryptographicAgility:
    def test_returns_component_count(self):
        fake_cbom = {
            "bomFormat": "CycloneDX",
            "components": [{"id": "CBOM-001"}, {"id": "CBOM-002"}, {"id": "CBOM-003"}],
        }
        mock_gen = MagicMock()
        mock_gen.generate.return_value = fake_cbom
        mock_cls = MagicMock(return_value=mock_gen)

        with patch.dict(
            "sys.modules",
            {"runtime.compliance.cbom_generator": MagicMock(CBOMGenerator=mock_cls)},
        ):
            result = _cryptographic_agility()

        assert result["status"] == "active"
        assert result["count"] == 3

    def test_error_on_exception(self):
        import sys
        saved = sys.modules.pop("runtime.compliance.cbom_generator", None)
        try:
            with patch("builtins.__import__", side_effect=ImportError("cbom missing")):
                result = _cryptographic_agility()
            assert result["status"] == "error"
        finally:
            if saved is not None:
                sys.modules["runtime.compliance.cbom_generator"] = saved


# ---------------------------------------------------------------------------
# _incident_response
# ---------------------------------------------------------------------------

class TestIncidentResponse:
    def test_returns_transport_count(self):
        fake_entries = [{"transport_id": "t1"}, {"transport_id": "t2"}]
        mock_module = MagicMock()
        mock_module.load_alert_transport_registry.return_value = fake_entries

        with patch.dict(
            "sys.modules",
            {"runtime.compliance.invariant.alert_delivery_transport": mock_module},
        ):
            result = _incident_response()

        assert result["status"] == "active"
        assert result["count"] == 2

    def test_error_when_registry_raises(self):
        mock_module = MagicMock()
        mock_module.load_alert_transport_registry.side_effect = RuntimeError("no yaml file")

        with patch.dict(
            "sys.modules",
            {"runtime.compliance.invariant.alert_delivery_transport": mock_module},
        ):
            result = _incident_response()

        assert result["status"] == "error"
        assert "no yaml file" in result["reason"]

    def test_error_on_import(self):
        import sys
        saved = sys.modules.pop("runtime.compliance.invariant.alert_delivery_transport", None)
        try:
            with patch("builtins.__import__", side_effect=ImportError("transport missing")):
                result = _incident_response()
            assert result["status"] == "error"
        finally:
            if saved is not None:
                sys.modules["runtime.compliance.invariant.alert_delivery_transport"] = saved


# ---------------------------------------------------------------------------
# _monitoring_telemetry
# ---------------------------------------------------------------------------

class TestMonitoringTelemetry:
    def test_returns_control_count(self):
        fake_registry = tuple(FakeEntry("T1") for _ in range(19))

        with patch.dict(
            "sys.modules",
            {
                "runtime.compliance.invariant.ucl_criticality_registry": MagicMock(
                    UCL_CRITICALITY_REGISTRY=fake_registry,
                )
            },
        ):
            result = _monitoring_telemetry()

        assert result["status"] == "active"
        assert result["count"] == 19

    def test_error_on_import(self):
        import sys
        saved = sys.modules.pop("runtime.compliance.invariant.ucl_criticality_registry", None)
        try:
            with patch("builtins.__import__", side_effect=ImportError("ucl missing")):
                result = _monitoring_telemetry()
            assert result["status"] == "error"
        finally:
            if saved is not None:
                sys.modules["runtime.compliance.invariant.ucl_criticality_registry"] = saved


# ---------------------------------------------------------------------------
# get_operating_model_status — integration
# ---------------------------------------------------------------------------

class TestGetOperatingModelStatus:
    def test_returns_all_six_keys(self):
        with (
            patch(
                "runtime.operating_model.dashboard._discovery_operations",
                return_value={"status": "active", "count": 5},
            ),
            patch(
                "runtime.operating_model.dashboard._risk_control",
                return_value={"status": "active", "count": 19},
            ),
            patch(
                "runtime.operating_model.dashboard._lifecycle_management",
                return_value={"status": "active", "count": 0},
            ),
            patch(
                "runtime.operating_model.dashboard._cryptographic_agility",
                return_value={"status": "active", "count": 30},
            ),
            patch(
                "runtime.operating_model.dashboard._incident_response",
                return_value={"status": "error", "reason": "no file"},
            ),
            patch(
                "runtime.operating_model.dashboard._monitoring_telemetry",
                return_value={"status": "active", "count": 19},
            ),
        ):
            result = get_operating_model_status()

        expected_keys = {
            "discovery_operations",
            "risk_control",
            "lifecycle_management",
            "cryptographic_agility",
            "incident_response",
            "monitoring_telemetry",
        }
        assert set(result.keys()) == expected_keys
        assert result["discovery_operations"]["status"] == "active"
        assert result["incident_response"]["status"] == "error"

    def test_each_function_error_is_isolated(self):
        """An error in one function does not prevent others from returning."""
        with (
            patch(
                "runtime.operating_model.dashboard._discovery_operations",
                return_value={"status": "error", "reason": "boom"},
            ),
            patch(
                "runtime.operating_model.dashboard._risk_control",
                return_value={"status": "active", "count": 5},
            ),
            patch(
                "runtime.operating_model.dashboard._lifecycle_management",
                return_value={"status": "active", "count": 0},
            ),
            patch(
                "runtime.operating_model.dashboard._cryptographic_agility",
                return_value={"status": "active", "count": 30},
            ),
            patch(
                "runtime.operating_model.dashboard._incident_response",
                return_value={"status": "active", "count": 2},
            ),
            patch(
                "runtime.operating_model.dashboard._monitoring_telemetry",
                return_value={"status": "active", "count": 19},
            ),
        ):
            result = get_operating_model_status()

        assert result["discovery_operations"]["status"] == "error"
        assert result["risk_control"]["status"] == "active"
