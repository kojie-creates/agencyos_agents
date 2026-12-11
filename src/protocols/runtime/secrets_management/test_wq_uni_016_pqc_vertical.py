"""
runtime/secrets/test_wq_uni_016_pqc_vertical.py -- WQ-UNI-016

Test suite for PQC Control Vertical Integration.
(runtime/secrets/pqc_control_vertical.py)

Coverage targets per admissibility criteria:
  1.  All five PQCControlLayer members are present and have correct values.
  2.  All four PQCReadinessLevel members are present and have correct values.
  3.  PQCControlStatus construction succeeds with valid inputs.
  4.  PQCControlStatus raises PQCVerticalError for empty algorithm.
  5.  PQCControlStatus raises PQCVerticalError for invalid layer type.
  6.  PQCControlStatus raises PQCVerticalError for invalid readiness type.
  7.  PQCControlStatus is immutable (frozen dataclass).
  8.  PQCVerticalIntegrationReport construction succeeds with valid inputs.
  9.  PQCVerticalIntegrationReport raises PQCVerticalError for pct out of range.
  10. PQCVerticalIntegrationReport raises PQCVerticalError for empty generated_at.
  11. PQCVerticalIntegrationReport is immutable (frozen dataclass).
  12. assess_layer() returns PQCControlStatus for each of the five layers.
  13. assess_layer() raises PQCVerticalError for non-PQCControlLayer input.
  14. generate_report() returns all five layers in declaration order.
  15. generate_report() overall_readiness_pct is correct for default assessments.
  16. generate_report() generated_at is a valid ISO 8601 UTC string.
  17. generate_report() raises PQCVerticalError for naive (non-tz-aware) datetime.
  18. generate_report() is deterministic: same now → identical reports.
  19. layer_overrides replaces the specified layer's assessment.
  20. layer_overrides raises PQCVerticalError for invalid layer key.
  21. layer_overrides raises PQCVerticalError for malformed entry tuple.
  22. layer_overrides raises PQCVerticalError for empty algorithm in override.
  23. quantum_safe_layers() returns only QUANTUM_SAFE layers.
  24. hybrid_layers() returns only HYBRID layers.
  25. classical_only_layers() returns only CLASSICAL_ONLY layers.
  26. unknown_layers() returns only UNKNOWN layers.
  27. overall_readiness_pct is 0.0 when all layers are CLASSICAL_ONLY.
  28. overall_readiness_pct is 100.0 when all layers are QUANTUM_SAFE.
  29. overall_readiness_pct is 100.0 when all layers are HYBRID.
  30. PQCVerticalIntegrationReport.layers is a list (not a tuple or other type).
"""

from __future__ import annotations

# WQ-UNI-016

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.secrets_management.pqc_control_vertical import (
    PQCControlLayer,
    PQCReadinessLevel,
    PQCControlStatus,
    PQCVerticalIntegrationReport,
    PQCVerticalIntegrator,
    PQCVerticalError,
)


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

FIXED_NOW = datetime(2026, 4, 14, 12, 0, 0, tzinfo=timezone.utc)


def _make_status(
    layer: PQCControlLayer = PQCControlLayer.SIGNING,
    algorithm: str = "ML-DSA-65",
    readiness: PQCReadinessLevel = PQCReadinessLevel.QUANTUM_SAFE,
    notes: str = "test",
) -> PQCControlStatus:
    return PQCControlStatus(
        layer=layer,
        algorithm=algorithm,
        readiness=readiness,
        notes=notes,
    )


def _make_report(
    layers: list[PQCControlStatus] | None = None,
    overall_pct: float = 80.0,
    generated_at: str = "2026-04-14T12:00:00+00:00",
) -> PQCVerticalIntegrationReport:
    if layers is None:
        layers = [_make_status()]
    return PQCVerticalIntegrationReport(
        layers=layers,
        overall_readiness_pct=overall_pct,
        generated_at=generated_at,
    )


# ---------------------------------------------------------------------------
# 1. PQCControlLayer enum members
# ---------------------------------------------------------------------------

class TestPQCControlLayerEnum:
    def test_all_five_members_exist(self):
        expected = {
            "ENCRYPTION_AT_REST",
            "TLS",
            "SIGNING",
            "KEY_MANAGEMENT",
            "ATTESTATION",
        }
        actual = {m.name for m in PQCControlLayer}
        assert actual == expected

    def test_values_are_strings(self):
        for member in PQCControlLayer:
            assert isinstance(member.value, str)

    def test_specific_values(self):
        assert PQCControlLayer.ENCRYPTION_AT_REST.value == "encryption_at_rest"
        assert PQCControlLayer.TLS.value == "tls"
        assert PQCControlLayer.SIGNING.value == "signing"
        assert PQCControlLayer.KEY_MANAGEMENT.value == "key_management"
        assert PQCControlLayer.ATTESTATION.value == "attestation"


# ---------------------------------------------------------------------------
# 2. PQCReadinessLevel enum members
# ---------------------------------------------------------------------------

class TestPQCReadinessLevelEnum:
    def test_all_four_members_exist(self):
        expected = {"QUANTUM_SAFE", "HYBRID", "CLASSICAL_ONLY", "UNKNOWN"}
        actual = {m.name for m in PQCReadinessLevel}
        assert actual == expected

    def test_values_are_strings(self):
        for member in PQCReadinessLevel:
            assert isinstance(member.value, str)

    def test_specific_values(self):
        assert PQCReadinessLevel.QUANTUM_SAFE.value == "quantum_safe"
        assert PQCReadinessLevel.HYBRID.value == "hybrid"
        assert PQCReadinessLevel.CLASSICAL_ONLY.value == "classical_only"
        assert PQCReadinessLevel.UNKNOWN.value == "unknown"


# ---------------------------------------------------------------------------
# 3-7. PQCControlStatus dataclass
# ---------------------------------------------------------------------------

class TestPQCControlStatus:
    def test_valid_construction(self):
        status = _make_status()
        assert status.layer == PQCControlLayer.SIGNING
        assert status.algorithm == "ML-DSA-65"
        assert status.readiness == PQCReadinessLevel.QUANTUM_SAFE
        assert status.notes == "test"

    def test_empty_algorithm_raises(self):
        with pytest.raises(PQCVerticalError, match="algorithm must not be empty"):
            PQCControlStatus(
                layer=PQCControlLayer.SIGNING,
                algorithm="",
                readiness=PQCReadinessLevel.QUANTUM_SAFE,
                notes="",
            )

    def test_whitespace_algorithm_raises(self):
        with pytest.raises(PQCVerticalError, match="algorithm must not be empty"):
            PQCControlStatus(
                layer=PQCControlLayer.SIGNING,
                algorithm="   ",
                readiness=PQCReadinessLevel.QUANTUM_SAFE,
                notes="",
            )

    def test_invalid_layer_type_raises(self):
        with pytest.raises(PQCVerticalError, match="layer must be a PQCControlLayer"):
            PQCControlStatus(
                layer="signing",  # type: ignore[arg-type]
                algorithm="ML-DSA-65",
                readiness=PQCReadinessLevel.QUANTUM_SAFE,
                notes="",
            )

    def test_invalid_readiness_type_raises(self):
        with pytest.raises(PQCVerticalError, match="readiness must be a PQCReadinessLevel"):
            PQCControlStatus(
                layer=PQCControlLayer.SIGNING,
                algorithm="ML-DSA-65",
                readiness="quantum_safe",  # type: ignore[arg-type]
                notes="",
            )

    def test_is_frozen(self):
        status = _make_status()
        with pytest.raises((AttributeError, TypeError)):
            status.algorithm = "changed"  # type: ignore[misc]

    def test_notes_may_be_empty_string(self):
        status = PQCControlStatus(
            layer=PQCControlLayer.TLS,
            algorithm="ECDH+ML-KEM-768",
            readiness=PQCReadinessLevel.HYBRID,
            notes="",
        )
        assert status.notes == ""


# ---------------------------------------------------------------------------
# 8-11. PQCVerticalIntegrationReport dataclass
# ---------------------------------------------------------------------------

class TestPQCVerticalIntegrationReport:
    def test_valid_construction(self):
        report = _make_report()
        assert len(report.layers) == 1
        assert report.overall_readiness_pct == 80.0
        assert report.generated_at == "2026-04-14T12:00:00+00:00"

    def test_pct_below_zero_raises(self):
        with pytest.raises(PQCVerticalError, match="overall_readiness_pct"):
            _make_report(overall_pct=-0.01)

    def test_pct_above_100_raises(self):
        with pytest.raises(PQCVerticalError, match="overall_readiness_pct"):
            _make_report(overall_pct=100.01)

    def test_pct_zero_is_valid(self):
        report = _make_report(overall_pct=0.0)
        assert report.overall_readiness_pct == 0.0

    def test_pct_100_is_valid(self):
        report = _make_report(overall_pct=100.0)
        assert report.overall_readiness_pct == 100.0

    def test_empty_generated_at_raises(self):
        with pytest.raises(PQCVerticalError, match="generated_at must not be empty"):
            _make_report(generated_at="")

    def test_whitespace_generated_at_raises(self):
        with pytest.raises(PQCVerticalError, match="generated_at must not be empty"):
            _make_report(generated_at="   ")

    def test_is_frozen(self):
        report = _make_report()
        with pytest.raises((AttributeError, TypeError)):
            report.overall_readiness_pct = 50.0  # type: ignore[misc]

    def test_layers_is_list(self):
        report = _make_report()
        assert isinstance(report.layers, list)

    def test_empty_layers_list_is_valid(self):
        report = _make_report(layers=[], overall_pct=0.0)
        assert report.layers == []

    def test_quantum_safe_layers_accessor(self):
        layers = [
            _make_status(
                layer=PQCControlLayer.SIGNING,
                readiness=PQCReadinessLevel.QUANTUM_SAFE,
            ),
            _make_status(
                layer=PQCControlLayer.TLS,
                readiness=PQCReadinessLevel.HYBRID,
            ),
        ]
        report = _make_report(layers=layers, overall_pct=100.0)
        qs = report.quantum_safe_layers()
        assert len(qs) == 1
        assert qs[0].layer == PQCControlLayer.SIGNING

    def test_hybrid_layers_accessor(self):
        layers = [
            _make_status(
                layer=PQCControlLayer.TLS,
                readiness=PQCReadinessLevel.HYBRID,
            ),
            _make_status(
                layer=PQCControlLayer.KEY_MANAGEMENT,
                readiness=PQCReadinessLevel.QUANTUM_SAFE,
            ),
        ]
        report = _make_report(layers=layers, overall_pct=100.0)
        hyb = report.hybrid_layers()
        assert len(hyb) == 1
        assert hyb[0].layer == PQCControlLayer.TLS

    def test_classical_only_layers_accessor(self):
        layers = [
            _make_status(
                layer=PQCControlLayer.ENCRYPTION_AT_REST,
                readiness=PQCReadinessLevel.CLASSICAL_ONLY,
                algorithm="AES-256-GCM",
            ),
            _make_status(
                layer=PQCControlLayer.SIGNING,
                readiness=PQCReadinessLevel.QUANTUM_SAFE,
            ),
        ]
        report = _make_report(layers=layers, overall_pct=50.0)
        co = report.classical_only_layers()
        assert len(co) == 1
        assert co[0].layer == PQCControlLayer.ENCRYPTION_AT_REST

    def test_unknown_layers_accessor(self):
        layers = [
            _make_status(
                layer=PQCControlLayer.ATTESTATION,
                readiness=PQCReadinessLevel.UNKNOWN,
                algorithm="unknown",
            ),
        ]
        report = _make_report(layers=layers, overall_pct=0.0)
        uk = report.unknown_layers()
        assert len(uk) == 1
        assert uk[0].layer == PQCControlLayer.ATTESTATION


# ---------------------------------------------------------------------------
# 12-18. PQCVerticalIntegrator core behaviour
# ---------------------------------------------------------------------------

class TestPQCVerticalIntegrator:
    def test_assess_layer_returns_status_for_each_layer(self):
        integrator = PQCVerticalIntegrator()
        for layer in PQCControlLayer:
            status = integrator.assess_layer(layer)
            assert isinstance(status, PQCControlStatus)
            assert status.layer == layer

    def test_assess_layer_invalid_type_raises(self):
        integrator = PQCVerticalIntegrator()
        with pytest.raises(PQCVerticalError, match="expected PQCControlLayer"):
            integrator.assess_layer("signing")  # type: ignore[arg-type]

    def test_generate_report_returns_all_five_layers(self):
        integrator = PQCVerticalIntegrator()
        report = integrator.generate_report(now=FIXED_NOW)
        assert len(report.layers) == 5

    def test_generate_report_layer_order_matches_enum_declaration(self):
        integrator = PQCVerticalIntegrator()
        report = integrator.generate_report(now=FIXED_NOW)
        expected_order = list(PQCControlLayer)
        actual_order = [s.layer for s in report.layers]
        assert actual_order == expected_order

    def test_generate_report_default_overall_pct_correct(self):
        """
        Default: TLS=HYBRID, SIGNING=HYBRID, KEY_MANAGEMENT=QUANTUM_SAFE,
        ATTESTATION=QUANTUM_SAFE → 4 of 5 have PQC component → 80.0%.
        """
        integrator = PQCVerticalIntegrator()
        report = integrator.generate_report(now=FIXED_NOW)
        assert report.overall_readiness_pct == 80.0

    def test_generate_report_generated_at_is_iso8601_utc(self):
        integrator = PQCVerticalIntegrator()
        report = integrator.generate_report(now=FIXED_NOW)
        # Must be parseable as ISO 8601 and be UTC
        parsed = datetime.fromisoformat(report.generated_at)
        assert parsed.tzinfo is not None
        assert parsed == FIXED_NOW

    def test_generate_report_naive_datetime_raises(self):
        integrator = PQCVerticalIntegrator()
        naive = datetime(2026, 4, 14, 12, 0, 0)
        with pytest.raises(PQCVerticalError, match="timezone-aware"):
            integrator.generate_report(now=naive)

    def test_generate_report_is_deterministic(self):
        integrator = PQCVerticalIntegrator()
        report_a = integrator.generate_report(now=FIXED_NOW)
        report_b = integrator.generate_report(now=FIXED_NOW)
        assert report_a.layers == report_b.layers
        assert report_a.overall_readiness_pct == report_b.overall_readiness_pct
        assert report_a.generated_at == report_b.generated_at

    def test_generate_report_default_now_is_used_when_not_provided(self):
        integrator = PQCVerticalIntegrator()
        before = datetime.now(timezone.utc)
        report = integrator.generate_report()
        after = datetime.now(timezone.utc)
        generated = datetime.fromisoformat(report.generated_at)
        assert before <= generated <= after


# ---------------------------------------------------------------------------
# 19-22. layer_overrides
# ---------------------------------------------------------------------------

class TestLayerOverrides:
    def test_override_replaces_layer_assessment(self):
        integrator = PQCVerticalIntegrator(
            layer_overrides={
                PQCControlLayer.ENCRYPTION_AT_REST: (
                    "ML-KEM-768",
                    PQCReadinessLevel.QUANTUM_SAFE,
                    "Upgraded to PQC KEM wrapping.",
                )
            }
        )
        status = integrator.assess_layer(PQCControlLayer.ENCRYPTION_AT_REST)
        assert status.algorithm == "ML-KEM-768"
        assert status.readiness == PQCReadinessLevel.QUANTUM_SAFE

    def test_override_affects_overall_pct(self):
        # Override the one CLASSICAL_ONLY layer to QUANTUM_SAFE → 5/5 = 100%
        integrator = PQCVerticalIntegrator(
            layer_overrides={
                PQCControlLayer.ENCRYPTION_AT_REST: (
                    "ML-KEM-768",
                    PQCReadinessLevel.QUANTUM_SAFE,
                    "All layers PQC now.",
                )
            }
        )
        report = integrator.generate_report(now=FIXED_NOW)
        assert report.overall_readiness_pct == 100.0

    def test_override_invalid_layer_key_raises(self):
        with pytest.raises(PQCVerticalError, match="PQCControlLayer instance"):
            PQCVerticalIntegrator(
                layer_overrides={
                    "encryption_at_rest": (  # type: ignore[dict-item]
                        "ML-KEM-768",
                        PQCReadinessLevel.QUANTUM_SAFE,
                        "bad key",
                    )
                }
            )

    def test_override_malformed_tuple_raises(self):
        with pytest.raises(PQCVerticalError, match="tuple of"):
            PQCVerticalIntegrator(
                layer_overrides={
                    PQCControlLayer.TLS: (  # type: ignore[dict-item]
                        "ML-KEM-768",
                        # Missing third element
                    )
                }
            )

    def test_override_empty_algorithm_raises(self):
        with pytest.raises(PQCVerticalError, match="algorithm must not be empty"):
            PQCVerticalIntegrator(
                layer_overrides={
                    PQCControlLayer.TLS: (
                        "",  # empty algorithm
                        PQCReadinessLevel.HYBRID,
                        "bad",
                    )
                }
            )

    def test_non_overridden_layers_retain_defaults(self):
        integrator = PQCVerticalIntegrator(
            layer_overrides={
                PQCControlLayer.ENCRYPTION_AT_REST: (
                    "ML-KEM-768",
                    PQCReadinessLevel.QUANTUM_SAFE,
                    "override",
                )
            }
        )
        # TLS should still be the default HYBRID assessment
        tls_status = integrator.assess_layer(PQCControlLayer.TLS)
        assert tls_status.readiness == PQCReadinessLevel.HYBRID


# ---------------------------------------------------------------------------
# 27-29. overall_readiness_pct edge cases
# ---------------------------------------------------------------------------

class TestOverallReadinessPct:
    def _all_layers_report(self, readiness: PQCReadinessLevel) -> PQCVerticalIntegrationReport:
        overrides = {
            layer: (f"algo-{layer.value}", readiness, "")
            for layer in PQCControlLayer
        }
        integrator = PQCVerticalIntegrator(layer_overrides=overrides)
        return integrator.generate_report(now=FIXED_NOW)

    def test_all_classical_only_gives_zero_pct(self):
        report = self._all_layers_report(PQCReadinessLevel.CLASSICAL_ONLY)
        assert report.overall_readiness_pct == 0.0

    def test_all_quantum_safe_gives_100_pct(self):
        report = self._all_layers_report(PQCReadinessLevel.QUANTUM_SAFE)
        assert report.overall_readiness_pct == 100.0

    def test_all_hybrid_gives_100_pct(self):
        report = self._all_layers_report(PQCReadinessLevel.HYBRID)
        assert report.overall_readiness_pct == 100.0

    def test_all_unknown_gives_zero_pct(self):
        overrides = {
            layer: ("unknown-algo", PQCReadinessLevel.UNKNOWN, "")
            for layer in PQCControlLayer
        }
        integrator = PQCVerticalIntegrator(layer_overrides=overrides)
        report = integrator.generate_report(now=FIXED_NOW)
        assert report.overall_readiness_pct == 0.0

    def test_mixed_readiness_pct_is_rounded_to_two_decimals(self):
        # 3 of 5 layers with PQC → 60.0
        overrides = {
            PQCControlLayer.ENCRYPTION_AT_REST: (
                "AES-256-GCM",
                PQCReadinessLevel.CLASSICAL_ONLY,
                "",
            ),
            PQCControlLayer.ATTESTATION: (
                "RSA-2048",
                PQCReadinessLevel.CLASSICAL_ONLY,
                "",
            ),
            PQCControlLayer.TLS: (
                "ECDH+ML-KEM-768",
                PQCReadinessLevel.HYBRID,
                "",
            ),
            PQCControlLayer.SIGNING: (
                "ML-DSA-65",
                PQCReadinessLevel.QUANTUM_SAFE,
                "",
            ),
            PQCControlLayer.KEY_MANAGEMENT: (
                "ML-KEM-768",
                PQCReadinessLevel.QUANTUM_SAFE,
                "",
            ),
        }
        integrator = PQCVerticalIntegrator(layer_overrides=overrides)
        report = integrator.generate_report(now=FIXED_NOW)
        assert report.overall_readiness_pct == 60.0
