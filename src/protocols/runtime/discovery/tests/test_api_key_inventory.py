"""Unit tests for runtime/discovery/scanners/api_key_inventory.py (WQ-UNI-3209).

NOTE: synthetic key values only; no real API keys appear in this file.
"""

from __future__ import annotations

import hashlib
import json

from unittest.mock import patch

from src.protocols.runtime.discovery.scanners.api_key_inventory import ApiKeyInventoryScanner


# Synthetic test fixture — NOT a real API key. Random hex.
SYNTHETIC_KEY = "test_synthetic_value_0000000000000000"


def _hash8(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:8]


class TestApiKeyInventoryScanner:
    def test_provider_name(self):
        assert ApiKeyInventoryScanner().provider_name == "api_key_inventory"

    def test_empty_environment_returns_empty(self):
        scanner = ApiKeyInventoryScanner(host_id="h1", environ={})
        assert scanner.scan("env") == []

    def test_finds_openai_key(self):
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={"OPENAI_API_KEY": SYNTHETIC_KEY},
        )
        results = scanner.scan("env")
        assert len(results) == 1
        agent = results[0]
        assert agent.source_provider == "api_key_inventory"
        assert agent.metadata["provider"] == "openai"
        assert agent.metadata["env_var_name"] == "OPENAI_API_KEY"
        assert agent.metadata["key_hash_prefix"] == _hash8(SYNTHETIC_KEY)

    def test_raw_key_value_never_present(self):
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={"OPENAI_API_KEY": SYNTHETIC_KEY},
        )
        agents = scanner.scan("env")
        serialised = json.dumps([a.to_dict() for a in agents])
        assert SYNTHETIC_KEY not in serialised

    def test_azure_prefix_match(self):
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={"AZURE_OPENAI_KEY": SYNTHETIC_KEY},
        )
        results = scanner.scan("env")
        assert len(results) == 1
        assert results[0].metadata["provider"] == "azure_openai"

    def test_aws_bedrock_prefix(self):
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={"AWS_BEDROCK_SECRET": SYNTHETIC_KEY},
        )
        results = scanner.scan("env")
        assert len(results) == 1
        assert results[0].metadata["provider"] == "aws_bedrock"

    def test_unknown_env_var_skipped(self):
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={"PATH": "/usr/bin", "HOME": "/root"},
        )
        assert scanner.scan("env") == []

    def test_empty_value_skipped(self):
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={"OPENAI_API_KEY": ""},
        )
        assert scanner.scan("env") == []

    def test_multiple_providers(self):
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={
                "OPENAI_API_KEY": SYNTHETIC_KEY + "1",
                "ANTHROPIC_API_KEY": SYNTHETIC_KEY + "2",
                "GOOGLE_API_KEY": SYNTHETIC_KEY + "3",
            },
        )
        results = scanner.scan("env")
        providers = {a.metadata["provider"] for a in results}
        assert providers == {"openai", "anthropic", "google"}

    def test_default_host_id_via_socket(self):
        with patch(
            "runtime.discovery.scanners.api_key_inventory.socket.gethostname",
            return_value="auto-host",
        ):
            scanner = ApiKeyInventoryScanner(environ={})
        assert scanner._host_id == "auto-host"

    def test_uses_os_environ_when_no_override(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        monkeypatch.delenv("GOOGLE_GENERATIVE_AI_API_KEY", raising=False)
        monkeypatch.delenv("COHERE_API_KEY", raising=False)
        monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
        # Strip any AZURE_OPENAI_*, AWS_BEDROCK_* that may exist in CI env
        for k in list(__import__("os").environ.keys()):
            if k.startswith("AZURE_OPENAI_") or k.startswith("AWS_BEDROCK_"):
                monkeypatch.delenv(k, raising=False)
        monkeypatch.setenv("OPENAI_API_KEY", SYNTHETIC_KEY)
        scanner = ApiKeyInventoryScanner(host_id="h1")
        results = scanner.scan("env")
        assert len(results) == 1
        assert results[0].metadata["provider"] == "openai"

    def test_no_duplicate_for_exact_key_var(self):
        # OPENAI_API_KEY is in both _KEY_VARS and prefix-resolution path; ensure
        # only one DiscoveredAgent emitted.
        scanner = ApiKeyInventoryScanner(
            host_id="h1",
            environ={"OPENAI_API_KEY": SYNTHETIC_KEY},
        )
        results = scanner.scan("env")
        assert len(results) == 1
