"""
Tests for runtime/discovery/fingerprints.py (WQ-UNI-3113).

Verifies that fingerprint catalogs are correctly defined, that lookup
helpers return correct results, and that banner matching works.
"""

from __future__ import annotations

from src.protocols.runtime.discovery.fingerprints import (
    AWS_FINGERPRINTS,
    AZURE_FINGERPRINTS,
    CLOUD_FINGERPRINT_MAP,
    GCP_FINGERPRINTS,
    PORT_FINGERPRINTS,
    CloudFingerprint,
    PortFingerprint,
    get_cloud_fingerprints,
    get_port_fingerprint,
    match_banner_to_runtime,
)


class TestCloudFingerprints:
    """Tests for cloud provider AI runtime fingerprint catalogs."""

    def test_aws_has_entries(self):
        """AWS fingerprint catalog is non-empty."""
        assert len(AWS_FINGERPRINTS) > 0

    def test_gcp_has_entries(self):
        """GCP fingerprint catalog is non-empty."""
        assert len(GCP_FINGERPRINTS) > 0

    def test_azure_has_entries(self):
        """Azure fingerprint catalog is non-empty."""
        assert len(AZURE_FINGERPRINTS) > 0

    def test_all_three_providers_in_map(self):
        """CLOUD_FINGERPRINT_MAP contains all three providers."""
        assert "aws" in CLOUD_FINGERPRINT_MAP
        assert "gcp" in CLOUD_FINGERPRINT_MAP
        assert "azure" in CLOUD_FINGERPRINT_MAP

    def test_unknown_provider_returns_empty(self):
        """get_cloud_fingerprints returns empty tuple for unknown provider."""
        assert get_cloud_fingerprints("oracle") == ()

    def test_get_aws_fingerprints(self):
        """get_cloud_fingerprints('aws') returns AWS_FINGERPRINTS."""
        result = get_cloud_fingerprints("aws")
        assert result == AWS_FINGERPRINTS

    def test_all_fingerprints_are_cloud_fingerprint_type(self):
        """All entries in cloud catalogs are CloudFingerprint instances."""
        for provider in ("aws", "gcp", "azure"):
            for fp in get_cloud_fingerprints(provider):
                assert isinstance(fp, CloudFingerprint)
                assert fp.service_name
                assert fp.api_method
                assert fp.filter_key


class TestPortFingerprints:
    """Tests for network port fingerprint registry."""

    def test_port_registry_non_empty(self):
        """PORT_FINGERPRINTS has at least one entry."""
        assert len(PORT_FINGERPRINTS) > 0

    def test_all_entries_are_port_fingerprint_type(self):
        """All entries in port registry are PortFingerprint instances."""
        for fp in PORT_FINGERPRINTS:
            assert isinstance(fp, PortFingerprint)
            assert isinstance(fp.port, int)
            assert fp.protocol == "tcp"
            assert fp.runtime_name

    def test_get_known_port(self):
        """get_port_fingerprint returns correct entry for known port."""
        fp = get_port_fingerprint(11434)
        assert fp is not None
        assert fp.port == 11434
        assert fp.runtime_name == "ollama"

    def test_get_unknown_port(self):
        """get_port_fingerprint returns None for unknown port."""
        fp = get_port_fingerprint(99999)
        assert fp is None

    def test_match_banner_ollama(self):
        """match_banner_to_runtime matches 'ollama' banner."""
        runtime, sig = match_banner_to_runtime(b"ollama v0.5.0")
        assert runtime == "ollama"
        assert sig == "ollama"

    def test_match_banner_vllm(self):
        """match_banner_to_runtime matches 'vLLM' banner."""
        runtime, sig = match_banner_to_runtime(b"vLLM API server")
        assert runtime == "vllm"
        assert sig == "vLLM"

    def test_match_banner_triton(self):
        """match_banner_to_runtime matches 'Triton' banner."""
        runtime, sig = match_banner_to_runtime(b"Triton Inference Server")
        assert runtime == "triton-inference-server"
        assert sig == "Triton"

    def test_no_match_returns_none(self):
        """Unknown banner returns (None, None)."""
        runtime, sig = match_banner_to_runtime(b"Apache/2.4.41")
        assert runtime is None
        assert sig is None

    def test_empty_banner_returns_none(self):
        """Empty banner returns (None, None)."""
        runtime, sig = match_banner_to_runtime(b"")
        assert runtime is None
        assert sig is None


class TestPortFingerprintPorts:
    """Tests that specific known ports are in the registry."""

    def test_ollama_port(self):
        assert get_port_fingerprint(11434) is not None

    def test_vllm_port(self):
        assert get_port_fingerprint(8000) is not None

    def test_triton_port_8001(self):
        assert get_port_fingerprint(8001) is not None

    def test_triton_port_8002(self):
        assert get_port_fingerprint(8002) is not None

    def test_bedrock_port_443(self):
        assert get_port_fingerprint(443) is not None
