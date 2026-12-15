"""
WQ-UNI-092 — Tests for 42 CFR Part 2 Re-Disclosure Prohibition Notice Generator.

Verifies:
  - RedisclosureNoticeType enum values
  - CFRPart2Notice frozen dataclass fields and immutability
  - STANDARD_NOTICE_TEXT contains required §2.32 language elements
  - CFRPart2NoticeGenerator.generate_notice() happy path and validation
  - CFRPart2NoticeGenerator.mark_delivered() happy path
  - CFRPart2NoticeGenerator.mark_delivered() idempotency guard
  - CFRPart2NoticeGenerator.get_notice() happy path and not-found error
  - NoticeNotFoundError and NoticeAlreadyDeliveredError error types
  - Thread safety of concurrent generate_notice calls
  - to_dict() serialization
"""

# WQ-UNI-092

from __future__ import annotations

import threading
import uuid
from dataclasses import FrozenInstanceError

import pytest

from src.protocols.runtime.compliance.cfr_part2_redisclosure import (
    STANDARD_NOTICE_TEXT,
    CFRPart2Notice,
    CFRPart2NoticeGenerator,
    NoticeAlreadyDeliveredError,
    NoticeNotFoundError,
    RedisclosureNoticeType,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_generator() -> CFRPart2NoticeGenerator:
    return CFRPart2NoticeGenerator()


def _generate(
    generator: CFRPart2NoticeGenerator,
    recipient_name: str = "Dr. Jane Smith",
    recipient_org: str = "Metro Health Clinic",
    patient_id_hash: str = "abc123hashed",
    notice_type: RedisclosureNoticeType = RedisclosureNoticeType.WRITTEN,
    disclosure_date: str = "2026-04-14T00:00:00+00:00",
) -> CFRPart2Notice:
    return generator.generate_notice(
        recipient_name=recipient_name,
        recipient_org=recipient_org,
        patient_id_hash=patient_id_hash,
        notice_type=notice_type,
        disclosure_date=disclosure_date,
    )


# ---------------------------------------------------------------------------
# RedisclosureNoticeType enum
# ---------------------------------------------------------------------------

class TestRedisclosureNoticeType:
    def test_enum_has_written(self):
        assert RedisclosureNoticeType.WRITTEN.value == "written"

    def test_enum_has_electronic(self):
        assert RedisclosureNoticeType.ELECTRONIC.value == "electronic"

    def test_enum_has_verbal_with_followup(self):
        assert RedisclosureNoticeType.VERBAL_WITH_FOLLOWUP.value == "verbal_with_followup"

    def test_enum_members_count(self):
        assert len(RedisclosureNoticeType) == 3

    def test_enum_is_str(self):
        # RedisclosureNoticeType extends str
        assert isinstance(RedisclosureNoticeType.WRITTEN, str)


# ---------------------------------------------------------------------------
# STANDARD_NOTICE_TEXT
# ---------------------------------------------------------------------------

class TestStandardNoticeText:
    def test_is_string(self):
        assert isinstance(STANDARD_NOTICE_TEXT, str)

    def test_not_empty(self):
        assert len(STANDARD_NOTICE_TEXT.strip()) > 0

    def test_references_42_cfr_part_2(self):
        assert "42 CFR Part 2" in STANDARD_NOTICE_TEXT

    def test_references_prohibition_on_further_disclosure(self):
        lower = STANDARD_NOTICE_TEXT.lower()
        assert "further disclosure" in lower

    def test_references_written_consent(self):
        lower = STANDARD_NOTICE_TEXT.lower()
        assert "written consent" in lower

    def test_references_general_authorization_not_sufficient(self):
        lower = STANDARD_NOTICE_TEXT.lower()
        assert "general authorization" in lower
        assert "not sufficient" in lower or "not" in lower

    def test_references_substance_use_or_alcohol_drug(self):
        lower = STANDARD_NOTICE_TEXT.lower()
        assert "alcohol" in lower or "drug" in lower or "substance use" in lower


# ---------------------------------------------------------------------------
# CFRPart2Notice dataclass
# ---------------------------------------------------------------------------

class TestCFRPart2Notice:
    def test_is_frozen(self):
        gen = _make_generator()
        notice = _generate(gen)
        with pytest.raises((FrozenInstanceError, TypeError)):
            notice.recipient_name = "altered"  # type: ignore[misc]

    def test_fields_populated(self):
        gen = _make_generator()
        notice = _generate(gen)
        assert notice.notice_id
        assert notice.recipient_name == "Dr. Jane Smith"
        assert notice.recipient_org == "Metro Health Clinic"
        assert notice.disclosure_date == "2026-04-14T00:00:00+00:00"
        assert notice.notice_type == RedisclosureNoticeType.WRITTEN
        assert notice.patient_id_hash == "abc123hashed"
        assert notice.notice_text == STANDARD_NOTICE_TEXT
        assert notice.delivered_at is None

    def test_notice_id_is_uuid(self):
        gen = _make_generator()
        notice = _generate(gen)
        # Should not raise
        uuid.UUID(notice.notice_id)

    def test_to_dict_keys(self):
        gen = _make_generator()
        notice = _generate(gen)
        d = notice.to_dict()
        expected_keys = {
            "notice_id", "recipient_name", "recipient_org",
            "disclosure_date", "notice_type", "patient_id_hash",
            "notice_text", "delivered_at",
        }
        assert set(d.keys()) == expected_keys

    def test_to_dict_notice_type_is_string(self):
        gen = _make_generator()
        notice = _generate(gen, notice_type=RedisclosureNoticeType.ELECTRONIC)
        d = notice.to_dict()
        assert d["notice_type"] == "electronic"

    def test_to_dict_delivered_at_none_when_not_delivered(self):
        gen = _make_generator()
        notice = _generate(gen)
        assert notice.to_dict()["delivered_at"] is None


# ---------------------------------------------------------------------------
# CFRPart2NoticeGenerator.generate_notice
# ---------------------------------------------------------------------------

class TestGenerateNotice:
    def test_returns_cfr_part2_notice(self):
        gen = _make_generator()
        notice = _generate(gen)
        assert isinstance(notice, CFRPart2Notice)

    def test_unique_notice_ids(self):
        gen = _make_generator()
        n1 = _generate(gen)
        n2 = _generate(gen)
        assert n1.notice_id != n2.notice_id

    def test_notice_stored_and_retrievable(self):
        gen = _make_generator()
        notice = _generate(gen)
        retrieved = gen.get_notice(notice.notice_id)
        assert retrieved == notice

    def test_notice_text_equals_standard(self):
        gen = _make_generator()
        notice = _generate(gen)
        assert notice.notice_text == STANDARD_NOTICE_TEXT

    def test_delivered_at_none_initially(self):
        gen = _make_generator()
        notice = _generate(gen)
        assert notice.delivered_at is None

    def test_notice_type_written(self):
        gen = _make_generator()
        notice = _generate(gen, notice_type=RedisclosureNoticeType.WRITTEN)
        assert notice.notice_type == RedisclosureNoticeType.WRITTEN

    def test_notice_type_electronic(self):
        gen = _make_generator()
        notice = _generate(gen, notice_type=RedisclosureNoticeType.ELECTRONIC)
        assert notice.notice_type == RedisclosureNoticeType.ELECTRONIC

    def test_notice_type_verbal_with_followup(self):
        gen = _make_generator()
        notice = _generate(
            gen, notice_type=RedisclosureNoticeType.VERBAL_WITH_FOLLOWUP
        )
        assert notice.notice_type == RedisclosureNoticeType.VERBAL_WITH_FOLLOWUP

    def test_disclosure_date_defaults_to_now_when_omitted(self):
        gen = _make_generator()
        notice = gen.generate_notice(
            recipient_name="Recipient",
            recipient_org="Org",
            patient_id_hash="hash123",
            notice_type=RedisclosureNoticeType.WRITTEN,
        )
        # disclosure_date should be a non-empty ISO8601 string
        assert notice.disclosure_date
        assert "T" in notice.disclosure_date or len(notice.disclosure_date) >= 10

    def test_raises_on_empty_recipient_name(self):
        gen = _make_generator()
        with pytest.raises(ValueError, match="recipient_name"):
            gen.generate_notice(
                recipient_name="",
                recipient_org="Org",
                patient_id_hash="hash",
                notice_type=RedisclosureNoticeType.WRITTEN,
            )

    def test_raises_on_whitespace_recipient_name(self):
        gen = _make_generator()
        with pytest.raises(ValueError, match="recipient_name"):
            gen.generate_notice(
                recipient_name="   ",
                recipient_org="Org",
                patient_id_hash="hash",
                notice_type=RedisclosureNoticeType.WRITTEN,
            )

    def test_raises_on_empty_recipient_org(self):
        gen = _make_generator()
        with pytest.raises(ValueError, match="recipient_org"):
            gen.generate_notice(
                recipient_name="Name",
                recipient_org="",
                patient_id_hash="hash",
                notice_type=RedisclosureNoticeType.WRITTEN,
            )

    def test_raises_on_empty_patient_id_hash(self):
        gen = _make_generator()
        with pytest.raises(ValueError, match="patient_id_hash"):
            gen.generate_notice(
                recipient_name="Name",
                recipient_org="Org",
                patient_id_hash="",
                notice_type=RedisclosureNoticeType.WRITTEN,
            )

    def test_patient_id_hash_not_stored_raw(self):
        """The stored hash must match what was passed — verify we never modify it."""
        raw_hash = "sha256:deadbeef"
        gen = _make_generator()
        notice = gen.generate_notice(
            recipient_name="Name",
            recipient_org="Org",
            patient_id_hash=raw_hash,
            notice_type=RedisclosureNoticeType.WRITTEN,
        )
        # The field must be exactly the hash passed in, not the raw patient ID
        assert notice.patient_id_hash == raw_hash


# ---------------------------------------------------------------------------
# CFRPart2NoticeGenerator.mark_delivered
# ---------------------------------------------------------------------------

class TestMarkDelivered:
    def test_sets_delivered_at(self):
        gen = _make_generator()
        notice = _generate(gen)
        delivered = gen.mark_delivered(notice.notice_id)
        assert delivered.delivered_at is not None

    def test_delivered_at_is_iso8601(self):
        gen = _make_generator()
        notice = _generate(gen)
        delivered = gen.mark_delivered(notice.notice_id)
        # ISO8601 strings contain 'T' separator or are date-only
        assert "T" in delivered.delivered_at

    def test_other_fields_unchanged(self):
        gen = _make_generator()
        notice = _generate(gen)
        delivered = gen.mark_delivered(notice.notice_id)
        assert delivered.notice_id == notice.notice_id
        assert delivered.recipient_name == notice.recipient_name
        assert delivered.recipient_org == notice.recipient_org
        assert delivered.disclosure_date == notice.disclosure_date
        assert delivered.notice_type == notice.notice_type
        assert delivered.patient_id_hash == notice.patient_id_hash
        assert delivered.notice_text == notice.notice_text

    def test_get_notice_reflects_delivery(self):
        gen = _make_generator()
        notice = _generate(gen)
        gen.mark_delivered(notice.notice_id)
        stored = gen.get_notice(notice.notice_id)
        assert stored.delivered_at is not None

    def test_raises_not_found_on_unknown_id(self):
        gen = _make_generator()
        with pytest.raises(NoticeNotFoundError) as exc_info:
            gen.mark_delivered("nonexistent-id")
        assert exc_info.value.notice_id == "nonexistent-id"

    def test_raises_already_delivered_on_second_call(self):
        gen = _make_generator()
        notice = _generate(gen)
        gen.mark_delivered(notice.notice_id)
        with pytest.raises(NoticeAlreadyDeliveredError) as exc_info:
            gen.mark_delivered(notice.notice_id)
        assert exc_info.value.notice_id == notice.notice_id

    def test_returns_cfr_part2_notice(self):
        gen = _make_generator()
        notice = _generate(gen)
        result = gen.mark_delivered(notice.notice_id)
        assert isinstance(result, CFRPart2Notice)


# ---------------------------------------------------------------------------
# CFRPart2NoticeGenerator.get_notice
# ---------------------------------------------------------------------------

class TestGetNotice:
    def test_returns_stored_notice(self):
        gen = _make_generator()
        notice = _generate(gen)
        assert gen.get_notice(notice.notice_id) == notice

    def test_raises_not_found_for_unknown_id(self):
        gen = _make_generator()
        with pytest.raises(NoticeNotFoundError) as exc_info:
            gen.get_notice("unknown-id")
        assert exc_info.value.notice_id == "unknown-id"

    def test_not_found_error_message(self):
        gen = _make_generator()
        with pytest.raises(NoticeNotFoundError, match="not-there"):
            gen.get_notice("not-there")


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class TestErrorTypes:
    def test_notice_not_found_error_is_key_error(self):
        err = NoticeNotFoundError("some-id")
        assert isinstance(err, KeyError)
        assert err.notice_id == "some-id"

    def test_notice_already_delivered_error_is_value_error(self):
        err = NoticeAlreadyDeliveredError("some-id")
        assert isinstance(err, ValueError)
        assert err.notice_id == "some-id"


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestThreadSafety:
    def test_concurrent_generate_notice_produces_unique_ids(self):
        gen = _make_generator()
        results: list[CFRPart2Notice] = []
        lock = threading.Lock()

        def worker():
            n = _generate(gen, recipient_name=f"Recipient-{uuid.uuid4()}")
            with lock:
                results.append(n)

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(results) == 20
        ids = {n.notice_id for n in results}
        assert len(ids) == 20  # all unique

    def test_concurrent_mark_delivered_raises_for_second_caller(self):
        gen = _make_generator()
        notice = _generate(gen)
        success_count = 0
        error_count = 0
        lock = threading.Lock()

        def try_deliver():
            nonlocal success_count, error_count
            try:
                gen.mark_delivered(notice.notice_id)
                with lock:
                    success_count += 1
            except NoticeAlreadyDeliveredError:
                with lock:
                    error_count += 1

        threads = [threading.Thread(target=try_deliver) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert success_count == 1
        assert error_count == 9
