"""
Tests for WQ-265: Policy-to-Decision Binding Layer.

Covers:
  - PolicyBindingRegistry.resolve() happy path, unknown rule, wildcard version
  - PolicyBindingRegistry.resolve() returns None on version mismatch (no wildcard fallback)
  - TraceEnricher.enrich_output_state() injection, unmapped rule, no-mutation
  - TraceEnricher.enrich_event_dict() from rule_version_id, already-enriched skip,
    malformed id handling
  - reload() clears cache
  - to_dict() JSON-serialisability
  - Fire-and-forget: broken registry never raises from enricher
  - _compute_control_coverage() grouping, unmapped_count, missing file, multiple controls
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pytest

# Ensure repo root is on sys.path so runtime.* imports resolve.
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.policy_binding.registry import PolicyBindingRegistry
from src.protocols.runtime.policy_binding.schema import ControlReference, PolicyControlMapping
from src.protocols.runtime.policy_binding.trace_enricher import TraceEnricher
from src.protocols.runtime.audit.compliance_report import _compute_control_coverage

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_MAPPINGS = {
    "mappings": [
        {
            "rule_id": "GOV-R004",
            "framework": "EU-AI-ACT",
            "control_id": "EU-AIA-ART-9",
            "version": "1.0.0",
        },
        {
            "rule_id": "GOV-R004",
            "framework": "NIST-AI-RMF",
            "control_id": "NIST-AI-RMF-3.1",
            "version": "1.0.0",
        },
        {
            "rule_id": "GOV-R001",
            "framework": "EU-AI-ACT",
            "control_id": "EU-AIA-ART-7",
            # No version field — wildcard
        },
    ]
}


def _write_mappings(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "rule_framework_mappings.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Registry tests
# ---------------------------------------------------------------------------

class TestPolicyBindingRegistry:

    def test_resolve_known_rule_returns_mapping(self, tmp_path):
        """resolve() returns correct PolicyControlMapping for known rule."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        mapping = registry.resolve("GOV-R004", "1.0.0")
        assert mapping is not None
        assert mapping.rule_id == "GOV-R004"
        assert mapping.policy_version == "1.0.0"
        control_ids = {cr.control_id for cr in mapping.control_references}
        assert "EU-AIA-ART-9" in control_ids
        assert "NIST-AI-RMF-3.1" in control_ids

    def test_resolve_unknown_rule_returns_none(self, tmp_path):
        """resolve() returns None for unknown rule."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        result = registry.resolve("GOV-UNKNOWN", "1.0.0")
        assert result is None

    def test_resolve_never_raises_for_unknown(self, tmp_path):
        """resolve() never raises even for completely unknown inputs."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        # Should not raise
        result = registry.resolve("", "")
        assert result is None

    def test_resolve_uses_wildcard_version(self, tmp_path):
        """resolve() uses wildcard ('*') entries when no version field present."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        # GOV-R001 entries have no "version" field — should match any version
        mapping = registry.resolve("GOV-R001", "2.5.0")
        assert mapping is not None
        assert mapping.rule_id == "GOV-R001"
        assert any(cr.control_id == "EU-AIA-ART-7" for cr in mapping.control_references)

    def test_resolve_caches_result(self, tmp_path):
        """resolve() caches results; same object returned on second call."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        m1 = registry.resolve("GOV-R004", "1.0.0")
        m2 = registry.resolve("GOV-R004", "1.0.0")
        assert m1 is m2  # Same cached object

    def test_reload_clears_cache_and_rereads(self, tmp_path):
        """reload() clears cache and re-reads from file."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        m_before = registry.resolve("GOV-R004", "1.0.0")
        assert m_before is not None

        # Update the file with new data
        new_data = {
            "mappings": [
                {
                    "rule_id": "GOV-R004",
                    "framework": "NEW-FRAMEWORK",
                    "control_id": "NEW-CTRL-1",
                    "version": "1.0.0",
                }
            ]
        }
        p.write_text(json.dumps(new_data), encoding="utf-8")
        registry.reload()

        m_after = registry.resolve("GOV-R004", "1.0.0")
        assert m_after is not None
        assert any(cr.framework == "NEW-FRAMEWORK" for cr in m_after.control_references)

    def test_policy_id_defaults_to_rule_id(self, tmp_path):
        """When no explicit policy_id in mapping, policy_id falls back to rule_id."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        mapping = registry.resolve("GOV-R004", "1.0.0")
        assert mapping is not None
        assert mapping.policy_id == "GOV-R004"

    def test_explicit_policy_id_used_when_present(self, tmp_path):
        """When policy_id is present in mapping entries, it overrides rule_id."""
        data = {
            "mappings": [
                {
                    "rule_id": "GOV-R010",
                    "policy_id": "EXPLICIT-POLICY",
                    "framework": "EU-AI-ACT",
                    "control_id": "EU-AIA-ART-1",
                    "version": "1.0.0",
                }
            ]
        }
        p = _write_mappings(tmp_path, data)
        registry = PolicyBindingRegistry(mappings_path=p)
        mapping = registry.resolve("GOV-R010", "1.0.0")
        assert mapping is not None
        assert mapping.policy_id == "EXPLICIT-POLICY"


# ---------------------------------------------------------------------------
# to_dict / JSON serialisability tests
# ---------------------------------------------------------------------------

class TestPolicyControlMappingToDict:

    def test_to_dict_is_json_serialisable(self, tmp_path):
        """to_dict() on PolicyControlMapping is JSON-serialisable."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        mapping = registry.resolve("GOV-R004", "1.0.0")
        assert mapping is not None
        d = mapping.to_dict()
        # Should not raise
        serialised = json.dumps(d)
        parsed = json.loads(serialised)
        assert parsed["rule_id"] == "GOV-R004"
        assert isinstance(parsed["control_references"], list)
        for cr in parsed["control_references"]:
            assert "framework" in cr
            assert "control_id" in cr

    def test_to_dict_contains_required_keys(self, tmp_path):
        """to_dict() returns all required keys."""
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        mapping = registry.resolve("GOV-R004", "1.0.0")
        d = mapping.to_dict()
        for key in ("rule_id", "policy_id", "policy_version", "control_references", "mapped_at"):
            assert key in d, f"Missing key: {key}"


# ---------------------------------------------------------------------------
# TraceEnricher tests
# ---------------------------------------------------------------------------

class TestTraceEnricher:

    def _make_enricher(self, tmp_path) -> TraceEnricher:
        p = _write_mappings(tmp_path, SAMPLE_MAPPINGS)
        registry = PolicyBindingRegistry(mappings_path=p)
        return TraceEnricher(registry=registry)

    def test_enrich_output_state_injects_policy_binding(self, tmp_path):
        """enrich_output_state() injects policy_binding key."""
        enricher = self._make_enricher(tmp_path)
        base = {"decision": "allow", "score": 0.9}
        result = enricher.enrich_output_state("GOV-R004", "1.0.0", base)
        assert "policy_binding" in result
        assert result["policy_binding"] is not None
        assert result["policy_binding"]["rule_id"] == "GOV-R004"

    def test_enrich_output_state_injects_none_for_unmapped(self, tmp_path):
        """enrich_output_state() injects None for unmapped rule."""
        enricher = self._make_enricher(tmp_path)
        base = {"decision": "allow"}
        result = enricher.enrich_output_state("GOV-UNKNOWN", "1.0.0", base)
        assert "policy_binding" in result
        assert result["policy_binding"] is None

    def test_enrich_output_state_does_not_mutate_input(self, tmp_path):
        """enrich_output_state() does not mutate the base_output_state dict."""
        enricher = self._make_enricher(tmp_path)
        base = {"decision": "allow"}
        original_keys = set(base.keys())
        enricher.enrich_output_state("GOV-R004", "1.0.0", base)
        assert set(base.keys()) == original_keys

    def test_enrich_output_state_preserves_existing_fields(self, tmp_path):
        """enrich_output_state() preserves all existing fields."""
        enricher = self._make_enricher(tmp_path)
        base = {"decision": "block", "reason": "test", "score": 0.1}
        result = enricher.enrich_output_state("GOV-R004", "1.0.0", base)
        assert result["decision"] == "block"
        assert result["reason"] == "test"
        assert result["score"] == 0.1

    def test_enrich_event_dict_enriches_from_rule_version_id(self, tmp_path):
        """enrich_event_dict() enriches from rule_version_id field."""
        enricher = self._make_enricher(tmp_path)
        event = {
            "rule_version_id": "GOV-R004@1.0.0",
            "output_state": {"decision": "allow"},
        }
        result = enricher.enrich_event_dict(event)
        assert "policy_binding" in result["output_state"]
        assert result["output_state"]["policy_binding"] is not None

    def test_enrich_event_dict_skips_if_already_enriched(self, tmp_path):
        """enrich_event_dict() skips if policy_binding already present."""
        enricher = self._make_enricher(tmp_path)
        existing_binding = {"rule_id": "GOV-R004", "policy_id": "GOV-R004"}
        event = {
            "rule_version_id": "GOV-R004@1.0.0",
            "output_state": {"decision": "allow", "policy_binding": existing_binding},
        }
        result = enricher.enrich_event_dict(event)
        # Must not overwrite
        assert result["output_state"]["policy_binding"] is existing_binding

    def test_enrich_event_dict_handles_malformed_rule_version_id(self, tmp_path):
        """enrich_event_dict() handles malformed rule_version_id without raising."""
        enricher = self._make_enricher(tmp_path)
        event = {
            "rule_version_id": "MALFORMED-NO-AT-SIGN",
            "output_state": {},
        }
        result = enricher.enrich_event_dict(event)
        # Returned unchanged
        assert result == event

    def test_enrich_event_dict_handles_missing_rule_version_id(self, tmp_path):
        """enrich_event_dict() returns unchanged when rule_version_id absent."""
        enricher = self._make_enricher(tmp_path)
        event = {"output_state": {"decision": "allow"}}
        result = enricher.enrich_event_dict(event)
        assert "policy_binding" not in result.get("output_state", {})

    def test_enrich_event_dict_does_not_mutate_input(self, tmp_path):
        """enrich_event_dict() never mutates the input dict."""
        enricher = self._make_enricher(tmp_path)
        output_state = {"decision": "allow"}
        event = {
            "rule_version_id": "GOV-R004@1.0.0",
            "output_state": output_state,
        }
        enricher.enrich_event_dict(event)
        # Original output_state must not have been mutated
        assert "policy_binding" not in output_state


# ---------------------------------------------------------------------------
# Fire-and-forget: broken registry never raises
# ---------------------------------------------------------------------------

class TestFireAndForget:

    def test_broken_registry_resolve_never_raises_from_enricher(self, tmp_path):
        """A broken registry that raises must not propagate out of TraceEnricher."""

        class BrokenRegistry:
            def resolve(self, rule_id, policy_version):
                raise RuntimeError("registry exploded")

        enricher = TraceEnricher(registry=BrokenRegistry())  # type: ignore[arg-type]
        base = {"decision": "allow"}
        # Must not raise
        result = enricher.enrich_output_state("GOV-R004", "1.0.0", base)
        # Should still return a dict with policy_binding=None
        assert "policy_binding" in result
        assert result["policy_binding"] is None

    def test_broken_registry_in_enrich_event_dict_never_raises(self, tmp_path):
        """enrich_event_dict() swallows exceptions from broken registry."""

        class BrokenRegistry:
            def resolve(self, rule_id, policy_version):
                raise RuntimeError("registry exploded")

        enricher = TraceEnricher(registry=BrokenRegistry())  # type: ignore[arg-type]
        event = {
            "rule_version_id": "GOV-R004@1.0.0",
            "output_state": {"decision": "allow"},
        }
        # Must not raise
        result = enricher.enrich_event_dict(event)
        # Returns original event unchanged on error — same object, no mutation
        assert result is event


# ---------------------------------------------------------------------------
# GAP-1: version-mismatch returns None
# ---------------------------------------------------------------------------

class TestRegistryVersionMismatch:

    def test_resolve_mismatched_version_returns_none(self, tmp_path):
        """resolve() returns None when rule_id has only versioned entries and requested version differs."""
        data = {
            "mappings": [
                {
                    "rule_id": "GOV-R004",
                    "framework": "EU-AI-ACT",
                    "control_id": "EU-AIA-ART-9",
                    "version": "1.0.0",
                }
            ]
        }
        p = _write_mappings(tmp_path, data)
        registry = PolicyBindingRegistry(mappings_path=p)
        # Request a version that does not exist and there are no wildcard entries
        result = registry.resolve("GOV-R004", "9.9.9")
        assert result is None


# ---------------------------------------------------------------------------
# GAP-3: _compute_control_coverage tests
# ---------------------------------------------------------------------------

def _write_trace(tmp_path: Path, lines: list) -> Path:
    p = tmp_path / "causal_trace.jsonl"
    p.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")
    return p


class TestComputeControlCoverage:

    def test_populated_policy_binding_groups_by_control_id(self, tmp_path):
        """Records with policy_binding populate by_control_id correctly."""
        lines = [
            {
                "trace_id": "T1",
                "output_state": {
                    "policy_binding": {
                        "rule_id": "GOV-R004",
                        "policy_id": "GOV-R004",
                        "policy_version": "1.0.0",
                        "control_references": [
                            {"framework": "EU-AI-ACT", "control_id": "EU-AIA-ART-9"}
                        ],
                        "mapped_at": "2026-01-01T00:00:00+00:00",
                    }
                },
            }
        ]
        p = _write_trace(tmp_path, lines)
        result = _compute_control_coverage(str(p))
        assert "EU-AIA-ART-9" in result["by_control_id"]
        decisions = result["by_control_id"]["EU-AIA-ART-9"]
        assert len(decisions) == 1
        assert decisions[0]["trace_id"] == "T1"
        assert decisions[0]["rule_id"] == "GOV-R004"
        assert result["unmapped_count"] == 0

    def test_policy_binding_none_increments_unmapped_count(self, tmp_path):
        """Records with policy_binding=None increment unmapped_count."""
        lines = [
            {
                "trace_id": "T2",
                "output_state": {"policy_binding": None},
            }
        ]
        p = _write_trace(tmp_path, lines)
        result = _compute_control_coverage(str(p))
        assert result["unmapped_count"] == 1
        assert result["by_control_id"] == {}
        assert result["per_decision"] == []

    def test_record_without_policy_binding_key_skipped_no_crash(self, tmp_path):
        """Records without policy_binding key are skipped without crashing."""
        lines = [
            {"trace_id": "T3", "output_state": {"decision": "allow"}}
        ]
        p = _write_trace(tmp_path, lines)
        result = _compute_control_coverage(str(p))
        assert result["unmapped_count"] == 0
        assert result["per_decision"] == []
        assert result["by_control_id"] == {}

    def test_missing_causal_trace_file_returns_empty(self, tmp_path):
        """Missing causal trace file does not crash and returns empty coverage."""
        missing = str(tmp_path / "nonexistent_trace.jsonl")
        result = _compute_control_coverage(missing)
        assert result is not None
        assert result["per_decision"] == []
        assert result["by_control_id"] == {}
        assert result["unmapped_count"] == 0

    def test_multiple_control_references_each_counted_independently(self, tmp_path):
        """Records with multiple control_references count each control_id separately."""
        lines = [
            {
                "trace_id": "T4",
                "output_state": {
                    "policy_binding": {
                        "rule_id": "GOV-R004",
                        "policy_id": "GOV-R004",
                        "policy_version": "1.0.0",
                        "control_references": [
                            {"framework": "EU-AI-ACT", "control_id": "EU-AIA-ART-9"},
                            {"framework": "NIST-AI-RMF", "control_id": "NIST-AI-RMF-3.1"},
                        ],
                        "mapped_at": "2026-01-01T00:00:00+00:00",
                    }
                },
            }
        ]
        p = _write_trace(tmp_path, lines)
        result = _compute_control_coverage(str(p))
        assert "EU-AIA-ART-9" in result["by_control_id"]
        assert "NIST-AI-RMF-3.1" in result["by_control_id"]
        assert len(result["by_control_id"]["EU-AIA-ART-9"]) == 1
        assert len(result["by_control_id"]["NIST-AI-RMF-3.1"]) == 1
