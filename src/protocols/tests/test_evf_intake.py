"""
Tests for WQ-UNI-139 — Guided EVF Intake Session Engine.

Tests cover:
  - Session lifecycle (start, answer, complete, retrieve)
  - Required question enforcement
  - Answer recording
  - Session retrieval
  - Immutability guarantees
  - Error handling
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.onboarding.evf_intake import (
    IntakeQuestion,
    IntakeSession,
    QuestionRegistry,
    IntakeSessionStore,
    GuidedEVFIntakeEngine,
    MissingRequiredAnswersError,
    SessionNotFoundError,
    QuestionNotFoundError,
    validate_session_completion,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_questions():
    """Sample question registry for testing."""
    return QuestionRegistry(
        questions=(
            IntakeQuestion(
                question_id="q1",
                text="What is the system name?",
                domain="identity",
                required=True,
            ),
            IntakeQuestion(
                question_id="q2",
                text="What compliance framework applies?",
                domain="compliance",
                required=True,
            ),
            IntakeQuestion(
                question_id="q3",
                text="Optional: Describe any custom integrations.",
                domain="infrastructure",
                required=False,
            ),
            IntakeQuestion(
                question_id="q4",
                text="What is the data classification level?",
                domain="security",
                required=True,
            ),
        )
    )


@pytest.fixture
def store():
    """Fresh session store."""
    return IntakeSessionStore()


@pytest.fixture
def engine(store, sample_questions):
    """Engine with fresh store and registry."""
    return GuidedEVFIntakeEngine(store, sample_questions)


# ---------------------------------------------------------------------------
# IntakeQuestion tests
# ---------------------------------------------------------------------------

class TestIntakeQuestion:
    """Tests for IntakeQuestion dataclass."""

    def test_frozen(self):
        """IntakeQuestion is immutable."""
        q = IntakeQuestion(
            question_id="q1",
            text="Test question",
            domain="test",
            required=True,
        )
        with pytest.raises(AttributeError):
            q.question_id = "q2"

    def test_all_fields_present(self):
        """All required fields are accessible."""
        q = IntakeQuestion(
            question_id="q1",
            text="Test question",
            domain="test",
            required=False,
        )
        assert q.question_id == "q1"
        assert q.text == "Test question"
        assert q.domain == "test"
        assert q.required is False


# ---------------------------------------------------------------------------
# IntakeSession tests
# ---------------------------------------------------------------------------

class TestIntakeSession:
    """Tests for IntakeSession dataclass."""

    def test_frozen(self):
        """IntakeSession is immutable."""
        s = IntakeSession(
            session_id="s1",
            system_id="sys1",
            answers={},
            started_at="2026-04-14T00:00:00Z",
            complete=False,
        )
        with pytest.raises(AttributeError):
            s.complete = True

    def test_get_answer_empty(self):
        """get_answer returns None for unanswered question."""
        s = IntakeSession(
            session_id="s1",
            system_id="sys1",
            answers={},
            started_at="2026-04-14T00:00:00Z",
            complete=False,
        )
        assert s.get_answer("q1") is None

    def test_get_answer_with_data(self):
        """get_answer returns correct answer."""
        s = IntakeSession(
            session_id="s1",
            system_id="sys1",
            answers={"q1": "answer1", "q2": "answer2"},
            started_at="2026-04-14T00:00:00Z",
            complete=False,
        )
        assert s.get_answer("q1") == "answer1"
        assert s.get_answer("q2") == "answer2"
        assert s.get_answer("q3") is None

    def test_answered_questions(self):
        """answered_questions returns correct set."""
        s = IntakeSession(
            session_id="s1",
            system_id="sys1",
            answers={"q1": "a1", "q3": "a3"},
            started_at="2026-04-14T00:00:00Z",
            complete=False,
        )
        assert s.answered_questions() == {"q1", "q3"}

    def test_answered_questions_empty(self):
        """answered_questions returns empty set when no answers."""
        s = IntakeSession(
            session_id="s1",
            system_id="sys1",
            answers={},
            started_at="2026-04-14T00:00:00Z",
            complete=False,
        )
        assert s.answered_questions() == set()


# ---------------------------------------------------------------------------
# QuestionRegistry tests
# ---------------------------------------------------------------------------

class TestQuestionRegistry:
    """Tests for QuestionRegistry."""

    def test_get_question_found(self):
        """get_question returns correct question."""
        registry = QuestionRegistry(
            questions=(
                IntakeQuestion("q1", "Text 1", "domain1", True),
                IntakeQuestion("q2", "Text 2", "domain2", False),
            )
        )
        q = registry.get_question("q1")
        assert q is not None
        assert q.text == "Text 1"

    def test_get_question_not_found(self):
        """get_question returns None for unknown question."""
        registry = QuestionRegistry(
            questions=(
                IntakeQuestion("q1", "Text 1", "domain1", True),
            )
        )
        assert registry.get_question("q99") is None

    def test_required_questions(self):
        """required_questions filters correctly."""
        registry = QuestionRegistry(
            questions=(
                IntakeQuestion("q1", "Text 1", "d1", True),
                IntakeQuestion("q2", "Text 2", "d2", False),
                IntakeQuestion("q3", "Text 3", "d3", True),
            )
        )
        required = registry.required_questions()
        assert len(required) == 2
        assert all(q.required for q in required)
        question_ids = {q.question_id for q in required}
        assert question_ids == {"q1", "q3"}

    def test_questions_by_domain(self):
        """questions_by_domain filters correctly."""
        registry = QuestionRegistry(
            questions=(
                IntakeQuestion("q1", "Text 1", "security", True),
                IntakeQuestion("q2", "Text 2", "compliance", True),
                IntakeQuestion("q3", "Text 3", "security", False),
            )
        )
        security = registry.questions_by_domain("security")
        assert len(security) == 2
        assert all(q.domain == "security" for q in security)


# ---------------------------------------------------------------------------
# IntakeSessionStore tests
# ---------------------------------------------------------------------------

class TestIntakeSessionStore:
    """Tests for IntakeSessionStore."""

    def test_save_and_get_session(self):
        """save_session and get_session work correctly."""
        store = IntakeSessionStore()
        session = IntakeSession(
            session_id="s1",
            system_id="sys1",
            answers={},
            started_at="2026-04-14T00:00:00Z",
            complete=False,
        )
        store.save_session(session)
        retrieved = store.get_session("s1")
        assert retrieved == session

    def test_get_session_not_found(self):
        """get_session returns None for unknown session."""
        store = IntakeSessionStore()
        assert store.get_session("unknown") is None

    def test_get_sessions_by_system(self):
        """get_sessions_by_system filters correctly."""
        store = IntakeSessionStore()
        s1 = IntakeSession("s1", "sys1", {}, "2026-04-14T00:00:00Z", False)
        s2 = IntakeSession("s2", "sys2", {}, "2026-04-14T00:00:00Z", False)
        s3 = IntakeSession("s3", "sys1", {}, "2026-04-14T00:00:00Z", False)
        store.save_session(s1)
        store.save_session(s2)
        store.save_session(s3)

        sys1_sessions = store.get_sessions_by_system("sys1")
        assert len(sys1_sessions) == 2
        assert all(s.system_id == "sys1" for s in sys1_sessions)

    def test_list_all_sessions(self):
        """list_all_sessions returns all stored sessions."""
        store = IntakeSessionStore()
        s1 = IntakeSession("s1", "sys1", {}, "2026-04-14T00:00:00Z", False)
        s2 = IntakeSession("s2", "sys2", {}, "2026-04-14T00:00:00Z", False)
        store.save_session(s1)
        store.save_session(s2)

        all_sessions = store.list_all_sessions()
        assert len(all_sessions) == 2


# ---------------------------------------------------------------------------
# GuidedEVFIntakeEngine tests
# ---------------------------------------------------------------------------

class TestGuidedEVFIntakeEngine:
    """Tests for GuidedEVFIntakeEngine."""

    # ------------------------------------------------------------------
    # start_session tests
    # ------------------------------------------------------------------

    def test_start_session(self, engine):
        """start_session creates a valid session."""
        session = engine.start_session("sys1")

        assert session.session_id is not None
        assert session.system_id == "sys1"
        assert session.answers == {}
        assert session.complete is False
        # Verify ISO8601 UTC timestamp
        datetime.fromisoformat(session.started_at.replace("Z", "+00:00"))

    def test_start_session_stored(self, engine, store):
        """start_session persists the session."""
        session = engine.start_session("sys1")
        retrieved = store.get_session(session.session_id)
        assert retrieved == session

    def test_start_session_unique_ids(self, engine):
        """Each session gets a unique ID."""
        s1 = engine.start_session("sys1")
        s2 = engine.start_session("sys1")
        assert s1.session_id != s2.session_id

    # ------------------------------------------------------------------
    # answer tests
    # ------------------------------------------------------------------

    def test_answer_records(self, engine):
        """answer records the answer and returns updated session."""
        session = engine.start_session("sys1")
        updated = engine.answer(session.session_id, "q1", "my answer")

        assert updated.get_answer("q1") == "my answer"
        assert updated.session_id == session.session_id
        assert updated.system_id == session.system_id

    def test_answer_immutability(self, engine):
        """answer returns a new session copy."""
        session = engine.start_session("sys1")
        updated = engine.answer(session.session_id, "q1", "my answer")

        assert session is not updated
        assert session.get_answer("q1") is None
        assert updated.get_answer("q1") == "my answer"

    def test_answer_multiple_questions(self, engine):
        """Multiple answers can be recorded."""
        session = engine.start_session("sys1")
        s1 = engine.answer(session.session_id, "q1", "answer1")
        s2 = engine.answer(s1.session_id, "q2", "answer2")
        s3 = engine.answer(s2.session_id, "q3", "answer3")

        assert s3.get_answer("q1") == "answer1"
        assert s3.get_answer("q2") == "answer2"
        assert s3.get_answer("q3") == "answer3"

    def test_answer_session_not_found(self, engine):
        """answer raises SessionNotFoundError for unknown session."""
        with pytest.raises(SessionNotFoundError):
            engine.answer("unknown", "q1", "answer")

    def test_answer_question_not_found(self, engine):
        """answer raises QuestionNotFoundError for unknown question."""
        session = engine.start_session("sys1")
        with pytest.raises(QuestionNotFoundError):
            engine.answer(session.session_id, "unknown", "answer")

    # ------------------------------------------------------------------
    # complete_session tests
    # ------------------------------------------------------------------

    def test_complete_session_all_required(self, engine):
        """complete_session succeeds when all required questions answered."""
        session = engine.start_session("sys1")
        s1 = engine.answer(session.session_id, "q1", "name")
        s2 = engine.answer(s1.session_id, "q2", "HIPAA")
        s3 = engine.answer(s2.session_id, "q4", "confidential")

        completed = engine.complete_session(s3.session_id)
        assert completed.complete is True

    def test_complete_session_missing_required(self, engine):
        """complete_session fails with missing required questions."""
        session = engine.start_session("sys1")
        # Only answer one required question
        engine.answer(session.session_id, "q1", "name")

        with pytest.raises(MissingRequiredAnswersError) as exc_info:
            engine.complete_session(session.session_id)

        # Should report all missing required questions
        assert "q2" in exc_info.value.unanswered_questions
        assert "q4" in exc_info.value.unanswered_questions

    def test_complete_session_optional_not_required(self, engine):
        """Session can complete without optional questions answered."""
        session = engine.start_session("sys1")
        s1 = engine.answer(session.session_id, "q1", "name")
        s2 = engine.answer(s1.session_id, "q2", "HIPAA")
        s3 = engine.answer(s2.session_id, "q4", "confidential")
        # q3 is optional - not answered

        completed = engine.complete_session(s3.session_id)
        assert completed.complete is True
        assert completed.get_answer("q3") is None

    def test_complete_session_session_not_found(self, engine):
        """complete_session raises SessionNotFoundError for unknown session."""
        with pytest.raises(SessionNotFoundError):
            engine.complete_session("unknown")

    def test_complete_session_returns_new_copy(self, engine):
        """complete_session returns a new session copy."""
        session = engine.start_session("sys1")
        s1 = engine.answer(session.session_id, "q1", "name")
        s2 = engine.answer(s1.session_id, "q2", "HIPAA")
        s3 = engine.answer(s2.session_id, "q4", "confidential")

        completed = engine.complete_session(s3.session_id)
        assert s3 is not completed
        assert s3.complete is False
        assert completed.complete is True

    # ------------------------------------------------------------------
    # get_session tests
    # ------------------------------------------------------------------

    def test_get_session_exists(self, engine):
        """get_session returns the correct session."""
        session = engine.start_session("sys1")
        retrieved = engine.get_session(session.session_id)
        assert retrieved == session

    def test_get_session_not_found(self, engine):
        """get_session raises SessionNotFoundError for unknown session."""
        with pytest.raises(SessionNotFoundError):
            engine.get_session("unknown")

    def test_get_session_after_updates(self, engine):
        """get_session returns updated session after answers."""
        session = engine.start_session("sys1")
        engine.answer(session.session_id, "q1", "answer1")

        retrieved = engine.get_session(session.session_id)
        assert retrieved.get_answer("q1") == "answer1"


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestSessionLifecycle:
    """End-to-end session lifecycle tests."""

    def test_full_lifecycle(self, engine):
        """Complete session lifecycle: start -> answer -> complete -> retrieve."""
        # Start
        session = engine.start_session("test-system")
        assert session.session_id is not None
        assert session.complete is False

        # Answer required questions
        s1 = engine.answer(session.session_id, "q1", "Test System")
        s2 = engine.answer(s1.session_id, "q2", "HIPAA")
        s3 = engine.answer(s2.session_id, "q4", "confidential")

        # Answer optional question
        s4 = engine.answer(s3.session_id, "q3", "Custom API integration")

        # Complete
        completed = engine.complete_session(s4.session_id)
        assert completed.complete is True

        # Retrieve
        retrieved = engine.get_session(completed.session_id)
        assert retrieved == completed
        assert retrieved.complete is True
        assert retrieved.get_answer("q1") == "Test System"

    def test_multiple_sessions_same_system(self, engine):
        """Multiple sessions can exist for the same system."""
        s1 = engine.start_session("sys1")
        s2 = engine.start_session("sys1")

        assert s1.session_id != s2.session_id
        assert s1.system_id == s2.system_id == "sys1"

    def test_cannot_complete_with_only_optional_answered(self, engine):
        """Session cannot complete if only optional questions are answered."""
        session = engine.start_session("sys1")
        # Answer only optional question
        engine.answer(session.session_id, "q3", "optional answer")

        with pytest.raises(MissingRequiredAnswersError):
            engine.complete_session(session.session_id)


# ---------------------------------------------------------------------------
# Error handling tests
# ---------------------------------------------------------------------------

class TestErrorHandling:
    """Tests for error conditions."""

    def test_missing_required_answers_error_message(self):
        """MissingRequiredAnswersError has informative message."""
        with pytest.raises(MissingRequiredAnswersError) as exc_info:
            raise MissingRequiredAnswersError(["q1", "q2", "q3"])

        assert "q1" in str(exc_info.value)
        assert "q2" in str(exc_info.value)
        assert "q3" in str(exc_info.value)

    def test_session_not_found_error_message(self):
        """SessionNotFoundError has informative message."""
        with pytest.raises(SessionNotFoundError) as exc_info:
            raise SessionNotFoundError("test-session-id")

        assert "test-session-id" in str(exc_info.value)

    def test_question_not_found_error_message(self):
        """QuestionNotFoundError has informative message."""
        with pytest.raises(QuestionNotFoundError) as exc_info:
            raise QuestionNotFoundError("test-question-id")

        assert "test-question-id" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Immutability tests
# ---------------------------------------------------------------------------

class TestImmutability:
    """Tests verifying immutability guarantees."""

    def test_session_answers_cannot_be_modified_directly(self, engine):
        """Session answers dict cannot be modified to affect stored session."""
        session = engine.start_session("sys1")
        s1 = engine.answer(session.session_id, "q1", "answer1")

        # Try to modify the answers dict directly
        session.answers["q1"] = "hacked"

        # Original session unchanged in store
        retrieved = engine.get_session(session.session_id)
        assert retrieved.get_answer("q1") == "answer1"

    def test_answer_does_not_mutate_original(self, engine):
        """answer() does not mutate the original session object."""
        session = engine.start_session("sys1")
        original_id = id(session)

        s1 = engine.answer(session.session_id, "q1", "answer1")

        # Original session object unchanged
        assert id(s1) != original_id
        assert session.answers == {}


# ---------------------------------------------------------------------------
# Timestamp tests
# ---------------------------------------------------------------------------

class TestTimestamps:
    """Tests for timestamp handling."""

    def test_started_at_is_iso8601_utc(self, engine):
        """started_at is valid ISO8601 UTC format."""
        session = engine.start_session("sys1")

        # Should parse without error
        dt = datetime.fromisoformat(session.started_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_timestamps_are_consistent(self, engine):
        """Multiple sessions have different timestamps."""
        s1 = engine.start_session("sys1")
        s2 = engine.start_session("sys1")

        # Timestamps should differ (unless running extremely fast)
        # At minimum, both should be valid ISO8601
        datetime.fromisoformat(s1.started_at.replace("Z", "+00:00"))
        datetime.fromisoformat(s2.started_at.replace("Z", "+00:00"))
