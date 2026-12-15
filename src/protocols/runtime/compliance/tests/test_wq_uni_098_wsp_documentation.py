"""
WQ-UNI-098 — FINRA Written Supervisory Procedures (WSP) Documentation Test Suite.

Tests for the WSP documentation engine implementing FINRA Rule 3110(b) compliance.
Covers schema validation, engine operations, UCL control traceability, review
cadence, and document generation.

Test Categories:
  - Schema Tests: WSPProcedure, WSPVersion, WSPDocument, ReviewSchedule
  - Engine Tests: create_procedure, link_ucl_control, set_review_cadence, generate_wsp_document
  - Validation Tests: Missing fields, empty values, UCL control requirements
  - Store Tests: CRUD operations, lookups, thread safety
  - Integration Tests: Full WSP document workflow
  - Determinism Tests: Reproducibility, content hash verification

FINRA Rule 3110(b) Requirements Tested:
  - Written supervisory procedures for AI/algorithmic activities
  - Each procedure references controlling UCL control ID
  - Supervisory review cadence specified (minimum annual)
  - Document versioned and traceable
"""

import pytest
import threading
import time
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.compliance.financial.wsp_documentation import (
    # Enums
    ProcedureCategory,
    ReviewCadence,
    DocumentStatus,
    # Dataclasses
    WSPProcedure,
    WSPVersion,
    WSPDocument,
    ReviewSchedule,
    # Store
    WSPStore,
    # Engine
    WSPDocumentationEngine,
    # Errors
    WSPSchemaError,
    WSPNotFoundError,
    # Convenience
    create_default_ai_trading_wsp,
    # Validation
    validate_procedure,
    validate_document,
    compute_content_hash,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def store():
    """Create a fresh WSPStore for each test."""
    return WSPStore()


@pytest.fixture
def engine(store):
    """Create a WSPDocumentationEngine with a fresh store."""
    return WSPDocumentationEngine(store)


@pytest.fixture
def sample_procedure(engine):
    """Create a sample WSPProcedure for testing."""
    return engine.create_procedure(
        category=ProcedureCategory.MODEL_VALIDATION,
        title="Model Validation Procedure",
        description="Validates AI/ML models before deployment",
        ucl_control_id="UCL-AI-VAL-001",
        review_cadence=ReviewCadence.QUARTERLY,
        responsible_role="Chief Model Risk Officer",
        version="1.0.0",
        effective_date="2026-01-01",
    )


@pytest.fixture
def sample_procedures(engine):
    """Create multiple sample procedures for testing."""
    procedures = []

    # Model Validation
    procedures.append(engine.create_procedure(
        category=ProcedureCategory.MODEL_VALIDATION,
        title="Model Validation Procedure",
        description="Validates AI/ML models before deployment",
        ucl_control_id="UCL-AI-VAL-001",
        review_cadence=ReviewCadence.QUARTERLY,
        responsible_role="Chief Model Risk Officer",
    ))

    # Trade Supervision
    procedures.append(engine.create_procedure(
        category=ProcedureCategory.TRADE_SUPERVISION,
        title="Trade Order Supervision",
        description="Supervises algorithmic trade orders",
        ucl_control_id="UCL-AI-TRD-001",
        review_cadence=ReviewCadence.DAILY,
        responsible_role="Registered Principal - Trading",
    ))

    # Customer Communications
    procedures.append(engine.create_procedure(
        category=ProcedureCategory.CUSTOMER_COMMUNICATIONS,
        title="AI Communications Review",
        description="Reviews AI-generated customer communications",
        ucl_control_id="UCL-AI-COM-001",
        review_cadence=ReviewCadence.WEEKLY,
        responsible_role="Registered Principal - Compliance",
    ))

    # Record Keeping
    procedures.append(engine.create_procedure(
        category=ProcedureCategory.RECORD_KEEPING,
        title="Record Retention Procedure",
        description="Retains AI trading records per FINRA requirements",
        ucl_control_id="UCL-AI-REC-001",
        review_cadence=ReviewCadence.ANNUAL,
        responsible_role="Chief Compliance Officer",
    ))

    return tuple(procedures)


# =============================================================================
# Enum Tests
# =============================================================================

class TestProcedureCategoryEnum:
    """Tests for ProcedureCategory enumeration."""

    def test_all_categories_exist(self):
        """Verify all required procedure categories are defined."""
        assert ProcedureCategory.MODEL_VALIDATION.value == "model_validation"
        assert ProcedureCategory.TRADE_SUPERVISION.value == "trade_supervision"
        assert ProcedureCategory.CUSTOMER_COMMUNICATIONS.value == "customer_communications"
        assert ProcedureCategory.RECORD_KEEPING.value == "record_keeping"

    def test_categories_are_strings(self):
        """Verify category values are strings."""
        for category in ProcedureCategory:
            assert isinstance(category.value, str)

    def test_categories_are_unique(self):
        """Verify all category values are unique."""
        values = [c.value for c in ProcedureCategory]
        assert len(values) == len(set(values))


class TestReviewCadenceEnum:
    """Tests for ReviewCadence enumeration."""

    def test_all_cadences_exist(self):
        """Verify all review cadences are defined."""
        assert ReviewCadence.DAILY.value == "daily"
        assert ReviewCadence.WEEKLY.value == "weekly"
        assert ReviewCadence.MONTHLY.value == "monthly"
        assert ReviewCadence.QUARTERLY.value == "quarterly"
        assert ReviewCadence.ANNUAL.value == "annual"
        assert ReviewCadence.EVENT_DRIVEN.value == "event_driven"

    def test_cadences_are_strings(self):
        """Verify cadence values are strings."""
        for cadence in ReviewCadence:
            assert isinstance(cadence.value, str)


class TestDocumentStatusEnum:
    """Tests for DocumentStatus enumeration."""

    def test_all_statuses_exist(self):
        """Verify all document statuses are defined."""
        assert DocumentStatus.DRAFT.value == "draft"
        assert DocumentStatus.UNDER_REVIEW.value == "under_review"
        assert DocumentStatus.APPROVED.value == "approved"
        assert DocumentStatus.SUPERSEDED.value == "superseded"
        assert DocumentStatus.ARCHIVED.value == "archived"


# =============================================================================
# WSPProcedure Tests
# =============================================================================

class TestWSPProcedure:
    """Tests for WSPProcedure dataclass."""

    def test_create_procedure(self, engine):
        """Test creating a valid WSPProcedure."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Test Procedure",
            description="Test description",
            ucl_control_id="UCL-TEST-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Test Role",
        )

        assert procedure.procedure_id is not None
        assert procedure.category == ProcedureCategory.MODEL_VALIDATION
        assert procedure.title == "Test Procedure"
        assert procedure.description == "Test description"
        assert procedure.ucl_control_id == "UCL-TEST-001"
        assert procedure.review_cadence == ReviewCadence.MONTHLY
        assert procedure.responsible_role == "Test Role"
        assert procedure.version == "1.0.0"  # default
        assert procedure.created_at is not None
        assert procedure.effective_date is not None

    def test_procedure_is_frozen(self, engine):
        """Verify WSPProcedure is immutable."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Test",
            description="Test",
            ucl_control_id="UCL-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Test",
        )

        with pytest.raises(AttributeError):
            procedure.title = "Modified"

    def test_procedure_to_dict(self, engine):
        """Test WSPProcedure serialization."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.TRADE_SUPERVISION,
            title="Trade Review",
            description="Reviews trades",
            ucl_control_id="UCL-TRD-001",
            review_cadence=ReviewCadence.DAILY,
            responsible_role="Trading Principal",
            version="2.0.0",
        )

        result = procedure.to_dict()

        assert result["procedure_id"] == procedure.procedure_id
        assert result["category"] == "trade_supervision"
        assert result["title"] == "Trade Review"
        assert result["description"] == "Reviews trades"
        assert result["ucl_control_id"] == "UCL-TRD-001"
        assert result["review_cadence"] == "daily"
        assert result["responsible_role"] == "Trading Principal"
        assert result["version"] == "2.0.0"

    def test_procedure_iso8601_timestamp(self, engine):
        """Verify procedure timestamps are ISO8601 UTC."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Test",
            description="Test",
            ucl_control_id="UCL-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Test",
        )

        # Should parse without error
        dt = datetime.fromisoformat(procedure.created_at)
        assert dt.tzinfo is not None


# =============================================================================
# WSPVersion Tests
# =============================================================================

class TestWSPVersion:
    """Tests for WSPVersion dataclass."""

    def test_create_version(self):
        """Test creating a WSPVersion."""
        version = WSPVersion(
            version_id="v1",
            document_id="doc1",
            version="1.0.0",
            status=DocumentStatus.APPROVED,
            change_description="Initial version",
            superseded_by=None,
            created_at="2026-01-01T00:00:00+00:00",
            approved_at="2026-01-01T00:00:01+00:00",
            approved_by="Approver Name",
        )

        assert version.version_id == "v1"
        assert version.document_id == "doc1"
        assert version.version == "1.0.0"
        assert version.status == DocumentStatus.APPROVED
        assert version.change_description == "Initial version"
        assert version.superseded_by is None
        assert version.approved_by == "Approver Name"

    def test_version_is_frozen(self):
        """Verify WSPVersion is immutable."""
        version = WSPVersion(
            version_id="v1",
            document_id="doc1",
            version="1.0.0",
            status=DocumentStatus.DRAFT,
            change_description="Draft",
            superseded_by=None,
            created_at="2026-01-01T00:00:00+00:00",
            approved_at=None,
            approved_by=None,
        )

        with pytest.raises(AttributeError):
            version.status = DocumentStatus.APPROVED

    def test_version_to_dict(self):
        """Test WSPVersion serialization."""
        version = WSPVersion(
            version_id="v1",
            document_id="doc1",
            version="1.0.0",
            status=DocumentStatus.SUPERSEDED,
            change_description="Superseded by 2.0",
            superseded_by="v2",
            created_at="2026-01-01T00:00:00+00:00",
            approved_at="2026-01-01T00:00:01+00:00",
            approved_by="Approver",
        )

        result = version.to_dict()

        assert result["version_id"] == "v1"
        assert result["status"] == "superseded"
        assert result["superseded_by"] == "v2"


# =============================================================================
# WSPDocument Tests
# =============================================================================

class TestWSPDocument:
    """Tests for WSPDocument dataclass."""

    def test_create_document(self, engine, sample_procedures):
        """Test creating a WSPDocument."""
        document = engine.generate_wsp_document(
            title="AI Trading WSP",
            procedures=sample_procedures,
            version="1.0.0",
            change_description="Initial WSP document",
            approver="Chief Compliance Officer",
        )

        assert document.document_id is not None
        assert document.title == "AI Trading WSP"
        assert document.framework_id == "FINRA-3110"
        assert document.version == "1.0.0"
        assert len(document.procedures) == 4
        assert len(document.versions) == 1
        assert document.content_hash is not None
        assert document.created_at is not None

    def test_document_is_frozen(self, engine, sample_procedures):
        """Verify WSPDocument is immutable."""
        document = engine.generate_wsp_document(
            title="Test",
            procedures=sample_procedures[:1],
            version="1.0.0",
        )

        with pytest.raises(AttributeError):
            document.title = "Modified"

    def test_document_get_procedure(self, engine, sample_procedures):
        """Test retrieving a procedure from document."""
        document = engine.generate_wsp_document(
            title="Test",
            procedures=sample_procedures,
            version="1.0.0",
        )

        # Find existing procedure
        proc_id = sample_procedures[0].procedure_id
        result = document.get_procedure(proc_id)
        assert result is not None
        assert result.procedure_id == proc_id

        # Non-existent procedure
        result = document.get_procedure("non-existent")
        assert result is None

    def test_document_get_current_version(self, engine, sample_procedures):
        """Test retrieving current version from document."""
        document = engine.generate_wsp_document(
            title="Test",
            procedures=sample_procedures,
            version="1.0.0",
            approver="Approver",
        )

        current = document.get_current_version()
        assert current is not None
        assert current.version == "1.0.0"
        assert current.status == DocumentStatus.APPROVED
        assert current.superseded_by is None

    def test_document_to_dict(self, engine, sample_procedures):
        """Test WSPDocument serialization."""
        document = engine.generate_wsp_document(
            title="AI Trading WSP",
            procedures=sample_procedures,
            version="1.0.0",
        )

        result = document.to_dict()

        assert result["document_id"] == document.document_id
        assert result["title"] == "AI Trading WSP"
        assert result["framework_id"] == "FINRA-3110"
        assert len(result["procedures"]) == 4
        assert len(result["versions"]) == 1


# =============================================================================
# ReviewSchedule Tests
# =============================================================================

class TestReviewSchedule:
    """Tests for ReviewSchedule dataclass."""

    def test_create_schedule(self, engine, sample_procedure):
        """Test creating a ReviewSchedule."""
        schedule = engine.set_review_cadence(
            procedure=sample_procedure,
            cadence=ReviewCadence.MONTHLY,
            reviewer_role="Compliance Manager",
            next_review_date="2026-05-01",
        )

        assert schedule.schedule_id is not None
        assert schedule.procedure_id == sample_procedure.procedure_id
        assert schedule.cadence == ReviewCadence.MONTHLY
        assert schedule.next_review_date == "2026-05-01"
        assert schedule.last_review_date is None
        assert schedule.reviewer_role == "Compliance Manager"

    def test_schedule_auto_computes_next_review(self, engine, sample_procedure):
        """Verify next review date is computed from cadence."""
        schedule = engine.set_review_cadence(
            procedure=sample_procedure,
            cadence=ReviewCadence.WEEKLY,
            reviewer_role="Manager",
        )

        # Should be approximately 7 days from now
        next_date = datetime.strptime(schedule.next_review_date, "%Y-%m-%d").date()
        today = datetime.now(timezone.utc).date()
        delta = (next_date - today).days

        assert 6 <= delta <= 8  # Allow some variance

    def test_schedule_is_frozen(self, engine, sample_procedure):
        """Verify ReviewSchedule is immutable."""
        schedule = engine.set_review_cadence(
            procedure=sample_procedure,
            cadence=ReviewCadence.MONTHLY,
            reviewer_role="Manager",
        )

        with pytest.raises(AttributeError):
            schedule.cadence = ReviewCadence.QUARTERLY


# =============================================================================
# Validation Tests
# =============================================================================

class TestValidation:
    """Tests for validation functions."""

    def test_validate_valid_procedure(self, engine):
        """Test validating a valid procedure."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Valid Procedure",
            description="Valid description",
            ucl_control_id="UCL-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Valid Role",
        )

        violations = validate_procedure(procedure)
        assert len(violations) == 0

    def test_validate_procedure_missing_title(self, store):
        """Test validation catches missing title."""
        engine = WSPDocumentationEngine(store)

        with pytest.raises(WSPSchemaError) as exc_info:
            engine.create_procedure(
                category=ProcedureCategory.MODEL_VALIDATION,
                title="",
                description="Description",
                ucl_control_id="UCL-001",
                review_cadence=ReviewCadence.MONTHLY,
                responsible_role="Role",
            )

        assert "title" in str(exc_info.value).lower()

    def test_validate_procedure_missing_description(self, store):
        """Test validation catches missing description."""
        engine = WSPDocumentationEngine(store)

        with pytest.raises(WSPSchemaError) as exc_info:
            engine.create_procedure(
                category=ProcedureCategory.MODEL_VALIDATION,
                title="Title",
                description="",
                ucl_control_id="UCL-001",
                review_cadence=ReviewCadence.MONTHLY,
                responsible_role="Role",
            )

        assert "description" in str(exc_info.value).lower()

    def test_validate_procedure_missing_ucl_control(self, store):
        """Test validation catches missing UCL control ID."""
        engine = WSPDocumentationEngine(store)

        with pytest.raises(WSPSchemaError) as exc_info:
            engine.create_procedure(
                category=ProcedureCategory.MODEL_VALIDATION,
                title="Title",
                description="Description",
                ucl_control_id="",
                review_cadence=ReviewCadence.MONTHLY,
                responsible_role="Role",
            )

        assert "ucl" in str(exc_info.value).lower()

    def test_validate_procedure_missing_responsible_role(self, store):
        """Test validation catches missing responsible role."""
        engine = WSPDocumentationEngine(store)

        with pytest.raises(WSPSchemaError) as exc_info:
            engine.create_procedure(
                category=ProcedureCategory.MODEL_VALIDATION,
                title="Title",
                description="Description",
                ucl_control_id="UCL-001",
                review_cadence=ReviewCadence.MONTHLY,
                responsible_role="",
            )

        assert "role" in str(exc_info.value).lower()

    def test_validate_document_no_procedures(self, store):
        """Test validation catches document with no procedures."""
        engine = WSPDocumentationEngine(store)

        with pytest.raises(WSPSchemaError) as exc_info:
            engine.generate_wsp_document(
                title="Empty Document",
                procedures=(),
                version="1.0.0",
            )

        assert "no procedures" in str(exc_info.value).lower()

    def test_validate_all_violations_reported(self, store):
        """Test that all validation violations are reported together."""
        engine = WSPDocumentationEngine(store)

        with pytest.raises(WSPSchemaError) as exc_info:
            engine.create_procedure(
                category=ProcedureCategory.MODEL_VALIDATION,
                title="",
                description="",
                ucl_control_id="",
                review_cadence=ReviewCadence.MONTHLY,
                responsible_role="",
            )

        error_msg = str(exc_info.value)
        assert "title" in error_msg.lower()
        assert "description" in error_msg.lower()
        assert "ucl" in error_msg.lower()
        assert "role" in error_msg.lower()


# =============================================================================
# WSPDocumentationEngine Tests
# =============================================================================

class TestWSPDocumentationEngine:
    """Tests for WSPDocumentationEngine class."""

    def test_create_procedure_stores_ucl_mapping(self, engine):
        """Verify create_procedure stores UCL control mapping."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Test",
            description="Test",
            ucl_control_id="UCL-MAP-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Test",
        )

        stored_ucl = engine._store.get_ucl_control(procedure.procedure_id)
        assert stored_ucl == "UCL-MAP-001"

    def test_link_ucl_control(self, engine, sample_procedure):
        """Test linking a new UCL control to a procedure."""
        new_procedure = engine.link_ucl_control(
            procedure=sample_procedure,
            ucl_control_id="UCL-NEW-001",
        )

        assert new_procedure.ucl_control_id == "UCL-NEW-001"
        # Original is unchanged (frozen)
        assert sample_procedure.ucl_control_id == "UCL-AI-VAL-001"

        # Store mapping updated
        stored_ucl = engine._store.get_ucl_control(sample_procedure.procedure_id)
        assert stored_ucl == "UCL-NEW-001"

    def test_link_ucl_control_empty_rejects(self, engine, sample_procedure):
        """Test link_ucl_control rejects empty UCL control ID."""
        with pytest.raises(WSPSchemaError) as exc_info:
            engine.link_ucl_control(
                procedure=sample_procedure,
                ucl_control_id="",
            )

        assert "ucl" in str(exc_info.value).lower()

    def test_set_review_cadence_empty_role_rejects(self, engine, sample_procedure):
        """Test set_review_cadence rejects empty reviewer role."""
        with pytest.raises(WSPSchemaError) as exc_info:
            engine.set_review_cadence(
                procedure=sample_procedure,
                cadence=ReviewCadence.MONTHLY,
                reviewer_role="",
            )

        assert "reviewer" in str(exc_info.value).lower()

    def test_generate_wsp_document_framework_id(self, engine, sample_procedures):
        """Verify generated document has correct framework ID."""
        document = engine.generate_wsp_document(
            title="Test WSP",
            procedures=sample_procedures,
            version="1.0.0",
        )

        assert document.framework_id == "FINRA-3110"

    def test_generate_wsp_document_content_hash(self, engine, sample_procedures):
        """Verify generated document has valid content hash."""
        document = engine.generate_wsp_document(
            title="Test WSP",
            procedures=sample_procedures,
            version="1.0.0",
        )

        assert document.content_hash is not None
        assert len(document.content_hash) == 64  # SHA-256 hex length

    def test_get_document_not_found(self, engine):
        """Test get_document raises WSPNotFoundError for missing document."""
        with pytest.raises(WSPNotFoundError):
            engine.get_document("non-existent-id")

    def test_list_documents(self, engine, sample_procedures):
        """Test listing all documents."""
        # Create multiple documents
        engine.generate_wsp_document(
            title="Document 1",
            procedures=sample_procedures[:2],
            version="1.0.0",
        )
        engine.generate_wsp_document(
            title="Document 2",
            procedures=sample_procedures[2:],
            version="1.0.0",
        )

        documents = engine.list_documents()
        assert len(documents) == 2

    def test_get_upcoming_reviews(self, engine, sample_procedures):
        """Test getting upcoming review schedules."""
        # Create schedules with different cadences
        for proc in sample_procedures:
            engine.set_review_cadence(
                procedure=proc,
                cadence=ReviewCadence.DAILY,  # Should show up in 30-day window
                reviewer_role="Reviewer",
            )

        upcoming = engine.get_upcoming_reviews(days_ahead=30)
        assert len(upcoming) == 4


# =============================================================================
# WSPStore Tests
# =============================================================================

class TestWSPStore:
    """Tests for WSPStore class."""

    def test_store_and_get_document(self, store, engine, sample_procedures):
        """Test storing and retrieving a document."""
        document = engine.generate_wsp_document(
            title="Test",
            procedures=sample_procedures,
            version="1.0.0",
        )

        retrieved = store.get_document(document.document_id)
        assert retrieved is not None
        assert retrieved.document_id == document.document_id

    def test_store_document_replaces_previous(self, store, engine, sample_procedures):
        """Test that storing a document replaces previous version."""
        document_v1 = engine.generate_wsp_document(
            title="Test",
            procedures=sample_procedures,
            version="1.0.0",
        )

        document_v2 = engine.generate_wsp_document(
            title="Test Updated",
            procedures=sample_procedures,
            version="2.0.0",
        )

        # Same document_id should have updated title
        retrieved = store.get_document(document_v2.document_id)
        assert retrieved.title == "Test Updated"

    def test_get_documents_by_framework(self, store, engine, sample_procedures):
        """Test filtering documents by framework."""
        engine.generate_wsp_document(
            title="FINRA Doc",
            procedures=sample_procedures,
            version="1.0.0",
        )

        results = store.get_documents_by_framework("FINRA-3110")
        assert len(results) == 1

    def test_store_and_get_schedule(self, store, engine, sample_procedure):
        """Test storing and retrieving a schedule."""
        schedule = engine.set_review_cadence(
            procedure=sample_procedure,
            cadence=ReviewCadence.MONTHLY,
            reviewer_role="Reviewer",
        )

        retrieved = store.get_schedule(sample_procedure.procedure_id)
        assert retrieved is not None
        assert retrieved.schedule_id == schedule.schedule_id

    def test_store_schedule_replaces_previous(self, store, engine, sample_procedure):
        """Test that storing a schedule replaces previous."""
        engine.set_review_cadence(
            procedure=sample_procedure,
            cadence=ReviewCadence.DAILY,
            reviewer_role="Reviewer1",
        )

        engine.set_review_cadence(
            procedure=sample_procedure,
            cadence=ReviewCadence.WEEKLY,
            reviewer_role="Reviewer2",
        )

        retrieved = store.get_schedule(sample_procedure.procedure_id)
        assert retrieved.cadence == ReviewCadence.WEEKLY
        assert retrieved.reviewer_role == "Reviewer2"

    def test_get_schedules_by_cadence(self, store, engine, sample_procedures):
        """Test filtering schedules by cadence."""
        for i, proc in enumerate(sample_procedures):
            cadence = [ReviewCadence.DAILY, ReviewCadence.WEEKLY,
                       ReviewCadence.MONTHLY, ReviewCadence.QUARTERLY][i]
            engine.set_review_cadence(
                procedure=proc,
                cadence=cadence,
                reviewer_role="Reviewer",
            )

        weekly = store.get_schedules_by_cadence(ReviewCadence.WEEKLY)
        assert len(weekly) == 1

    def test_map_procedure_to_ucl(self, store):
        """Test UCL control mapping."""
        store.map_procedure_to_ucl("proc-1", "UCL-001")

        result = store.get_ucl_control("proc-1")
        assert result == "UCL-001"

    def test_get_ucl_control_not_found(self, store):
        """Test UCL control lookup for non-existent procedure."""
        result = store.get_ucl_control("non-existent")
        assert result is None

    def test_list_all_documents(self, store, engine, sample_procedures):
        """Test listing all documents."""
        engine.generate_wsp_document(
            title="Doc1",
            procedures=sample_procedures[:2],
            version="1.0.0",
        )
        engine.generate_wsp_document(
            title="Doc2",
            procedures=sample_procedures[2:],
            version="1.0.0",
        )

        docs = store.list_all_documents()
        assert len(docs) == 2

    def test_list_all_schedules(self, store, engine, sample_procedures):
        """Test listing all schedules."""
        for proc in sample_procedures:
            engine.set_review_cadence(
                procedure=proc,
                cadence=ReviewCadence.MONTHLY,
                reviewer_role="Reviewer",
            )

        schedules = store.list_all_schedules()
        assert len(schedules) == 4

    def test_store_thread_safety_documents(self, store, engine, sample_procedures):
        """Test thread safety of document operations."""
        results = []
        errors = []

        def create_doc(thread_id):
            try:
                doc = engine.generate_wsp_document(
                    title=f"Thread-{thread_id}",
                    procedures=sample_procedures,
                    version="1.0.0",
                )
                results.append(doc)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=create_doc, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(results) == 10

    def test_store_thread_safety_schedules(self, store, engine):
        """Test thread safety of schedule operations."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Test",
            description="Test",
            ucl_control_id="UCL-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Test",
        )

        results = []
        errors = []

        def set_cadence(thread_id):
            try:
                schedule = engine.set_review_cadence(
                    procedure=procedure,
                    cadence=ReviewCadence.MONTHLY,
                    reviewer_role=f"Reviewer-{thread_id}",
                )
                results.append(schedule)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=set_cadence, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        # Last writer wins, so we should have 10 results but only 1 schedule in store
        assert len(store.list_all_schedules()) == 1


# =============================================================================
# Determinism Tests
# =============================================================================

class TestDeterminism:
    """Tests for deterministic, reproducible output."""

    def test_content_hash_is_deterministic(self, engine, sample_procedures):
        """Verify content hash is deterministic for same inputs."""
        doc1 = engine.generate_wsp_document(
            title="Test",
            procedures=sample_procedures,
            version="1.0.0",
        )

        doc2 = engine.generate_wsp_document(
            title="Test",
            procedures=sample_procedures,
            version="1.0.0",
        )

        # Different document IDs, but same content structure
        hash1 = compute_content_hash("fixed-id", sample_procedures, "1.0.0")
        hash2 = compute_content_hash("fixed-id", sample_procedures, "1.0.0")

        assert hash1 == hash2

    def test_content_hash_changes_with_procedure(self, engine, sample_procedures):
        """Verify content hash changes when procedures change."""
        hash1 = compute_content_hash("doc1", sample_procedures, "1.0.0")

        # Modify one procedure
        modified = list(sample_procedures)
        modified[0] = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Modified Title",
            description="Modified",
            ucl_control_id="UCL-MOD-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Modified Role",
        )

        hash2 = compute_content_hash("doc1", tuple(modified), "1.0.0")

        assert hash1 != hash2

    def test_timestamps_are_utc(self, engine):
        """Verify all timestamps use UTC timezone."""
        procedure = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Test",
            description="Test",
            ucl_control_id="UCL-001",
            review_cadence=ReviewCadence.MONTHLY,
            responsible_role="Test",
        )

        # Parse and verify timezone
        dt = datetime.fromisoformat(procedure.created_at)
        assert dt.tzinfo == timezone.utc


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for complete WSP workflows."""

    def test_full_wsp_creation_workflow(self, store):
        """Test complete WSP document creation workflow."""
        engine = WSPDocumentationEngine(store)

        # Create procedures
        proc1 = engine.create_procedure(
            category=ProcedureCategory.MODEL_VALIDATION,
            title="Model Validation",
            description="Validates models",
            ucl_control_id="UCL-VAL-001",
            review_cadence=ReviewCadence.QUARTERLY,
            responsible_role="Model Risk Officer",
        )

        proc2 = engine.create_procedure(
            category=ProcedureCategory.TRADE_SUPERVISION,
            title="Trade Supervision",
            description="Supervises trades",
            ucl_control_id="UCL-TRD-001",
            review_cadence=ReviewCadence.DAILY,
            responsible_role="Trading Principal",
        )

        # Set review cadences
        schedule1 = engine.set_review_cadence(
            procedure=proc1,
            cadence=ReviewCadence.QUARTERLY,
            reviewer_role="Senior Model Risk Officer",
        )

        schedule2 = engine.set_review_cadence(
            procedure=proc2,
            cadence=ReviewCadence.DAILY,
            reviewer_role="Head of Trading",
        )

        # Generate document
        document = engine.generate_wsp_document(
            title="Integrated WSP Document",
            procedures=(proc1, proc2),
            version="1.0.0",
            change_description="Initial integrated document",
            approver="Chief Compliance Officer",
        )

        # Verify document
        assert document.document_id is not None
        assert len(document.procedures) == 2
        assert document.framework_id == "FINRA-3110"

        # Verify UCL mappings
        assert store.get_ucl_control(proc1.procedure_id) == "UCL-VAL-001"
        assert store.get_ucl_control(proc2.procedure_id) == "UCL-TRD-001"

        # Verify schedules
        assert store.get_schedule(proc1.procedure_id) is not None
        assert store.get_schedule(proc2.procedure_id) is not None

    def test_create_default_ai_trading_wsp(self):
        """Test the convenience function for default WSP creation."""
        engine, document = create_default_ai_trading_wsp(
            approver="Test Approver"
        )

        assert engine is not None
        assert document is not None
        assert document.framework_id == "FINRA-3110"
        assert len(document.procedures) == 4

        # Verify all categories are covered
        categories = {p.category for p in document.procedures}
        assert ProcedureCategory.MODEL_VALIDATION in categories
        assert ProcedureCategory.TRADE_SUPERVISION in categories
        assert ProcedureCategory.CUSTOMER_COMMUNICATIONS in categories
        assert ProcedureCategory.RECORD_KEEPING in categories

        # Verify document is approved
        current_version = document.get_current_version()
        assert current_version is not None
        assert current_version.status == DocumentStatus.APPROVED
        assert current_version.approved_by == "Test Approver"

    def test_ucl_control_traceability(self, store, engine):
        """Test UCL control traceability end-to-end."""
        # Create procedure with UCL control
        procedure = engine.create_procedure(
            category=ProcedureCategory.RECORD_KEEPING,
            title="Record Keeping",
            description="Keeps records",
            ucl_control_id="UCL-TRACE-001",
            review_cadence=ReviewCadence.ANNUAL,
            responsible_role="CCO",
        )

        # Verify UCL control is stored
        stored_ucl = engine._store.get_ucl_control(procedure.procedure_id)
        assert stored_ucl == "UCL-TRACE-001"

        # Verify UCL control in procedure
        assert procedure.ucl_control_id == "UCL-TRACE-001"

        # Include in document
        document = engine.generate_wsp_document(
            title="Traceability Test",
            procedures=(procedure,),
            version="1.0.0",
        )

        # Verify UCL control in document
        doc_procedure = document.get_procedure(procedure.procedure_id)
        assert doc_procedure is not None
        assert doc_procedure.ucl_control_id == "UCL-TRACE-001"

    def test_version_history_tracking(self, engine, sample_procedures):
        """Test version history is properly tracked."""
        # Create initial document
        doc_v1 = engine.generate_wsp_document(
            title="Versioned Document",
            procedures=sample_procedures,
            version="1.0.0",
            change_description="Initial version",
            approver="Approver1",
        )

        # Create new version (new document with superseded tracking)
        doc_v2 = engine.generate_wsp_document(
            title="Versioned Document",
            procedures=sample_procedures,
            version="2.0.0",
            change_description="Updated procedures",
            approver="Approver2",
        )

        # Verify v2 has correct version
        v2_version = doc_v2.get_current_version()
        assert v2_version.version == "2.0.0"
        assert v2_version.approved_by == "Approver2"
        assert v2_version.change_description == "Updated procedures"


# =============================================================================
# FINRA Rule 3110(b) Compliance Tests
# =============================================================================

class TestFINRARule3110bCompliance:
    """Tests verifying FINRA Rule 3110(b) compliance requirements."""

    def test_all_ai_trading_categories_covered(self):
        """Verify all AI/algorithmic trading categories have procedures."""
        engine, document = create_default_ai_trading_wsp()

        categories = {p.category for p in document.procedures}

        # All four required categories must be present
        assert ProcedureCategory.MODEL_VALIDATION in categories
        assert ProcedureCategory.TRADE_SUPERVISION in categories
        assert ProcedureCategory.CUSTOMER_COMMUNICATIONS in categories
        assert ProcedureCategory.RECORD_KEEPING in categories

    def test_each_procedure_has_ucl_control(self, engine, sample_procedures):
        """Verify each procedure references a UCL control ID."""
        for proc in sample_procedures:
            assert proc.ucl_control_id is not None
            assert proc.ucl_control_id.strip() != ""

    def test_each_procedure_has_review_cadence(self, engine, sample_procedures):
        """Verify each procedure has a defined review cadence."""
        for proc in sample_procedures:
            assert proc.review_cadence is not None
            # Minimum annual review per Rule 3110(b)
            assert proc.review_cadence in [
                ReviewCadence.DAILY,
                ReviewCadence.WEEKLY,
                ReviewCadence.MONTHLY,
                ReviewCadence.QUARTERLY,
                ReviewCadence.ANNUAL,
            ]

    def test_document_is_versioned(self, engine, sample_procedures):
        """Verify document has version information."""
        document = engine.generate_wsp_document(
            title="Versioned WSP",
            procedures=sample_procedures,
            version="1.0.0",
        )

        assert document.version is not None
        assert document.version.strip() != ""
        assert len(document.versions) > 0

    def test_document_is_traceable(self, engine, sample_procedures):
        """Verify document has traceability features."""
        document = engine.generate_wsp_document(
            title="Traceable WSP",
            procedures=sample_procedures,
            version="1.0.0",
            approver="Compliance Officer",
        )

        # Document ID for traceability
        assert document.document_id is not None

        # Content hash for integrity
        assert document.content_hash is not None

        # Timestamps for audit trail
        assert document.created_at is not None
        assert document.updated_at is not None

        # Version history
        version = document.get_current_version()
        assert version is not None
        assert version.approved_at is not None
        assert version.approved_by is not None


# =============================================================================
# Module Exports Test
# =============================================================================

class TestModuleExports:
    """Tests verifying module exports are correct."""

    def test_all_public_exports_available(self):
        """Verify all public exports are available."""
        from src.protocols.runtime.compliance.financial.wsp_documentation import (
            ProcedureCategory,
            ReviewCadence,
            DocumentStatus,
            WSPVersion,
            WSPStore,
            WSPDocumentationEngine,
            WSPSchemaError,
            WSPNotFoundError,
            create_default_ai_trading_wsp,
        )

        # Verify they're the right types
        assert ProcedureCategory.MODEL_VALIDATION in ProcedureCategory
        assert ReviewCadence.ANNUAL in ReviewCadence
        assert DocumentStatus.APPROVED in DocumentStatus


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
