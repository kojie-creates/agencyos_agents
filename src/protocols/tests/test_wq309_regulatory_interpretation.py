"""
WQ-309 — Regulatory Interpretation Validation & Dispute Tracking.

Tests covering:
1. InterpretationStatus and DisputeStatus enum values
2. RegulatoryInterpretation construction and to_dict()
3. RegulatorInteraction construction and to_dict()
4. InterpretationDispute construction and to_dict()
5. InterpretationArtifactRef construction and to_dict()
6. InterpretationStore: add, get, list_all, list_by_framework, list_by_policy, list_by_rule, list_by_status
7. InterpretationStore: get_version_chain
8. InterpretationStore: get() returns None for unknown id
9. DisputeStore: add, get, list_all, list_by_interpretation, list_by_status
10. DisputeStore: get() returns None for unknown id
11. All frozen dataclasses are immutable
12. All to_dict() outputs are JSON-serialisable
13. /api/interpretations and /api/interpretations/disputes endpoints present in server.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.regulatory_interpretation.schema import (
    DisputeStatus,
    InterpretationArtifactRef,
    InterpretationDispute,
    InterpretationStatus,
    RegulatorInteraction,
    RegulatoryInterpretation,
    new_id,
    now_iso,
)
from src.protocols.runtime.regulatory_interpretation.store import DisputeStore, InterpretationStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = now_iso()


def make_interpretation(
    interpretation_id=None,
    framework="EU-AI-ACT",
    policy_id="POL-001",
    rule_id="GOV-R001",
    control_id="EU-AIA-ART-9",
    status=InterpretationStatus.draft,
    version="1.0.0",
    previous_interpretation_id=None,
) -> RegulatoryInterpretation:
    return RegulatoryInterpretation(
        interpretation_id=interpretation_id or new_id(),
        framework=framework,
        policy_id=policy_id,
        rule_id=rule_id,
        control_id=control_id,
        status=status,
        version=version,
        previous_interpretation_id=previous_interpretation_id,
        interpretation_text="This control requires human oversight.",
        interpreted_by="compliance-analyst",
        interpreted_at=NOW,
    )


def make_dispute(
    dispute_id=None,
    interpretation_id="INTERP-001",
    status=DisputeStatus.open,
) -> InterpretationDispute:
    return InterpretationDispute(
        dispute_id=dispute_id or new_id(),
        interpretation_id=interpretation_id,
        status=status,
        raised_by="legal-reviewer",
        raised_at=NOW,
        dispute_reason="The interpretation is overly broad.",
    )


# ---------------------------------------------------------------------------
# Enum tests
# ---------------------------------------------------------------------------


class TestEnums:
    def test_interpretation_status_values(self):
        values = {e.value for e in InterpretationStatus}
        assert {"draft", "under_review", "approved", "superseded", "disputed"} == values

    def test_dispute_status_values(self):
        values = {e.value for e in DisputeStatus}
        assert {"open", "under_review", "resolved", "withdrawn"} == values


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestRegulatoryInterpretation:
    def test_construction(self):
        r = make_interpretation()
        assert r.framework == "EU-AI-ACT"
        assert r.status == InterpretationStatus.draft
        assert r.previous_interpretation_id is None

    def test_to_dict(self):
        r = make_interpretation()
        d = r.to_dict()
        assert d["status"] == "draft"
        assert d["interpreted_by"] == "compliance-analyst"
        assert d["reviewed_by"] is None
        json.dumps(d)

    def test_frozen(self):
        r = make_interpretation()
        with pytest.raises((AttributeError, TypeError)):
            r.status = InterpretationStatus.approved  # type: ignore[misc]

    def test_version_chain_reference(self):
        id1 = new_id()
        r1 = make_interpretation(interpretation_id=id1)
        r2 = make_interpretation(previous_interpretation_id=id1, version="1.1.0")
        assert r2.previous_interpretation_id == id1


class TestRegulatorInteraction:
    def test_construction(self):
        i = RegulatorInteraction(
            interaction_id=new_id(),
            interpretation_id="INTERP-001",
            regulator="EU-AI-OFFICE",
            interaction_type="inquiry",
            description="Requested clarification on Article 9.",
            actor="compliance-analyst",
            occurred_at=NOW,
            logged_at=NOW,
        )
        assert i.regulator == "EU-AI-OFFICE"
        assert i.outcome is None

    def test_to_dict(self):
        i = RegulatorInteraction(
            interaction_id=new_id(),
            interpretation_id="INTERP-001",
            regulator="EU-AI-OFFICE",
            interaction_type="notice",
            description="Formal notice received.",
            actor="analyst",
            occurred_at=NOW,
            logged_at=NOW,
            outcome="Acknowledged",
        )
        d = i.to_dict()
        assert d["outcome"] == "Acknowledged"
        json.dumps(d)


class TestInterpretationDispute:
    def test_construction(self):
        d = make_dispute()
        assert d.status == DisputeStatus.open
        assert d.raised_by == "legal-reviewer"

    def test_to_dict(self):
        d = make_dispute()
        dct = d.to_dict()
        assert dct["status"] == "open"
        assert dct["resolved_by"] is None
        json.dumps(dct)

    def test_frozen(self):
        d = make_dispute()
        with pytest.raises((AttributeError, TypeError)):
            d.status = DisputeStatus.resolved  # type: ignore[misc]


class TestInterpretationArtifactRef:
    def test_to_dict(self):
        ref = InterpretationArtifactRef(
            decision_id="DEC-001",
            interpretation_id="INTERP-001",
            interpretation_version="1.0.0",
            referenced_at=NOW,
            actor="actor-001",
        )
        json.dumps(ref.to_dict())


# ---------------------------------------------------------------------------
# InterpretationStore tests
# ---------------------------------------------------------------------------


class TestInterpretationStore:
    def test_add_and_list_all(self):
        store = InterpretationStore()
        r = make_interpretation()
        store.add(r)
        assert len(store.list_all()) == 1

    def test_get(self):
        store = InterpretationStore()
        r = make_interpretation()
        store.add(r)
        found = store.get(r.interpretation_id)
        assert found is not None
        assert found.interpretation_id == r.interpretation_id

    def test_get_unknown_returns_none(self):
        store = InterpretationStore()
        assert store.get("nonexistent") is None

    def test_list_by_framework(self):
        store = InterpretationStore()
        store.add(make_interpretation(framework="EU-AI-ACT"))
        store.add(make_interpretation(framework="NIST-AI-RMF"))
        assert len(store.list_by_framework("EU-AI-ACT")) == 1

    def test_list_by_policy(self):
        store = InterpretationStore()
        store.add(make_interpretation(policy_id="POL-001"))
        store.add(make_interpretation(policy_id="POL-002"))
        assert len(store.list_by_policy("POL-001")) == 1

    def test_list_by_rule(self):
        store = InterpretationStore()
        store.add(make_interpretation(rule_id="GOV-R001"))
        store.add(make_interpretation(rule_id="GOV-R002"))
        assert len(store.list_by_rule("GOV-R001")) == 1

    def test_list_by_status(self):
        store = InterpretationStore()
        store.add(make_interpretation(status=InterpretationStatus.draft))
        store.add(make_interpretation(status=InterpretationStatus.approved))
        drafts = store.list_by_status(InterpretationStatus.draft)
        assert len(drafts) == 1

    def test_get_version_chain(self):
        store = InterpretationStore()
        id1 = new_id()
        id2 = new_id()
        r1 = make_interpretation(interpretation_id=id1)
        r2 = make_interpretation(
            interpretation_id=id2,
            previous_interpretation_id=id1,
            version="1.1.0",
        )
        store.add(r1)
        store.add(r2)
        chain = store.get_version_chain(id2)
        assert len(chain) == 2
        assert chain[0].interpretation_id == id1
        assert chain[1].interpretation_id == id2

    def test_get_version_chain_single(self):
        store = InterpretationStore()
        r = make_interpretation()
        store.add(r)
        chain = store.get_version_chain(r.interpretation_id)
        assert len(chain) == 1

    def test_get_version_chain_unknown(self):
        store = InterpretationStore()
        chain = store.get_version_chain("nonexistent")
        assert chain == []

    def test_json_serialisable(self):
        store = InterpretationStore()
        store.add(make_interpretation())
        json.dumps([r.to_dict() for r in store.list_all()])


# ---------------------------------------------------------------------------
# DisputeStore tests
# ---------------------------------------------------------------------------


class TestDisputeStore:
    def test_add_and_list_all(self):
        store = DisputeStore()
        d = make_dispute()
        store.add(d)
        assert len(store.list_all()) == 1

    def test_get(self):
        store = DisputeStore()
        d = make_dispute()
        store.add(d)
        found = store.get(d.dispute_id)
        assert found is not None

    def test_get_unknown_returns_none(self):
        store = DisputeStore()
        assert store.get("nonexistent") is None

    def test_list_by_interpretation(self):
        store = DisputeStore()
        store.add(make_dispute(interpretation_id="INTERP-001"))
        store.add(make_dispute(interpretation_id="INTERP-002"))
        assert len(store.list_by_interpretation("INTERP-001")) == 1

    def test_list_by_status(self):
        store = DisputeStore()
        store.add(make_dispute(status=DisputeStatus.open))
        store.add(make_dispute(status=DisputeStatus.resolved))
        assert len(store.list_by_status(DisputeStatus.open)) == 1

    def test_json_serialisable(self):
        store = DisputeStore()
        store.add(make_dispute())
        json.dumps([d.to_dict() for d in store.list_all()])


# ---------------------------------------------------------------------------
# API endpoint test
# ---------------------------------------------------------------------------


class TestInterpretationAPIEndpoints:
    def test_interpretations_endpoint_registered(self):
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        assert os.path.exists(server_path)
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/interpretations" in content, (
            "/api/interpretations endpoint must be registered in server.py"
        )

    def test_disputes_endpoint_registered(self):
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/interpretations/disputes" in content or "/api/disputes" in content, (
            "A disputes endpoint must be registered in server.py"
        )
