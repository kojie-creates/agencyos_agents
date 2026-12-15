"""
WQ-302 — Policy Binding & Enforcement Interface
Tests for: policy_schema, policy_version_store, policy_binding_store,
and policy_references extension in decision_packet ResolutionResult.
"""

import pytest
import tempfile
import os
import json
from datetime import datetime, timezone

from src.protocols.runtime.governance.policy_schema import (
    PolicyObject,
    PolicyVersionEntry,
    PolicyBinding,
    PolicyReference,
    PolicyLifecycleState,
    PolicyLifecycleTransitionError,
    validate_policy_transition,
)


# ---------------------------------------------------------------------------
# PolicyLifecycleState — transition validation
# ---------------------------------------------------------------------------

class TestPolicyLifecycleTransitions:
    def test_legal_draft_to_approved(self):
        validate_policy_transition(PolicyLifecycleState.DRAFT, PolicyLifecycleState.APPROVED)

    def test_legal_approved_to_active(self):
        validate_policy_transition(PolicyLifecycleState.APPROVED, PolicyLifecycleState.ACTIVE)

    def test_legal_active_to_deprecated(self):
        validate_policy_transition(PolicyLifecycleState.ACTIVE, PolicyLifecycleState.DEPRECATED)

    def test_illegal_draft_to_active(self):
        with pytest.raises(PolicyLifecycleTransitionError):
            validate_policy_transition(PolicyLifecycleState.DRAFT, PolicyLifecycleState.ACTIVE)

    def test_illegal_active_to_approved(self):
        with pytest.raises(PolicyLifecycleTransitionError):
            validate_policy_transition(PolicyLifecycleState.ACTIVE, PolicyLifecycleState.APPROVED)

    def test_illegal_deprecated_any(self):
        with pytest.raises(PolicyLifecycleTransitionError):
            validate_policy_transition(PolicyLifecycleState.DEPRECATED, PolicyLifecycleState.ACTIVE)


# ---------------------------------------------------------------------------
# PolicyObject
# ---------------------------------------------------------------------------

class TestPolicyObject:
    def test_to_dict(self):
        obj = PolicyObject(
            policy_id="POL-001",
            name="Data Privacy Policy",
            version="1.0.0",
            jurisdiction="EU",
            created_at="2026-04-01T00:00:00Z",
            updated_at="2026-04-12T00:00:00Z",
            owner="compliance_officer_001",
        )
        d = obj.to_dict()
        assert d["policy_id"] == "POL-001"
        assert d["name"] == "Data Privacy Policy"
        assert d["version"] == "1.0.0"
        assert d["jurisdiction"] == "EU"
        assert d["owner"] == "compliance_officer_001"
        # Verify it's JSON-safe
        json.dumps(d)

    def test_frozen_immutability(self):
        obj = PolicyObject(
            policy_id="POL-001",
            name="Test",
            version="1.0.0",
            jurisdiction="GLOBAL",
            created_at="2026-04-01T00:00:00Z",
            updated_at="2026-04-12T00:00:00Z",
        )
        with pytest.raises(Exception):  # frozen
            obj.policy_id = "POL-002"


# ---------------------------------------------------------------------------
# PolicyVersionEntry
# ---------------------------------------------------------------------------

class TestPolicyVersionEntry:
    def test_to_dict(self):
        entry = PolicyVersionEntry(
            policy_id="POL-001",
            version="1.0.0",
            lifecycle_state=PolicyLifecycleState.ACTIVE,
            timestamp="2026-04-12T00:00:00Z",
            author="alice",
            approver="bob",
        )
        d = entry.to_dict()
        assert d["policy_id"] == "POL-001"
        assert d["version"] == "1.0.0"
        assert d["lifecycle_state"] == "ACTIVE"
        assert d["author"] == "alice"
        assert d["approver"] == "bob"
        json.dumps(d)


# ---------------------------------------------------------------------------
# PolicyBinding
# ---------------------------------------------------------------------------

class TestPolicyBinding:
    def test_to_dict(self):
        binding = PolicyBinding(
            binding_id="bid-12345",
            rule_id="GOV-R001",
            rule_version="1.0.0",
            policy_id="POL-001",
            policy_version="1.0.0",
            bound_at="2026-04-12T10:00:00Z",
            bound_by="alice",
            org_id="org-test",
        )
        d = binding.to_dict()
        assert d["binding_id"] == "bid-12345"
        assert d["org_id"] == "org-test"
        assert d["rule_id"] == "GOV-R001"
        assert d["rule_version"] == "1.0.0"
        assert d["policy_id"] == "POL-001"
        assert d["policy_version"] == "1.0.0"
        json.dumps(d)


# ---------------------------------------------------------------------------
# PolicyReference
# ---------------------------------------------------------------------------

class TestPolicyReference:
    def test_to_dict(self):
        ref = PolicyReference(
            policy_id="POL-001",
            policy_version="1.0.0",
            binding_id="bid-12345",
            rule_id="GOV-R001",
            rule_version="1.0.0",
        )
        d = ref.to_dict()
        assert d["policy_id"] == "POL-001"
        assert d["policy_version"] == "1.0.0"
        assert d["binding_id"] == "bid-12345"
        assert d["rule_id"] == "GOV-R001"
        json.dumps(d)


# ---------------------------------------------------------------------------
# PolicyVersionStore
# ---------------------------------------------------------------------------

class TestPolicyVersionStore:
    def _tmp_path(self):
        return os.path.join(self._tmpdir, "policy_versions.json")

    def setup_method(self):
        self._tmpdir = tempfile.mkdtemp()

    def teardown_method(self):
        import shutil
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def test_add_and_get_current_version(self):
        from src.protocols.runtime.governance.policy_version_store import PolicyVersionStore, _now_iso
        store = PolicyVersionStore(history_path=self._tmp_path())

        now = _now_iso()
        entry = PolicyVersionEntry(
            policy_id="POL-001",
            version="1.0.0",
            lifecycle_state=PolicyLifecycleState.ACTIVE,
            timestamp=now,
            author="alice",
        )
        store.add_entry(entry)

        current = store.get_current_version("POL-001")
        assert current is not None
        assert current.policy_id == "POL-001"
        assert current.lifecycle_state == PolicyLifecycleState.ACTIVE

    def test_get_history(self):
        from src.protocols.runtime.governance.policy_version_store import PolicyVersionStore, _now_iso
        store = PolicyVersionStore(history_path=self._tmp_path())

        now = _now_iso()
        v1 = PolicyVersionEntry("POL-001", "1.0.0", PolicyLifecycleState.ACTIVE, now, author="alice")
        store.add_entry(v1)

        history = store.get_history("POL-001")
        assert len(history) == 1
        assert history[0].version == "1.0.0"

    def test_lifecycle_transition_blocked(self):
        from src.protocols.runtime.governance.policy_version_store import PolicyVersionStore, _now_iso
        store = PolicyVersionStore(history_path=self._tmp_path())

        now = _now_iso()
        # Add ACTIVE
        active = PolicyVersionEntry("POL-001", "1.0.0", PolicyLifecycleState.ACTIVE, now, author="alice")
        store.add_entry(active)

        # Try to add another ACTIVE for same version — should raise
        from src.protocols.runtime.governance.policy_schema import PolicyLifecycleTransitionError
        with pytest.raises(PolicyLifecycleTransitionError):
            duplicate = PolicyVersionEntry("POL-001", "1.0.0", PolicyLifecycleState.ACTIVE, now, author="bob")
            store.add_entry(duplicate)


# ---------------------------------------------------------------------------
# PolicyBindingStore
# ---------------------------------------------------------------------------

class TestPolicyBindingStore:
    def _tmp_path(self):
        return os.path.join(self._tmpdir, "bindings.json")

    def setup_method(self):
        self._tmpdir = tempfile.mkdtemp()

    def teardown_method(self):
        import shutil
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def test_add_binding(self):
        from src.protocols.runtime.governance.policy_binding_store import PolicyBindingStore
        store = PolicyBindingStore(bindings_path=self._tmp_path())

        binding = PolicyBinding(
            binding_id="bid-001",
            rule_id="GOV-R001",
            rule_version="1.0.0",
            policy_id="POL-001",
            policy_version="1.0.0",
            bound_at="2026-04-12T10:00:00Z",
            bound_by="alice",
            org_id="org-test",
        )
        store.add_binding(binding)

        bindings = store.list_all_bindings()
        assert len(bindings) == 1
        assert bindings[0].binding_id == "bid-001"

    def test_get_bindings_for_rule(self):
        from src.protocols.runtime.governance.policy_binding_store import PolicyBindingStore
        store = PolicyBindingStore(bindings_path=self._tmp_path())

        store.add_binding(PolicyBinding(
            binding_id="bid-001", rule_id="GOV-R001", rule_version="1.0.0",
            policy_id="POL-001", policy_version="1.0.0",
            bound_at="2026-04-12T10:00:00Z", bound_by="alice",
            org_id="org-test",
        ))
        store.add_binding(PolicyBinding(
            binding_id="bid-002", rule_id="GOV-R001", rule_version="1.1.0",
            policy_id="POL-002", policy_version="1.0.0",
            bound_at="2026-04-12T11:00:00Z", bound_by="bob",
            org_id="org-test",
        ))

        rule_bindings = store.get_bindings_for_rule("GOV-R001")
        assert len(rule_bindings) == 2

    def test_get_policy_map(self):
        from src.protocols.runtime.governance.policy_binding_store import PolicyBindingStore
        store = PolicyBindingStore(bindings_path=self._tmp_path())

        store.add_binding(PolicyBinding(
            binding_id="bid-001", rule_id="GOV-R001", rule_version="1.0.0",
            policy_id="POL-001", policy_version="1.0.0",
            bound_at="2026-04-12T10:00:00Z", bound_by="alice",
            org_id="org-test",
        ))
        store.add_binding(PolicyBinding(
            binding_id="bid-002", rule_id="GOV-R002", rule_version="1.0.0",
            policy_id="POL-001", policy_version="1.0.0",
            bound_at="2026-04-12T11:00:00Z", bound_by="bob",
            org_id="org-test",
        ))

        pm = store.get_policy_map(org_id="org-test")
        assert "POL-001" in pm
        assert len(pm["POL-001"]) == 2  # two rules bound to POL-001

    def test_get_rule_map(self):
        from src.protocols.runtime.governance.policy_binding_store import PolicyBindingStore
        store = PolicyBindingStore(bindings_path=self._tmp_path())

        store.add_binding(PolicyBinding(
            binding_id="bid-001", rule_id="GOV-R001", rule_version="1.0.0",
            policy_id="POL-001", policy_version="1.0.0",
            bound_at="2026-04-12T10:00:00Z", bound_by="alice",
            org_id="org-test",
        ))

        rm = store.get_rule_map(org_id="org-test")
        assert "GOV-R001" in rm
        assert len(rm["GOV-R001"]) == 1

    def test_org_filter_isolates_bindings(self):
        # WQ-UNI-2993 AT-1: org filter on read.
        from src.protocols.runtime.governance.policy_binding_store import (
            PolicyBindingStore,
            ALL_ORGS_SENTINEL,
        )

        store = PolicyBindingStore(bindings_path=self._tmp_path())
        store.add_binding(PolicyBinding(
            binding_id="bid-a", rule_id="GOV-R001", rule_version="1.0.0",
            policy_id="POL-001", policy_version="1.0.0",
            bound_at="2026-04-12T10:00:00Z", bound_by="alice",
            org_id="org-a",
        ))
        store.add_binding(PolicyBinding(
            binding_id="bid-b", rule_id="GOV-R002", rule_version="1.0.0",
            policy_id="POL-002", policy_version="1.0.0",
            bound_at="2026-04-12T11:00:00Z", bound_by="bob",
            org_id="org-b",
        ))

        pm_a = store.get_policy_map(org_id="org-a")
        assert "POL-001" in pm_a
        assert "POL-002" not in pm_a

        rm_b = store.get_rule_map(org_id="org-b")
        assert "GOV-R002" in rm_b
        assert "GOV-R001" not in rm_b

        # Super-admin sentinel returns both.
        assert len(store.list_all_bindings(org_id=ALL_ORGS_SENTINEL)) == 2
        # Non-matching org returns empty.
        assert store.list_all_bindings(org_id="org-unknown") == []


# ---------------------------------------------------------------------------
# ResolutionResult — policy_references extension
# ---------------------------------------------------------------------------

class TestResolutionResultPolicyReferences:
    def test_policy_references_field_present(self):
        from src.protocols.runtime.admissibility.decision_packet import ResolutionResult, AdmissibilityDecision

        result = ResolutionResult(
            decision=AdmissibilityDecision.admitted,
            criterion_outcomes=[],
            failing_criteria=[],
            indeterminate_criteria=[],
            resolution_rule="all_criteria_pass",
            packet_id="p-001",
            packet_hash="abc123",
            criteria_versions={},
            policy_references=[],
        )
        assert hasattr(result, "policy_references")
        assert result.policy_references == []

    def test_policy_references_settable(self):
        from src.protocols.runtime.admissibility.decision_packet import ResolutionResult, AdmissibilityDecision
        from src.protocols.runtime.governance.policy_schema import PolicyReference

        ref = PolicyReference(
            policy_id="POL-001",
            policy_version="1.0.0",
            binding_id="bid-001",
            rule_id="GOV-R001",
            rule_version="1.0.0",
        )

        result = ResolutionResult(
            decision=AdmissibilityDecision.admitted,
            criterion_outcomes=[],
            failing_criteria=[],
            indeterminate_criteria=[],
            resolution_rule="all_criteria_pass",
            packet_id="p-001",
            packet_hash="abc123",
            criteria_versions={},
            policy_references=[ref.to_dict()],
        )
        assert len(result.policy_references) == 1
        assert result.policy_references[0]["policy_id"] == "POL-001"

    def test_evaluate_packet_default_empty(self):
        from src.protocols.runtime.admissibility.decision_packet import (
            evaluate_packet,
            AdmissibilityDecisionPacket,
            FreshnessToken,
            compute_packet_hash,
        )

        packet = AdmissibilityDecisionPacket(
            candidate_snapshot={},
            authority_snapshot={},
            context_snapshot_ref={},
            freshness_token=FreshnessToken(
                evaluated_at="2026-04-12T00:00:00Z",
                time_source="system_utc",
                ttl_seconds=60,
            ),
            evidence_bundle={},
            packet_id="p-test-001",
            packet_schema_version="1.0",
        )

        result = evaluate_packet(packet)
        assert hasattr(result, "policy_references")
        assert result.policy_references == []