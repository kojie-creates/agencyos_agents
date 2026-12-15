"""
WQ-UNI-139 — Guided EVF Intake Session Engine.

Implements a guided intake session engine for EVF (Enterprise Verification Framework)
onboarding. Provides session management, question-answer recording, and completion
validation for system onboarding workflows.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All required questions must be answered before session completion —
     MissingRequiredAnswersError raised otherwise.
  5. All sessions carry started_at ISO8601 UTC timestamp.
  6. Sessions are immutable — answer() returns a new session copy.
  7. No downstream system may rely on a session that has not been validated.

Integration:
  - Session store: In-memory, thread-safe store matching ComplianceStore pattern.
  - Question registry: Pre-defined question catalog with domain classification.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class MissingRequiredAnswersError(ValueError):
    """
    Raised when attempting to complete a session with unanswered required questions.

    Attributes:
        unanswered_questions: Non-empty list of question_ids that are required
            but have not been answered. All violations reported together — never
            truncated.
    """

    def __init__(self, unanswered_questions: List[str]) -> None:
        if not unanswered_questions:
            raise AssertionError(
                "MissingRequiredAnswersError must be raised with at least one "
                "unanswered required question"
            )
        self.unanswered_questions = unanswered_questions
        names = ", ".join(unanswered_questions)
        super().__init__(
            f"Session cannot complete with unanswered required questions: {names}"
        )


class SessionNotFoundError(KeyError):
    """
    Raised when attempting to access a session that does not exist.
    """

    def __init__(self, session_id: str) -> None:
        super().__init__(f"Session not found: {session_id}")


class QuestionNotFoundError(KeyError):
    """
    Raised when attempting to answer a question that is not registered.
    """

    def __init__(self, question_id: str) -> None:
        super().__init__(f"Question not found: {question_id}")


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IntakeQuestion:
    """
    A single question in the EVF intake questionnaire.

    Fields:
        question_id: Unique identifier for this question.
        text:        The question text presented to the user.
        domain:      Domain classification (e.g. "security", "compliance", "infrastructure").
        required:    Whether this question must be answered before session completion.
    """
    question_id: str
    text: str
    domain: str
    required: bool


@dataclass(frozen=True)
class IntakeSession:
    """
    An immutable EVF intake session.

    Tracks a system's progress through the intake questionnaire. Sessions are
    immutable — answering a question returns a new session copy.

    Fields:
        session_id:  Unique identifier for this session (uuid4).
        system_id:   Opaque identifier of the system being onboarded.
        answers:     Dict mapping question_id -> answer string.
        started_at:  ISO8601 UTC timestamp of session creation.
        complete:    Whether the session has been marked complete.
    """
    session_id: str
    system_id: str
    answers: Dict[str, str]
    started_at: str
    complete: bool

    def get_answer(self, question_id: str) -> Optional[str]:
        """Return the answer for a question, or None if not answered."""
        return self.answers.get(question_id)

    def answered_questions(self) -> Set[str]:
        """Return set of question_ids that have been answered."""
        return set(self.answers.keys())


@dataclass(frozen=True)
class QuestionRegistry:
    """
    Registry of all available intake questions.

    Provides a central catalog of questions that can be used across sessions.
    Questions are indexed by question_id.
    """
    questions: tuple[IntakeQuestion, ...]

    def get_question(self, question_id: str) -> Optional[IntakeQuestion]:
        """Return the IntakeQuestion for the given question_id, or None."""
        for q in self.questions:
            if q.question_id == question_id:
                return q
        return None

    def required_questions(self) -> List[IntakeQuestion]:
        """Return list of all required questions."""
        return [q for q in self.questions if q.required]

    def questions_by_domain(self, domain: str) -> List[IntakeQuestion]:
        """Return list of questions in the given domain."""
        return [q for q in self.questions if q.domain == domain]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_session_completion(
    session: IntakeSession,
    registry: QuestionRegistry,
) -> None:
    """
    Validate that a session has answered all required questions.

    Args:
        session:  The IntakeSession to validate.
        registry: The QuestionRegistry containing all question definitions.

    Raises:
        MissingRequiredAnswersError: If any required question has not been
            answered. All missing questions reported together — never short-circuited.

    Returns:
        None on success (all required questions answered).
    """
    answered = session.answered_questions()
    missing: List[str] = []

    for question in registry.required_questions():
        if question.question_id not in answered:
            missing.append(question.question_id)

    if missing:
        raise MissingRequiredAnswersError(missing)


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class IntakeSessionStore:
    """
    In-memory, thread-safe store for IntakeSession records.

    Supports write and lookup by session_id and system_id.
    No persistence layer — in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: Dict[str, IntakeSession] = {}

    def save_session(self, session: IntakeSession) -> None:
        """Store or update a session."""
        with self._lock:
            self._sessions[session.session_id] = session

    def get_session(self, session_id: str) -> Optional[IntakeSession]:
        """Return the session for the given session_id, or None."""
        with self._lock:
            return self._sessions.get(session_id)

    def get_sessions_by_system(self, system_id: str) -> List[IntakeSession]:
        """Return all sessions for the given system_id."""
        with self._lock:
            return [s for s in self._sessions.values() if s.system_id == system_id]

    def list_all_sessions(self) -> List[IntakeSession]:
        """Return all sessions."""
        with self._lock:
            return list(self._sessions.values())


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class GuidedEVFIntakeEngine:
    """
    Orchestrates guided EVF intake sessions for system onboarding.

    Responsibilities:
      - start_session(): Create a new intake session for a system.
      - answer(): Record an answer to a question, returning updated session.
      - complete_session(): Mark a session as complete after validation.
      - get_session(): Retrieve a session by ID.

    All operations write to the provided IntakeSessionStore. Sessions are
    immutable — answer() and complete_session() return new session copies.

    Admissibility rules:
      - Required questions must be answered before complete_session() succeeds.
      - Sessions are immutable — mutations return new copies.
      - All timestamps are ISO8601 UTC.
    """

    def __init__(
        self,
        store: IntakeSessionStore,
        registry: QuestionRegistry,
    ) -> None:
        self._store = store
        self._registry = registry

    def start_session(self, system_id: str) -> IntakeSession:
        """
        Create a new intake session for a system.

        Args:
            system_id: Opaque identifier of the system being onboarded.

        Returns:
            A new IntakeSession with empty answers and started_at timestamp.
        """
        session_id = str(uuid.uuid4())
        started_at = datetime.now(timezone.utc).isoformat()
        session = IntakeSession(
            session_id=session_id,
            system_id=system_id,
            answers={},
            started_at=started_at,
            complete=False,
        )
        self._store.save_session(session)
        return session

    def answer(
        self,
        session_id: str,
        question_id: str,
        answer: str,
    ) -> IntakeSession:
        """
        Record an answer to a question.

        Sessions are immutable — this method returns a new session copy with
        the answer recorded.

        Args:
            session_id:  The session to update.
            question_id: The question being answered.
            answer:      The answer string.

        Returns:
            A new IntakeSession copy with the answer recorded.

        Raises:
            SessionNotFoundError: If the session does not exist.
            QuestionNotFoundError: If the question is not registered.
        """
        session = self._store.get_session(session_id)
        if session is None:
            raise SessionNotFoundError(session_id)

        question = self._registry.get_question(question_id)
        if question is None:
            raise QuestionNotFoundError(question_id)

        new_answers = dict(session.answers)
        new_answers[question_id] = answer

        new_session = replace(session, answers=new_answers)
        self._store.save_session(new_session)
        return new_session

    def complete_session(self, session_id: str) -> IntakeSession:
        """
        Mark a session as complete.

        Validates that all required questions have been answered before
        marking the session complete.

        Args:
            session_id: The session to complete.

        Returns:
            A new IntakeSession copy with complete=True.

        Raises:
            SessionNotFoundError: If the session does not exist.
            MissingRequiredAnswersError: If required questions are unanswered.
        """
        session = self._store.get_session(session_id)
        if session is None:
            raise SessionNotFoundError(session_id)

        validate_session_completion(session, self._registry)

        new_session = replace(session, complete=True)
        self._store.save_session(new_session)
        return new_session

    def get_session(self, session_id: str) -> IntakeSession:
        """
        Retrieve a session by ID.

        Args:
            session_id: The session to retrieve.

        Returns:
            The IntakeSession.

        Raises:
            SessionNotFoundError: If the session does not exist.
        """
        session = self._store.get_session(session_id)
        if session is None:
            raise SessionNotFoundError(session_id)
        return session
