"""
Tests for AkuOkuSupabasePersistence — WQ-UNI-3087 / WQ-UNI-3142.

Covers:
- INSERT to each of the 4 Aku/Oku tables via Backend protocol
- Non-blocking failure handling (exception logged, not raised)
- Optional FK fields (classification_id, authority_id)
"""

from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AkuOkuTraceRecord,
    AuthorityValidationResult,
    SplitHandlingDirective,
)
from src.protocols.runtime.compliance.aku_oku.supabase_persistence import (
    AkuOkuSupabasePersistence,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_backend():
    """Patch SupabaseRESTBackend so the adapter uses a mock Backend."""
    with patch("runtime.compliance.aku_oku.supabase_persistence.SupabaseRESTBackend") as cls:
        be = MagicMock()
        be.insert.return_value = []
        cls.return_value = be
        yield be


@pytest.fixture
def persistence(mock_backend: MagicMock) -> AkuOkuSupabasePersistence:
    """Persistence adapter with fake URL/key (no real connection)."""
    return AkuOkuSupabasePersistence(
        url="https://test-project.supabase.co",
        service_key="test-service-key",
    )


@pytest.fixture
def classification() -> AkuOkuClassificationResult:
    """Sample A-category classification."""
    return AkuOkuClassificationResult(
        data_element_id="test_elem_001",
        primary_category=AkuOkuCategory.A,
        secondary_categories=(),
        confidence=0.95,
        classification_basis="Test classification",
        requires_split_handling=False,
        requires_collective_authority=False,
        classified_at="2026-05-01T00:00:00+00:00",
    )


@pytest.fixture
def o_classification() -> AkuOkuClassificationResult:
    """Sample O-category classification."""
    return AkuOkuClassificationResult(
        data_element_id="test_elem_002",
        primary_category=AkuOkuCategory.O,
        secondary_categories=(),
        confidence=0.92,
        classification_basis="Moko kauae detected",
        requires_split_handling=False,
        requires_collective_authority=True,
        classified_at="2026-05-01T00:00:00+00:00",
    )


@pytest.fixture
def directive() -> SplitHandlingDirective:
    """Sample split-handling directive."""
    return SplitHandlingDirective(
        data_element_id="test_elem_003",
        a_content_description="Face image (A-category)",
        o_content_description="Moko kauae present (O-category)",
        o_restrictions=("not_indexed", "not_enrolled"),
        directive_issued_at="2026-05-01T00:00:00+00:00",
    )


@pytest.fixture
def auth_decision() -> AuthorityValidationResult:
    """Sample passed authority decision."""
    return AuthorityValidationResult(
        data_element_id="test_elem_001",
        category=AkuOkuCategory.A,
        individual_consent_granted=True,
        collective_authority_granted=None,
        collective_authority_body=None,
        authority_basis="Individual consent granted",
        validated_at="2026-05-01T00:00:00+00:00",
        passed=True,
    )


@pytest.fixture
def trace() -> AkuOkuTraceRecord:
    """Sample trace record."""
    return AkuOkuTraceRecord(
        trace_id="aku_oku:test_trace_001",
        data_element_id="test_elem_002",
        framework_name="aku_oku",
        framework_origin="InDA / Lisa Pizzoni",
        classification={"primary_category": "o"},
        authority_result={"passed": True},
        authority_body="InDA_certified_tikanga_authority",
        traced_at="2026-05-01T00:00:00+00:00",
    )


# ---------------------------------------------------------------------------
# Classification persistence
# ---------------------------------------------------------------------------

class TestWriteClassification:
    """Tests for write_classification."""

    def _first_row(self, mock_backend):
        """Return the first row from the insert call (positional arg 1)."""
        return mock_backend.insert.call_args.args[1][0]

    def test_inserts_to_correct_table(self, persistence, mock_backend, classification):
        """Verify INSERT to aku_oku_classifications."""
        persistence.write_classification(classification, "face_photo")

        mock_backend.insert.assert_called_once()
        table = mock_backend.insert.call_args.args[0]
        row = self._first_row(mock_backend)
        assert table == "aku_oku_classifications"
        assert row["data_element_id"] == "test_elem_001"
        assert row["primary_category"] == "a"
        assert row["element_type"] == "face_photo"
        assert row["confidence"] == 0.95

    def test_includes_metadata_when_provided(self, persistence, mock_backend, classification):
        """Verify metadata dict is passed through."""
        metadata = {"tenant_id": "ida-nz", "session_id": "sess_001"}
        persistence.write_classification(classification, "face_photo", metadata=metadata)

        row = self._first_row(mock_backend)
        assert row["metadata"] == metadata

    def test_non_blocking_on_failure(self, persistence, mock_backend, classification, caplog):
        """Verify backend failure is logged, not raised."""
        caplog.set_level(logging.WARNING)
        mock_backend.insert.side_effect = RuntimeError("db down")

        # Must not raise
        persistence.write_classification(classification, "face_photo")

        assert len(caplog.records) >= 1
        assert "Aku/Oku Supabase write failed" in caplog.text
        assert "db down" in caplog.text


# ---------------------------------------------------------------------------
# Split directive persistence
# ---------------------------------------------------------------------------

class TestWriteSplitDirective:
    """Tests for write_split_directive."""

    def _first_row(self, mock_backend):
        return mock_backend.insert.call_args.args[1][0]

    def test_inserts_to_correct_table(self, persistence, mock_backend, directive):
        """Verify INSERT to aku_oku_split_directives."""
        persistence.write_split_directive(directive)

        mock_backend.insert.assert_called_once()
        table = mock_backend.insert.call_args.args[0]
        row = self._first_row(mock_backend)
        assert table == "aku_oku_split_directives"
        assert row["data_element_id"] == "test_elem_003"
        assert row["a_content_description"] == "Face image (A-category)"
        assert row["o_restrictions"] == ["not_indexed", "not_enrolled"]

    def test_includes_classification_id(self, persistence, mock_backend, directive):
        """Verify optional classification_id is included."""
        persistence.write_split_directive(directive, classification_id=42)

        row = self._first_row(mock_backend)
        assert row["classification_id"] == 42

    def test_non_blocking_on_failure(self, persistence, mock_backend, directive, caplog):
        """Verify backend failure is logged, not raised."""
        caplog.set_level(logging.WARNING)
        mock_backend.insert.side_effect = RuntimeError("timeout")

        persistence.write_split_directive(directive)

        assert len(caplog.records) >= 1
        assert "timeout" in caplog.text


# ---------------------------------------------------------------------------
# Authority decision persistence
# ---------------------------------------------------------------------------

class TestWriteAuthorityDecision:
    """Tests for write_authority_decision."""

    def _first_row(self, mock_backend):
        return mock_backend.insert.call_args.args[1][0]

    def test_inserts_to_correct_table(self, persistence, mock_backend, auth_decision):
        """Verify INSERT to aku_oku_authority_decisions."""
        persistence.write_authority_decision(auth_decision)

        mock_backend.insert.assert_called_once()
        table = mock_backend.insert.call_args.args[0]
        row = self._first_row(mock_backend)
        assert table == "aku_oku_authority_decisions"
        assert row["data_element_id"] == "test_elem_001"
        assert row["passed"] is True
        assert row["individual_consent_granted"] is True

    def test_includes_classification_id_and_metadata(
        self, persistence, mock_backend, auth_decision
    ):
        """Verify optional FK and metadata."""
        metadata = {"tenant_id": "ida-nz"}

        persistence.write_authority_decision(
            auth_decision, classification_id=7, metadata=metadata
        )

        row = self._first_row(mock_backend)
        assert row["classification_id"] == 7
        assert row["metadata"] == metadata

    def test_non_blocking(self, persistence, mock_backend, auth_decision, caplog):
        """Verify non-blocking on error."""
        caplog.set_level(logging.WARNING)
        mock_backend.insert.side_effect = RuntimeError("http 500")

        persistence.write_authority_decision(auth_decision)

        assert len(caplog.records) >= 1


# ---------------------------------------------------------------------------
# Trace record persistence
# ---------------------------------------------------------------------------

class TestWriteTraceRecord:
    """Tests for write_trace_record."""

    def _first_row(self, mock_backend):
        return mock_backend.insert.call_args.args[1][0]

    def test_inserts_to_correct_table(self, persistence, mock_backend, trace):
        """Verify INSERT to aku_oku_trace_records."""
        persistence.write_trace_record(trace)

        mock_backend.insert.assert_called_once()
        table = mock_backend.insert.call_args.args[0]
        row = self._first_row(mock_backend)
        assert table == "aku_oku_trace_records"
        assert row["trace_id"] == "aku_oku:test_trace_001"
        assert row["classification_snapshot"] == {"primary_category": "o"}

    def test_includes_foreign_keys(self, persistence, mock_backend, trace):
        """Verify optional classification_id and authority_id."""
        persistence.write_trace_record(trace, classification_id=7, authority_id=42)

        row = self._first_row(mock_backend)
        assert row["classification_id"] == 7
        assert row["authority_id"] == 42

    def test_non_blocking(self, persistence, mock_backend, trace, caplog):
        """Verify non-blocking on failure."""
        caplog.set_level(logging.WARNING)
        mock_backend.insert.side_effect = RuntimeError("db unreachable")

        persistence.write_trace_record(trace)

        assert len(caplog.records) >= 1
        assert "db unreachable" in caplog.text


# ---------------------------------------------------------------------------
# Constructor
# ---------------------------------------------------------------------------

class TestConstructor:
    """Tests for AkuOkuSupabasePersistence constructor."""

    def test_strips_trailing_slash(self):
        """Verify trailing slash is removed from URL."""
        p = AkuOkuSupabasePersistence(
            url="https://test.supabase.co/",
            service_key="key",
        )
        assert p._url == "https://test.supabase.co"

    def test_headers_include_auth(self):
        """Verify auth headers are set correctly."""
        p = AkuOkuSupabasePersistence(
            url="https://test.supabase.co",
            service_key="test-key",
        )
        headers = p._headers()
        assert headers["apikey"] == "test-key"
        assert headers["Authorization"] == "Bearer test-key"
        assert headers["Content-Type"] == "application/json"
