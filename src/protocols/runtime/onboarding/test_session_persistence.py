"""
WQ-UNI-140 — EVF Session Persistence & Resume.

Tests for:
  - SessionSnapshot: frozen dataclass with session_id, state, saved_at, resumable
  - EVFSessionPersistenceEngine: save/load/list_resumable/delete operations
  - SessionPersistenceStore: in-memory thread-safe storage
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.onboarding.evf_intake import (
    IntakeQuestion,
    IntakeSession,
    IntakeSessionStore,
    QuestionRegistry,
)
from src.protocols.runtime.onboarding.session_persistence import (
    EVFSessionPersistenceEngine,
    SessionPersistenceStore,
    SessionSnapshot,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_session(
    session_id: str = "sess_001",
    system_id: str = "sys_001",
    answers: dict | None = None,
    started_at: str | None = None,
    complete: bool = False,
) -> IntakeSession:
    """Create a test IntakeSession."""
    if started_at is None:
        started_at = datetime.now(timezone.utc).isoformat()
    if answers is None:
        answers = {}
    return IntakeSession(
        session_id=session_id,
        system_id=system_id,
        answers=answers,
        started_at=started_at,
        complete=complete,
    )


def make_question_registry() -> QuestionRegistry:
    """Create a test QuestionRegistry."""
    questions = (
        IntakeQuestion(
            question_id="q1",
            text="What is the system name?",
            domain="identity",
            required=True,
        ),
        IntakeQuestion(
            question_id="q2",
            text="What security controls are in place?",
            domain="security",
            required=True,
        ),
        IntakeQuestion(
            question_id="q3",
            text="Optional: Additional notes?",
            domain="general",
            required=False,
        ),
    )
    return QuestionRegistry(questions=questions)


# ---------------------------------------------------------------------------
# SessionSnapshot tests
# ---------------------------------------------------------------------------

class TestSessionSnapshot:
    def test_snapshot_is_frozen(self) -> None:
        """Verify SessionSnapshot is immutable."""
        snapshot = SessionSnapshot(
            session_id="sess_001",
            state={"system_id": "sys_001", "answers": {}, "complete": False},
            saved_at=datetime.now(timezone.utc).isoformat(),
            resumable=True,
        )
        # Attempting to modify should raise an error
        try:
            snapshot.resumable = False  # type: ignore
            assert False, "Expected dataclass to be frozen"
        except (AttributeError, TypeError):
            pass  # Expected for frozen dataclass

    def test_snapshot_fields(self) -> None:
        """Verify all required fields are present."""
        saved_at = datetime.now(timezone.utc).isoformat()
        snapshot = SessionSnapshot(
            session_id="sess_001",
            state={"system_id": "sys_001"},
            saved_at=saved_at,
            resumable=True,
        )
        assert snapshot.session_id == "sess_001"
        assert snapshot.state == {"system_id": "sys_001"}
        assert snapshot.saved_at == saved_at
        assert snapshot.resumable is True


# ---------------------------------------------------------------------------
# SessionPersistenceStore tests
# ---------------------------------------------------------------------------

class TestSessionPersistenceStore:
    def test_save_and_get_snapshot(self) -> None:
        """Test basic save and retrieval."""
        store = SessionPersistenceStore()
        snapshot = SessionSnapshot(
            session_id="sess_001",
            state={"system_id": "sys_001"},
            saved_at=datetime.now(timezone.utc).isoformat(),
            resumable=True,
        )
        store.save_snapshot(snapshot)
        retrieved = store.get_snapshot("sess_001")
        assert retrieved is not None
        assert retrieved.session_id == "sess_001"

    def test_get_nonexistent_returns_none(self) -> None:
        """Test that getting a non-existent session returns None."""
        store = SessionPersistenceStore()
        retrieved = store.get_snapshot("nonexistent")
        assert retrieved is None

    def test_delete_snapshot(self) -> None:
        """Test delete behavior."""
        store = SessionPersistenceStore()
        snapshot = SessionSnapshot(
            session_id="sess_001",
            state={"system_id": "sys_001"},
            saved_at=datetime.now(timezone.utc).isoformat(),
            resumable=True,
        )
        store.save_snapshot(snapshot)
        assert store.delete_snapshot("sess_001") is True
        assert store.get_snapshot("sess_001") is None

    def test_delete_nonexistent_returns_false(self) -> None:
        """Test deleting non-existent session returns False."""
        store = SessionPersistenceStore()
        result = store.delete_snapshot("nonexistent")
        assert result is False

    def test_list_all_snapshots(self) -> None:
        """Test listing all snapshots."""
        store = SessionPersistenceStore()
        for i in range(3):
            store.save_snapshot(SessionSnapshot(
                session_id=f"sess_{i:03d}",
                state={"system_id": f"sys_{i:03d}"},
                saved_at=datetime.now(timezone.utc).isoformat(),
                resumable=True,
            ))
        all_snapshots = store.list_all_snapshots()
        assert len(all_snapshots) == 3

    def test_list_resumable_snapshots(self) -> None:
        """Test filtering by resumable flag."""
        store = SessionPersistenceStore()
        store.save_snapshot(SessionSnapshot(
            session_id="sess_resumable",
            state={"system_id": "sys_001", "complete": False},
            saved_at=datetime.now(timezone.utc).isoformat(),
            resumable=True,
        ))
        store.save_snapshot(SessionSnapshot(
            session_id="sess_complete",
            state={"system_id": "sys_002", "complete": True},
            saved_at=datetime.now(timezone.utc).isoformat(),
            resumable=False,
        ))
        resumable = store.list_resumable_snapshots()
        assert len(resumable) == 1
        assert resumable[0].session_id == "sess_resumable"

    def test_update_existing_snapshot(self) -> None:
        """Test that saving with same session_id updates the snapshot."""
        store = SessionPersistenceStore()
        snapshot_v1 = SessionSnapshot(
            session_id="sess_001",
            state={"version": 1},
            saved_at=datetime.now(timezone.utc).isoformat(),
            resumable=True,
        )
        store.save_snapshot(snapshot_v1)
        snapshot_v2 = SessionSnapshot(
            session_id="sess_001",
            state={"version": 2},
            saved_at=datetime.now(timezone.utc).isoformat(),
            resumable=False,
        )
        store.save_snapshot(snapshot_v2)
        retrieved = store.get_snapshot("sess_001")
        assert retrieved is not None
        assert retrieved.state == {"version": 2}


# ---------------------------------------------------------------------------
# EVFSessionPersistenceEngine tests
# ---------------------------------------------------------------------------

class TestEVFSessionPersistenceEngine:
    def test_save_load_roundtrip(self) -> None:
        """Test save and load roundtrip."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(
            session_id="sess_001",
            system_id="sys_001",
            answers={"q1": "Test System"},
            complete=False,
        )
        snapshot = engine.save(session)
        assert snapshot.session_id == "sess_001"
        assert snapshot.state["system_id"] == "sys_001"
        assert snapshot.state["answers"] == {"q1": "Test System"}
        assert snapshot.state["complete"] is False
        assert snapshot.resumable is True

        loaded = engine.load("sess_001")
        assert loaded is not None
        assert loaded.session_id == snapshot.session_id
        assert loaded.state == snapshot.state

    def test_save_marks_incomplete_session_as_resumable(self) -> None:
        """Test that incomplete sessions are marked resumable."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(complete=False)
        snapshot = engine.save(session)
        assert snapshot.resumable is True

    def test_save_marks_complete_session_as_not_resumable(self) -> None:
        """Test that complete sessions are marked not resumable."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(complete=True)
        snapshot = engine.save(session)
        assert snapshot.resumable is False

    def test_load_nonexistent_returns_none(self) -> None:
        """Test loading non-existent session returns None."""
        engine = EVFSessionPersistenceEngine()
        result = engine.load("nonexistent")
        assert result is None

    def test_list_resumable_filtering(self) -> None:
        """Test list_resumable returns only resumable sessions."""
        engine = EVFSessionPersistenceEngine()
        # Save mix of resumable and complete sessions
        engine.save(make_session(session_id="sess_1", complete=False))
        engine.save(make_session(session_id="sess_2", complete=True))
        engine.save(make_session(session_id="sess_3", complete=False))

        resumable = engine.list_resumable()
        assert len(resumable) == 2
        resumable_ids = {s.session_id for s in resumable}
        assert "sess_1" in resumable_ids
        assert "sess_3" in resumable_ids
        assert "sess_2" not in resumable_ids

    def test_delete_behavior(self) -> None:
        """Test delete returns True for existing, False for non-existent."""
        engine = EVFSessionPersistenceEngine()
        session = make_session()
        engine.save(session)

        # Delete existing
        result = engine.delete("sess_001")
        assert result is True
        assert engine.load("sess_001") is None

        # Delete non-existent
        result = engine.delete("sess_001")
        assert result is False

    def test_state_preserves_all_session_fields(self) -> None:
        """Test that save preserves all session fields in state."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(
            session_id="sess_001",
            system_id="sys_001",
            answers={"q1": "answer1", "q2": "answer2"},
            started_at="2026-04-14T10:00:00+00:00",
            complete=False,
        )
        snapshot = engine.save(session)
        assert snapshot.state["system_id"] == "sys_001"
        assert snapshot.state["answers"] == {"q1": "answer1", "q2": "answer2"}
        assert snapshot.state["complete"] is False
        assert snapshot.state["started_at"] == "2026-04-14T10:00:00+00:00"

    def test_saved_at_is_iso8601_utc(self) -> None:
        """Test that saved_at timestamp is ISO8601 UTC format."""
        engine = EVFSessionPersistenceEngine()
        session = make_session()
        snapshot = engine.save(session)
        # Verify it parses as a valid ISO8601 timestamp
        parsed = datetime.fromisoformat(snapshot.saved_at)
        assert parsed.tzinfo is not None

    def test_custom_store_injection(self) -> None:
        """Test that a custom store can be injected."""
        custom_store = SessionPersistenceStore()
        engine = EVFSessionPersistenceEngine(store=custom_store)
        session = make_session()
        engine.save(session)
        # Verify it's in the custom store
        assert custom_store.get_snapshot("sess_001") is not None


# ---------------------------------------------------------------------------
# Resumable Logic Tests
# ---------------------------------------------------------------------------

class TestResumableLogic:
    def test_resumable_when_not_complete(self) -> None:
        """Session is resumable when complete=False."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(complete=False)
        snapshot = engine.save(session)
        assert snapshot.resumable is True

    def test_not_resumable_when_complete(self) -> None:
        """Session is not resumable when complete=True."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(complete=True)
        snapshot = engine.save(session)
        assert snapshot.resumable is False

    def test_resumable_with_empty_answers(self) -> None:
        """Session with no answers is still resumable if not complete."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(answers={}, complete=False)
        snapshot = engine.save(session)
        assert snapshot.resumable is True

    def test_resumable_with_partial_answers(self) -> None:
        """Session with partial answers is resumable if not complete."""
        engine = EVFSessionPersistenceEngine()
        session = make_session(
            answers={"q1": "answered"},
            complete=False,
        )
        snapshot = engine.save(session)
        assert snapshot.resumable is True

    def test_list_resumable_empty_when_all_complete(self) -> None:
        """list_resumable returns empty when all sessions are complete."""
        engine = EVFSessionPersistenceEngine()
        engine.save(make_session(session_id="s1", complete=True))
        engine.save(make_session(session_id="s2", complete=True))
        resumable = engine.list_resumable()
        assert len(resumable) == 0
