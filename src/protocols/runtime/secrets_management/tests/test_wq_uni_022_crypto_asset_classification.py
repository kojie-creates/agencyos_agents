"""
runtime/secrets/tests/test_wq_uni_022_crypto_asset_classification.py

QA tests for runtime/secrets/crypto_asset_classification.py — WQ-UNI-022.

Coverage:
  - CryptoAssetClassifier.classify for all 13 required algorithms
  - Alias / alternate-spelling resolution
  - Bare "RSA" + explicit key_size disambiguation
  - UnknownAlgorithmError on unknown algorithm (no silent pass)
  - UnknownAlgorithmError on incompatible usage context
  - Empty algorithm string raises UnknownAlgorithmError
  - CryptoAssetRegistry.register, get, list_by_strength_tier, list_deprecated
  - CryptoAssetRegistry.list_by_type, list_by_usage
  - DuplicateAssetError on duplicate register
  - build_default_registry populates all 13 canonical assets
  - CryptoAsset field validation (empty asset_id, empty usage_contexts, etc.)
  - Determinism: two classify calls with the same 'now' return identical assets
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.secrets_management.crypto_asset_classification import (
    CryptoAsset,
    CryptoAssetClassifier,
    CryptoAssetRegistry,
    CryptoAssetType,
    DuplicateAssetError,
    StrengthTier,
    UnknownAlgorithmError,
    UsageContext,
    build_default_registry,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

NOW = datetime(2026, 4, 14, 0, 0, 0, tzinfo=timezone.utc)

@pytest.fixture
def classifier() -> CryptoAssetClassifier:
    return CryptoAssetClassifier()


@pytest.fixture
def registry() -> CryptoAssetRegistry:
    return CryptoAssetRegistry()


@pytest.fixture
def default_registry() -> CryptoAssetRegistry:
    return build_default_registry(now=NOW)


# ---------------------------------------------------------------------------
# CryptoAssetClassifier — required algorithms
# ---------------------------------------------------------------------------

class TestClassifierRequiredAlgorithms:
    """Verify all 13 required algorithms classify correctly."""

    def test_aes256(self, classifier):
        asset = classifier.classify("AES-256", now=NOW)
        assert asset.asset_id == "aes-256"
        assert asset.asset_type == CryptoAssetType.SYMMETRIC
        assert asset.strength_tier == StrengthTier.STRONG
        assert asset.key_size_bits == 256
        assert UsageContext.AT_REST in asset.usage_contexts
        assert UsageContext.IN_TRANSIT in asset.usage_contexts
        assert "FIPS 197" in asset.compliance_refs

    def test_rsa_2048(self, classifier):
        asset = classifier.classify("RSA-2048", now=NOW)
        assert asset.asset_id == "rsa-2048"
        assert asset.asset_type == CryptoAssetType.ASYMMETRIC
        assert asset.strength_tier == StrengthTier.ADEQUATE
        assert asset.key_size_bits == 2048

    def test_rsa_4096(self, classifier):
        asset = classifier.classify("RSA-4096", now=NOW)
        assert asset.asset_id == "rsa-4096"
        assert asset.strength_tier == StrengthTier.STRONG
        assert asset.key_size_bits == 4096

    def test_sha256(self, classifier):
        asset = classifier.classify("SHA-256", now=NOW)
        assert asset.asset_id == "sha-256"
        assert asset.asset_type == CryptoAssetType.HASH
        assert asset.strength_tier == StrengthTier.STRONG

    def test_sha3(self, classifier):
        asset = classifier.classify("SHA-3", now=NOW)
        assert asset.asset_id == "sha-3"
        assert asset.asset_type == CryptoAssetType.HASH
        assert asset.strength_tier == StrengthTier.QUANTUM_SAFE

    def test_hmac_sha256(self, classifier):
        asset = classifier.classify("HMAC-SHA256", now=NOW)
        assert asset.asset_id == "hmac-sha256"
        assert asset.asset_type == CryptoAssetType.MAC
        assert asset.strength_tier == StrengthTier.STRONG

    def test_pbkdf2(self, classifier):
        asset = classifier.classify("PBKDF2", now=NOW)
        assert asset.asset_id == "pbkdf2"
        assert asset.asset_type == CryptoAssetType.KDF
        assert UsageContext.KEY_DERIVATION in asset.usage_contexts

    def test_hkdf(self, classifier):
        asset = classifier.classify("HKDF", now=NOW)
        assert asset.asset_id == "hkdf"
        assert asset.asset_type == CryptoAssetType.KDF
        assert asset.strength_tier == StrengthTier.STRONG

    def test_ed25519(self, classifier):
        asset = classifier.classify("Ed25519", now=NOW)
        assert asset.asset_id == "ed25519"
        assert asset.asset_type == CryptoAssetType.ASYMMETRIC
        assert UsageContext.SIGNING in asset.usage_contexts

    def test_ml_kem_768(self, classifier):
        asset = classifier.classify("ML-KEM-768", now=NOW)
        assert asset.asset_id == "ml-kem-768"
        assert asset.asset_type == CryptoAssetType.PQC
        assert asset.strength_tier == StrengthTier.QUANTUM_SAFE
        assert "FIPS 203" in asset.compliance_refs

    def test_x25519(self, classifier):
        asset = classifier.classify("X25519", now=NOW)
        assert asset.asset_id == "x25519"
        assert asset.asset_type == CryptoAssetType.ASYMMETRIC
        assert UsageContext.IN_TRANSIT in asset.usage_contexts

    def test_tls_1_2(self, classifier):
        asset = classifier.classify("TLS 1.2", now=NOW)
        assert asset.asset_id == "tls-1.2"
        assert asset.asset_type == CryptoAssetType.TLS_PROTOCOL
        assert asset.strength_tier == StrengthTier.ADEQUATE
        assert asset.key_size_bits is None

    def test_tls_1_3(self, classifier):
        asset = classifier.classify("TLS 1.3", now=NOW)
        assert asset.asset_id == "tls-1.3"
        assert asset.asset_type == CryptoAssetType.TLS_PROTOCOL
        assert asset.strength_tier == StrengthTier.STRONG


# ---------------------------------------------------------------------------
# CryptoAssetClassifier — alias resolution
# ---------------------------------------------------------------------------

class TestClassifierAliases:
    """Verify alternate spellings and aliases resolve correctly."""

    @pytest.mark.parametrize("alias", [
        "AES-256-GCM",
        "aes256gcm",
        "aes256",
    ])
    def test_aes_aliases(self, classifier, alias):
        asset = classifier.classify(alias, now=NOW)
        assert asset.asset_id == "aes-256"

    @pytest.mark.parametrize("alias", [
        "sha256",
        "SHA256",
        "sha-256",
    ])
    def test_sha256_aliases(self, classifier, alias):
        asset = classifier.classify(alias, now=NOW)
        assert asset.asset_id == "sha-256"

    @pytest.mark.parametrize("alias", [
        "HMAC-SHA-256",
        "hmacsha256",
    ])
    def test_hmac_aliases(self, classifier, alias):
        asset = classifier.classify(alias, now=NOW)
        assert asset.asset_id == "hmac-sha256"

    @pytest.mark.parametrize("alias,expected", [
        ("Kyber768",    "ml-kem-768"),
        ("mlkem768",    "ml-kem-768"),
        ("ml_kem_768",  "ml-kem-768"),
    ])
    def test_pqc_aliases(self, classifier, alias, expected):
        asset = classifier.classify(alias, now=NOW)
        assert asset.asset_id == expected

    def test_tls12_alias(self, classifier):
        asset = classifier.classify("tls1.2", now=NOW)
        assert asset.asset_id == "tls-1.2"

    def test_tls13_alias(self, classifier):
        asset = classifier.classify("tls1.3", now=NOW)
        assert asset.asset_id == "tls-1.3"


# ---------------------------------------------------------------------------
# CryptoAssetClassifier — bare RSA + key_size disambiguation
# ---------------------------------------------------------------------------

class TestClassifierRsaDisambiguation:
    def test_rsa_with_key_size_2048(self, classifier):
        asset = classifier.classify("RSA", key_size=2048, now=NOW)
        assert asset.asset_id == "rsa-2048"

    def test_rsa_with_key_size_4096(self, classifier):
        asset = classifier.classify("RSA", key_size=4096, now=NOW)
        assert asset.asset_id == "rsa-4096"

    def test_rsa_without_key_size_raises(self, classifier):
        with pytest.raises(UnknownAlgorithmError):
            classifier.classify("RSA", now=NOW)


# ---------------------------------------------------------------------------
# CryptoAssetClassifier — error cases
# ---------------------------------------------------------------------------

class TestClassifierErrorCases:
    def test_unknown_algorithm_raises(self, classifier):
        with pytest.raises(UnknownAlgorithmError, match="not in the classification table"):
            classifier.classify("3DES", now=NOW)

    def test_unknown_algorithm_no_silent_pass(self, classifier):
        """An unknown algorithm must never return an asset."""
        with pytest.raises(UnknownAlgorithmError):
            classifier.classify("MD5", now=NOW)

    def test_empty_algorithm_raises(self, classifier):
        with pytest.raises(UnknownAlgorithmError, match="must not be empty"):
            classifier.classify("", now=NOW)

    def test_whitespace_only_algorithm_raises(self, classifier):
        with pytest.raises(UnknownAlgorithmError, match="must not be empty"):
            classifier.classify("   ", now=NOW)

    def test_incompatible_usage_raises(self, classifier):
        """SHA-256 is not classified for KEY_DERIVATION; must raise."""
        with pytest.raises(UnknownAlgorithmError, match="not classified for usage"):
            classifier.classify(
                "SHA-256", usage=UsageContext.KEY_DERIVATION, now=NOW
            )

    def test_compatible_usage_does_not_raise(self, classifier):
        """AES-256 classified for AT_REST; must not raise."""
        asset = classifier.classify(
            "AES-256", usage=UsageContext.AT_REST, now=NOW
        )
        assert asset.asset_id == "aes-256"

    def test_naive_datetime_raises(self, classifier):
        with pytest.raises(ValueError, match="timezone-aware"):
            classifier.classify("AES-256", now=datetime(2026, 1, 1))


# ---------------------------------------------------------------------------
# CryptoAsset field validation
# ---------------------------------------------------------------------------

class TestCryptoAssetValidation:
    def test_empty_asset_id_raises(self):
        with pytest.raises(ValueError, match="asset_id must not be empty"):
            CryptoAsset(
                asset_id="",
                algorithm="AES-256",
                asset_type=CryptoAssetType.SYMMETRIC,
                strength_tier=StrengthTier.STRONG,
                usage_contexts=[UsageContext.AT_REST],
                key_size_bits=256,
                compliance_refs=[],
                notes="",
                classified_at=NOW,
            )

    def test_empty_usage_contexts_raises(self):
        with pytest.raises(ValueError, match="usage_contexts must not be empty"):
            CryptoAsset(
                asset_id="test",
                algorithm="AES-256",
                asset_type=CryptoAssetType.SYMMETRIC,
                strength_tier=StrengthTier.STRONG,
                usage_contexts=[],
                key_size_bits=256,
                compliance_refs=[],
                notes="",
                classified_at=NOW,
            )

    def test_naive_classified_at_raises(self):
        with pytest.raises(ValueError, match="timezone-aware"):
            CryptoAsset(
                asset_id="test",
                algorithm="AES-256",
                asset_type=CryptoAssetType.SYMMETRIC,
                strength_tier=StrengthTier.STRONG,
                usage_contexts=[UsageContext.AT_REST],
                key_size_bits=256,
                compliance_refs=[],
                notes="",
                classified_at=datetime(2026, 1, 1),  # naive
            )

    def test_zero_key_size_raises(self):
        with pytest.raises(ValueError, match="positive integer"):
            CryptoAsset(
                asset_id="test",
                algorithm="AES-256",
                asset_type=CryptoAssetType.SYMMETRIC,
                strength_tier=StrengthTier.STRONG,
                usage_contexts=[UsageContext.AT_REST],
                key_size_bits=0,
                compliance_refs=[],
                notes="",
                classified_at=NOW,
            )


# ---------------------------------------------------------------------------
# CryptoAssetRegistry
# ---------------------------------------------------------------------------

class TestCryptoAssetRegistry:
    def test_register_and_get(self, classifier, registry):
        asset = classifier.classify("AES-256", now=NOW)
        registry.register(asset)
        retrieved = registry.get("aes-256")
        assert retrieved is not None
        assert retrieved.asset_id == "aes-256"

    def test_get_unknown_returns_none(self, registry):
        assert registry.get("nonexistent-id") is None

    def test_duplicate_register_raises(self, classifier, registry):
        asset = classifier.classify("AES-256", now=NOW)
        registry.register(asset)
        with pytest.raises(DuplicateAssetError, match="already registered"):
            registry.register(asset)

    def test_list_by_strength_tier_strong(self, default_registry):
        strong = default_registry.list_by_strength_tier(StrengthTier.STRONG)
        strong_ids = {a.asset_id for a in strong}
        assert "aes-256" in strong_ids
        assert "hkdf" in strong_ids
        assert "sha-256" in strong_ids
        assert "ed25519" in strong_ids
        assert "tls-1.3" in strong_ids

    def test_list_by_strength_tier_quantum_safe(self, default_registry):
        qs = default_registry.list_by_strength_tier(StrengthTier.QUANTUM_SAFE)
        qs_ids = {a.asset_id for a in qs}
        assert "ml-kem-768" in qs_ids
        assert "sha-3" in qs_ids

    def test_list_by_strength_tier_adequate(self, default_registry):
        adequate = default_registry.list_by_strength_tier(StrengthTier.ADEQUATE)
        adequate_ids = {a.asset_id for a in adequate}
        assert "rsa-2048" in adequate_ids
        assert "tls-1.2" in adequate_ids
        assert "pbkdf2" in adequate_ids

    def test_list_deprecated_empty_by_default(self, default_registry):
        """The current classification table has no DEPRECATED entries."""
        deprecated = default_registry.list_deprecated()
        assert deprecated == []

    def test_list_deprecated_returns_deprecated(self, classifier, registry):
        """Register a manually-constructed DEPRECATED asset and verify listing."""
        deprecated_asset = CryptoAsset(
            asset_id="md5",
            algorithm="MD5",
            asset_type=CryptoAssetType.HASH,
            strength_tier=StrengthTier.DEPRECATED,
            usage_contexts=[UsageContext.AUTHENTICATION],
            key_size_bits=128,
            compliance_refs=[],
            notes="MD5 is cryptographically broken. Do not use.",
            classified_at=NOW,
        )
        registry.register(deprecated_asset)
        deprecated = registry.list_deprecated()
        assert len(deprecated) == 1
        assert deprecated[0].asset_id == "md5"

    def test_list_by_type_pqc(self, default_registry):
        pqc_assets = default_registry.list_by_type(CryptoAssetType.PQC)
        assert any(a.asset_id == "ml-kem-768" for a in pqc_assets)

    def test_list_by_usage_at_rest(self, default_registry):
        at_rest = default_registry.list_by_usage(UsageContext.AT_REST)
        at_rest_ids = {a.asset_id for a in at_rest}
        assert "aes-256" in at_rest_ids

    def test_list_by_usage_key_derivation(self, default_registry):
        kd = default_registry.list_by_usage(UsageContext.KEY_DERIVATION)
        kd_ids = {a.asset_id for a in kd}
        assert "hkdf" in kd_ids
        assert "pbkdf2" in kd_ids
        assert "ml-kem-768" in kd_ids

    def test_list_results_sorted_by_asset_id(self, default_registry):
        strong = default_registry.list_by_strength_tier(StrengthTier.STRONG)
        ids = [a.asset_id for a in strong]
        assert ids == sorted(ids)

    def test_all_assets_sorted(self, default_registry):
        all_assets = default_registry.all_assets()
        ids = [a.asset_id for a in all_assets]
        assert ids == sorted(ids)


# ---------------------------------------------------------------------------
# build_default_registry
# ---------------------------------------------------------------------------

class TestBuildDefaultRegistry:
    REQUIRED_IDS = {
        "aes-256", "rsa-2048", "rsa-4096", "sha-256", "sha-3",
        "hmac-sha256", "pbkdf2", "hkdf", "ed25519", "ml-kem-768",
        "x25519", "tls-1.2", "tls-1.3",
    }

    def test_contains_all_required_assets(self, default_registry):
        registered_ids = {a.asset_id for a in default_registry.all_assets()}
        assert self.REQUIRED_IDS.issubset(registered_ids), (
            f"Missing assets: {self.REQUIRED_IDS - registered_ids}"
        )

    def test_deterministic_given_same_now(self):
        r1 = build_default_registry(now=NOW)
        r2 = build_default_registry(now=NOW)
        ids1 = [a.asset_id for a in r1.all_assets()]
        ids2 = [a.asset_id for a in r2.all_assets()]
        assert ids1 == ids2

    def test_classified_at_matches_now(self, default_registry):
        for asset in default_registry.all_assets():
            assert asset.classified_at == NOW

    def test_all_assets_have_nonempty_compliance_refs(self, default_registry):
        for asset in default_registry.all_assets():
            assert asset.compliance_refs, (
                f"Asset '{asset.asset_id}' has no compliance_refs"
            )

    def test_all_assets_have_nonempty_notes(self, default_registry):
        for asset in default_registry.all_assets():
            assert asset.notes.strip(), (
                f"Asset '{asset.asset_id}' has empty notes"
            )
