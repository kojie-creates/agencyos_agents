# coding: utf-8
"""
WQ-ATTEST-27 — Behavioral tests for LGPD Art 18 Data Subject Rights workflow.

The article_18_workflow module had no dedicated suite (39% incidental coverage).
This suite exercises real behavior: intake construction/validation, evidence
item + pack + integrity hash, assemble_evidence_pack (happy + missing-types +
bad-right), all event-emission record_* functions, and the LGPDArt18Engine
compliance facade (fulfilled / within-window / elapsed->violation).
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.lgpd.article_18_workflow import (
    Article18IntakeRequest,
    Article18EvidenceItem,
    Article18EvidencePack,
    assemble_evidence_pack,
    record_intake_acknowledgement,
    record_response_delivery,
    record_timeline_extension,
    record_evidence_redaction,
    record_cross_border_routing,
    record_transfer_prohibited,
    LGPDArt18Engine,
    IntakeValidationError,
    EvidenceAssemblyError,
)


def _intake(**over):
    kw = dict(
        request_id="req-1", right_id="ART18_CONFIRMATION", data_subject_id="ds-1",
        system_id="sys-1", request_payload={"q": "confirm"}, identity_attestation="verified",
        attested_by="DPO", attested_at="2026-06-15T00:00:00+00:00",
        submitted_at="2026-06-15T00:00:00+00:00", causal_context={"trace_id": "t-1"},
        trace_id="t-1",
    )
    kw.update(over)
    return Article18IntakeRequest(**kw)


def _item(evidence_type, item_id=None):
    return Article18EvidenceItem(
        item_id=item_id or f"ev-{evidence_type}", evidence_type=evidence_type,
        description=f"{evidence_type} item", content_ref=f"ref://{evidence_type}",
        generated_at="2026-06-15T00:00:00+00:00", validity_start="2026-06-15T00:00:00+00:00",
        validity_end="2026-09-15T00:00:00+00:00",
    )


class _Log:
    def __init__(self):
        self.events = []

    def append_event(self, **kw):
        self.events.append(kw)
        return f"evt-{len(self.events)}"


class TestArticle18Intake(unittest.TestCase):
    def test_valid_construction_and_deadline_and_to_dict(self):
        r = _intake()
        self.assertEqual(r.right_id, "ART18_CONFIRMATION")
        # response_deadline = submitted + 15 days
        self.assertTrue(r.response_deadline().startswith("2026-06-30"))
        d = r.to_dict()
        self.assertEqual(d["request_id"], "req-1")
        self.assertIn("response_deadline", d)

    def test_empty_request_id_raises(self):
        with self.assertRaises(IntakeValidationError):
            _intake(request_id="")

    def test_empty_data_subject_raises(self):
        with self.assertRaises(IntakeValidationError):
            _intake(data_subject_id="")

    def test_empty_system_id_raises(self):
        with self.assertRaises(IntakeValidationError):
            _intake(system_id="")

    def test_invalid_right_raises(self):
        with self.assertRaises(IntakeValidationError):
            _intake(right_id="ART18_BOGUS")

    def test_unverified_identity_raises(self):
        with self.assertRaises(IntakeValidationError):
            _intake(identity_attestation="pending")

    def test_non_dict_causal_context_raises(self):
        with self.assertRaises(IntakeValidationError):
            _intake(causal_context=["not", "a", "dict"])

    def test_empty_trace_id_raises(self):
        with self.assertRaises(IntakeValidationError):
            _intake(trace_id="")


class TestEvidenceItemAndPack(unittest.TestCase):
    def test_item_to_dict(self):
        d = _item("intake").to_dict()
        self.assertEqual(d["evidence_type"], "intake")
        self.assertFalse(d["redacted"])

    def test_item_empty_id_raises(self):
        with self.assertRaises(EvidenceAssemblyError):
            Article18EvidenceItem(item_id="", evidence_type="intake", description="d",
                                  content_ref="r", generated_at="t", validity_start="t",
                                  validity_end="t")

    def test_item_invalid_type_raises(self):
        with self.assertRaises(EvidenceAssemblyError):
            _item("not_a_type")

    def test_item_empty_content_ref_raises(self):
        with self.assertRaises(EvidenceAssemblyError):
            Article18EvidenceItem(item_id="x", evidence_type="intake", description="d",
                                  content_ref="", generated_at="t", validity_start="t",
                                  validity_end="t")

    def test_pack_integrity_hash_and_to_dict(self):
        items = (_item("intake"), _item("attestation"), _item("record"))
        pack = Article18EvidencePack(
            pack_id="pk-1", request_id="req-1", right_id="ART18_CONFIRMATION",
            system_id="sys-1", evidence_items=items,
            assembled_at="2026-06-15T00:00:00+00:00",
        )
        self.assertEqual(len(pack.integrity_hash), 64)
        d = pack.to_dict()
        self.assertEqual(d["pack_id"], "pk-1")
        self.assertEqual(len(d["evidence_items"]), 3)

    def test_pack_empty_id_raises(self):
        with self.assertRaises(EvidenceAssemblyError):
            Article18EvidencePack(pack_id="", request_id="r", right_id="ART18_ACCESS",
                                  system_id="s", evidence_items=(),
                                  assembled_at="2026-06-15T00:00:00+00:00")

    def test_pack_bad_right_raises(self):
        with self.assertRaises(EvidenceAssemblyError):
            Article18EvidencePack(pack_id="p", request_id="r", right_id="BOGUS",
                                  system_id="s", evidence_items=(),
                                  assembled_at="2026-06-15T00:00:00+00:00")

    def test_pack_non_tuple_items_raises(self):
        with self.assertRaises(EvidenceAssemblyError):
            Article18EvidencePack(pack_id="p", request_id="r", right_id="ART18_ACCESS",
                                  system_id="s", evidence_items=[_item("intake")],
                                  assembled_at="2026-06-15T00:00:00+00:00")


class TestAssembleEvidencePack(unittest.TestCase):
    def test_assemble_confirmation_happy(self):
        items = [_item("intake"), _item("attestation"), _item("record")]
        pack = assemble_evidence_pack(
            request_id="req-1", right_id="ART18_CONFIRMATION", system_id="sys-1",
            evidence_items=items, consequence_owner="Encarregado",
            accountable_role="Engineering",
            ownership_basis="role_descriptions.md: Encarregado owns Art18 response",
            trace_id="t-1", assembled_at="2026-06-15T00:00:00+00:00",
        )
        self.assertEqual(pack.right_id, "ART18_CONFIRMATION")
        self.assertEqual(pack.consequence_owner, "Encarregado")
        self.assertEqual(len(pack.integrity_hash), 64)

    def test_assemble_bad_right_raises(self):
        with self.assertRaises(EvidenceAssemblyError):
            assemble_evidence_pack(
                request_id="r", right_id="BOGUS", system_id="s", evidence_items=[],
                consequence_owner="o", accountable_role="a", ownership_basis="b", trace_id="t",
            )

    def test_assemble_missing_types_raises(self):
        # CONFIRMATION needs intake+attestation+record; provide only intake
        with self.assertRaises(EvidenceAssemblyError):
            assemble_evidence_pack(
                request_id="r", right_id="ART18_CONFIRMATION", system_id="s",
                evidence_items=[_item("intake")],
                consequence_owner="o", accountable_role="a", ownership_basis="b", trace_id="t",
            )


class TestEventEmission(unittest.TestCase):
    def test_record_intake_acknowledgement(self):
        log = _Log()
        eid = record_intake_acknowledgement(_intake(), log)
        self.assertTrue(eid)
        self.assertEqual(log.events[0]["event_type"], "article18_intake_received")

    def test_record_response_delivery(self):
        log = _Log()
        eid = record_response_delivery(
            request_id="req-1", delivery_channel="portal", delivered_by="DPO",
            data_subject_acknowledged=True, trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertEqual(log.events[0]["event_type"], "article18_response_delivered")

    def test_record_timeline_extension(self):
        log = _Log()
        eid = record_timeline_extension(
            request_id="req-1", original_deadline="2026-06-30T00:00:00+00:00",
            extended_deadline="2026-07-15T00:00:00+00:00",
            extension_basis="justified_complexity", declared_by="DPO", trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertEqual(log.events[0]["event_type"], "article18_timeline_extension_declared")

    def test_record_evidence_redaction(self):
        log = _Log()
        eid = record_evidence_redaction(
            pack_id="pk-1", item_id="ev-1", redaction_basis="pii", trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertEqual(log.events[0]["event_type"], "article18_evidence_redacted")

    def test_record_cross_border_routing(self):
        log = _Log()
        eid = record_cross_border_routing(
            request_id="req-1", transfer_jurisdiction="US", adequacy_status="restricted",
            safeguard_applied="SCCs", safeguard_ref="SCC-2021", trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertEqual(log.events[0]["event_type"], "article18_cross_border_routing_required")

    def test_record_transfer_prohibited(self):
        log = _Log()
        eid = record_transfer_prohibited(
            request_id="req-1", transfer_jurisdiction="XX", prohibition_basis="no safeguard",
            alternative_delivery="on_premises", trace_id="t-1", event_log=log,
        )
        self.assertTrue(eid)
        self.assertEqual(log.events[0]["event_type"], "article18_transfer_prohibited")


class TestLGPDArt18Engine(unittest.TestCase):
    def test_evaluate_fulfilled_with_pack(self):
        eng = LGPDArt18Engine(control_writer=None)
        items = (_item("intake"), _item("attestation"), _item("record"))
        pack = Article18EvidencePack(
            pack_id="pk-1", request_id="req-1", right_id="ART18_CONFIRMATION",
            system_id="sys-1", evidence_items=items, assembled_at="2026-06-15T00:00:00+00:00",
        )
        res = eng.evaluate(_intake(), pack=pack)
        self.assertTrue(res.compliant)

    def test_evaluate_within_window_no_pack(self):
        eng = LGPDArt18Engine(control_writer=None)
        future = (datetime.now(timezone.utc)).isoformat()
        res = eng.evaluate(_intake(submitted_at=future), pack=None)
        self.assertTrue(res.compliant)

    def test_evaluate_elapsed_emits_violation(self):
        writer = MagicMock()
        eng = LGPDArt18Engine(control_writer=writer)
        past = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        res = eng.evaluate(_intake(submitted_at=past), pack=None)
        self.assertFalse(res.compliant)
        self.assertTrue(writer.write.called)


class TestRecordValidationErrors(unittest.TestCase):
    """Invalid enum inputs to record_* funcs raise ValueError (validation branches)."""

    def test_timeline_extension_invalid_basis(self):
        with self.assertRaises(ValueError):
            record_timeline_extension(
                request_id="r", original_deadline="2026-06-30T00:00:00+00:00",
                extended_deadline="2026-07-15T00:00:00+00:00", extension_basis="whatever",
                declared_by="DPO", trace_id="t", event_log=_Log(),
            )

    def test_cross_border_invalid_adequacy(self):
        with self.assertRaises(ValueError):
            record_cross_border_routing(
                request_id="r", transfer_jurisdiction="US", adequacy_status="bogus",
                safeguard_applied="SCCs", safeguard_ref="x", trace_id="t", event_log=_Log(),
            )

    def test_cross_border_invalid_safeguard(self):
        with self.assertRaises(ValueError):
            record_cross_border_routing(
                request_id="r", transfer_jurisdiction="US", adequacy_status="restricted",
                safeguard_applied="bogus", safeguard_ref="x", trace_id="t", event_log=_Log(),
            )

    def test_transfer_prohibited_invalid_alternative(self):
        with self.assertRaises(ValueError):
            record_transfer_prohibited(
                request_id="r", transfer_jurisdiction="XX", prohibition_basis="b",
                alternative_delivery="bogus", trace_id="t", event_log=_Log(),
            )

    def test_response_delivery_invalid_channel(self):
        # invalid delivery_channel should raise (channel validation branch)
        with self.assertRaises(ValueError):
            record_response_delivery(
                request_id="r", delivery_channel="carrier_pigeon", delivered_by="DPO",
                data_subject_acknowledged=False, trace_id="t", event_log=_Log(),
            )


class TestEvaluateBadDeadline(unittest.TestCase):
    def test_unparseable_submitted_at_treated_as_overdue(self):
        # response_deadline() raises on bad submitted_at -> except branch -> violation
        writer = MagicMock()
        eng = LGPDArt18Engine(control_writer=writer)
        res = eng.evaluate(_intake(submitted_at="not-a-date"), pack=None)
        self.assertFalse(res.compliant)


if __name__ == "__main__":
    unittest.main()
