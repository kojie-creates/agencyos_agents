"""
Tests for WQ-UNI-212 — LGPD Article 18 Data Subject Rights Workflow.

Covers:
  1. RIGHT_ID enum — all 9 rights exist and are accessible
  2. Article18IntakeRequest — valid construction succeeds; null/empty
     request_id/right_id/data_subject_id raises IntakeValidationError;
     identity_attestation != "verified" raises IntakeValidationError
  3. Article18EvidenceItem and Article18EvidencePack — frozen dataclasses
     construct correctly; ownership stamps are present
  4. assemble_evidence_pack — validates evidence completeness per right
     per EVIDENCE_TYPE_MAP; returns pack with correct pack_id and integrity_hash
  5. record_intake_acknowledgement — emits article18_intake_received event
     with correct payload including response_deadline
  6. record_response_delivery — emits article18_response_delivered event
  7. record_cross_border_routing — emits article18_cross_border_routing_required event
  8. record_transfer_prohibited — emits article18_transfer_prohibited event
  9. Hard lines — no delivery mechanism, no PII in evidence pack structure
"""

from __future__ import annotations

import uuid
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.lgpd.article_18_workflow import (
    RIGHT_ID,
    RIGHT_ID_values,
    Article18IntakeRequest,
    Article18EvidenceItem,
    Article18EvidencePack,
    IntakeValidationError,
    EvidenceAssemblyError,
    CONSEQUENCE_OWNER_MAP,
    EVIDENCE_TYPE_MAP,
    DEFAULT_RESPONSE_WINDOW_DAYS,
    RESPONSE_CHANNELS,
    assemble_evidence_pack,
    record_intake_acknowledgement,
    record_response_delivery,
    record_cross_border_routing,
    record_transfer_prohibited,
)


# ---------------------------------------------------------------------------
# Constants & helpers
# ---------------------------------------------------------------------------

# Canonical "now" for deterministic timestamps
_FIXED_NOW = "2026-04-16T10:00:00+00:00"

# Valid roles per validate_role (from role_resolver.py _KNOWN_ROLES).
# Used when calling assemble_evidence_pack (which validates roles).
_VALID_ROLE = "engineering"  # one of the known roles
_VALID_ACCOUNTABLE_ROLE = "qa-tester"  # another known role


def _make_minimal_request(
    request_id: str = "req-001",
    right_id: str = "ART18_CONFIRMATION",
    data_subject_id: str = "ds-001",
    identity_attestation: str = "verified",
    trace_id: str = "trace-001",
    submitted_at: str = _FIXED_NOW,
) -> Article18IntakeRequest:
    """Construct a valid Article18IntakeRequest for test use."""
    return Article18IntakeRequest(
        request_id=request_id,
        right_id=right_id,
        data_subject_id=data_subject_id,
        system_id="ai-system-001",
        request_payload={"note": "test request"},
        identity_attestation=identity_attestation,
        attested_by="Data Subject",
        attested_at=_FIXED_NOW,
        submitted_at=submitted_at,
        causal_context={"trace_id": trace_id},
        trace_id=trace_id,
    )


def _make_item(
    item_id: str = "item-001",
    evidence_type: str = "intake",
    content_ref: str = "ref/intake/001",
    generated_at: str = _FIXED_NOW,
    redacted: bool = False,
) -> Article18EvidenceItem:
    """Construct a valid Article18EvidenceItem for test use."""
    return Article18EvidenceItem(
        item_id=item_id,
        evidence_type=evidence_type,
        description=f"Evidence item {item_id}",
        content_ref=content_ref,
        generated_at=generated_at,
        validity_start=generated_at,
        validity_end="2027-04-16T10:00:00+00:00",
        redacted=redacted,
    )


def _make_base_items() -> list[Article18EvidenceItem]:
    """Return the intake + attestation items common to all rights."""
    now = _FIXED_NOW
    return [
        Article18EvidenceItem(
            item_id="intake-001",
            evidence_type="intake",
            description="Intake request",
            content_ref="ref/intake/001",
            generated_at=now,
            validity_start=now,
            validity_end="2027-04-16T10:00:00+00:00",
        ),
        Article18EvidenceItem(
            item_id="attestation-001",
            evidence_type="attestation",
            description="Identity attestation",
            content_ref="ref/attestation/001",
            generated_at=now,
            validity_start=now,
            validity_end="2027-04-16T10:00:00+00:00",
        ),
    ]


def _valid_items_for(right_id: str) -> list[Article18EvidenceItem]:
    """Return all required evidence items for the given right_id per EVIDENCE_TYPE_MAP."""
    now = _FIXED_NOW
    items = _make_base_items()

    # Rights that need extra evidence types beyond base
    if right_id == "ART18_ACCESS":
        items.extend([
            Article18EvidenceItem(
                item_id="record-001", evidence_type="record",
                description="System record", content_ref="ref/record/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="processing-history-001", evidence_type="processing_history",
                description="Processing history", content_ref="ref/proc-hist/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="source-systems-001", evidence_type="source_systems",
                description="Source systems", content_ref="ref/source-sys/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
        ])
    elif right_id == "ART18_SHARED_PARTIES":
        items.extend([
            Article18EvidenceItem(
                item_id="disclosure-log-001", evidence_type="disclosure_log",
                description="Disclosure log", content_ref="ref/disc/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="third-party-recipient-list-001",
                evidence_type="third_party_recipient_list",
                description="Third-party recipient list",
                content_ref="ref/tp-recipients/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="purpose-of-disclosure-001",
                evidence_type="purpose_of_disclosure",
                description="Purpose of disclosure",
                content_ref="ref/purpose/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="record-001", evidence_type="record",
                description="System record", content_ref="ref/record/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
        ])
    elif right_id == "ART18_NO_CONSENT":
        items.extend([
            Article18EvidenceItem(
                item_id="consent-record-001", evidence_type="consent_record",
                description="Consent record", content_ref="ref/consent/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="withdrawal-evidence-001", evidence_type="withdrawal_evidence",
                description="Withdrawal evidence", content_ref="ref/withdrawal/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
        ])
    elif right_id == "ART18_OPPOSITION":
        items.extend([
            Article18EvidenceItem(
                item_id="opposition-001", evidence_type="opposition",
                description="Opposition filing", content_ref="ref/opp/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="assessment-record-001", evidence_type="assessment_record",
                description="Assessment record", content_ref="ref/assessment/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
            Article18EvidenceItem(
                item_id="record-001", evidence_type="record",
                description="System record", content_ref="ref/record/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ),
        ])
    else:
        # For all other rights, add "record" if required by EVIDENCE_TYPE_MAP
        if "record" in EVIDENCE_TYPE_MAP.get(right_id, ()):
            items.append(Article18EvidenceItem(
                item_id="record-001", evidence_type="record",
                description="System record", content_ref="ref/record/001",
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ))
        # Add right-specific extra types
        extra: dict[str, list] = {
            "ART18_CORRECTION": [("correction-001", "correction", "Correction request", "ref/correction/001")],
            "ART18_ANONYMIZATION": [("anon-001", "anonymization", "Anonymization operation", "ref/anon/001")],
            "ART18_PORTABILITY": [("port-001", "portability", "Portability export", "ref/port/001")],
            "ART18_CONSENT_REVOKE": [
                ("rev-001", "revocation", "Revocation record", "ref/rev/001"),
                ("consent-001", "consent_record", "Consent record", "ref/consent/001"),
            ],
        }
        for item_id, ev_type, desc, ref in extra.get(right_id, []):
            items.append(Article18EvidenceItem(
                item_id=item_id, evidence_type=ev_type,
                description=desc, content_ref=ref,
                generated_at=now, validity_start=now, validity_end="2027-04-16T10:00:00+00:00",
            ))

    return items


# ---------------------------------------------------------------------------
# Mock ImmutableEventLog
# ---------------------------------------------------------------------------

class MockEventLog:
    """Minimal mock of ImmutableEventLog for article-18 event emission tests."""

    def __init__(self) -> None:
        self.events: list = []

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        region: str = "",
        jurisdiction: str = "",
        *,
        ai_system_id: str = "test-system",
    ) -> str:
        event_id = str(uuid.uuid4())
        self.events.append({
            "event_id": event_id,
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
            "event_type": event_type,
            "payload": payload,
            "region": region,
            "jurisdiction": jurisdiction,
        })
        return event_id


# ---------------------------------------------------------------------------
# 1. RIGHT_ID enum — all 9 rights exist and are accessible
# ---------------------------------------------------------------------------

class TestRIGHT_IDEnum:
    """Test that RIGHT_ID enum has all 9 LGPD Art. 18 rights."""

    def test_nine_members(self) -> None:
        assert len(RIGHT_ID) == 9

    def test_all_values_are_right_id(self) -> None:
        for member in RIGHT_ID:
            assert isinstance(member.value, str)
            assert member.value.startswith("ART18_")

    def test_confirmation(self) -> None:
        assert RIGHT_ID.ART18_CONFIRMATION.value == "ART18_CONFIRMATION"

    def test_access(self) -> None:
        assert RIGHT_ID.ART18_ACCESS.value == "ART18_ACCESS"

    def test_correction(self) -> None:
        assert RIGHT_ID.ART18_CORRECTION.value == "ART18_CORRECTION"

    def test_anonymization(self) -> None:
        assert RIGHT_ID.ART18_ANONYMIZATION.value == "ART18_ANONYMIZATION"

    def test_portability(self) -> None:
        assert RIGHT_ID.ART18_PORTABILITY.value == "ART18_PORTABILITY"

    def test_shared_parties(self) -> None:
        assert RIGHT_ID.ART18_SHARED_PARTIES.value == "ART18_SHARED_PARTIES"

    def test_no_consent(self) -> None:
        assert RIGHT_ID.ART18_NO_CONSENT.value == "ART18_NO_CONSENT"

    def test_consent_revoke(self) -> None:
        assert RIGHT_ID.ART18_CONSENT_REVOKE.value == "ART18_CONSENT_REVOKE"

    def test_opposition(self) -> None:
        assert RIGHT_ID.ART18_OPPOSITION.value == "ART18_OPPOSITION"

    def test_right_id_values_matches_enum(self) -> None:
        """RIGHT_ID_values frozenset contains exactly the 9 enum values."""
        assert RIGHT_ID_values == frozenset(r.value for r in RIGHT_ID)
        assert len(RIGHT_ID_values) == 9


# ---------------------------------------------------------------------------
# 2. Article18IntakeRequest construction and validation
# ---------------------------------------------------------------------------

class TestArticle18IntakeRequestValid:
    """Test valid Article18IntakeRequest construction."""

    def test_constructs_with_valid_fields(self) -> None:
        req = _make_minimal_request()
        assert req.request_id == "req-001"
        assert req.right_id == "ART18_CONFIRMATION"
        assert req.data_subject_id == "ds-001"
        assert req.identity_attestation == "verified"

    def test_response_deadline_is_15_days_after_submitted_at(self) -> None:
        submitted = "2026-04-16T10:00:00+00:00"
        req = _make_minimal_request(submitted_at=submitted)
        deadline = req.response_deadline()
        expected = "2026-05-01T10:00:00+00:00"
        assert deadline == expected

    def test_to_dict_contains_all_required_keys(self) -> None:
        req = _make_minimal_request()
        d = req.to_dict()
        assert d["request_id"] == "req-001"
        assert d["right_id"] == "ART18_CONFIRMATION"
        assert d["data_subject_id"] == "ds-001"
        assert d["system_id"] == "ai-system-001"
        assert d["identity_attestation"] == "verified"
        assert d["attested_by"] == "Data Subject"
        assert d["trace_id"] == "trace-001"
        assert "response_deadline" in d

    def test_right_id_all_nine_values_accepted(self) -> None:
        for right_id in RIGHT_ID_values:
            req = _make_minimal_request(right_id=right_id)
            assert req.right_id == right_id


class TestArticle18IntakeRequestValidation:
    """Test IntakeValidationError is raised on invalid construction."""

    def test_null_request_id_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(request_id="")
        assert "request_id" in str(exc.value)

    def test_whitespace_only_request_id_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(request_id="   ")
        assert "request_id" in str(exc.value)

    def test_null_right_id_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(right_id="")
        assert "right_id" in str(exc.value)

    def test_invalid_right_id_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(right_id="NOT_A_RIGHT")
        assert "NOT_A_RIGHT" in str(exc.value)

    def test_null_data_subject_id_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(data_subject_id="")
        assert "data_subject_id" in str(exc.value)

    def test_identity_attestation_pending_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(identity_attestation="pending")
        assert "verified" in str(exc.value)

    def test_identity_attestation_empty_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(identity_attestation="")
        assert "verified" in str(exc.value)

    def test_null_trace_id_in_causal_context_raises(self) -> None:
        with pytest.raises(IntakeValidationError) as exc:
            _make_minimal_request(trace_id="")
        assert "trace_id" in str(exc.value)


# ---------------------------------------------------------------------------
# 3. Article18EvidenceItem and Article18EvidencePack — frozen dataclasses
# ---------------------------------------------------------------------------

class TestArticle18EvidenceItem:
    """Test Article18EvidenceItem dataclass."""

    def test_constructs_with_valid_fields(self) -> None:
        item = _make_item()
        assert item.item_id == "item-001"
        assert item.evidence_type == "intake"
        assert item.redacted is False

    def test_to_dict_contains_all_required_keys(self) -> None:
        item = _make_item()
        d = item.to_dict()
        assert d["item_id"] == "item-001"
        assert d["evidence_type"] == "intake"
        assert d["description"] == "Evidence item item-001"
        assert d["content_ref"] == "ref/intake/001"
        assert d["generated_at"] == _FIXED_NOW
        assert d["validity_start"] == _FIXED_NOW
        assert d["validity_end"] == "2027-04-16T10:00:00+00:00"
        assert d["redacted"] is False

    def test_redacted_true_is_accepted(self) -> None:
        item = _make_item(redacted=True)
        assert item.redacted is True

    def test_invalid_evidence_type_raises(self) -> None:
        with pytest.raises(EvidenceAssemblyError) as exc:
            _make_item(evidence_type="not_a_type")
        assert "not_a_type" in str(exc.value)

    def test_null_item_id_raises(self) -> None:
        with pytest.raises(EvidenceAssemblyError) as exc:
            _make_item(item_id="")
        assert "item_id" in str(exc.value)

    def test_frozen_dataclass_is_immutable(self) -> None:
        item = _make_item()
        with pytest.raises(FrozenInstanceError):
            item.item_id = "changed"  # type: ignore[index]

    def test_all_evidence_types_accepted(self) -> None:
        valid_types = {
            "intake", "attestation", "record", "correction",
            "anonymization", "portability", "disclosure_log",
            "consent_record", "revocation", "opposition", "delivery_receipt",
            "processing_history", "source_systems", "third_party_recipient_list",
            "purpose_of_disclosure", "withdrawal_evidence", "assessment_record",
        }
        for ev_type in valid_types:
            item = _make_item(evidence_type=ev_type)
            assert item.evidence_type == ev_type


class TestArticle18EvidencePack:
    """Test Article18EvidencePack dataclass."""

    def test_constructs_with_valid_fields(self) -> None:
        items = (_make_item(),)
        pack = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
            consequence_owner="engineering",
            accountable_role="qa-tester",
            ownership_basis="WQ-UNI-212: Art.18 I confirmation — test",
            trace_id="trace-001",
        )
        assert pack.pack_id == "pack-001"
        assert pack.request_id == "req-001"
        assert pack.right_id == "ART18_CONFIRMATION"
        assert pack.assembled_by == "OBEXGATE"
        assert pack.consequence_owner == "engineering"
        assert pack.accountable_role == "qa-tester"
        assert pack.ownership_basis == "WQ-UNI-212: Art.18 I confirmation — test"
        assert pack.trace_id == "trace-001"

    def test_integrity_hash_is_computed(self) -> None:
        items = (_make_item(),)
        pack = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
        )
        assert pack.integrity_hash != ""
        assert len(pack.integrity_hash) == 64  # SHA256 hex

    def test_integrity_hash_is_deterministic(self) -> None:
        items = (_make_item(),)
        pack1 = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
        )
        pack2 = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
        )
        assert pack1.integrity_hash == pack2.integrity_hash

    def test_integrity_hash_changes_on_content_change(self) -> None:
        items1 = (_make_item(item_id="item-001"),)
        items2 = (_make_item(item_id="item-002"),)
        pack1 = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items1,
            assembled_at=_FIXED_NOW,
        )
        pack2 = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items2,
            assembled_at=_FIXED_NOW,
        )
        assert pack1.integrity_hash != pack2.integrity_hash

    def test_to_dict_contains_ownership_stamps(self) -> None:
        items = (_make_item(),)
        pack = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
            consequence_owner="engineering",
            accountable_role="qa-tester",
            ownership_basis="WQ-UNI-212: test",
            trace_id="trace-001",
        )
        d = pack.to_dict()
        assert d["consequence_owner"] == "engineering"
        assert d["accountable_role"] == "qa-tester"
        assert d["ownership_basis"] == "WQ-UNI-212: test"
        assert d["trace_id"] == "trace-001"
        assert d["assembled_by"] == "OBEXGATE"

    def test_frozen_dataclass_is_immutable(self) -> None:
        items = (_make_item(),)
        pack = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
        )
        with pytest.raises(FrozenInstanceError):
            pack.pack_id = "changed"  # type: ignore[index]

    def test_invalid_right_id_raises(self) -> None:
        items = (_make_item(),)
        with pytest.raises(EvidenceAssemblyError) as exc:
            Article18EvidencePack(
                pack_id="pack-001",
                request_id="req-001",
                right_id="NOT_A_RIGHT",
                system_id="ai-system-001",
                evidence_items=items,
                assembled_at=_FIXED_NOW,
            )
        assert "NOT_A_RIGHT" in str(exc.value)


# ---------------------------------------------------------------------------
# 4. assemble_evidence_pack
# ---------------------------------------------------------------------------

class TestAssembleEvidencePack:
    """Test the evidence pack assembly engine."""

    def test_assembles_pack_for_confirmation_right(self) -> None:
        items = _valid_items_for("ART18_CONFIRMATION")
        pack = assemble_evidence_pack(
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            consequence_owner=_VALID_ROLE,
            accountable_role=_VALID_ACCOUNTABLE_ROLE,
            ownership_basis="WQ-UNI-212: Art.18 I confirmation — test",
            trace_id="trace-001",
        )
        assert isinstance(pack, Article18EvidencePack)
        assert pack.request_id == "req-001"
        assert pack.right_id == "ART18_CONFIRMATION"
        assert pack.system_id == "ai-system-001"
        assert pack.pack_id != ""
        assert pack.integrity_hash != ""
        assert pack.consequence_owner == _VALID_ROLE
        assert pack.accountable_role == _VALID_ACCOUNTABLE_ROLE
        assert pack.trace_id == "trace-001"

    def test_assembles_pack_for_all_nine_rights(self) -> None:
        for right_id in RIGHT_ID_values:
            items = _valid_items_for(right_id)
            pack = assemble_evidence_pack(
                request_id=f"req-{right_id}",
                right_id=right_id,
                system_id="ai-system-001",
                evidence_items=items,
                consequence_owner=_VALID_ROLE,
                accountable_role=_VALID_ACCOUNTABLE_ROLE,
                ownership_basis=f"WQ-UNI-212: test for {right_id}",
                trace_id=f"trace-{right_id}",
            )
            assert pack.right_id == right_id
            assert pack.integrity_hash != ""

    def test_missing_required_evidence_type_raises(self) -> None:
        # ART18_ACCESS requires: intake, attestation, record, processing_history, source_systems
        # Provide only intake and attestation (missing record, processing_history, source_systems)
        items = [
            _make_item(item_id="intake-001", evidence_type="intake"),
            _make_item(item_id="attestation-001", evidence_type="attestation"),
        ]
        with pytest.raises(EvidenceAssemblyError) as exc:
            assemble_evidence_pack(
                request_id="req-001",
                right_id="ART18_ACCESS",
                system_id="ai-system-001",
                evidence_items=items,
                consequence_owner=_VALID_ROLE,
                accountable_role=_VALID_ACCOUNTABLE_ROLE,
                ownership_basis="WQ-UNI-212: test",
                trace_id="trace-001",
            )
        assert "missing" in str(exc.value)
        # Missing types include processing_history, record, source_systems
        msg = str(exc.value)
        assert "processing_history" in msg or "source_systems" in msg or "record" in msg

    def test_invalid_right_id_raises(self) -> None:
        items = [_make_item()]
        with pytest.raises(EvidenceAssemblyError) as exc:
            assemble_evidence_pack(
                request_id="req-001",
                right_id="NOT_A_RIGHT",
                system_id="ai-system-001",
                evidence_items=items,
                consequence_owner=_VALID_ROLE,
                accountable_role=_VALID_ACCOUNTABLE_ROLE,
                ownership_basis="WQ-UNI-212: test",
                trace_id="trace-001",
            )
        assert "NOT_A_RIGHT" in str(exc.value)

    def test_pack_id_can_be_overridden(self) -> None:
        items = _valid_items_for("ART18_CONFIRMATION")
        pack = assemble_evidence_pack(
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            consequence_owner=_VALID_ROLE,
            accountable_role=_VALID_ACCOUNTABLE_ROLE,
            ownership_basis="WQ-UNI-212: test",
            trace_id="trace-001",
            pack_id="custom-pack-id",
        )
        assert pack.pack_id == "custom-pack-id"


# ---------------------------------------------------------------------------
# 5. record_intake_acknowledgement
# ---------------------------------------------------------------------------

class TestRecordIntakeAcknowledgement:
    """Test record_intake_acknowledgement emits article18_intake_received."""

    def test_emits_event_with_correct_event_type(self) -> None:
        req = _make_minimal_request()
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert len(log.events) == 1
        assert log.events[0]["event_type"] == "article18_intake_received"

    def test_payload_contains_request_id(self) -> None:
        req = _make_minimal_request(request_id="req-test-042")
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert log.events[0]["payload"]["request_id"] == "req-test-042"

    def test_payload_contains_right_id(self) -> None:
        req = _make_minimal_request(right_id="ART18_ACCESS")
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert log.events[0]["payload"]["right_id"] == "ART18_ACCESS"

    def test_payload_contains_data_subject_id(self) -> None:
        req = _make_minimal_request(data_subject_id="ds-test-042")
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert log.events[0]["payload"]["data_subject_id"] == "ds-test-042"

    def test_payload_contains_system_id(self) -> None:
        req = _make_minimal_request()
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert "system_id" in log.events[0]["payload"]

    def test_payload_contains_response_deadline(self) -> None:
        submitted = "2026-04-16T10:00:00+00:00"
        req = _make_minimal_request(submitted_at=submitted)
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert "response_deadline" in log.events[0]["payload"]
        assert log.events[0]["payload"]["response_deadline"] == "2026-05-01T10:00:00+00:00"

    def test_payload_contains_acknowledged_at(self) -> None:
        req = _make_minimal_request()
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert "acknowledged_at" in log.events[0]["payload"]

    def test_trace_id_passed_to_event(self) -> None:
        req = _make_minimal_request(trace_id="trace-lgpd-042")
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert log.events[0]["trace_id"] == "trace-lgpd-042"

    def test_region_and_jurisdiction_default_to_br(self) -> None:
        req = _make_minimal_request()
        log = MockEventLog()
        record_intake_acknowledgement(req, log)
        assert log.events[0]["region"] == "BR"
        assert log.events[0]["jurisdiction"] == "BR"

    def test_custom_turn_number_and_sequence(self) -> None:
        req = _make_minimal_request()
        log = MockEventLog()
        record_intake_acknowledgement(req, log, turn_number=5, sequence=3)
        assert log.events[0]["turn_number"] == 5
        assert log.events[0]["sequence"] == 3

    def test_returns_event_id(self) -> None:
        req = _make_minimal_request()
        log = MockEventLog()
        event_id = record_intake_acknowledgement(req, log)
        assert isinstance(event_id, str)
        assert len(event_id) > 0


# ---------------------------------------------------------------------------
# 6. record_response_delivery
# ---------------------------------------------------------------------------

class TestRecordResponseDelivery:
    """Test record_response_delivery emits article18_response_delivered."""

    def test_emits_event_with_correct_event_type(self) -> None:
        log = MockEventLog()
        record_response_delivery(
            request_id="req-001",
            delivery_channel="email",
            delivered_by="Legal Compliance Lead",
            data_subject_acknowledged=True,
            trace_id="trace-001",
            event_log=log,
        )
        assert len(log.events) == 1
        assert log.events[0]["event_type"] == "article18_response_delivered"

    def test_payload_contains_request_id(self) -> None:
        log = MockEventLog()
        record_response_delivery(
            request_id="req-test-042",
            delivery_channel="portal",
            delivered_by="Legal Compliance Lead",
            data_subject_acknowledged=False,
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["request_id"] == "req-test-042"

    def test_payload_contains_delivery_channel(self) -> None:
        log = MockEventLog()
        record_response_delivery(
            request_id="req-001",
            delivery_channel="certified_mail",
            delivered_by="Legal Compliance Lead",
            data_subject_acknowledged=True,
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["delivery_channel"] == "certified_mail"

    def test_payload_contains_delivered_by(self) -> None:
        log = MockEventLog()
        record_response_delivery(
            request_id="req-001",
            delivery_channel="email",
            delivered_by="Data Protection Officer",
            data_subject_acknowledged=True,
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["delivered_by"] == "Data Protection Officer"

    def test_payload_contains_data_subject_acknowledged(self) -> None:
        log = MockEventLog()
        record_response_delivery(
            request_id="req-001",
            delivery_channel="email",
            delivered_by="Legal Compliance Lead",
            data_subject_acknowledged=True,
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["data_subject_acknowledged"] is True

    def test_invalid_delivery_channel_raises(self) -> None:
        log = MockEventLog()
        with pytest.raises(ValueError) as exc:
            record_response_delivery(
                request_id="req-001",
                delivery_channel="not_a_channel",
                delivered_by="Legal Compliance Lead",
                data_subject_acknowledged=True,
                trace_id="trace-001",
                event_log=log,
            )
        assert "not_a_channel" in str(exc.value)

    def test_returns_event_id(self) -> None:
        log = MockEventLog()
        event_id = record_response_delivery(
            request_id="req-001",
            delivery_channel="email",
            delivered_by="Legal Compliance Lead",
            data_subject_acknowledged=True,
            trace_id="trace-001",
            event_log=log,
        )
        assert isinstance(event_id, str)
        assert len(event_id) > 0


# ---------------------------------------------------------------------------
# 7. record_cross_border_routing
# ---------------------------------------------------------------------------

class TestRecordCrossBorderRouting:
    """Test record_cross_border_routing emits article18_cross_border_routing_required."""

    def test_emits_event_with_correct_event_type(self) -> None:
        log = MockEventLog()
        record_cross_border_routing(
            request_id="req-001",
            transfer_jurisdiction="US",
            adequacy_status="adequate",
            safeguard_applied="SCCs",
            safeguard_ref="ref/sccs/2026",
            trace_id="trace-001",
            event_log=log,
        )
        assert len(log.events) == 1
        assert log.events[0]["event_type"] == "article18_cross_border_routing_required"

    def test_payload_contains_request_id(self) -> None:
        log = MockEventLog()
        record_cross_border_routing(
            request_id="req-cross-042",
            transfer_jurisdiction="US",
            adequacy_status="adequate",
            safeguard_applied="SCCs",
            safeguard_ref="ref/sccs/2026",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["request_id"] == "req-cross-042"

    def test_payload_contains_transfer_jurisdiction(self) -> None:
        log = MockEventLog()
        record_cross_border_routing(
            request_id="req-001",
            transfer_jurisdiction="EU",
            adequacy_status="equivalent",
            safeguard_applied="BCRs",
            safeguard_ref="ref/bcrs/001",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["transfer_jurisdiction"] == "EU"

    def test_payload_contains_adequacy_status(self) -> None:
        log = MockEventLog()
        record_cross_border_routing(
            request_id="req-001",
            transfer_jurisdiction="US",
            adequacy_status="restricted",
            safeguard_applied="consent",
            safeguard_ref="ref/consent/001",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["adequacy_status"] == "restricted"

    def test_payload_contains_safeguard_applied(self) -> None:
        log = MockEventLog()
        record_cross_border_routing(
            request_id="req-001",
            transfer_jurisdiction="US",
            adequacy_status="adequate",
            safeguard_applied="BCRs",
            safeguard_ref="ref/bcrs/2026",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["safeguard_applied"] == "BCRs"

    def test_invalid_adequacy_status_raises(self) -> None:
        log = MockEventLog()
        with pytest.raises(ValueError) as exc:
            record_cross_border_routing(
                request_id="req-001",
                transfer_jurisdiction="XX",
                adequacy_status="invalid",
                safeguard_applied="SCCs",
                safeguard_ref="ref",
                trace_id="trace-001",
                event_log=log,
            )
        assert "invalid" in str(exc.value)

    def test_invalid_safeguard_applied_raises(self) -> None:
        log = MockEventLog()
        with pytest.raises(ValueError) as exc:
            record_cross_border_routing(
                request_id="req-001",
                transfer_jurisdiction="XX",
                adequacy_status="adequate",
                safeguard_applied="invalid",
                safeguard_ref="ref",
                trace_id="trace-001",
                event_log=log,
            )
        assert "invalid" in str(exc.value)

    def test_returns_event_id(self) -> None:
        log = MockEventLog()
        event_id = record_cross_border_routing(
            request_id="req-001",
            transfer_jurisdiction="US",
            adequacy_status="adequate",
            safeguard_applied="SCCs",
            safeguard_ref="ref/sccs/2026",
            trace_id="trace-001",
            event_log=log,
        )
        assert isinstance(event_id, str)
        assert len(event_id) > 0


# ---------------------------------------------------------------------------
# 8. record_transfer_prohibited
# ---------------------------------------------------------------------------

class TestRecordTransferProhibited:
    """Test record_transfer_prohibited emits article18_transfer_prohibited."""

    def test_emits_event_with_correct_event_type(self) -> None:
        log = MockEventLog()
        record_transfer_prohibited(
            request_id="req-001",
            transfer_jurisdiction="XX",
            prohibition_basis="LGPD Art. 33 prohibits transfer",
            alternative_delivery="on_premises",
            trace_id="trace-001",
            event_log=log,
        )
        assert len(log.events) == 1
        assert log.events[0]["event_type"] == "article18_transfer_prohibited"

    def test_payload_contains_request_id(self) -> None:
        log = MockEventLog()
        record_transfer_prohibited(
            request_id="req-proh-042",
            transfer_jurisdiction="XX",
            prohibition_basis="LGPD Art. 33",
            alternative_delivery="encrypted_physical_media",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["request_id"] == "req-proh-042"

    def test_payload_contains_transfer_jurisdiction(self) -> None:
        log = MockEventLog()
        record_transfer_prohibited(
            request_id="req-001",
            transfer_jurisdiction="KZ",
            prohibition_basis="No adequacy decision",
            alternative_delivery="on_premises",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["transfer_jurisdiction"] == "KZ"

    def test_payload_contains_prohibition_basis(self) -> None:
        log = MockEventLog()
        record_transfer_prohibited(
            request_id="req-001",
            transfer_jurisdiction="XX",
            prohibition_basis="LGPD Art. 33 — no adequacy",
            alternative_delivery="on_premises",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["prohibition_basis"] == "LGPD Art. 33 — no adequacy"

    def test_payload_contains_alternative_delivery(self) -> None:
        log = MockEventLog()
        record_transfer_prohibited(
            request_id="req-001",
            transfer_jurisdiction="XX",
            prohibition_basis="LGPD Art. 33",
            alternative_delivery="encrypted_physical_media",
            trace_id="trace-001",
            event_log=log,
        )
        assert log.events[0]["payload"]["alternative_delivery"] == "encrypted_physical_media"

    def test_invalid_alternative_delivery_raises(self) -> None:
        log = MockEventLog()
        with pytest.raises(ValueError) as exc:
            record_transfer_prohibited(
                request_id="req-001",
                transfer_jurisdiction="XX",
                prohibition_basis="LGPD Art. 33",
                alternative_delivery="email",
                trace_id="trace-001",
                event_log=log,
            )
        assert "email" in str(exc.value)

    def test_returns_event_id(self) -> None:
        log = MockEventLog()
        event_id = record_transfer_prohibited(
            request_id="req-001",
            transfer_jurisdiction="XX",
            prohibition_basis="LGPD Art. 33",
            alternative_delivery="on_premises",
            trace_id="trace-001",
            event_log=log,
        )
        assert isinstance(event_id, str)
        assert len(event_id) > 0


# ---------------------------------------------------------------------------
# 9. Hard lines — no delivery mechanism, no PII in evidence pack structure
# ---------------------------------------------------------------------------

class TestHardLinesNoDeliveryMechanism:
    """Verify OBEXGATE has no delivery mechanism — evidence assembly only."""

    def test_evidence_pack_has_no_delivery_channel_field(self) -> None:
        items = (_make_item(),)
        pack = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
        )
        d = pack.to_dict()
        # No delivery mechanism fields in the pack itself
        assert "delivery_channel" not in d
        assert "delivered_at" not in d
        assert "delivered_by" not in d
        assert "data_subject_acknowledged" not in d

    def test_evidence_item_has_no_pii_fields(self) -> None:
        item = _make_item()
        d = item.to_dict()
        pii_keywords = {"name", "email", "phone", "address", "ssn", "cpf", "pwd", "password"}
        for key in d:
            assert key.lower() not in pii_keywords, f"Found PII keyword in field: {key}"

    def test_evidence_pack_has_no_pii_fields(self) -> None:
        items = (_make_item(),)
        pack = Article18EvidencePack(
            pack_id="pack-001",
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            assembled_at=_FIXED_NOW,
            consequence_owner="engineering",
            accountable_role="qa-tester",
            ownership_basis="WQ-UNI-212: test",
            trace_id="trace-001",
        )
        d = pack.to_dict()
        pii_keywords = {"name", "email", "phone", "address", "ssn", "cpf", "pwd", "password"}
        for key in d:
            assert key.lower() not in pii_keywords, f"Found PII keyword in field: {key}"

    def test_intake_request_has_no_direct_pii_fields(self) -> None:
        # The data_subject_id is an opaque identifier, not PII
        req = _make_minimal_request(data_subject_id="ds-opaque-001")
        d = req.to_dict()
        pii_keywords = {"name", "email", "phone", "address", "ssn", "cpf", "pwd", "password"}
        for key in d:
            assert key.lower() not in pii_keywords, f"Found PII keyword in field: {key}"

    def test_consequence_owner_map_all_rights_present(self) -> None:
        """CONSEQUENCE_OWNER_MAP covers all nine rights with non-empty, non-speculative entries."""
        for right_id in RIGHT_ID_values:
            assert right_id in CONSEQUENCE_OWNER_MAP, f"Right {right_id} not in CONSEQUENCE_OWNER_MAP"
            owner, role, basis = CONSEQUENCE_OWNER_MAP[right_id]
            assert owner != "", f"Empty consequence_owner for {right_id}"
            assert role != "", f"Empty accountable_role for {right_id}"
            assert basis != "", f"Empty ownership_basis for {right_id}"
            speculative = {
                "derived from", "inferred", "assumed", "likely",
                "presumed", "probably", "default owner", "fallback", "submitter",
            }
            basis_lower = basis.lower()
            for pattern in speculative:
                assert pattern not in basis_lower, f"Speculative language '{pattern}' in ownership_basis for {right_id}"

    def test_assembled_by_is_always_obexgate(self) -> None:
        items = _valid_items_for("ART18_CONFIRMATION")
        pack = assemble_evidence_pack(
            request_id="req-001",
            right_id="ART18_CONFIRMATION",
            system_id="ai-system-001",
            evidence_items=items,
            consequence_owner=_VALID_ROLE,
            accountable_role=_VALID_ACCOUNTABLE_ROLE,
            ownership_basis="WQ-UNI-212: test",
            trace_id="trace-001",
        )
        assert pack.assembled_by == "OBEXGATE"

    def test_default_response_window_is_15_days(self) -> None:
        assert DEFAULT_RESPONSE_WINDOW_DAYS == 15

    def test_response_channels_are_customer_facing_only(self) -> None:
        """RESPONSE_CHANNELS represent customer-side delivery, not OBEXGATE."""
        assert RESPONSE_CHANNELS == frozenset({
            "email", "portal", "written", "certified_mail",
        })
        # OBEXGATE itself is not a channel
        assert "obexgate" not in RESPONSE_CHANNELS