"""Unit + integration tests for runtime/discovery/redaction.py (WQ-UNI-3560).

Every secret in this file is SYNTHETIC (clearly fake), following the
SYNTHETIC_KEY convention in test_api_key_inventory.py.

Pattern classes under test (design REQ-3560-002..005):
    key-name, secret-format, high-entropy, email
plus recursive traversal (REQ-006), idempotence (REQ-010), the capture
hook in ScannerEngine.run_scan (REQ-007), and the persistence gate in
write_inventory / write_diff (REQ-008).
"""

from __future__ import annotations

import json

import pytest

from src.protocols.runtime.discovery.persistence import write_diff, write_inventory
from src.protocols.runtime.discovery.redaction import redact_agent, redact_mapping, redact_value
from src.protocols.runtime.discovery.scanner import ScannerEngine, ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


# ---------------------------------------------------------------------------
# Synthetic secrets -- never real values
# ---------------------------------------------------------------------------

SYNTHETIC_SK = "sk-syntheticFAKEsyntheticFAKE0000"
SYNTHETIC_AKIA = "AKIATESTFAKE0000TEST"
SYNTHETIC_GHP = "ghp_syntheticFAKEsyntheticFAKE0000000000"
SYNTHETIC_XOX = "xoxb-0000-synthetic-fake-token"
SYNTHETIC_JWT = "eyJhbGciOiJub25lIn0.eyJzdWIiOiJmYWtlIn0.c3ludGhldGljc2ln"
SYNTHETIC_PEM = (
    "-----BEGIN RSA PRIVATE KEY-----\n"
    "c3ludGhldGljLWZha2Uta2V5\n"
    "-----END RSA PRIVATE KEY-----"
)
SYNTHETIC_BEARER = "Bearer synthetic-fake-token-0000"

# 36 distinct alphanumeric chars -> Shannon entropy log2(36) ~= 5.17 bits/char
HIGH_ENTROPY_VALUE = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
# 20 chars over 5 symbols -> entropy log2(5) ~= 2.32 bits/char
LOW_ENTROPY_VALUE = "aaaabbbbccccddddeeee"

SYNTHETIC_EMAIL = "shadow.operator@example.com"

MARKER_KEY_NAME = "[REDACTED:key-name]"
MARKER_SECRET_FORMAT = "[REDACTED:secret-format]"
MARKER_HIGH_ENTROPY = "[REDACTED:high-entropy]"
MARKER_EMAIL = "[REDACTED:email]"


def _agent(**overrides) -> DiscoveredAgent:
    fields = dict(
        agent_id="agent-1",
        agent_name="clean agent",
        agent_type="llm",
        discovered_at="2026-07-02T10:15:30+00:00",
        source_provider="host_process",
        endpoint="tcp://10.0.0.5:11434",
        metadata={"runtime": "ollama"},
    )
    fields.update(overrides)
    return DiscoveredAgent(**fields)


# ---------------------------------------------------------------------------
# REQ-3560-002 -- key-name class
# ---------------------------------------------------------------------------

class TestKeyNameClass:
    @pytest.mark.parametrize(
        "key",
        [
            "OPENAI_API_KEY",
            "api-key",
            "apikey",
            "client_secret",
            "Secret",
            "auth_token",
            "TOKEN",
            "password",
            "passwd",
            "db_credential",
            "Authorization",
            "bearer",
            "private_key",
            "PRIVATE-KEY",
        ],
    )
    def test_indicator_keys_redacted(self, key):
        assert redact_value(key, "plain-visible-value") == MARKER_KEY_NAME

    def test_key_preserved_value_replaced(self):
        result = redact_mapping({"OPENAI_API_KEY": "plain-visible-value"})
        assert result == {"OPENAI_API_KEY": MARKER_KEY_NAME}

    def test_neutral_key_value_untouched(self):
        # env var NAME as a value is evidence, not a secret.
        assert redact_value("env_var_name", "OPENAI_API_KEY") == "OPENAI_API_KEY"

    def test_empty_value_untouched(self):
        # An empty value carries no secret; do not fabricate a marker.
        assert redact_value("OPENAI_API_KEY", "") == ""


# ---------------------------------------------------------------------------
# REQ-3560-003 -- secret-format class
# ---------------------------------------------------------------------------

class TestSecretFormatClass:
    @pytest.mark.parametrize(
        "secret",
        [
            SYNTHETIC_SK,
            SYNTHETIC_AKIA,
            SYNTHETIC_GHP,
            SYNTHETIC_XOX,
            SYNTHETIC_JWT,
            SYNTHETIC_PEM,
            SYNTHETIC_BEARER,
        ],
    )
    def test_full_value_formats_redacted(self, secret):
        assert redact_value("banner_snippet", secret) == MARKER_SECRET_FORMAT

    def test_substring_embedded_in_banner(self):
        # NetworkDiscoveryScanner banner_snippet case (scanner.py:320-321):
        # surrounding fingerprint context is preserved, only the secret
        # substring is replaced.
        banner = f"HTTP/1.1 200 OK\nX-Auth: {SYNTHETIC_SK} ollama/0.1"
        result = redact_value("banner_snippet", banner)
        assert result == f"HTTP/1.1 200 OK\nX-Auth: {MARKER_SECRET_FORMAT} ollama/0.1"

    def test_embedded_bearer_header(self):
        banner = f"401 Unauthorized: retry with {SYNTHETIC_BEARER} header"
        result = redact_value("banner_snippet", banner)
        assert SYNTHETIC_BEARER not in result
        assert MARKER_SECRET_FORMAT in result


# ---------------------------------------------------------------------------
# REQ-3560-004 -- high-entropy class + safe-key allowlist + FP guards
# ---------------------------------------------------------------------------

class TestHighEntropyClass:
    def test_high_entropy_value_redacted(self):
        assert redact_value("session_blob", HIGH_ENTROPY_VALUE) == MARKER_HIGH_ENTROPY

    @pytest.mark.parametrize(
        "safe_key",
        [
            "key_hash_prefix",
            "content_digest",
            "signature",
            "agent_id",
            "sha256_hash",
            # Identifier keys (design section 7: allowlist is the correct
            # fix for identifier collisions; evidence: cloud scanner
            # resource_id values are path-shaped identifiers).
            "resource_id",
            "scan_id",
        ],
    )
    def test_safe_key_allowlist_skips_redaction(self, safe_key):
        assert redact_value(safe_key, HIGH_ENTROPY_VALUE) == HIGH_ENTROPY_VALUE

    def test_low_entropy_untouched(self):
        assert redact_value("session_blob", LOW_ENTROPY_VALUE) == LOW_ENTROPY_VALUE

    def test_short_string_untouched(self):
        assert redact_value("session_blob", "AbCdEfGh0") == "AbCdEfGh0"

    @pytest.mark.parametrize(
        "value",
        [
            "2026-07-02T10:15:30+00:00",                     # ISO timestamp
            "arn:aws:iam::123456789012:role/agent-runner",   # ARN
            "https://api.example.com/v1/models/agent-lab",   # URL
        ],
    )
    def test_false_positive_guards(self, value):
        assert redact_value("observed_value", value) == value

    def test_api_key_inventory_metadata_intact(self):
        # C3 metadata shape from api_key_inventory.py:125-131 -- the
        # sha256 prefix and env var NAME are evidence and must survive.
        metadata = {
            "host_id": "host-1",
            "provider": "openai",
            "env_var_name": "OPENAI_API_KEY",
            "key_hash_prefix": "9f2c4a1b",
            "observation": {
                "host_id": "host-1",
                "env_var_name": "OPENAI_API_KEY",
                "key_hash_prefix": "9f2c4a1b",
                "provider": "openai",
                "first_seen": "2026-07-02T10:15:30+00:00",
                "last_seen": "2026-07-02T10:15:30+00:00",
            },
        }
        assert redact_mapping(metadata) == metadata


# ---------------------------------------------------------------------------
# REQ-3560-005 -- email class; network evidence untouched
# ---------------------------------------------------------------------------

class TestEmailClass:
    def test_email_redacted(self):
        assert redact_value("contact", SYNTHETIC_EMAIL) == MARKER_EMAIL

    def test_embedded_email_redacted(self):
        result = redact_value("note", f"escalate to {SYNTHETIC_EMAIL} on failure")
        assert result == f"escalate to {MARKER_EMAIL} on failure"

    @pytest.mark.parametrize(
        "value",
        [
            "10.0.0.5",
            "ollama-host.local",
            "tcp://10.0.0.5:11434",
            "arn:aws:bedrock:us-east-1:123456789012:agent/synth",
        ],
    )
    def test_network_evidence_untouched(self, value):
        assert redact_value("endpoint", value) == value

    def test_principal_in_identifier_key_untouched(self):
        # Design section 2.3: principal names are NOT redacted -- they
        # ARE the discovery evidence (GCP vertex_invoke resource ids
        # embed the invoking principal).
        rid = "projects/p/vertex_invoke/alice@example.com"
        assert redact_value("resource_id", rid) == rid

    def test_principal_as_agent_name_untouched(self):
        # Cloud scanners (gcp.py vertex_invoke, aws.py bedrock_invoke)
        # place the invoking principal in agent_name.
        agent = _agent(agent_name="alice@example.com", metadata={})
        assert redact_agent(agent) is agent


# ---------------------------------------------------------------------------
# REQ-3560-006 -- recursive traversal preserving structure and keys
# ---------------------------------------------------------------------------

class TestRecursiveTraversal:
    def test_nested_witness_event_shape(self):
        # Mirrors the LogAuditScanner event copy (scanner.py:513-515):
        # whole event dict lands in metadata with arbitrary nesting.
        event = {
            "operation": "invoke_model",
            "context": {
                "OPENAI_API_KEY": "synthetic-raw-key-000",
                "headers": ["accept: application/json", SYNTHETIC_BEARER],
                "trace": ({"authorization": "synthetic-raw-auth"},),
            },
            "attempt": 3,
            "flag": None,
        }
        result = redact_mapping(event)
        assert result == {
            "operation": "invoke_model",
            "context": {
                "OPENAI_API_KEY": MARKER_KEY_NAME,
                "headers": ["accept: application/json", MARKER_SECRET_FORMAT],
                "trace": ({"authorization": MARKER_KEY_NAME},),
            },
            "attempt": 3,
            "flag": None,
        }
        # Structure types preserved.
        assert isinstance(result["context"]["trace"], tuple)
        assert isinstance(result["context"]["headers"], list)
        # Input not mutated.
        assert event["context"]["OPENAI_API_KEY"] == "synthetic-raw-key-000"


# ---------------------------------------------------------------------------
# REQ-3560-001 -- redact_agent frozen-safe copy
# ---------------------------------------------------------------------------

class TestRedactAgent:
    def test_returns_redacted_copy_input_unchanged(self):
        agent = _agent(metadata={"OPENAI_API_KEY": "synthetic-raw-key-000"})
        result = redact_agent(agent)
        assert result is not agent
        assert result.metadata == {"OPENAI_API_KEY": MARKER_KEY_NAME}
        # Frozen input never mutated.
        assert agent.metadata == {"OPENAI_API_KEY": "synthetic-raw-key-000"}

    def test_identity_fast_path_when_clean(self):
        agent = _agent()
        assert redact_agent(agent) is agent

    def test_endpoint_none_handled(self):
        agent = _agent(endpoint=None, metadata={})
        assert redact_agent(agent) is agent

    def test_agent_name_secret_format_redacted(self):
        # agent_name is still covered by the secret-format class; only
        # the email class is exempted there (principals are evidence).
        agent = _agent(agent_name=f"agent {SYNTHETIC_SK}")
        result = redact_agent(agent)
        assert result.agent_name == f"agent {MARKER_SECRET_FORMAT}"

    def test_endpoint_evidence_preserved(self):
        agent = _agent(metadata={"token": "synthetic-raw"})
        result = redact_agent(agent)
        assert result.endpoint == "tcp://10.0.0.5:11434"


# ---------------------------------------------------------------------------
# REQ-3560-010 -- idempotence and determinism
# ---------------------------------------------------------------------------

class TestIdempotence:
    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("OPENAI_API_KEY", "synthetic-raw-key-000"),
            ("banner_snippet", SYNTHETIC_SK),
            ("banner_snippet", f"HTTP/1.1 200 OK {SYNTHETIC_BEARER} tail"),
            ("session_blob", HIGH_ENTROPY_VALUE),
            ("contact", f"escalate to {SYNTHETIC_EMAIL}"),
            ("runtime", "ollama"),
        ],
    )
    def test_double_application_stable(self, key, value):
        once = redact_value(key, value)
        twice = redact_value(key, once)
        assert twice == once
        assert "[REDACTED:[REDACTED" not in twice

    def test_redact_mapping_idempotent(self):
        data = {
            "OPENAI_API_KEY": "synthetic-raw-key-000",
            "banner_snippet": f"200 OK {SYNTHETIC_SK}",
            "contact": SYNTHETIC_EMAIL,
        }
        once = redact_mapping(data)
        assert redact_mapping(once) == once

    def test_redact_agent_idempotent_identity(self):
        agent = _agent(metadata={"OPENAI_API_KEY": "synthetic-raw-key-000"})
        once = redact_agent(agent)
        # Second pass finds nothing to change -> identity fast-path.
        assert redact_agent(once) is once


# ---------------------------------------------------------------------------
# REQ-3560-007 -- capture hook in ScannerEngine.run_scan
# ---------------------------------------------------------------------------

class _SecretProvider(ScannerProvider):
    """Fake provider that emits an agent carrying raw synthetic secrets."""

    @property
    def provider_name(self) -> str:
        return "fake_secret"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        return [
            _agent(
                agent_id="fake-1",
                metadata={
                    "OPENAI_API_KEY": "synthetic-raw-key-000",
                    "banner_snippet": f"HTTP/1.1 200 OK {SYNTHETIC_SK}",
                },
            )
        ]


class TestCaptureHook:
    def test_run_scan_redacts_every_provider_agent(self):
        engine = ScannerEngine(providers=[_SecretProvider()])
        result = engine.run_scan("env-test")
        (agent,) = result.discovered_agents
        assert agent.metadata["OPENAI_API_KEY"] == MARKER_KEY_NAME
        assert SYNTHETIC_SK not in agent.metadata["banner_snippet"]
        assert MARKER_SECRET_FORMAT in agent.metadata["banner_snippet"]
        serialised = json.dumps(agent.to_dict())
        assert "synthetic-raw-key-000" not in serialised
        assert SYNTHETIC_SK not in serialised
        # Discovery evidence survives.
        assert agent.endpoint == "tcp://10.0.0.5:11434"


# ---------------------------------------------------------------------------
# REQ-3560-008 -- persistence gate (engine bypassed)
# ---------------------------------------------------------------------------

class TestPersistenceGate:
    def test_write_inventory_redacts_direct_writes(self, tmp_path):
        agent = _agent(metadata={"OPENAI_API_KEY": "synthetic-raw-key-000"})
        path = write_inventory("t1", [agent], root=tmp_path)
        text = path.read_text(encoding="utf-8")
        assert "synthetic-raw-key-000" not in text
        assert MARKER_KEY_NAME in text
        record = json.loads(text.splitlines()[0])
        assert record["source"] == "host_process"
        assert record["agent_id"] == "agent-1"

    def test_write_diff_redacts_direct_writes(self, tmp_path):
        scan_id = "3f9d2c81-4b7e-4f0a-9c1d-8e5a6b7c9d0e"
        diff = ReconciliationDiff(
            tenant_id="t1",
            scan_id=scan_id,
            timestamp="2026-07-02T10:15:30+00:00",
            unregistered=(
                _agent(metadata={"auth_token": "synthetic-raw-token-000"}),
            ),
            drifted=(),
            clean=(),
        )
        diff_path = write_diff("t1", diff, root=tmp_path)
        for artifact in (diff_path, diff_path.parent / "latest.json"):
            text = artifact.read_text(encoding="utf-8")
            assert "synthetic-raw-token-000" not in text
            assert MARKER_KEY_NAME in text
            # Identity fields are never redacted.
            assert scan_id in text
            assert '"tenant_id": "t1"' in text
