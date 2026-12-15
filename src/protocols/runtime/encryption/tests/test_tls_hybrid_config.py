"""
WQ-UNI-113 — Hybrid TLS Configuration: Test Suite.

Tests cover all admissibility criteria and success criteria:

Admissibility:
1. Outputs derived from validated inputs
2. Deterministic and reproducible
3. No implicit assumptions about dependencies
4. All dependency states explicitly validated
5. Missing dependencies = failure state (or explicit classical fallback)
6. Hybrid vs classical mode explicitly enumerated
7. Temporal validity context on all configs

Success:
1. Hybrid TLS configuration builder implemented
2. ML-KEM-768 parameters per FIPS 203
3. Rollback strategy via INNERLIGHT_PQC_TLS environment toggle
"""

import os
import pytest
from src.protocols.runtime.encryption.tls_hybrid_config import (
    HybridTLSConfig,
    HybridTLSUnavailableError,
    build_hybrid_context,
    validate_hybrid_capabilities,
    get_hybrid_status,
    DEFAULT_CLASSICAL_KEM,
    DEFAULT_PQC_KEM,
    DEFAULT_TLS_VERSION,
    ML_KEM_LEVEL_1,
    ML_KEM_LEVEL_3,
    ML_KEM_LEVEL_5,
)


# ---------------------------------------------------------------------------
# Test ML-KEM constants (Success Criterion 2)
# ---------------------------------------------------------------------------


class TestMLKEMConstants:
    """Test FIPS 203 ML-KEM security levels."""

    def test_ml_kem_level_1(self):
        """ML-KEM-512 defined (AES-128 equivalent)."""
        assert ML_KEM_LEVEL_1 == "ML-KEM-512"

    def test_ml_kem_level_3_default(self):
        """ML-KEM-768 defined as default (AES-192 equivalent)."""
        assert ML_KEM_LEVEL_3 == "ML-KEM-768"
        assert DEFAULT_PQC_KEM == ML_KEM_LEVEL_3

    def test_ml_kem_level_5(self):
        """ML-KEM-1024 defined (AES-256 equivalent)."""
        assert ML_KEM_LEVEL_5 == "ML-KEM-1024"

    def test_classical_kem_x25519(self):
        """X25519 classical KEM defined."""
        assert DEFAULT_CLASSICAL_KEM == "X25519"

    def test_tls_version_1_3_required(self):
        """TLS 1.3 required for hybrid key exchange."""
        assert DEFAULT_TLS_VERSION == "TLSv1_3"


# ---------------------------------------------------------------------------
# Test HybridTLSConfig dataclass
# ---------------------------------------------------------------------------


class TestHybridTLSConfig:
    """Test HybridTLSConfig frozen dataclass."""

    def test_creation(self):
        """Config can be created with all fields."""
        config = HybridTLSConfig(
            classical_kem="X25519",
            pqc_kem="ML-KEM-768",
            tls_version="TLSv1_3",
            openssl_version="3.0.0",
            oqs_provider_version="0.6.0",
            hybrid_enabled=True,
            temporal_context="2026-04-15T00:00:00Z",
            config_id="test-123",
        )
        assert config.classical_kem == "X25519"
        assert config.pqc_kem == "ML-KEM-768"
        assert config.hybrid_enabled is True

    def test_frozen(self):
        """Config is immutable."""
        config = HybridTLSConfig(
            classical_kem="X25519",
            pqc_kem="ML-KEM-768",
            tls_version="TLSv1_3",
            openssl_version="3.0.0",
            oqs_provider_version="0.6.0",
            hybrid_enabled=True,
            temporal_context="now",
            config_id="test",
        )
        with pytest.raises(AttributeError):
            config.hybrid_enabled = False  # type: ignore

    def test_to_dict(self):
        """to_dict() produces plain dict."""
        config = HybridTLSConfig(
            classical_kem="X25519",
            pqc_kem="ML-KEM-768",
            tls_version="TLSv1_3",
            openssl_version="3.0.0",
            oqs_provider_version="0.6.0",
            hybrid_enabled=True,
            temporal_context="t",
            config_id="c",
        )
        d = config.to_dict()
        assert d["classical_kem"] == "X25519"
        assert d["pqc_kem"] == "ML-KEM-768"
        assert d["hybrid_enabled"] is True
        assert d["config_id"] == "c"


# ---------------------------------------------------------------------------
# Test validate_hybrid_capabilities
# ---------------------------------------------------------------------------


class TestValidateHybridCapabilities:
    """Test hybrid TLS capability detection."""

    def test_returns_dict_structure(self):
        """Returns dict with all expected keys."""
        result = validate_hybrid_capabilities()
        assert isinstance(result, dict)
        assert "cryptography_installed" in result
        assert "oqs_python_installed" in result
        assert "oqs_provider_available" in result
        assert "ml_kem_supported" in result
        assert "classical_kem" in result
        assert "pqc_kem" in result
        assert "openssl_version" in result
        assert "ready" in result

    def test_cryptography_detection(self):
        """Detects cryptography library presence."""
        result = validate_hybrid_capabilities()
        # cryptography is installed in this environment
        assert result["cryptography_installed"] is True
        assert result["openssl_version"] is not None

    def test_oqs_python_not_installed(self):
        """oqs-python not installed (expected in test env)."""
        result = validate_hybrid_capabilities()
        # oqs-python is NOT installed yet - that's the gap WQ-UNI-112/113 addresses
        assert result["oqs_python_installed"] is False
        assert result["ready"] is False

    def test_ready_requires_all_checks(self):
        """ready=True only if all capability checks pass."""
        result = validate_hybrid_capabilities()
        # ready should be False since oqs-python not installed
        assert result["ready"] is False


# ---------------------------------------------------------------------------
# Test get_hybrid_status
# ---------------------------------------------------------------------------


class TestGetHybridStatus:
    """Test hybrid status reporting."""

    def test_returns_dict_structure(self):
        """Returns dict with all expected keys."""
        status = get_hybrid_status()
        assert "hybrid_capable" in status
        assert "hybrid_enabled" in status
        assert "classical_kem" in status
        assert "pqc_kem" in status
        assert "openssl_version" in status
        assert "reason" in status

    def test_hybrid_not_capable_without_oqs(self):
        """hybrid_capable=False when oqs-python missing."""
        status = get_hybrid_status()
        assert status["hybrid_capable"] is False
        assert status["reason"] is not None
        assert "oqs-python" in status["reason"] or "Missing" in status["reason"]


# ---------------------------------------------------------------------------
# Test build_hybrid_context — Success paths
# ---------------------------------------------------------------------------


class TestBuildHybridContextSuccess:
    """Test successful hybrid context building."""

    def test_classical_mode_when_disabled(self, tmp_path):
        """Returns classical-only config when INNERLIGHT_PQC_TLS=disabled."""
        # Create temp cert and key files
        cert_path = tmp_path / "test.crt"
        key_path = tmp_path / "test.key"
        cert_path.write_text("cert")
        key_path.write_text("key")

        os.environ["INNERLIGHT_PQC_TLS"] = "disabled"
        config = build_hybrid_context(str(cert_path), str(key_path))

        assert config.hybrid_enabled is False
        assert config.pqc_kem == "none"
        assert config.classical_kem == "X25519"
        assert config.temporal_context is not None
        assert config.config_id is not None

        # Cleanup
        del os.environ["INNERLIGHT_PQC_TLS"]

    def test_config_has_unique_id(self, tmp_path):
        """Each config has unique config_id."""
        cert_path = tmp_path / "test.crt"
        key_path = tmp_path / "test.key"
        cert_path.write_text("cert")
        key_path.write_text("key")

        os.environ["INNERLIGHT_PQC_TLS"] = "disabled"
        c1 = build_hybrid_context(str(cert_path), str(key_path))
        c2 = build_hybrid_context(str(cert_path), str(key_path))

        assert c1.config_id != c2.config_id

        del os.environ["INNERLIGHT_PQC_TLS"]


# ---------------------------------------------------------------------------
# Test build_hybrid_context — Error paths
# ---------------------------------------------------------------------------


class TestBuildHybridContextErrors:
    """Test error handling in build_hybrid_context."""

    def test_returns_classical_config_when_hybrid_unavailable(self, tmp_path):
        """Returns classical config (not error) when hybrid unavailable in dev mode."""
        # In dev mode with hybrid unavailable, returns classical config gracefully
        cert_path = tmp_path / "test.crt"
        key_path = tmp_path / "test.key"
        cert_path.write_text("cert")
        key_path.write_text("key")

        config = build_hybrid_context(str(cert_path), str(key_path))

        # Should return classical-only config
        assert config.hybrid_enabled is False
        assert config.pqc_kem == "unavailable"
        assert config.classical_kem == "X25519"

    def test_hybrid_unavailable_error_in_production(self, tmp_path):
        """Raises HybridTLSUnavailableError in production when hybrid unavailable."""
        os.environ["INNERLIGHT_ENV"] = "production"
        # Don't set INNERLIGHT_PQC_TLS=disabled, so hybrid is required

        cert_path = tmp_path / "test.crt"
        key_path = tmp_path / "test.key"
        cert_path.write_text("cert")
        key_path.write_text("key")

        with pytest.raises(HybridTLSUnavailableError, match="Production"):
            build_hybrid_context(str(cert_path), str(key_path))

        # Cleanup
        del os.environ["INNERLIGHT_ENV"]


# ---------------------------------------------------------------------------
# Test determinism (Admissibility Criterion 2)
# ---------------------------------------------------------------------------


class TestDeterminism:
    """Test outputs are deterministic."""

    def test_classical_kem_deterministic(self, tmp_path):
        """classical_kem is deterministic."""
        cert_path = tmp_path / "test.crt"
        key_path = tmp_path / "test.key"
        cert_path.write_text("cert")
        key_path.write_text("key")

        os.environ["INNERLIGHT_PQC_TLS"] = "disabled"
        c1 = build_hybrid_context(str(cert_path), str(key_path))
        c2 = build_hybrid_context(str(cert_path), str(key_path))

        assert c1.classical_kem == c2.classical_kem == "X25519"

        del os.environ["INNERLIGHT_PQC_TLS"]

    def test_temporal_context_present(self, tmp_path):
        """temporal_context present on all configs."""
        cert_path = tmp_path / "test.crt"
        key_path = tmp_path / "test.key"
        cert_path.write_text("cert")
        key_path.write_text("key")

        os.environ["INNERLIGHT_PQC_TLS"] = "disabled"
        config = build_hybrid_context(str(cert_path), str(key_path))

        assert config.temporal_context is not None
        assert "T" in config.temporal_context  # ISO8601 format

        del os.environ["INNERLIGHT_PQC_TLS"]


# ---------------------------------------------------------------------------
# Test environment toggle (Success Criterion 3 - Rollback)
# ---------------------------------------------------------------------------


class TestRollbackStrategy:
    """Test INNERLIGHT_PQC_TLS environment toggle for rollback."""

    def test_hybrid_disabled_via_env(self, tmp_path):
        """Hybrid mode disabled via INNERLIGHT_PQC_TLS=disabled."""
        cert_path = tmp_path / "test.crt"
        key_path = tmp_path / "test.key"
        cert_path.write_text("cert")
        key_path.write_text("key")

        os.environ["INNERLIGHT_PQC_TLS"] = "disabled"
        status = get_hybrid_status()

        assert status["hybrid_enabled"] is False
        assert "disabled" in status["reason"]

        del os.environ["INNERLIGHT_PQC_TLS"]

    def test_hybrid_not_enabled_when_not_capable(self):
        """Hybrid not enabled when capabilities missing."""
        # In test env, hybrid is not capable (no oqs-python)
        # Ensure not in production mode to avoid exception
        os.environ["INNERLIGHT_ENV"] = "development"

        status = get_hybrid_status()
        # hybrid_capable is False, so hybrid_enabled is also False
        assert status["hybrid_capable"] is False
        assert status["hybrid_enabled"] is False

        del os.environ["INNERLIGHT_ENV"]


# ---------------------------------------------------------------------------
# Test version parsing helpers
# ---------------------------------------------------------------------------


class TestVersionHelpers:
    """Test version parsing utilities."""

    def test_parse_version(self):
        """Version string parsed to tuple."""
        from src.protocols.runtime.encryption.tls_hybrid_config import _parse_version

        assert _parse_version("3.0.0") == (3, 0, 0)
        assert _parse_version("0.6.0") == (0, 6, 0)
        assert _parse_version("3.1.2") == (3, 1, 2)

    def test_check_version(self):
        """Version comparison works correctly."""
        from src.protocols.runtime.encryption.tls_hybrid_config import _check_version

        assert _check_version("3.0.0", "3.0.0") is True
        assert _check_version("3.1.0", "3.0.0") is True
        assert _check_version("2.9.0", "3.0.0") is False
        assert _check_version("0.6.0", "0.5.0") is True
