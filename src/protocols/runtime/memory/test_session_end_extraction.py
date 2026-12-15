"""
Tests for session-end extraction trigger (WQ-073).

Covers the two required cases:
  1. Session end triggers extraction exactly once per session
  2. Repeated close signals do not produce duplicate writes
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import patch


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_temp_meta(tmp: Path, session_id: str | None = None) -> Path:
    meta_file = tmp / "persistent_context_meta.json"
    if session_id:
        meta_file.write_text(
            json.dumps({"last_extracted_session": session_id, "last_extraction_at": "2026-01-01T00:00:00+00:00"}),
            encoding="utf-8",
        )
    else:
        meta_file.write_text("{}", encoding="utf-8")
    return meta_file


def _read_meta(meta_file: Path) -> dict:
    try:
        return json.loads(meta_file.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Case 1: session end triggers extraction exactly once
# ---------------------------------------------------------------------------

def test_session_end_triggers_extraction_once():
    """handle_session_end writes facts and marks session; second call is skipped."""
    from . import persistent_context as pc
    from ..entry.runtime_entrypoint_wired import handle_session_end

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        context_file = tmp / "persistent_context.md"
        meta_file = tmp / "persistent_context_meta.json"
        meta_file.write_text("{}", encoding="utf-8")

        with (
            patch.object(pc, "_CONTEXT_FILE", context_file),
            patch.object(pc, "_META_FILE", meta_file),
        ):
            session_id = "run-test-session-001"

            # First call — should write the fact
            result1 = handle_session_end(
                facts=["Kojie prefers async workflows"],
                session_id=session_id,
            )
            assert result1["skipped"] is False, "First call must not be skipped"
            assert result1["written"] == 1, f"Expected 1 written, got {result1['written']}"
            assert result1["failed"] == 0
            assert result1["session_id"] == session_id

            # Meta must reflect extracted session
            meta = _read_meta(meta_file)
            assert meta.get("last_extracted_session") == session_id

            # Second call — same session must be skipped (idempotency guard)
            result2 = handle_session_end(
                facts=["Kojie prefers async workflows"],
                session_id=session_id,
            )
            assert result2["skipped"] is True, "Second call must be skipped — session already extracted"
            assert result2["written"] == 0


# ---------------------------------------------------------------------------
# Case 2: repeated close signals do not produce duplicate writes
# ---------------------------------------------------------------------------

def test_repeated_close_signals_no_duplicate_writes():
    """Repeated handle_session_end calls for same session do not produce multiple writes."""
    from . import persistent_context as pc
    from ..entry.runtime_entrypoint_wired import handle_session_end

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        context_file = tmp / "persistent_context.md"
        meta_file = tmp / "persistent_context_meta.json"
        meta_file.write_text("{}", encoding="utf-8")

        with (
            patch.object(pc, "_CONTEXT_FILE", context_file),
            patch.object(pc, "_META_FILE", meta_file),
        ):
            session_id = "run-test-session-002"
            fact = "InnerLight runtime is event-driven"

            # Fire session-end signal three times
            r1 = handle_session_end(facts=[fact], session_id=session_id)
            r2 = handle_session_end(facts=[fact], session_id=session_id)
            r3 = handle_session_end(facts=[fact], session_id=session_id)

            # Only the first should write
            assert r1["written"] == 1
            assert r2["skipped"] is True
            assert r3["skipped"] is True

            # Confirm only one block written to context file
            if context_file.exists():
                content = context_file.read_text(encoding="utf-8")
                block_count = content.count("fact_id:")
                assert block_count == 1, f"Expected 1 fact block, found {block_count}"


# ---------------------------------------------------------------------------
# Case 3: extraction without facts marks session without writing
# ---------------------------------------------------------------------------

def test_session_end_no_facts_marks_session():
    """handle_session_end with no facts marks the session as evaluated without writing."""
    from . import persistent_context as pc
    from ..entry.runtime_entrypoint_wired import handle_session_end

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        context_file = tmp / "persistent_context.md"
        meta_file = tmp / "persistent_context_meta.json"
        meta_file.write_text("{}", encoding="utf-8")

        with (
            patch.object(pc, "_CONTEXT_FILE", context_file),
            patch.object(pc, "_META_FILE", meta_file),
        ):
            session_id = "run-test-session-003"

            result = handle_session_end(facts=None, session_id=session_id)
            assert result["skipped"] is False
            assert result["written"] == 0
            assert result["failed"] == 0

            # Session must still be marked as evaluated
            meta = _read_meta(meta_file)
            assert meta.get("last_extracted_session") == session_id

            # Second call must be skipped
            result2 = handle_session_end(facts=["new fact"], session_id=session_id)
            assert result2["skipped"] is True


# ---------------------------------------------------------------------------
# Case 4: fail-safe — extraction error does not propagate
# ---------------------------------------------------------------------------

def test_session_end_fail_safe_on_error():
    """handle_session_end returns a safe dict on unexpected internal failure."""
    from ..entry import runtime_entrypoint_wired as ep

    # Patch the alias bound in the entrypoint module directly
    with patch.object(ep, "_pc_was_session_extracted", side_effect=RuntimeError("simulated failure")):
        result = ep.handle_session_end(facts=["some fact"], session_id="run-fail-safe-test")
        # Must return without raising; error key present
        assert "error" in result
        assert result["error"] == "fail_safe"


# ---------------------------------------------------------------------------
# Case 5: admissibility gate blocks extraction (WQ-067 enforcement)
# ---------------------------------------------------------------------------

def test_session_end_skips_when_admissibility_gate_blocks():
    """handle_session_end skips extraction when WQ-067 gate returns inadmissible."""
    from ..entry import runtime_entrypoint_wired as ep
    from ..router.app_state import AdmissibilityResult
    from unittest.mock import MagicMock

    # Simulate gate returning inadmissible (e.g. re-entrant call during command execution)
    blocked_verdict = AdmissibilityResult(
        admissible=False,
        reason="authority_violation — re-entrant route() call during active command execution",
    )
    mock_gate = MagicMock()
    mock_gate.evaluate_pre_routing.return_value = blocked_verdict

    original_gate = ep.router._admissibility_gate
    try:
        ep.router._admissibility_gate = mock_gate
        result = ep.handle_session_end(facts=["should not be written"], session_id="run-gate-blocked-test")

        assert result["skipped"] is True, "Extraction must be skipped when gate blocks"
        assert result["written"] == 0
        assert result.get("reason") == "admissibility_gate_blocked"
        mock_gate.evaluate_pre_routing.assert_called_once_with(ep.router.app_state)
    finally:
        ep.router._admissibility_gate = original_gate
