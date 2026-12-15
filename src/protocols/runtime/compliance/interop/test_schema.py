# coding: utf-8
"""
Tests for Interoperability Schema — WQ-UNI-280.

Authority: team/handoffs/WQ-UNI-280_architect_design.md
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.interop.schema import (
    SUPPORTED_PROTOCOLS,
    SUPPORTED_ALGORITHMS,
    SUPPORTED_COUNTERPARTY_TYPES,
    PROTOCOL_ALGORITHM_MAP,
    FAILURE_MODES,
    InteropResult,
    InteropEvidenceBundle,
    validate_interop_result_schema,
    validate_evidence_bundle_schema,
    compute_result_hash,
    compute_bundle_hash,
)


# ---------------------------------------------------------------------------
# InteropResult dataclass tests
# ---------------------------------------------------------------------------

class TestInteropResultDataclass:
    """InteropResult dataclass validation."""

    def test_construction_succeeds_with_valid_fields(self):
        result = InteropResult(
            counterparty="openSsl-3.3.0",
            protocol="TLS 1.3",
            algorithm="ML-KEM-768",
            fallback_exercised=False,
            fallback_path=None,
            latency_ms=150.5,
            failure_mode=None,
            timestamp="2026-04-18T10:00:00+00:00",
            evidence_ref="results/evt-000001.json",
        )
        assert result.counterparty == "openSsl-3.3.0"
        assert result.latency_ms == 150.5

    def test_construction_rejects_negative_latency(self):
        with pytest.raises(ValueError, match="latency_ms must be non-negative"):
            InteropResult(
                counterparty="openSsl-3.3.0",
                protocol="TLS 1.3",
                algorithm="ML-KEM-768",
                fallback_exercised=False,
                fallback_path=None,
                latency_ms=-10.0,
                failure_mode=None,
                timestamp="2026-04-18T10:00:00+00:00",
                evidence_ref="results/evt-000001.json",
            )

    def test_construction_rejects_fallback_exercised_without_fallback_path(self):
        with pytest.raises(ValueError, match="fallback_exercised=True requires fallback_path"):
            InteropResult(
                counterparty="openSsl-3.3.0",
                protocol="TLS 1.3",
                algorithm="hybrid(TLS+AESGCM)",
                fallback_exercised=True,
                fallback_path=None,  # Required when fallback_exercised=True
                latency_ms=200.0,
                failure_mode=None,
                timestamp="2026-04-18T10:00:00+00:00",
                evidence_ref="results/evt-000001.json",
            )

    def test_construction_rejects_unknown_failure_mode(self):
        with pytest.raises(ValueError, match="not in known failure modes"):
            InteropResult(
                counterparty="openSsl-3.3.0",
                protocol="TLS 1.3",
                algorithm="ML-KEM-768",
                fallback_exercised=False,
                fallback_path=None,
                latency_ms=150.0,
                failure_mode="unknown_failure",
                timestamp="2026-04-18T10:00:00+00:00",
                evidence_ref="results/evt-000001.json",
            )

    def test_construction_succeeds_with_known_failure_mode(self):
        result = InteropResult(
            counterparty="openSsl-3.3.0",
            protocol="TLS 1.3",
            algorithm="ML-KEM-768",
            fallback_exercised=False,
            fallback_path=None,
            latency_ms=5000.0,
            failure_mode="handshake_timeout",
            timestamp="2026-04-18T10:00:00+00:00",
            evidence_ref="results/evt-000001.json",
        )
        assert result.failure_mode == "handshake_timeout"

    def test_to_dict_serialization(self):
        result = InteropResult(
            counterparty="openSsl-3.3.0",
            protocol="TLS 1.3",
            algorithm="ML-KEM-768",
            fallback_exercised=True,
            fallback_path="ECDHE-P256",
            latency_ms=200.0,
            failure_mode=None,
            timestamp="2026-04-18T10:00:00+00:00",
            evidence_ref="results/evt-000001.json",
        )
        d = result.to_dict()
        assert d["counterparty"] == "openSsl-3.3.0"
        assert d["fallback_exercised"] is True
        assert d["fallback_path"] == "ECDHE-P256"
        assert d["latency_ms"] == 200.0


# ---------------------------------------------------------------------------
# InteropEvidenceBundle dataclass tests
# ---------------------------------------------------------------------------

class TestInteropEvidenceBundleDataclass:
    """InteropEvidenceBundle dataclass validation."""

    def _make_result(self, **overrides):
        defaults = dict(
            counterparty="openSsl-3.3.0",
            protocol="TLS 1.3",
            algorithm="ML-KEM-768",
            fallback_exercised=False,
            fallback_path=None,
            latency_ms=100.0,
            failure_mode=None,
            timestamp="2026-04-18T10:00:00+00:00",
            evidence_ref="results/evt-000001.json",
        )
        defaults.update(overrides)
        return InteropResult(**defaults)

    def test_construction_succeeds_with_valid_data(self):
        result = self._make_result()
        bundle = InteropEvidenceBundle(
            wave_id="wave-001",
            generated_at="2026-04-18T10:00:00+00:00",
            results=(result,),
            summary={"total": 1, "passed": 1, "failed": 0},
        )
        assert bundle.wave_id == "wave-001"
        assert len(bundle.results) == 1

    def test_construction_rejects_summary_total_mismatch(self):
        result = self._make_result()
        with pytest.raises(ValueError, match="summary\\['total'\\]"):
            InteropEvidenceBundle(
                wave_id="wave-001",
                generated_at="2026-04-18T10:00:00+00:00",
                results=(result,),
                summary={"total": 99, "passed": 1, "failed": 0},  # mismatch
            )

    def test_construction_rejects_summary_counts_mismatch(self):
        result = self._make_result()
        with pytest.raises(ValueError, match="passed.*failed.*total"):
            InteropEvidenceBundle(
                wave_id="wave-001",
                generated_at="2026-04-18T10:00:00+00:00",
                results=(result,),
                summary={"total": 1, "passed": 0, "failed": 0},  # 0+0 != 1
            )

    def test_to_dict_includes_enforcement_signal(self):
        result = self._make_result()
        bundle = InteropEvidenceBundle(
            wave_id="wave-001",
            generated_at="2026-04-18T10:00:00+00:00",
            results=(result,),
            summary={"total": 1, "passed": 1, "failed": 0},
            enforcement_signal=True,
        )
        assert bundle.enforcement_signal is True
        assert bundle.to_dict()["enforcement_signal"] is True

    def test_to_json_produces_valid_json(self):
        result = self._make_result()
        bundle = InteropEvidenceBundle(
            wave_id="wave-001",
            generated_at="2026-04-18T10:00:00+00:00",
            results=(result,),
            summary={"total": 1, "passed": 1, "failed": 0},
        )
        import json
        parsed = json.loads(bundle.to_json())
        assert parsed["wave_id"] == "wave-001"


# ---------------------------------------------------------------------------
# Schema constants
# ---------------------------------------------------------------------------

class TestSchemaConstants:
    """Verify schema constants are correctly defined."""

    def test_supported_protocols_contains_tls_ssh_pki(self):
        assert "TLS 1.3" in SUPPORTED_PROTOCOLS
        assert "SSH 2.0" in SUPPORTED_PROTOCOLS
        assert "PKI/X.509" in SUPPORTED_PROTOCOLS

    def test_supported_algorithms_contains_pqc_and_hybrid(self):
        assert "ML-KEM-768" in SUPPORTED_ALGORITHMS
        assert "ML-DSA-44" in SUPPORTED_ALGORITHMS
        assert "hybrid(TLS+AESGCM)" in SUPPORTED_ALGORITHMS
        assert "ECDHE-P256" in SUPPORTED_ALGORITHMS

    def test_protocol_algorithm_map_tls_has_mlkem(self):
        assert "TLS 1.3" in PROTOCOL_ALGORITHM_MAP
        tls_algs = PROTOCOL_ALGORITHM_MAP["TLS 1.3"]
        assert "ML-KEM-768" in tls_algs
        assert "ECDHE-P256" in tls_algs

    def test_failure_modes_contains_timeout_and_mismatch(self):
        assert "handshake_timeout" in FAILURE_MODES
        assert "version_mismatch" in FAILURE_MODES
        assert "cbom_mismatch" in FAILURE_MODES


# ---------------------------------------------------------------------------
# Hash functions
# ---------------------------------------------------------------------------

class TestHashFunctions:
    """Hash computation for evidence deduplication."""

    def test_compute_result_hash_returns_hex_string(self):
        result = InteropResult(
            counterparty="openSsl-3.3.0",
            protocol="TLS 1.3",
            algorithm="ML-KEM-768",
            fallback_exercised=False,
            fallback_path=None,
            latency_ms=100.0,
            failure_mode=None,
            timestamp="2026-04-18T10:00:00+00:00",
            evidence_ref="results/evt-000001.json",
        )
        h = compute_result_hash(result)
        assert isinstance(h, str)
        assert len(h) == 64  # SHA256 hex

    def test_compute_bundle_hash_returns_hex_string(self):
        result = InteropResult(
            counterparty="openSsl-3.3.0",
            protocol="TLS 1.3",
            algorithm="ML-KEM-768",
            fallback_exercised=False,
            fallback_path=None,
            latency_ms=100.0,
            failure_mode=None,
            timestamp="2026-04-18T10:00:00+00:00",
            evidence_ref="results/evt-000001.json",
        )
        bundle = InteropEvidenceBundle(
            wave_id="wave-001",
            generated_at="2026-04-18T10:00:00+00:00",
            results=(result,),
            summary={"total": 1, "passed": 1, "failed": 0},
        )
        h = compute_bundle_hash(bundle)
        assert isinstance(h, str)
        assert len(h) == 64  # SHA256 hex

    def test_hash_is_deterministic(self):
        result1 = InteropResult(
            counterparty="openSsl-3.3.0",
            protocol="TLS 1.3",
            algorithm="ML-KEM-768",
            fallback_exercised=False,
            fallback_path=None,
            latency_ms=100.0,
            failure_mode=None,
            timestamp="2026-04-18T10:00:00+00:00",
            evidence_ref="results/evt-000001.json",
        )
        h1 = compute_result_hash(result1)
        h2 = compute_result_hash(result1)
        assert h1 == h2
