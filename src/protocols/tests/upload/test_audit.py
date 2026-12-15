"""
Tests for runtime/upload/audit.py
"""

import pytest

from src.protocols.runtime.upload.audit import (
    UploadEventKind,
    build_received_event,
    build_parsed_event,
    build_confirmed_event,
    build_discarded_event,
    build_purged_event,
    build_isolation_violation_event,
    build_event,
    UPLOAD_SUBSYSTEM_KINDS,
)


class TestUploadEventKinds:
    def test_received_kind(self):
        assert UploadEventKind.received.value == "received"
        assert UPLOAD_SUBSYSTEM_KINDS["evf"]["received"] == "evf_upload.received"

    def test_all_six_kinds_present(self):
        kinds = list(UploadEventKind)
        assert len(kinds) == 6
        assert "received" in [k.value for k in kinds]
        assert "parsed" in [k.value for k in kinds]
        assert "confirmed" in [k.value for k in kinds]
        assert "discarded" in [k.value for k in kinds]
        assert "purged" in [k.value for k in kinds]
        assert "isolation_violation" in [k.value for k in kinds]


class TestBuildReceivedEvent:
    def test_fields_present(self):
        event = build_received_event(
            org_id="org_abc",
            actor_user_id="user_123",
            file_sha256="abc123",
            file_size_bytes=1024,
            mime_sniffed="application/pdf",
            filename_submitted="evf_form.pdf",
        )
        assert event["event_type"] == "evf_upload.received"
        assert event["org_id"] == "org_abc"
        assert event["actor_user_id"] == "user_123"
        assert event["file_sha256"] == "abc123"
        assert event["file_size_bytes"] == 1024
        assert event["mime_sniffed"] == "application/pdf"
        assert "filename_submitted" in event

    def test_hashed_filename(self):
        import hashlib
        event = build_received_event(
            org_id="org",
            actor_user_id="user",
            file_sha256="x",
            file_size_bytes=1,
            mime_sniffed="application/pdf",
            filename_submitted="real_name.pdf",
        )
        # filename_submitted is stored hashed
        assert event["filename_submitted"] != "real_name.pdf"
        assert len(event["filename_submitted"]) == 64  # SHA-256 hex = 64 chars


class TestBuildParsedEvent:
    def test_fields(self):
        event = build_parsed_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            parse_status="template",
            fields_extracted_count=10,
            fields_unmapped_count=0,
        )
        assert event["event_type"] == "evf_upload.parsed"
        assert event["upload_id"] == "upload_abc"
        assert event["parse_status"] == "template"
        assert event["fields_extracted_count"] == 10
        assert event["fields_unmapped_count"] == 0

    def test_with_parse_error(self):
        event = build_parsed_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            parse_status="failed",
            fields_extracted_count=0,
            fields_unmapped_count=0,
            parse_error="no_text_layer",
        )
        assert event["parse_error"] == "no_text_layer"


class TestBuildConfirmedEvent:
    def test_fields(self):
        event = build_confirmed_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            actor_user_id="user_123",
            intake_session_id="sess_abc",
            fields_edited_count=2,
            fields_accepted_as_extracted_count=8,
        )
        assert event["event_type"] == "evf_upload.confirmed"
        assert event["upload_id"] == "upload_abc"
        assert event["intake_session_id"] == "sess_abc"
        assert event["fields_edited_count"] == 2
        assert event["fields_accepted_as_extracted_count"] == 8


class TestBuildDiscardedEvent:
    def test_practitioner_discarded(self):
        event = build_discarded_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            actor_user_id="user_123",
            reason="practitioner_discarded",
        )
        assert event["event_type"] == "evf_upload.discarded"
        assert event["reason"] == "practitioner_discarded"

    def test_parse_failed(self):
        event = build_discarded_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            actor_user_id="user_123",
            reason="parse_failed",
        )
        assert event["reason"] == "parse_failed"

    def test_retention_expired(self):
        event = build_discarded_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            actor_user_id="user_123",
            reason="retention_expired",
        )
        assert event["reason"] == "retention_expired"


class TestBuildPurgedEvent:
    def test_fields(self):
        event = build_purged_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            retention_policy="30d",
        )
        assert event["event_type"] == "evf_upload.purged"
        assert event["upload_id"] == "upload_abc"
        assert event["retention_policy"] == "30d"


class TestBuildIsolationViolationEvent:
    def test_fields(self):
        event = build_isolation_violation_event(
            upload_id="upload_abc",
            org_id="org_xyz",
            attempted_org_id="org_malicious",
        )
        assert event["event_type"] == "evf_upload.isolation_violation"
        assert event["upload_id"] == "upload_abc"
        assert event["attempted_org_id"] == "org_malicious"


class TestGenericSubsystemKinds:
    def test_workflow_subsystem_kinds(self):
        kinds = UPLOAD_SUBSYSTEM_KINDS.get("workflow")
        assert kinds is not None
        assert kinds["received"] == "workflow_upload.received"
        assert kinds["parsed"] == "workflow_upload.parsed"
        assert kinds["confirmed"] == "workflow_upload.confirmed"
        assert kinds["discarded"] == "workflow_upload.discarded"
        assert kinds["purged"] == "workflow_upload.purged"
        assert kinds["isolation_violation"] == "workflow_upload.isolation_violation"

    def test_build_event_with_custom_subsystem(self):
        event = build_event(
            subsystem="workflow",
            kind="received",
            org_id="org",
            actor_user_id="user",
            file_sha256="abc",
            file_size_bytes=100,
            mime_sniffed="application/pdf",
            filename_submitted="test.pdf",
        )
        assert event["event_type"] == "workflow_upload.received"


class TestBuildEvent:
    def test_unknown_kind_raises(self):
        with pytest.raises(ValueError):
            build_event(
                subsystem="evf",
                kind="unknown_kind",
                org_id="org",
            )

    def test_unknown_subsystem_raises(self):
        # Covers audit.py line 83: prefix is None when subsystem is unknown.
        with pytest.raises(ValueError) as exc_info:
            build_event(
                subsystem="not_a_real_subsystem",
                kind="received",
                org_id="org",
            )
        assert "Unknown subsystem" in str(exc_info.value)

    def test_build_event_no_extra_payload(self):
        # Covers audit.py branch 87->89: `if extra:` falsy path
        # build_event passes payload kwargs through; calling with no kwargs
        # produces an empty dict, taking the false branch.
        event = build_event(subsystem="evf", kind="received")
        assert event == {"event_type": "evf_upload.received"}
