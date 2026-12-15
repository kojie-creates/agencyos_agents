"""
WQ-384 — Regulatory Engagement & Challenge Workflow.

Tests covering:
1. EngagementType and EngagementStatus enum values
2. RegulatorEngagement construction and to_dict()
3. EngagementArtifactLink construction and to_dict()
4. EngagementStatusEvent construction and to_dict()
5. VALID_TRANSITIONS covers all EngagementStatus values
6. EngagementStore: add, get, list_all, list_by_type, list_by_status, list_by_regulator
7. EngagementStore: get() returns None for unknown id
8. EngagementArtifactLinkStore: add, get, list_by_engagement, list_by_artifact, list_by_decision
9. EngagementStatusEventStore: add, list_by_engagement, list_all
10. EngagementWorkflowService: open_engagement creates record in OPEN status
11. EngagementWorkflowService: advance_status progresses through valid transitions
12. EngagementWorkflowService: advance_status rejects invalid transitions
13. EngagementWorkflowService: resolve_engagement sets outcome and resolved fields
14. EngagementWorkflowService: resolve_engagement auto-advances from open
15. EngagementWorkflowService: resolve_engagement requires outcome_summary
16. EngagementWorkflowService: link_artifact creates EngagementArtifactLink
17. EngagementWorkflowService: link_artifact with decision_id
18. EngagementWorkflowService: link_artifact raises KeyError for unknown engagement
19. EngagementWorkflowService: get_status_history returns events in order
20. EngagementWorkflowService: get_artifact_links returns links for engagement
21. All frozen dataclasses are immutable
22. All to_dict() outputs are JSON-serialisable
23. /api/engagements endpoint present in server.py
"""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.regulatory_engagement import (
    EngagementArtifactLink,
    EngagementArtifactLinkStore,
    EngagementStatus,
    EngagementStatusEvent,
    EngagementStatusEventStore,
    EngagementStore,
    EngagementType,
    EngagementWorkflowService,
    RegulatorEngagement,
    VALID_TRANSITIONS,
    new_id,
    now_iso,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = now_iso()


def make_service():
    return EngagementWorkflowService(
        engagement_store=EngagementStore(),
        link_store=EngagementArtifactLinkStore(),
        event_store=EngagementStatusEventStore(),
    )


def make_engagement(
    engagement_id=None,
    engagement_type=EngagementType.inquiry,
    status=EngagementStatus.open,
    regulator="EU-AI-OFFICE",
) -> RegulatorEngagement:
    return RegulatorEngagement(
        engagement_id=engagement_id or new_id(),
        engagement_type=engagement_type,
        status=status,
        regulator=regulator,
        subject="Test engagement subject",
        description="Test engagement description.",
        received_by="compliance-analyst",
        received_at=NOW,
        logged_at=NOW,
    )


# ---------------------------------------------------------------------------
# Enum tests
# ---------------------------------------------------------------------------


class TestEnums:
    def test_engagement_type_values(self):
        values = {e.value for e in EngagementType}
        assert {"inquiry", "audit_challenge", "compliance_dispute", "notice"} == values

    def test_engagement_status_values(self):
        values = {e.value for e in EngagementStatus}
        assert {
            "open", "in_progress", "pending_response",
            "escalated", "resolved", "withdrawn"
        } == values

    def test_valid_transitions_covers_all_statuses(self):
        for status in EngagementStatus:
            assert status in VALID_TRANSITIONS, (
                f"VALID_TRANSITIONS missing key for {status.value}"
            )


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestRegulatorEngagement:
    def test_construction(self):
        e = make_engagement()
        assert e.status == EngagementStatus.open
        assert e.engagement_type == EngagementType.inquiry
        assert e.regulator == "EU-AI-OFFICE"

    def test_to_dict_json_serialisable(self):
        e = make_engagement()
        d = e.to_dict()
        assert d["status"] == "open"
        assert d["engagement_type"] == "inquiry"
        json.dumps(d)

    def test_frozen(self):
        e = make_engagement()
        with pytest.raises((AttributeError, TypeError)):
            e.status = EngagementStatus.resolved  # type: ignore[misc]

    def test_optional_fields_none_by_default(self):
        e = make_engagement()
        assert e.reference_number is None
        assert e.due_at is None
        assert e.outcome_summary is None
        assert e.resolved_by is None


class TestEngagementArtifactLink:
    def test_construction_and_to_dict(self):
        link = EngagementArtifactLink(
            link_id=new_id(),
            engagement_id="ENG-001",
            artifact_id="EVIDENCE-001",
            artifact_type="evidence",
            description="Supporting evidence.",
            linked_by="compliance-analyst",
            linked_at=NOW,
        )
        d = link.to_dict()
        assert d["artifact_type"] == "evidence"
        assert d["decision_id"] is None
        json.dumps(d)

    def test_with_decision_id(self):
        link = EngagementArtifactLink(
            link_id=new_id(),
            engagement_id="ENG-001",
            artifact_id="DEC-001",
            artifact_type="decision",
            description="Decision under challenge.",
            linked_by="legal-reviewer",
            linked_at=NOW,
            decision_id="DEC-001",
        )
        assert link.decision_id == "DEC-001"

    def test_frozen(self):
        link = EngagementArtifactLink(
            link_id=new_id(),
            engagement_id="ENG-001",
            artifact_id="ART-001",
            artifact_type="rule",
            description="Rule reference.",
            linked_by="analyst",
            linked_at=NOW,
        )
        with pytest.raises((AttributeError, TypeError)):
            link.artifact_id = "OTHER"  # type: ignore[misc]


class TestEngagementStatusEvent:
    def test_construction_and_to_dict(self):
        event = EngagementStatusEvent(
            event_id=new_id(),
            engagement_id="ENG-001",
            from_status=EngagementStatus.open,
            to_status=EngagementStatus.in_progress,
            actor="compliance-analyst",
            occurred_at=NOW,
            reason="Assigned to team.",
        )
        d = event.to_dict()
        assert d["from_status"] == "open"
        assert d["to_status"] == "in_progress"
        json.dumps(d)


# ---------------------------------------------------------------------------
# Store tests
# ---------------------------------------------------------------------------


class TestEngagementStore:
    def test_add_and_list_all(self):
        store = EngagementStore()
        store.add(make_engagement())
        assert len(store.list_all()) == 1

    def test_get(self):
        store = EngagementStore()
        e = make_engagement()
        store.add(e)
        found = store.get(e.engagement_id)
        assert found is not None
        assert found.engagement_id == e.engagement_id

    def test_get_unknown_returns_none(self):
        store = EngagementStore()
        assert store.get("nonexistent") is None

    def test_list_by_type(self):
        store = EngagementStore()
        store.add(make_engagement(engagement_type=EngagementType.inquiry))
        store.add(make_engagement(engagement_type=EngagementType.audit_challenge))
        assert len(store.list_by_type(EngagementType.inquiry)) == 1

    def test_list_by_status(self):
        store = EngagementStore()
        store.add(make_engagement(status=EngagementStatus.open))
        store.add(make_engagement(status=EngagementStatus.resolved))
        assert len(store.list_by_status(EngagementStatus.open)) == 1

    def test_list_by_regulator(self):
        store = EngagementStore()
        store.add(make_engagement(regulator="EU-AI-OFFICE"))
        store.add(make_engagement(regulator="NIST"))
        assert len(store.list_by_regulator("EU-AI-OFFICE")) == 1


class TestEngagementArtifactLinkStore:
    def _make_link(self, engagement_id="ENG-001", artifact_id="ART-001", decision_id=None):
        return EngagementArtifactLink(
            link_id=new_id(),
            engagement_id=engagement_id,
            artifact_id=artifact_id,
            artifact_type="evidence",
            description="Test.",
            linked_by="analyst",
            linked_at=NOW,
            decision_id=decision_id,
        )

    def test_add_and_list_all(self):
        store = EngagementArtifactLinkStore()
        store.add(self._make_link())
        assert len(store.list_all()) == 1

    def test_get(self):
        store = EngagementArtifactLinkStore()
        link = self._make_link()
        store.add(link)
        assert store.get(link.link_id) is not None

    def test_list_by_engagement(self):
        store = EngagementArtifactLinkStore()
        store.add(self._make_link(engagement_id="ENG-001"))
        store.add(self._make_link(engagement_id="ENG-002"))
        assert len(store.list_by_engagement("ENG-001")) == 1

    def test_list_by_artifact(self):
        store = EngagementArtifactLinkStore()
        store.add(self._make_link(artifact_id="ART-001"))
        store.add(self._make_link(artifact_id="ART-002"))
        assert len(store.list_by_artifact("ART-001")) == 1

    def test_list_by_decision(self):
        store = EngagementArtifactLinkStore()
        store.add(self._make_link(decision_id="DEC-001"))
        store.add(self._make_link(decision_id=None))
        assert len(store.list_by_decision("DEC-001")) == 1


class TestEngagementStatusEventStore:
    def _make_event(self, engagement_id="ENG-001"):
        return EngagementStatusEvent(
            event_id=new_id(),
            engagement_id=engagement_id,
            from_status=EngagementStatus.open,
            to_status=EngagementStatus.in_progress,
            actor="analyst",
            occurred_at=NOW,
        )

    def test_add_and_list_all(self):
        store = EngagementStatusEventStore()
        store.add(self._make_event())
        assert len(store.list_all()) == 1

    def test_list_by_engagement(self):
        store = EngagementStatusEventStore()
        store.add(self._make_event("ENG-001"))
        store.add(self._make_event("ENG-002"))
        assert len(store.list_by_engagement("ENG-001")) == 1


# ---------------------------------------------------------------------------
# Workflow service tests
# ---------------------------------------------------------------------------


class TestEngagementWorkflowService:
    def test_open_engagement_creates_open_record(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.inquiry,
            regulator="EU-AI-OFFICE",
            subject="Article 9 clarification",
            description="Request for clarification on scope.",
            received_by="compliance-analyst",
        )
        assert eng.status == EngagementStatus.open
        assert eng.engagement_type == EngagementType.inquiry

    def test_open_engagement_all_types(self):
        svc = make_service()
        for t in EngagementType:
            eng = svc.open_engagement(
                engagement_type=t,
                regulator="EU-AI-OFFICE",
                subject=f"Test {t.value}",
                description="Description.",
                received_by="analyst",
            )
            assert eng.engagement_type == t

    def test_advance_status_valid_transition(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.audit_challenge,
            regulator="FCA",
            subject="Audit challenge on decision DEC-001",
            description="FCA challenges governance decision.",
            received_by="legal-reviewer",
        )
        updated = svc.advance_status(
            engagement_id=eng.engagement_id,
            to_status=EngagementStatus.in_progress,
            actor="legal-reviewer",
            reason="Assigned to legal team.",
        )
        assert updated.status == EngagementStatus.in_progress

    def test_advance_status_invalid_transition_raises(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.compliance_dispute,
            regulator="EU-AI-OFFICE",
            subject="Dispute on compliance report",
            description="Dispute over Q3 compliance.",
            received_by="analyst",
        )
        with pytest.raises(ValueError, match="Invalid transition"):
            svc.advance_status(
                engagement_id=eng.engagement_id,
                to_status=EngagementStatus.resolved,
                actor="analyst",
                outcome_summary="Resolved.",
            )

    def test_advance_status_unknown_engagement_raises(self):
        svc = make_service()
        with pytest.raises(KeyError):
            svc.advance_status(
                engagement_id="nonexistent",
                to_status=EngagementStatus.in_progress,
                actor="analyst",
            )

    def test_resolve_engagement_sets_outcome(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.inquiry,
            regulator="EU-AI-OFFICE",
            subject="Inquiry on model card",
            description="Request for model card details.",
            received_by="analyst",
        )
        resolved = svc.resolve_engagement(
            engagement_id=eng.engagement_id,
            actor="compliance-lead",
            outcome_summary="Provided model card; regulator satisfied.",
        )
        assert resolved.status == EngagementStatus.resolved
        assert resolved.outcome_summary == "Provided model card; regulator satisfied."
        assert resolved.resolved_by == "compliance-lead"
        assert resolved.resolved_at is not None

    def test_resolve_engagement_from_open_auto_advances(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.notice,
            regulator="ICO",
            subject="ICO notice",
            description="Formal notice received.",
            received_by="analyst",
        )
        resolved = svc.resolve_engagement(
            engagement_id=eng.engagement_id,
            actor="compliance-lead",
            outcome_summary="Notice acknowledged and actioned.",
        )
        assert resolved.status == EngagementStatus.resolved

    def test_resolve_engagement_requires_outcome_summary(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.compliance_dispute,
            regulator="EU-AI-OFFICE",
            subject="Dispute",
            description="A dispute.",
            received_by="analyst",
        )
        # Advance to in_progress first
        svc.advance_status(
            engagement_id=eng.engagement_id,
            to_status=EngagementStatus.in_progress,
            actor="analyst",
        )
        with pytest.raises(ValueError, match="outcome_summary is required"):
            svc.advance_status(
                engagement_id=eng.engagement_id,
                to_status=EngagementStatus.resolved,
                actor="analyst",
            )

    def test_link_artifact_creates_link(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.audit_challenge,
            regulator="FCA",
            subject="Audit challenge",
            description="Challenge.",
            received_by="analyst",
        )
        link = svc.link_artifact(
            engagement_id=eng.engagement_id,
            artifact_id="EVIDENCE-001",
            artifact_type="evidence",
            description="Supporting evidence.",
            linked_by="analyst",
        )
        assert link.engagement_id == eng.engagement_id
        assert link.artifact_id == "EVIDENCE-001"
        assert link.artifact_type == "evidence"
        assert link.decision_id is None

    def test_link_artifact_with_decision_id(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.compliance_dispute,
            regulator="EU-AI-OFFICE",
            subject="Dispute on DEC-001",
            description="Dispute.",
            received_by="analyst",
        )
        link = svc.link_artifact(
            engagement_id=eng.engagement_id,
            artifact_id="DEC-001",
            artifact_type="decision",
            description="Decision under dispute.",
            linked_by="legal-reviewer",
            decision_id="DEC-001",
        )
        assert link.decision_id == "DEC-001"

    def test_link_artifact_unknown_engagement_raises(self):
        svc = make_service()
        with pytest.raises(KeyError):
            svc.link_artifact(
                engagement_id="nonexistent",
                artifact_id="ART-001",
                artifact_type="rule",
                description="Rule reference.",
                linked_by="analyst",
            )

    def test_get_status_history(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.inquiry,
            regulator="EU-AI-OFFICE",
            subject="Inquiry",
            description="Description.",
            received_by="analyst",
        )
        svc.advance_status(
            engagement_id=eng.engagement_id,
            to_status=EngagementStatus.in_progress,
            actor="analyst",
        )
        svc.advance_status(
            engagement_id=eng.engagement_id,
            to_status=EngagementStatus.pending_response,
            actor="analyst",
        )
        history = svc.get_status_history(eng.engagement_id)
        assert len(history) == 2
        assert history[0].from_status == EngagementStatus.open
        assert history[0].to_status == EngagementStatus.in_progress
        assert history[1].from_status == EngagementStatus.in_progress
        assert history[1].to_status == EngagementStatus.pending_response

    def test_get_artifact_links(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.audit_challenge,
            regulator="FCA",
            subject="Audit challenge",
            description="Challenge.",
            received_by="analyst",
        )
        svc.link_artifact(
            engagement_id=eng.engagement_id,
            artifact_id="ART-001",
            artifact_type="evidence",
            description="Evidence 1.",
            linked_by="analyst",
        )
        svc.link_artifact(
            engagement_id=eng.engagement_id,
            artifact_id="ART-002",
            artifact_type="rule",
            description="Rule reference.",
            linked_by="analyst",
        )
        links = svc.get_artifact_links(eng.engagement_id)
        assert len(links) == 2

    def test_full_workflow_json_serialisable(self):
        svc = make_service()
        eng = svc.open_engagement(
            engagement_type=EngagementType.compliance_dispute,
            regulator="EU-AI-OFFICE",
            subject="Full workflow test",
            description="Full lifecycle test.",
            received_by="analyst",
        )
        svc.advance_status(
            engagement_id=eng.engagement_id,
            to_status=EngagementStatus.in_progress,
            actor="analyst",
        )
        svc.link_artifact(
            engagement_id=eng.engagement_id,
            artifact_id="DEC-001",
            artifact_type="decision",
            description="Decision under dispute.",
            linked_by="analyst",
            decision_id="DEC-001",
        )
        resolved = svc.resolve_engagement(
            engagement_id=eng.engagement_id,
            actor="compliance-lead",
            outcome_summary="Dispute resolved; interpretation accepted.",
        )
        json.dumps(resolved.to_dict())
        for link in svc.get_artifact_links(eng.engagement_id):
            json.dumps(link.to_dict())
        for event in svc.get_status_history(eng.engagement_id):
            json.dumps(event.to_dict())


# ---------------------------------------------------------------------------
# API endpoint test
# ---------------------------------------------------------------------------


class TestEngagementsAPIEndpoint:
    def test_engagements_endpoint_registered(self):
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        assert os.path.exists(server_path)
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/engagements" in content, (
            "/api/engagements endpoint must be registered in server.py"
        )
