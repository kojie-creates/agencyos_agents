"""
WQ-304 — Regulatory Interpretation Layer.

Tests covering:
1. FrameworkMappingValidationState values (DRAFT, REVIEWED, APPROVED)
2. Legal transitions: DRAFT->REVIEWED->APPROVED
3. Illegal transitions raise FrameworkMappingTransitionError
4. FrameworkMappingValidationRecord construction and to_dict()
5. FrameworkMappingValidationRecord is frozen
6. new_validation_id() and now_iso() helpers
7. FrameworkMappingValidationStore: add() and list_all()
8. Store: list_by_framework, list_by_policy, list_by_rule, list_by_state
9. Store: get_version_chain via previous_validation_id
10. Store: get() returns correct record
11. to_dict() is JSON-serialisable
12. /api/framework/validation endpoint present in server.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.governance.framework_mapping_validation_schema import (
    FrameworkMappingTransitionError,
    FrameworkMappingValidationRecord,
    FrameworkMappingValidationState,
    new_validation_id,
    now_iso,
    validate_mapping_transition,
)
from src.protocols.runtime.governance.framework_mapping_validation_store import (
    FrameworkMappingValidationStore,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = now_iso()


def make_record(
    validation_id=None,
    framework="EU-AI-ACT",
    policy_id="POL-001",
    rule_id="GOV-R001",
    control_id="EU-AIA-ART-9",
    state=FrameworkMappingValidationState.DRAFT,
    version="1.0.0",
    previous_validation_id=None,
    interpreted_by="compliance-analyst",
    notes="Test mapping.",
) -> FrameworkMappingValidationRecord:
    return FrameworkMappingValidationRecord(
        validation_id=validation_id or new_validation_id(),
        framework=framework,
        policy_id=policy_id,
        rule_id=rule_id,
        control_id=control_id,
        state=state,
        version=version,
        previous_validation_id=previous_validation_id,
        interpreted_by=interpreted_by,
        interpreted_at=NOW,
        notes=notes,
    )


def make_store() -> FrameworkMappingValidationStore:
    """Return a store backed by a temp file."""
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    tmp.close()
    return FrameworkMappingValidationStore(store_path=tmp.name)


# ---------------------------------------------------------------------------
# Enum and transition tests
# ---------------------------------------------------------------------------


class TestFrameworkMappingValidationState:
    def test_values(self):
        values = {e.value for e in FrameworkMappingValidationState}
        assert values == {"DRAFT", "REVIEWED", "APPROVED"}

    def test_legal_transitions(self):
        validate_mapping_transition(
            FrameworkMappingValidationState.DRAFT,
            FrameworkMappingValidationState.REVIEWED,
        )
        validate_mapping_transition(
            FrameworkMappingValidationState.REVIEWED,
            FrameworkMappingValidationState.APPROVED,
        )
        # No exception raised — transitions are legal

    def test_illegal_draft_to_approved(self):
        with pytest.raises(FrameworkMappingTransitionError):
            validate_mapping_transition(
                FrameworkMappingValidationState.DRAFT,
                FrameworkMappingValidationState.APPROVED,
            )

    def test_illegal_backward_transition(self):
        with pytest.raises(FrameworkMappingTransitionError):
            validate_mapping_transition(
                FrameworkMappingValidationState.REVIEWED,
                FrameworkMappingValidationState.DRAFT,
            )

    def test_terminal_approved_raises(self):
        with pytest.raises(FrameworkMappingTransitionError):
            validate_mapping_transition(
                FrameworkMappingValidationState.APPROVED,
                FrameworkMappingValidationState.REVIEWED,
            )


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestFrameworkMappingValidationRecord:
    def test_construction(self):
        r = make_record()
        assert r.framework == "EU-AI-ACT"
        assert r.policy_id == "POL-001"
        assert r.rule_id == "GOV-R001"
        assert r.state == FrameworkMappingValidationState.DRAFT
        assert r.interpreted_by == "compliance-analyst"

    def test_to_dict(self):
        r = make_record()
        d = r.to_dict()
        assert d["state"] == "DRAFT"
        assert d["interpreted_by"] == "compliance-analyst"
        assert d["reviewed_by"] is None
        assert d["approved_by"] is None
        assert d["previous_validation_id"] is None
        json.dumps(d)

    def test_frozen(self):
        r = make_record()
        with pytest.raises((AttributeError, TypeError)):
            r.state = FrameworkMappingValidationState.APPROVED  # type: ignore[misc]

    def test_reviewed_by_and_approved_by(self):
        r = FrameworkMappingValidationRecord(
            validation_id=new_validation_id(),
            framework="EU-AI-ACT",
            policy_id="POL-001",
            rule_id="GOV-R001",
            control_id="EU-AIA-ART-9",
            state=FrameworkMappingValidationState.APPROVED,
            version="2.0.0",
            previous_validation_id=None,
            interpreted_by="analyst",
            interpreted_at=NOW,
            notes=None,
            reviewed_by="reviewer-001",
            approved_by="approver-001",
        )
        d = r.to_dict()
        assert d["reviewed_by"] == "reviewer-001"
        assert d["approved_by"] == "approver-001"
        json.dumps(d)

    def test_version_chain(self):
        first_id = new_validation_id()
        second_id = new_validation_id()
        r1 = make_record(validation_id=first_id)
        r2 = make_record(
            validation_id=second_id,
            previous_validation_id=first_id,
            version="1.1.0",
            state=FrameworkMappingValidationState.REVIEWED,
        )
        assert r2.previous_validation_id == first_id


# ---------------------------------------------------------------------------
# Helper function tests
# ---------------------------------------------------------------------------


class TestHelpers:
    def test_new_validation_id_unique(self):
        id1 = new_validation_id()
        id2 = new_validation_id()
        assert id1 != id2
        assert len(id1) == 36  # UUID4 format

    def test_now_iso_format(self):
        ts = now_iso()
        assert "T" in ts  # ISO8601 UTC
        assert ts.endswith("+00:00") or ts.endswith("Z") or "+" in ts or ts.endswith("00:00")


# ---------------------------------------------------------------------------
# Store tests
# ---------------------------------------------------------------------------


class TestFrameworkMappingValidationStore:
    def test_add_and_list_all(self):
        store = make_store()
        r = make_record()
        store.add(r)
        all_records = store.list_all()
        assert len(all_records) == 1
        assert all_records[0].validation_id == r.validation_id

    def test_get_by_id(self):
        store = make_store()
        r = make_record()
        store.add(r)
        found = store.get(r.validation_id)
        assert found is not None
        assert found.validation_id == r.validation_id

    def test_get_unknown_returns_none(self):
        store = make_store()
        assert store.get("nonexistent-id") is None

    def test_list_by_framework(self):
        store = make_store()
        store.add(make_record(framework="EU-AI-ACT"))
        store.add(make_record(framework="NIST-AI-RMF"))
        eu = store.list_by_framework("EU-AI-ACT")
        assert len(eu) == 1
        assert eu[0].framework == "EU-AI-ACT"

    def test_list_by_policy(self):
        store = make_store()
        store.add(make_record(policy_id="POL-001"))
        store.add(make_record(policy_id="POL-002"))
        pol1 = store.list_by_policy("POL-001")
        assert len(pol1) == 1

    def test_list_by_rule(self):
        store = make_store()
        store.add(make_record(rule_id="GOV-R001"))
        store.add(make_record(rule_id="GOV-R002"))
        r1 = store.list_by_rule("GOV-R001")
        assert len(r1) == 1

    def test_list_by_state(self):
        store = make_store()
        store.add(make_record(state=FrameworkMappingValidationState.DRAFT))
        store.add(make_record(state=FrameworkMappingValidationState.APPROVED))
        drafts = store.list_by_state(FrameworkMappingValidationState.DRAFT)
        assert len(drafts) == 1

    def test_get_version_chain(self):
        store = make_store()
        id1 = new_validation_id()
        id2 = new_validation_id()
        r1 = make_record(validation_id=id1)
        r2 = make_record(validation_id=id2, previous_validation_id=id1)
        store.add(r1)
        store.add(r2)
        chain = store.get_version_chain(id2)
        chain_ids = [c.validation_id for c in chain]
        assert id1 in chain_ids
        assert id2 in chain_ids

    def test_multiple_records_same_framework(self):
        store = make_store()
        for i in range(5):
            store.add(make_record(framework="EU-AI-ACT", rule_id=f"GOV-R{i:03d}"))
        assert len(store.list_by_framework("EU-AI-ACT")) == 5

    def test_all_records_json_serialisable(self):
        store = make_store()
        store.add(make_record())
        json.dumps([r.to_dict() for r in store.list_all()])


# ---------------------------------------------------------------------------
# API endpoint test
# ---------------------------------------------------------------------------


class TestFrameworkValidationAPIEndpoint:
    def test_endpoint_registered_in_server(self):
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        assert os.path.exists(server_path)
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/framework/validation" in content, (
            "/api/framework/validation endpoint must be registered in server.py"
        )

    def test_schema_importable(self):
        from src.protocols.runtime.governance.framework_mapping_validation_schema import (
            FrameworkMappingValidationState,
            FrameworkMappingValidationRecord,
        )
        assert FrameworkMappingValidationState.DRAFT.value == "DRAFT"
        assert FrameworkMappingValidationState.REVIEWED.value == "REVIEWED"
        assert FrameworkMappingValidationState.APPROVED.value == "APPROVED"
