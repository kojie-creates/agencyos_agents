"""
Tests for WQ-UNI-090 — HIPAA Notice of Privacy Practices (NPP) Interface.

Covers:
  - NPPSchemaError raised correctly on missing/empty elements
  - validate_npp_document() passes on fully-specified document
  - NPPEngine.generate_npp() returns valid document
  - NPPEngine.generate_npp() raises NPPSchemaError on incomplete elements
  - NPPEngine.record_delivery() persists record to store
  - NPPEngine.record_acknowledgement() persists record to store
  - NPPEngine.has_acknowledged() returns correct boolean
  - NPPStore lookup methods by subject and npp_id
  - NPPDeliveryRecord.to_dict() and NPPAcknowledgement.to_dict() are complete
  - NPPDocument.to_dict() covers all fields
  - All required §164.520 elements enforced
  - UCL control traceability present on all event records
  - No PHI fields on any stored record type
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.hipaa_npp import (
    NPPAcknowledgement,
    NPPDeliveryRecord,
    NPPDocument,
    NPPElement,
    NPPEngine,
    NPPRequiredElement,
    NPPSchemaError,
    NPPStore,
    validate_npp_document,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_all_elements() -> tuple[NPPElement, ...]:
    """Return a complete set of NPP elements covering all required elements."""
    return (
        NPPElement(
            element=NPPRequiredElement.HEADER,
            content="Notice of Privacy Practices",
            citation="§164.520(b)(1)(i)",
        ),
        NPPElement(
            element=NPPRequiredElement.EFFECTIVE_DATE,
            content="2026-04-14",
            citation="§164.520(b)(1)(ii)",
        ),
        NPPElement(
            element=NPPRequiredElement.USES_DISCLOSURES,
            content=(
                "We may use and disclose your PHI for treatment, payment, "
                "and healthcare operations as permitted by HIPAA."
            ),
            citation="§164.520(b)(1)(ii)(A)",
        ),
        NPPElement(
            element=NPPRequiredElement.INDIVIDUAL_RIGHTS,
            content=(
                "You have the right to access, amend, and request an "
                "accounting of disclosures of your PHI, and to request "
                "restrictions and confidential communications."
            ),
            citation="§164.520(b)(1)(iv)",
        ),
        NPPElement(
            element=NPPRequiredElement.COVERED_ENTITY_DUTIES,
            content=(
                "We are required by law to maintain the privacy of your PHI "
                "and to abide by the terms of this Notice."
            ),
            citation="§164.520(b)(1)(v)",
        ),
        NPPElement(
            element=NPPRequiredElement.COMPLAINTS,
            content=(
                "You may file a complaint with the Secretary of HHS or with "
                "our Privacy Officer. No retaliation will occur."
            ),
            citation="§164.520(b)(1)(vi)",
        ),
        NPPElement(
            element=NPPRequiredElement.CONTACT,
            content="Contact our Privacy Officer at privacy@coveredentity.example.",
            citation="§164.520(b)(1)(vii)",
        ),
    )


def _make_engine() -> tuple[NPPEngine, NPPStore]:
    store = NPPStore()
    engine = NPPEngine(store)
    return engine, store


# ---------------------------------------------------------------------------
# validate_npp_document
# ---------------------------------------------------------------------------

class TestValidateNPPDocument:

    def test_valid_document_passes(self) -> None:
        import uuid
        from datetime import datetime, timezone
        doc = NPPDocument(
            npp_id=str(uuid.uuid4()),
            covered_entity_name="Test Entity",
            framework_id="HIPAA-AI",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        # Must not raise
        validate_npp_document(doc)

    def test_missing_element_raises_schema_error(self) -> None:
        import uuid
        from datetime import datetime, timezone
        # Remove HEADER element
        elements = tuple(
            e for e in _make_all_elements()
            if e.element != NPPRequiredElement.HEADER
        )
        doc = NPPDocument(
            npp_id=str(uuid.uuid4()),
            covered_entity_name="Test Entity",
            framework_id="HIPAA-AI",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=elements,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(NPPSchemaError) as exc_info:
            validate_npp_document(doc)
        assert NPPRequiredElement.HEADER in exc_info.value.missing_elements

    def test_empty_content_raises_schema_error(self) -> None:
        import uuid
        from datetime import datetime, timezone
        # Replace COMPLAINTS with empty content
        elements = tuple(
            NPPElement(
                element=e.element,
                content="   ",  # whitespace-only
                citation=e.citation,
            ) if e.element == NPPRequiredElement.COMPLAINTS else e
            for e in _make_all_elements()
        )
        doc = NPPDocument(
            npp_id=str(uuid.uuid4()),
            covered_entity_name="Test Entity",
            framework_id="HIPAA-AI",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=elements,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(NPPSchemaError) as exc_info:
            validate_npp_document(doc)
        assert NPPRequiredElement.COMPLAINTS in exc_info.value.missing_elements

    def test_multiple_missing_elements_all_reported(self) -> None:
        import uuid
        from datetime import datetime, timezone
        # Remove three elements
        remove = {
            NPPRequiredElement.HEADER,
            NPPRequiredElement.COMPLAINTS,
            NPPRequiredElement.CONTACT,
        }
        elements = tuple(
            e for e in _make_all_elements() if e.element not in remove
        )
        doc = NPPDocument(
            npp_id=str(uuid.uuid4()),
            covered_entity_name="Test Entity",
            framework_id="HIPAA-AI",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=elements,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(NPPSchemaError) as exc_info:
            validate_npp_document(doc)
        for missing in remove:
            assert missing in exc_info.value.missing_elements

    def test_empty_elements_tuple_raises_schema_error(self) -> None:
        import uuid
        from datetime import datetime, timezone
        doc = NPPDocument(
            npp_id=str(uuid.uuid4()),
            covered_entity_name="Test Entity",
            framework_id="HIPAA-AI",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=(),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(NPPSchemaError):
            validate_npp_document(doc)


# ---------------------------------------------------------------------------
# NPPSchemaError
# ---------------------------------------------------------------------------

class TestNPPSchemaError:

    def test_error_message_contains_element_name(self) -> None:
        err = NPPSchemaError([NPPRequiredElement.HEADER])
        assert "header" in str(err)

    def test_raises_on_empty_list(self) -> None:
        with pytest.raises(AssertionError):
            NPPSchemaError([])


# ---------------------------------------------------------------------------
# NPPEngine.generate_npp
# ---------------------------------------------------------------------------

class TestNPPEngineGenerateNPP:

    def test_generates_valid_document(self) -> None:
        engine, _ = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="InnerLight Health",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        assert isinstance(doc, NPPDocument)
        assert doc.covered_entity_name == "InnerLight Health"
        assert doc.version == "1.0.0"
        assert doc.framework_id == "HIPAA-AI"
        assert doc.npp_id  # non-empty uuid
        assert doc.created_at  # non-empty timestamp

    def test_raises_on_incomplete_elements(self) -> None:
        engine, _ = _make_engine()
        # Omit INDIVIDUAL_RIGHTS
        elements = tuple(
            e for e in _make_all_elements()
            if e.element != NPPRequiredElement.INDIVIDUAL_RIGHTS
        )
        with pytest.raises(NPPSchemaError) as exc_info:
            engine.generate_npp(
                covered_entity_name="InnerLight Health",
                version="1.0.0",
                effective_date="2026-04-14",
                elements=elements,
            )
        assert NPPRequiredElement.INDIVIDUAL_RIGHTS in exc_info.value.missing_elements

    def test_framework_id_is_hipaa_ai(self) -> None:
        engine, _ = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="Test CE",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        assert doc.framework_id == "HIPAA-AI"

    def test_get_element_returns_correct_element(self) -> None:
        engine, _ = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="Test CE",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        header = doc.get_element(NPPRequiredElement.HEADER)
        assert header is not None
        assert header.element == NPPRequiredElement.HEADER

    def test_get_element_returns_none_for_absent(self) -> None:
        engine, _ = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="Test CE",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        # Manually check an element not duplicated — all present, so test
        # by creating a document without one element directly
        import uuid
        from datetime import datetime, timezone
        elements = tuple(
            e for e in _make_all_elements()
            if e.element != NPPRequiredElement.CONTACT
        )
        # Must use NPPDocument directly since generate_npp would raise
        bare_doc = NPPDocument(
            npp_id=str(uuid.uuid4()),
            covered_entity_name="Test CE",
            framework_id="HIPAA-AI",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=elements,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        assert bare_doc.get_element(NPPRequiredElement.CONTACT) is None


# ---------------------------------------------------------------------------
# NPPEngine.record_delivery
# ---------------------------------------------------------------------------

class TestNPPEngineRecordDelivery:

    def _generate_doc(self) -> tuple[NPPEngine, NPPStore, NPPDocument]:
        engine, store = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="InnerLight Health",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        return engine, store, doc

    def test_delivery_persisted_in_store(self) -> None:
        engine, store, doc = self._generate_doc()
        engine.record_delivery(
            document=doc,
            subject_id="subj-001",
            channel="portal",
            ucl_control_id="UCL-HIPAA-001",
        )
        deliveries = store.get_deliveries_by_subject("subj-001")
        assert len(deliveries) == 1
        assert deliveries[0].npp_id == doc.npp_id
        assert deliveries[0].npp_version == doc.version
        assert deliveries[0].channel == "portal"
        assert deliveries[0].ucl_control_id == "UCL-HIPAA-001"
        assert deliveries[0].recorded_at  # non-empty

    def test_delivery_record_has_no_phi_fields(self) -> None:
        engine, store, doc = self._generate_doc()
        record = engine.record_delivery(
            document=doc,
            subject_id="subj-001",
            channel="email",
            ucl_control_id="UCL-HIPAA-001",
        )
        d = record.to_dict()
        # Verify no PHI fields — only opaque identifiers
        assert "phi" not in d
        assert "name" not in d
        assert "dob" not in d
        assert "ssn" not in d
        assert d["subject_id"] == "subj-001"

    def test_multiple_deliveries_recorded_independently(self) -> None:
        engine, store, doc = self._generate_doc()
        engine.record_delivery(doc, "subj-001", "portal", "UCL-001")
        engine.record_delivery(doc, "subj-002", "email", "UCL-001")
        assert len(store.list_all_deliveries()) == 2
        assert len(store.get_deliveries_by_subject("subj-001")) == 1
        assert len(store.get_deliveries_by_subject("subj-002")) == 1

    def test_delivery_by_npp_id_lookup(self) -> None:
        engine, store, doc = self._generate_doc()
        engine.record_delivery(doc, "subj-001", "portal", "UCL-001")
        results = store.get_deliveries_by_npp(doc.npp_id)
        assert len(results) == 1

    def test_delivery_id_is_unique_per_call(self) -> None:
        engine, store, doc = self._generate_doc()
        r1 = engine.record_delivery(doc, "subj-001", "portal", "UCL-001")
        r2 = engine.record_delivery(doc, "subj-001", "portal", "UCL-001")
        assert r1.delivery_id != r2.delivery_id


# ---------------------------------------------------------------------------
# NPPEngine.record_acknowledgement
# ---------------------------------------------------------------------------

class TestNPPEngineRecordAcknowledgement:

    def _generate_doc(self) -> tuple[NPPEngine, NPPStore, NPPDocument]:
        engine, store = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="InnerLight Health",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        return engine, store, doc

    def test_acknowledgement_persisted_in_store(self) -> None:
        engine, store, doc = self._generate_doc()
        engine.record_acknowledgement(doc, "subj-001", "UCL-HIPAA-001")
        acks = store.get_acknowledgements_by_subject("subj-001")
        assert len(acks) == 1
        assert acks[0].npp_id == doc.npp_id
        assert acks[0].npp_version == doc.version
        assert acks[0].ucl_control_id == "UCL-HIPAA-001"
        assert acks[0].recorded_at

    def test_acknowledgement_record_has_no_phi_fields(self) -> None:
        engine, store, doc = self._generate_doc()
        record = engine.record_acknowledgement(doc, "subj-001", "UCL-001")
        d = record.to_dict()
        assert "phi" not in d
        assert "name" not in d
        assert "dob" not in d
        assert d["subject_id"] == "subj-001"

    def test_acknowledgement_id_is_unique_per_call(self) -> None:
        engine, store, doc = self._generate_doc()
        a1 = engine.record_acknowledgement(doc, "subj-001", "UCL-001")
        a2 = engine.record_acknowledgement(doc, "subj-001", "UCL-001")
        assert a1.acknowledgement_id != a2.acknowledgement_id

    def test_acknowledgements_by_npp_lookup(self) -> None:
        engine, store, doc = self._generate_doc()
        engine.record_acknowledgement(doc, "subj-001", "UCL-001")
        engine.record_acknowledgement(doc, "subj-002", "UCL-001")
        results = store.get_acknowledgements_by_npp(doc.npp_id)
        assert len(results) == 2


# ---------------------------------------------------------------------------
# NPPEngine.has_acknowledged
# ---------------------------------------------------------------------------

class TestNPPEngineHasAcknowledged:

    def _generate_doc(self) -> tuple[NPPEngine, NPPStore, NPPDocument]:
        engine, store = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="InnerLight Health",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        return engine, store, doc

    def test_returns_false_before_acknowledgement(self) -> None:
        engine, _, doc = self._generate_doc()
        assert engine.has_acknowledged("subj-001", doc) is False

    def test_returns_true_after_acknowledgement(self) -> None:
        engine, _, doc = self._generate_doc()
        engine.record_acknowledgement(doc, "subj-001", "UCL-001")
        assert engine.has_acknowledged("subj-001", doc) is True

    def test_different_subject_not_acknowledged(self) -> None:
        engine, _, doc = self._generate_doc()
        engine.record_acknowledgement(doc, "subj-001", "UCL-001")
        assert engine.has_acknowledged("subj-002", doc) is False

    def test_delivery_without_acknowledgement_returns_false(self) -> None:
        engine, _, doc = self._generate_doc()
        engine.record_delivery(doc, "subj-001", "portal", "UCL-001")
        # Delivery alone does not imply acknowledgement
        assert engine.has_acknowledged("subj-001", doc) is False


# ---------------------------------------------------------------------------
# NPPDocument.to_dict
# ---------------------------------------------------------------------------

class TestNPPDocumentToDict:

    def test_to_dict_contains_all_fields(self) -> None:
        engine, _ = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="InnerLight Health",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        d = doc.to_dict()
        assert d["npp_id"] == doc.npp_id
        assert d["covered_entity_name"] == "InnerLight Health"
        assert d["framework_id"] == "HIPAA-AI"
        assert d["version"] == "1.0.0"
        assert d["effective_date"] == "2026-04-14"
        assert isinstance(d["elements"], list)
        assert len(d["elements"]) == len(NPPRequiredElement)
        assert d["created_at"]

    def test_each_element_dict_has_required_keys(self) -> None:
        engine, _ = _make_engine()
        doc = engine.generate_npp(
            covered_entity_name="Test CE",
            version="1.0.0",
            effective_date="2026-04-14",
            elements=_make_all_elements(),
        )
        for elem in doc.to_dict()["elements"]:
            assert "element" in elem
            assert "content" in elem
            assert "citation" in elem


# ---------------------------------------------------------------------------
# Thread safety — concurrent writes to NPPStore
# ---------------------------------------------------------------------------

class TestNPPStoreThreadSafety:

    def test_concurrent_deliveries(self) -> None:
        import threading
        import uuid
        from datetime import datetime, timezone

        store = NPPStore()
        n = 50

        def write(i: int) -> None:
            rec = NPPDeliveryRecord(
                delivery_id=str(uuid.uuid4()),
                npp_id="npp-1",
                npp_version="1.0.0",
                subject_id=f"subj-{i}",
                channel="portal",
                ucl_control_id="UCL-001",
                recorded_at=datetime.now(timezone.utc).isoformat(),
            )
            store.record_delivery(rec)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_deliveries()) == n

    def test_concurrent_acknowledgements(self) -> None:
        import threading
        import uuid
        from datetime import datetime, timezone

        store = NPPStore()
        n = 50

        def write(i: int) -> None:
            rec = NPPAcknowledgement(
                acknowledgement_id=str(uuid.uuid4()),
                npp_id="npp-1",
                npp_version="1.0.0",
                subject_id=f"subj-{i}",
                ucl_control_id="UCL-001",
                recorded_at=datetime.now(timezone.utc).isoformat(),
            )
            store.record_acknowledgement(rec)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_acknowledgements()) == n
