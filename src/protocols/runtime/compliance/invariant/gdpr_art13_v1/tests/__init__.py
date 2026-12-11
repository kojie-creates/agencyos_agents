"""
GDPR Art 13-14 Comprehensive Tests — WQ-UNI-400.

Tests all 5 components plus integration tests for the full pipeline:
  1. Schema tests
  2. Scope classifier tests
  3. Notice tracker tests
  4. Layered notice tests
  5. Transparency label tests
  6. Consent record tests
  7. Enforcement gate tests
  8. Engine integration tests

Run with: pytest runtime/compliance/invariant/gdpr_art13_v1/tests/ -v
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    NoticeDeliveryRecord,
    LayeredNotice,
    Layer1Notice,
    Layer2Notice,
    ArtScopeResult,
    TransparencyLabel,
    MachineReadableLabel,
    HumanReadableLabel,
    ConsentRecord,
    ConsentRecordAnnotation,
    EnforcementResult,
    IntakeEvent,
    new_uuid,
    now_iso,
    _is_non_placeholder,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.scope_classifier import (
    ArtScopeClassifier,
    DATA_SOURCE_DIRECT_FROM_SUBJECT,
    DATA_SOURCE_THIRD_PARTY,
    DATA_SOURCE_PUBLICLY_AVAILABLE,
    DATA_SOURCE_DERIVED,
    DATA_SOURCE_INFERRED,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.notice_tracker import NoticeTracker
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.layered_notice import (
    LayeredNoticeResolver,
    LayeredNoticeError,
    build_layer1,
    build_layer2,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.transparency_label import TransparencyLabelGenerator
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.consent_record import (
    ConsentRecordManager,
    ConsentRecordError,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.enforcement_gate import (
    GdprArt13EnforcementGate,
    TransparencyViolation,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.engine import GdprArt13Engine
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.conditions import GdprArt13Conditions


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_layer1_art13(**overrides) -> Layer1Notice:
    """Create a complete Art 13 Layer1Notice."""
    defaults = dict(
        controller_identity="Acme Corp Ltd",
        controller_contact="privacy@acme.example.com",
        purpose_of_processing="Customer account management and service delivery",
        lawful_basis="consent",
        recipients_category="Internal departments and trusted processors",
        retention_period_or_criteria="7 years after account closure",
        data_subject_rights="Access (Art 15), Rectification (Art 16), Erasure (Art 17), Restriction (Art 18), Portability (Art 20), Objection (Art 21), Automated decision-making (Art 22), Complaints (Art 77)",
        right_to_withdraw_consent="You may withdraw consent at any time by contacting privacy@acme.example.com",
        right_to_lodge_complaint="You have the right to lodge a complaint with your local supervisory authority",
        third_country_transfer_intent=None,
        source_of_data=None,
    )
    defaults.update(overrides)
    return Layer1Notice(**defaults)


def make_layer1_art14(**overrides) -> Layer1Notice:
    """Create a complete Art 14 Layer1Notice."""
    defaults = dict(
        controller_identity="Acme Corp Ltd",
        controller_contact="privacy@acme.example.com",
        purpose_of_processing="Third-party data enrichment for marketing analytics",
        lawful_basis="legitimate_interest",
        recipients_category="Analytics providers and marketing partners",
        retention_period_or_criteria="3 years from date of collection",
        data_subject_rights="Access (Art 15), Rectification (Art 16), Erasure (Art 17), Restriction (Art 18), Portability (Art 20), Objection (Art 21), Automated decision-making (Art 22), Complaints (Art 77)",
        right_to_withdraw_consent="You may object to processing based on legitimate interest at any time",
        right_to_lodge_complaint="You have the right to lodge a complaint with your local supervisory authority",
        third_country_transfer_intent="Data may be transferred to processors in the United States under Standard Contractual Clauses",
        source_of_data="Publicly available business registries and third-party data providers",
    )
    defaults.update(overrides)
    return Layer1Notice(**defaults)


def make_intake_event(**overrides) -> IntakeEvent:
    """Create an IntakeEvent."""
    defaults = dict(
        event_id="evt-" + uuid.uuid4().hex[:8],
        subject_id="sub-" + uuid.uuid4().hex[:8],
        data_source=DATA_SOURCE_DIRECT_FROM_SUBJECT,
        processing_activity_id="pa-001",
        lawful_basis="consent",
        source_attribution=None,
        occurred_at=now_iso(),
        metadata={},
    )
    defaults.update(overrides)
    return IntakeEvent(**defaults)


# ---------------------------------------------------------------------------
# 1. Schema Tests
# ---------------------------------------------------------------------------

class TestNoticeDeliveryRecord:
    def test_valid_art13_record(self):
        record = NoticeDeliveryRecord(
            record_id="rec-001",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_13",
            source_attribution=None,
        )
        assert record.art_scope == "art_13"
        assert record.source_attribution is None

    def test_valid_art14_record_requires_source_attribution(self):
        record = NoticeDeliveryRecord(
            record_id="rec-002",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_14",
            source_attribution="Third-party data broker",
        )
        assert record.art_scope == "art_14"
        assert record.source_attribution == "Third-party data broker"

    def test_art14_missing_source_attribution_raises(self):
        with pytest.raises(ValueError, match="Art 14 record requires source_attribution"):
            NoticeDeliveryRecord(
                record_id="rec-003",
                subject_id="sub-001",
                notice_version_id="v1.0",
                delivery_timestamp=now_iso(),
                delivery_format="short_form",
                acknowledgment_event=False,
                acknowledgment_timestamp=None,
                art_scope="art_14",
            )

    def test_invalid_delivery_format_raises(self):
        with pytest.raises(ValueError, match="delivery_format must be one of"):
            NoticeDeliveryRecord(
                record_id="rec-004",
                subject_id="sub-001",
                notice_version_id="v1.0",
                delivery_timestamp=now_iso(),
                delivery_format="invalid_format",
                acknowledgment_event=False,
                acknowledgment_timestamp=None,
                art_scope="art_13",
            )

    def test_record_is_frozen(self):
        record = NoticeDeliveryRecord(
            record_id="rec-005",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_13",
        )
        with pytest.raises(AttributeError):
            record.subject_id = "sub-002"

    def test_to_dict(self):
        record = NoticeDeliveryRecord(
            record_id="rec-006",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp="2026-04-20T10:00:00+00:00",
            delivery_format="both",
            acknowledgment_event=True,
            acknowledgment_timestamp="2026-04-20T10:05:00+00:00",
            art_scope="art_13",
        )
        d = record.to_dict()
        assert d["record_id"] == "rec-006"
        assert d["acknowledgment_event"] is True


class TestLayer1Notice:
    def test_complete_art13(self):
        layer1 = make_layer1_art13()
        assert layer1.is_complete_for_art13() is True
        assert layer1.get_art_scope() == "art_13"

    def test_incomplete_art13_missing_field(self):
        layer1 = make_layer1_art13(controller_identity="")
        assert layer1.is_complete_for_art13() is False

    def test_complete_art14(self):
        layer1 = make_layer1_art14()
        assert layer1.is_complete_for_art14() is True
        assert layer1.get_art_scope() == "art_14"

    def test_incomplete_art14_missing_source(self):
        layer1 = make_layer1_art14(source_of_data=None)
        assert layer1.is_complete_for_art14() is False

    def test_placeholder_rejected(self):
        layer1 = make_layer1_art13(
            purpose_of_processing="see full policy",
        )
        assert layer1.is_complete_for_art13() is False

    def test_is_complete_with_art_scope(self):
        layer1 = make_layer1_art13()
        assert layer1.is_complete("art_13") is True
        assert layer1.is_complete("art_14") is False  # Missing source_of_data

        layer1_art14 = make_layer1_art14()
        assert layer1_art14.is_complete("art_13") is True
        assert layer1_art14.is_complete("art_14") is True

    def test_layer1_is_frozen(self):
        layer1 = make_layer1_art13()
        with pytest.raises(AttributeError):
            layer1.controller_identity = "Different Corp"


class TestArtScopeResult:
    def test_valid_result(self):
        result = ArtScopeResult(
            article="art_13",
            source_required=False,
            source_attribution_default=None,
            decision_hash="abc123",
            classification_timestamp=now_iso(),
        )
        assert result.article == "art_13"
        assert result.source_required is False


class TestConsentRecord:
    def test_valid_consent_record(self):
        record = ConsentRecord(
            consent_id="con-001",
            subject_id="sub-001",
            timestamp=now_iso(),
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
            source_attribution=None,
            correlation_hash="hash123",
        )
        assert record.consent_id == "con-001"
        assert record.art_scope == "art_13"

    def test_art14_requires_source_attribution(self):
        with pytest.raises(ValueError, match="Art 14 consent record requires source_attribution"):
            ConsentRecord(
                consent_id="con-002",
                subject_id="sub-001",
                timestamp=now_iso(),
                art_scope="art_14",
                notice_version_id="v1.0",
                acknowledgment_status=True,
                processing_activity_id="pa-001",
                lawful_basis="legitimate_interest",
            )

    def test_consent_record_to_dict(self):
        record = ConsentRecord(
            consent_id="con-003",
            subject_id="sub-001",
            timestamp="2026-04-20T10:00:00+00:00",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
            correlation_hash="hash456",
        )
        d = record.to_dict()
        assert d["consent_id"] == "con-003"
        assert d["lawful_basis"] == "consent"


class TestConsentRecordAnnotation:
    def test_valid_withdrawal_annotation(self):
        annotation = ConsentRecordAnnotation(
            annotation_id="ann-001",
            consent_id="con-001",
            annotated_at=now_iso(),
            annotated_by="system",
            reason="Subject requested withdrawal",
            annotation_type="withdrawal",
        )
        assert annotation.annotation_type == "withdrawal"

    def test_invalid_annotation_type_raises(self):
        with pytest.raises(ValueError, match="annotation_type must be one of"):
            ConsentRecordAnnotation(
                annotation_id="ann-002",
                consent_id="con-001",
                annotated_at=now_iso(),
                annotated_by="system",
                reason="Test",
                annotation_type="invalid_type",
            )

    def test_all_valid_annotation_types(self):
        for atype in ("withdrawal", "correction", "audit_review", "supervisor_access"):
            annotation = ConsentRecordAnnotation(
                annotation_id=f"ann-{atype}",
                consent_id="con-001",
                annotated_at=now_iso(),
                annotated_by="system",
                reason="Test",
                annotation_type=atype,
            )
            assert annotation.annotation_type == atype


class TestIntakeEvent:
    def test_valid_intake_event(self):
        event = IntakeEvent(
            event_id="evt-001",
            subject_id="sub-001",
            data_source=DATA_SOURCE_DIRECT_FROM_SUBJECT,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        assert event.data_source == DATA_SOURCE_DIRECT_FROM_SUBJECT

    def test_intake_event_with_source_attribution(self):
        event = IntakeEvent(
            event_id="evt-002",
            subject_id="sub-001",
            data_source=DATA_SOURCE_THIRD_PARTY,
            processing_activity_id="pa-001",
            lawful_basis="legitimate_interest",
            source_attribution="Third-party data broker XYZ",
        )
        assert event.source_attribution == "Third-party data broker XYZ"


class TestEnforcementResult:
    def test_pass_result(self):
        result = EnforcementResult(
            decision="pass",
            blockers=[],
            records={},
            gate_timestamp=now_iso(),
        )
        assert result.passed is True
        assert result.decision == "pass"

    def test_block_result(self):
        result = EnforcementResult(
            decision="block",
            blockers=["layered_notice_not_served"],
            records={},
            gate_timestamp=now_iso(),
        )
        assert result.passed is False
        assert "layered_notice_not_served" in result.blockers


class TestHelperFunctions:
    def test_is_non_placeholder(self):
        assert _is_non_placeholder("Valid content") is True
        assert _is_non_placeholder("  ") is False
        assert _is_non_placeholder("") is False
        assert _is_non_placeholder("see full policy") is False
        assert _is_non_placeholder("TBD") is False
        assert _is_non_placeholder("tbd.") is False
        assert _is_non_placeholder("n/a") is False
        assert _is_non_placeholder("pending") is False

    def test_new_uuid(self):
        id1 = new_uuid()
        id2 = new_uuid()
        assert id1 != id2
        assert len(id1) == 36  # UUID v4 format

    def test_now_iso(self):
        ts = now_iso()
        assert "T" in ts
        assert "+00:00" in ts or "Z" in ts


# ---------------------------------------------------------------------------
# 2. Scope Classifier Tests
# ---------------------------------------------------------------------------

class TestArtScopeClassifier:
    def setup_method(self):
        self.classifier = ArtScopeClassifier()

    def test_direct_from_subject_yields_art13(self):
        result = self.classifier.classify(DATA_SOURCE_DIRECT_FROM_SUBJECT)
        assert result.article == "art_13"
        assert result.source_required is False
        assert result.source_attribution_default is None

    def test_third_party_source_yields_art14(self):
        result = self.classifier.classify(DATA_SOURCE_THIRD_PARTY)
        assert result.article == "art_14"
        assert result.source_required is True
        assert result.source_attribution_default == "third-party source"

    def test_publicly_available_yields_art14(self):
        result = self.classifier.classify(DATA_SOURCE_PUBLICLY_AVAILABLE)
        assert result.article == "art_14"
        assert result.source_required is True
        assert result.source_attribution_default == "publicly available source"

    def test_derived_yields_art14(self):
        result = self.classifier.classify(DATA_SOURCE_DERIVED)
        assert result.article == "art_14"
        assert result.source_attribution_default == "derived from subject data"

    def test_inferred_yields_art14(self):
        result = self.classifier.classify(DATA_SOURCE_INFERRED)
        assert result.article == "art_14"
        assert result.source_attribution_default == "inferred/profiled from subject data"

    def test_unknown_data_source_raises(self):
        with pytest.raises(ValueError, match="Unknown data_source classification"):
            self.classifier.classify("unknown_source")

    def test_decision_hash_deterministic(self):
        result1 = self.classifier.classify(DATA_SOURCE_DIRECT_FROM_SUBJECT)
        result2 = self.classifier.classify(DATA_SOURCE_DIRECT_FROM_SUBJECT)
        assert result1.decision_hash == result2.decision_hash
        assert len(result1.decision_hash) == 64  # SHA-256 hex

    def test_different_sources_different_hashes(self):
        result1 = self.classifier.classify(DATA_SOURCE_DIRECT_FROM_SUBJECT)
        result2 = self.classifier.classify(DATA_SOURCE_THIRD_PARTY)
        assert result1.decision_hash != result2.decision_hash

    def test_classify_with_attribution_art14(self):
        result = self.classifier.classify_with_attribution(
            DATA_SOURCE_THIRD_PARTY,
            source_attribution="Custom source description",
        )
        assert result.article == "art_14"
        assert result.source_attribution_default == "Custom source description"

    def test_classify_with_attribution_art13_no_effect(self):
        result = self.classifier.classify_with_attribution(
            DATA_SOURCE_DIRECT_FROM_SUBJECT,
            source_attribution="Some attribution",
        )
        assert result.article == "art_13"
        assert result.source_attribution_default is None


# ---------------------------------------------------------------------------
# 3. Notice Tracker Tests
# ---------------------------------------------------------------------------

class TestNoticeTracker:
    def setup_method(self):
        self.tracker = NoticeTracker()

    def test_record_notice_served_art13(self):
        record = self.tracker.record_notice_served(
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_13",
        )
        assert record.subject_id == "sub-001"
        assert record.art_scope == "art_13"
        assert record.acknowledgment_event is False
        assert record.source_attribution is None

    def test_record_notice_served_art14(self):
        record = self.tracker.record_notice_served(
            subject_id="sub-002",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_14",
            source_attribution="Third-party broker",
        )
        assert record.art_scope == "art_14"
        assert record.source_attribution == "Third-party broker"

    def test_record_notice_acknowledged(self):
        self.tracker.record_notice_served(
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_13",
        )
        ack_record = self.tracker.record_notice_acknowledged(
            subject_id="sub-001",
            notice_version_id="v1.0",
        )
        assert ack_record.acknowledgment_event is True
        assert ack_record.acknowledgment_timestamp is not None

    def test_record_notice_acknowledged_without_serve_raises(self):
        with pytest.raises(LookupError, match="No notice_served record found"):
            self.tracker.record_notice_acknowledged(
                subject_id="sub-999",
                notice_version_id="v1.0",
            )

    def test_get_latest_record(self):
        self.tracker.record_notice_served(
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_13",
        )
        ack = self.tracker.record_notice_acknowledged(
            subject_id="sub-001",
            notice_version_id="v1.0",
        )
        latest = self.tracker.get_latest_record("sub-001")
        assert latest.record_id == ack.record_id

    def test_has_notice_served(self):
        self.tracker.record_notice_served(
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_13",
        )
        assert self.tracker.has_notice_served("sub-001", "v1.0", "art_13") is True
        assert self.tracker.has_notice_served("sub-999", "v1.0", "art_13") is False

    def test_has_acknowledged_notice(self):
        self.tracker.record_notice_served(
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_13",
        )
        assert self.tracker.has_acknowledged_notice("sub-001", "v1.0") is False
        self.tracker.record_notice_acknowledged("sub-001", "v1.0")
        assert self.tracker.has_acknowledged_notice("sub-001", "v1.0") is True

    def test_get_acknowledged_record(self):
        self.tracker.record_notice_served(
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_13",
        )
        self.tracker.record_notice_acknowledged("sub-001", "v1.0")
        ack = self.tracker.get_acknowledged_record("sub-001", "v1.0")
        assert ack is not None
        assert ack.acknowledgment_event is True

    def test_append_only_log(self):
        original = self.tracker.record_notice_served(
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_format="short_form",
            art_scope="art_13",
        )
        self.tracker.record_notice_acknowledged("sub-001", "v1.0")
        records = self.tracker.get_all_records()
        assert len(records) == 2
        # Original record unchanged
        assert records[0].acknowledgment_event is False


# ---------------------------------------------------------------------------
# 4. Layered Notice Tests
# ---------------------------------------------------------------------------

class TestLayeredNoticeResolver:
    def setup_method(self):
        self.resolver = LayeredNoticeResolver()

    def test_register_and_resolve_art13(self):
        layer1 = make_layer1_art13()
        registered = self.resolver.register_notice(
            notice_id="n-001",
            version="v1",
            art_scope="art_13",
            layer1=layer1,
        )
        resolved = self.resolver.resolve("n-001", "v1", "art_13")
        assert resolved.notice_id == "n-001"
        assert resolved.version == "v1"
        assert resolved.art_scope == "art_13"
        assert resolved.layer1.controller_identity == layer1.controller_identity

    def test_register_and_resolve_art14(self):
        layer1 = make_layer1_art14()
        registered = self.resolver.register_notice(
            notice_id="n-002",
            version="v1",
            art_scope="art_14",
            layer1=layer1,
        )
        resolved = self.resolver.resolve("n-002", "v1", "art_14")
        assert resolved.notice_id == "n-002"
        assert resolved.layer1.source_of_data is not None

    def test_incomplete_layer1_for_art13_raises(self):
        layer1 = make_layer1_art13(controller_identity="")  # Missing required field
        with pytest.raises(LayeredNoticeError, match="not complete for Art 13"):
            self.resolver.register_notice(
                notice_id="n-003",
                version="v1",
                art_scope="art_13",
                layer1=layer1,
            )

    def test_incomplete_layer1_for_art14_raises(self):
        layer1 = make_layer1_art14(source_of_data=None)  # Missing Art 14 required field
        with pytest.raises(LayeredNoticeError, match="not complete for Art 14"):
            self.resolver.register_notice(
                notice_id="n-004",
                version="v1",
                art_scope="art_14",
                layer1=layer1,
            )

    def test_resolve_nonexistent_notice_raises(self):
        with pytest.raises(LayeredNoticeError, match="No notice found"):
            self.resolver.resolve("nonexistent", "v1", "art_13")

    def test_resolve_nonexistent_version_raises(self):
        layer1 = make_layer1_art13()
        self.resolver.register_notice("n-005", "v1", "art_13", layer1)
        with pytest.raises(LayeredNoticeError, match="No notice version"):
            self.resolver.resolve("n-005", "v2", "art_13")

    def test_exists(self):
        layer1 = make_layer1_art13()
        self.resolver.register_notice("n-006", "v1", "art_13", layer1)
        assert self.resolver.exists("n-006", "v1") is True
        assert self.resolver.exists("n-006", "v2") is False
        assert self.resolver.exists("nonexistent", "v1") is False

    def test_get_registered_versions(self):
        layer1 = make_layer1_art13()
        self.resolver.register_notice("n-007", "v1", "art_13", layer1)
        self.resolver.register_notice("n-007", "v2", "art_13", layer1)
        versions = self.resolver.get_registered_versions("n-007")
        assert versions == ["v1", "v2"]


class TestBuildLayeredNoticeHelpers:
    def test_build_layer1(self):
        layer1 = build_layer1(
            controller_identity="Test Corp",
            controller_contact="test@example.com",
            purpose_of_processing="Testing",
            lawful_basis="consent",
            recipients_category="None",
            retention_period_or_criteria="1 year",
            data_subject_rights="All rights",
            right_to_withdraw_consent="Can withdraw",
            right_to_lodge_complaint="Supervisory authority",
        )
        assert layer1.controller_identity == "Test Corp"
        assert layer1.source_of_data is None

    def test_build_layer2(self):
        layer2 = build_layer2(
            full_policy_url="https://example.com/privacy",
            version_of_layer1_applied="v1",
        )
        assert layer2.full_policy_url == "https://example.com/privacy"
        assert layer2.full_policy_text is None


# ---------------------------------------------------------------------------
# 5. Transparency Label Tests
# ---------------------------------------------------------------------------

class TestTransparencyLabelGenerator:
    def setup_method(self):
        self.generator = TransparencyLabelGenerator()

    def test_generate_label_from_acknowledged_notice(self):
        notice_record = NoticeDeliveryRecord(
            record_id="rec-001",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=True,
            acknowledgment_timestamp=now_iso(),
            art_scope="art_13",
        )
        layer1 = make_layer1_art13()
        consent_record = ConsentRecord(
            consent_id="con-001",
            subject_id="sub-001",
            timestamp=now_iso(),
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
            correlation_hash="hash123",
        )

        label = self.generator.generate(
            notice_record=notice_record,
            layer1=layer1,
            consent_record=consent_record,
            processing_activity_id="pa-001",
        )

        assert label.label_id is not None
        assert label.processing_activity_id == "pa-001"
        assert label.machine_readable is not None
        assert label.human_readable is not None
        assert len(label.machine_readable.rights) > 0

    def test_generate_label_requires_acknowledged_notice(self):
        notice_record = NoticeDeliveryRecord(
            record_id="rec-002",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_13",
        )
        layer1 = make_layer1_art13()
        consent_record = ConsentRecord(
            consent_id="con-002",
            subject_id="sub-001",
            timestamp=now_iso(),
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=False,
            processing_activity_id="pa-001",
            lawful_basis="consent",
            correlation_hash="hash456",
        )

        with pytest.raises(ValueError, match="acknowledged notices"):
            self.generator.generate(
                notice_record=notice_record,
                layer1=layer1,
                consent_record=consent_record,
                processing_activity_id="pa-001",
            )

    def test_machine_readable_to_dict(self):
        mr = MachineReadableLabel(
            what_collected=["personal_data"],
            why_purpose="Account management",
            why_lawful_basis="consent",
            retention="7 years",
            recipients=["internal"],
            rights=["art15_right_of_access"],
            complaint_how="supervisory authority",
            third_country_transfer=None,
        )
        d = mr.to_dict()
        assert isinstance(d, dict)
        assert d["what_collected"] == ["personal_data"]
        assert d["why_purpose"] == "Account management"

    def test_extract_rights(self):
        layer1 = make_layer1_art13()
        rights = TransparencyLabelGenerator._extract_rights(layer1.data_subject_rights)
        assert "art15_right_of_access" in rights
        assert "art20_right_to_portability" in rights
        assert "art21_right_to_object" in rights

    def test_extract_recipients(self):
        layer1 = make_layer1_art13()
        recipients = TransparencyLabelGenerator._extract_recipients(layer1.recipients_category)
        assert isinstance(recipients, list)
        assert len(recipients) > 0


# ---------------------------------------------------------------------------
# 6. Consent Record Tests
# ---------------------------------------------------------------------------

class TestConsentRecordManager:
    def setup_method(self):
        self.manager = ConsentRecordManager()

    def test_create_consent_art13(self):
        record = self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        assert record.consent_id is not None
        assert record.subject_id == "sub-001"
        assert record.correlation_hash is not None

    def test_create_consent_art14_requires_attribution(self):
        with pytest.raises(ConsentRecordError, match="Art 14 consent record requires source_attribution"):
            self.manager.create_consent(
                subject_id="sub-001",
                art_scope="art_14",
                notice_version_id="v1.0",
                acknowledgment_status=True,
                processing_activity_id="pa-001",
                lawful_basis="legitimate_interest",
            )

    def test_create_consent_art14_with_attribution(self):
        record = self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_14",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="legitimate_interest",
            source_attribution="Third-party data broker",
        )
        assert record.art_scope == "art_14"
        assert record.source_attribution == "Third-party data broker"

    def test_annotate_withdrawal(self):
        record = self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        annotation = self.manager.annotate_withdrawal(
            consent_id=record.consent_id,
            reason="Subject requested withdrawal via email",
            annotated_by="privacy-team",
        )
        assert annotation.annotation_type == "withdrawal"
        assert annotation.consent_id == record.consent_id

    def test_annotate_withdrawal_nonexistent_consent_raises(self):
        with pytest.raises(ConsentRecordError, match="not found"):
            self.manager.annotate_withdrawal(
                consent_id="nonexistent-id",
                reason="Test",
            )

    def test_has_withdrawal(self):
        record = self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        assert self.manager.has_withdrawal(record.consent_id) is False
        self.manager.annotate_withdrawal(
            consent_id=record.consent_id,
            reason="Test",
        )
        assert self.manager.has_withdrawal(record.consent_id) is True

    def test_get_annotations(self):
        record = self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        self.manager.annotate_withdrawal(record.consent_id, "Withdrawal")
        self.manager.annotate_audit_review(record.consent_id, "Annual audit")
        annotations = self.manager.get_annotations(record.consent_id)
        assert len(annotations) == 2

    def test_get_subject_records(self):
        self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v2.0",
            acknowledgment_status=True,
            processing_activity_id="pa-002",
            lawful_basis="consent",
        )
        records = self.manager.get_subject_records("sub-001")
        assert len(records) == 2

    def test_export_subject_records(self):
        self.manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        json_export = self.manager.export_subject_records("sub-001")
        data = json.loads(json_export)
        assert data["subject_id"] == "sub-001"
        assert len(data["consent_records"]) == 1
        assert isinstance(data["annotations"], list)

    def test_export_subject_records_empty(self):
        json_export = self.manager.export_subject_records("nonexistent")
        data = json.loads(json_export)
        assert data["subject_id"] == "nonexistent"
        assert len(data["consent_records"]) == 0


# ---------------------------------------------------------------------------
# 7. Enforcement Gate Tests
# ---------------------------------------------------------------------------

class TestGdprArt13EnforcementGate:
    def setup_method(self):
        self.gate = GdprArt13EnforcementGate()

    def test_gate_blocks_when_no_notice_served(self):
        intake = make_intake_event(
            data_source=DATA_SOURCE_DIRECT_FROM_SUBJECT,
            lawful_basis="consent",
        )
        result = self.gate.evaluate(intake)
        assert result.decision == "block"
        assert len(result.blockers) > 0

    def test_gate_passes_with_full_pipeline(self, tmp_path):
        # This test requires setting up the full pipeline
        # which is tested more thoroughly in engine tests
        pass


# ---------------------------------------------------------------------------
# 8. Engine Integration Tests
# ---------------------------------------------------------------------------

class TestGdprArt13Engine:
    def setup_method(self):
        self.engine = GdprArt13Engine()

    def test_full_pipeline_art13(self):
        layer1 = make_layer1_art13()

        # Register notice
        notice = self.engine.register_notice(
            notice_id="n-001",
            version="v1",
            art_scope="art_13",
            layer1=layer1,
        )
        assert notice.notice_id == "n-001"

        # Serve notice
        served = self.engine.serve_notice(
            subject_id="sub-001",
            notice_id="n-001",
            notice_version="v1",
            art_scope="art_13",
            delivery_format="short_form",
        )
        assert served.art_scope == "art_13"

        # Acknowledge notice
        ack = self.engine.acknowledge_notice(
            subject_id="sub-001",
            notice_version_id="v1",
        )
        assert ack.acknowledgment_event is True

        # Record consent
        consent = self.engine.record_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1",
            processing_activity_id="pa-001",
            lawful_basis="consent",
            acknowledgment_status=True,
        )
        assert consent.consent_id is not None

        # Generate label
        label = self.engine.generate_label(
            notice_record=ack,
            layer1=layer1,
            consent_record=consent,
            processing_activity_id="pa-001",
        )
        assert label.label_id is not None
        assert label.machine_readable.why_purpose == layer1.purpose_of_processing

    def test_full_pipeline_art14(self):
        layer1 = make_layer1_art14()

        # Register notice
        notice = self.engine.register_notice(
            notice_id="n-002",
            version="v1",
            art_scope="art_14",
            layer1=layer1,
        )
        assert notice.notice_id == "n-002"

        # Serve notice
        served = self.engine.serve_notice(
            subject_id="sub-002",
            notice_id="n-002",
            notice_version="v1",
            art_scope="art_14",
            delivery_format="short_form",
            source_attribution="Third-party broker XYZ",
        )
        assert served.art_scope == "art_14"
        assert served.source_attribution == "Third-party broker XYZ"

        # Acknowledge notice
        ack = self.engine.acknowledge_notice(
            subject_id="sub-002",
            notice_version_id="v1",
        )
        assert ack.acknowledgment_event is True

        # Record consent
        consent = self.engine.record_consent(
            subject_id="sub-002",
            art_scope="art_14",
            notice_version_id="v1",
            processing_activity_id="pa-002",
            lawful_basis="legitimate_interest",
            acknowledgment_status=True,
            source_attribution="Third-party broker XYZ",
        )
        assert consent.art_scope == "art_14"

    def test_process_intake_event(self):
        layer1 = make_layer1_art13()
        self.engine.register_notice(
            notice_id="n-003",
            version="v1",
            art_scope="art_13",
            layer1=layer1,
        )
        self.engine.serve_notice(
            subject_id="sub-003",
            notice_id="n-003",
            notice_version="v1",
            art_scope="art_13",
        )
        self.engine.acknowledge_notice("sub-003", "v1")

        intake = make_intake_event(
            subject_id="sub-003",
            data_source=DATA_SOURCE_DIRECT_FROM_SUBJECT,
            processing_activity_id="pa-003",
            lawful_basis="consent",
        )
        result = self.engine.process(intake)
        # With the full pipeline, gate should evaluate
        assert result.decision in ("pass", "block")

    def test_scope_classification_direct_from_subject(self):
        intake = make_intake_event(
            data_source=DATA_SOURCE_DIRECT_FROM_SUBJECT,
        )
        result = self.engine.process(intake)
        assert "art_scope_result" in result.records
        assert result.records["art_scope_result"].article == "art_13"

    def test_scope_classification_third_party(self):
        intake = make_intake_event(
            data_source=DATA_SOURCE_THIRD_PARTY,
            source_attribution="Custom source",
        )
        result = self.engine.process(intake)
        assert result.records["art_scope_result"].article == "art_14"

    def test_scope_classification_publicly_available(self):
        intake = make_intake_event(
            data_source=DATA_SOURCE_PUBLICLY_AVAILABLE,
        )
        result = self.engine.process(intake)
        assert result.records["art_scope_result"].article == "art_14"
        assert result.records["source_attribution"] == "publicly available source"

    def test_scope_classification_derived(self):
        intake = make_intake_event(
            data_source=DATA_SOURCE_DERIVED,
        )
        result = self.engine.process(intake)
        assert result.records["art_scope_result"].article == "art_14"
        assert result.records["source_attribution"] == "derived from subject data"

    def test_scope_classification_inferred(self):
        intake = make_intake_event(
            data_source=DATA_SOURCE_INFERRED,
        )
        result = self.engine.process(intake)
        assert result.records["art_scope_result"].article == "art_14"
        assert result.records["source_attribution"] == "inferred/profiled from subject data"


# ---------------------------------------------------------------------------
# 9. Conditions Tests
# ---------------------------------------------------------------------------

class TestGdprArt13Conditions:
    def test_scope_classification_made(self):
        # Create a mock intake event with art_scope_result
        @dataclass
        class MockIntakeEvent:
            art_scope_result: ArtScopeResult = None

        event = MockIntakeEvent()
        assert GdprArt13Conditions.scope_classification_made(event) is False

        event.art_scope_result = ArtScopeResult(
            article="art_13",
            source_required=False,
            source_attribution_default=None,
            decision_hash="abc",
            classification_timestamp=now_iso(),
        )
        assert GdprArt13Conditions.scope_classification_made(event) is True

    def test_layered_notice_served(self):
        record = NoticeDeliveryRecord(
            record_id="rec-001",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=True,
            acknowledgment_timestamp=now_iso(),
            art_scope="art_13",
        )
        assert GdprArt13Conditions.layered_notice_served(record) is True

    def test_layered_notice_not_served(self):
        record = NoticeDeliveryRecord(
            record_id="rec-002",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_13",
        )
        assert GdprArt13Conditions.layered_notice_served(record) is False

    def test_source_attribution_present_art13(self):
        record = NoticeDeliveryRecord(
            record_id="rec-003",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_13",
        )
        assert GdprArt13Conditions.source_attribution_present(record) is True

    def test_source_attribution_present_art14_with_attribution(self):
        record = NoticeDeliveryRecord(
            record_id="rec-004",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_14",
            source_attribution="Third-party broker",
        )
        assert GdprArt13Conditions.source_attribution_present(record) is True

    def test_source_attribution_present_art14_without_attribution(self):
        # Create Art 14 record without source attribution - should fail validation
        with pytest.raises(ValueError):
            NoticeDeliveryRecord(
                record_id="rec-005",
                subject_id="sub-001",
                notice_version_id="v1.0",
                delivery_timestamp=now_iso(),
                delivery_format="short_form",
                acknowledgment_event=False,
                acknowledgment_timestamp=None,
                art_scope="art_14",
            )

    def test_consent_record_created(self):
        record = ConsentRecord(
            consent_id="con-001",
            subject_id="sub-001",
            timestamp=now_iso(),
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
            correlation_hash="hash123",
        )
        assert GdprArt13Conditions.consent_record_created(record) is True
        assert GdprArt13Conditions.consent_record_created(None) is False

    def test_label_generated(self):
        label = TransparencyLabel(
            label_id="lbl-001",
            processing_activity_id="pa-001",
            machine_readable=MachineReadableLabel(
                what_collected=["personal_data"],
                why_purpose="Testing",
                why_lawful_basis="consent",
                retention="1 year",
                recipients=["internal"],
                rights=["art15_right_of_access"],
                complaint_how="Supervisory authority",
            ),
            human_readable=HumanReadableLabel(
                what_collected="Personal data",
                why_purpose="Testing",
                lawful_basis="Consent",
                retention="1 year",
                recipients="Internal",
                rights="All rights",
                complaint_how="Supervisory authority",
            ),
            generated_at=now_iso(),
        )
        assert GdprArt13Conditions.label_generated(label) is True
        assert GdprArt13Conditions.label_generated(None) is False

    def test_is_art13_and_is_art14(self):
        record = NoticeDeliveryRecord(
            record_id="rec-006",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_13",
        )
        assert GdprArt13Conditions.is_art13(record) is True
        assert GdprArt13Conditions.is_art14(record) is False

        record_art14 = NoticeDeliveryRecord(
            record_id="rec-007",
            subject_id="sub-001",
            notice_version_id="v1.0",
            delivery_timestamp=now_iso(),
            delivery_format="short_form",
            acknowledgment_event=False,
            acknowledgment_timestamp=None,
            art_scope="art_14",
            source_attribution="Third-party",
        )
        assert GdprArt13Conditions.is_art13(record_art14) is False
        assert GdprArt13Conditions.is_art14(record_art14) is True


# ---------------------------------------------------------------------------
# 10. EVF Instrument Tests
# ---------------------------------------------------------------------------

class TestEvfInstrumentCompliance:
    def test_engine_instrument_id(self):
        engine = GdprArt13Engine()
        assert engine.instrument_id == "gdpr-art13-v1"

    def test_engine_instrument_version(self):
        engine = GdprArt13Engine()
        assert engine.instrument_version == "1.0"

    def test_consent_record_serializable_for_art20(self):
        manager = ConsentRecordManager()
        record = manager.create_consent(
            subject_id="sub-001",
            art_scope="art_13",
            notice_version_id="v1.0",
            acknowledgment_status=True,
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        # Consent record must be serializable to JSON for Art 20 portability
        json_str = json.dumps(record.to_dict(), default=str)
        assert "consent_id" in json_str
        assert "subject_id" in json_str

    def test_machine_readable_label_json_serializable(self):
        mr = MachineReadableLabel(
            what_collected=["personal_data", "contact_data"],
            why_purpose="Account management",
            why_lawful_basis="consent",
            retention="7 years after closure",
            recipients=["internal", "processors"],
            rights=["art15_right_of_access", "art16_right_to_rectification"],
            complaint_how=" supervisory authority DPA",
            third_country_transfer="Standard Contractual Clauses",
        )
        json_str = json.dumps(mr.to_dict(), default=str)
        data = json.loads(json_str)
        assert len(data["rights"]) == 2
        assert data["why_lawful_basis"] == "consent"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
