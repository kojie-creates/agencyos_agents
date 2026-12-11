# coding: utf-8
"""
runtime/compliance/singapore/ai_verify_module.py -- WQ-UNI-3068

AI Verify Testing Framework Compliance Surface.

AI Verify is Singapore's AI testing framework developed by IMDA and PDPC.
It covers five testing dimensions:
  - fairness: Absence of bias against protected groups
  - explainability: Ability to explain AI model decisions
  - robustness: Model resilience to adversarial inputs and edge cases
  - transparency: Disclosure of AI system use and limitations
  - accountability: Clear ownership and governance structures

Key design constraints:
  - AI Verify is VOLUNTARY by default — violations are advisory.
  - When voluntary_mode=False, violations become blocking (mandatory).
  - The `voluntary_mode` flag controls enforcement severity.

This module EMITs:
  - sg_ai_verify_test_submitted
  - sg_ai_verify_test_failure

Emit/consume contract per architect design.
"""

from __future__ import annotations

import uuid
import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional

# ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
from src.protocols.runtime.compliance.singapore.schema import (
    AIVerifyTestResult,
    SINGAPORE_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# AI Verify Module Exceptions
# ---------------------------------------------------------------------------


class AIVerifyComplianceError(Exception):
    """Raised when AI Verify test indicates compliance gap."""
    failure_mode: str = "SG_AI_VERIFY_TEST_FAILURE"


class AIVerifyTestFailure(AIVerifyComplianceError):
    """Raised when one or more AI Verify test categories fail."""
    failure_mode: str = "SG_AI_VERIFY_TEST_FAILURE"


# ---------------------------------------------------------------------------
# ControlViolationWriter integration
# ---------------------------------------------------------------------------

_ai_verify_control_writer: Optional["ControlViolationWriter"] = None
_ai_verify_incident_engine: Optional["IncidentResponseEngine"] = None


def _emit_ai_verify_violation(
    test_id: str,
    entity_id: str,
    violation_type: str,
    detected_at: str,
    blocked: bool,
) -> None:
    """Emit ControlViolationRecord for AI Verify test failures."""
    if not _ai_verify_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040e",
        rule_id="sg-ai-verify-test-failure",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=blocked,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis="role_descriptions.md: Engineering owns AI Verify compliance; UCL-040e fires when AI Verify test categories fail",
    )
    trace_id = f"sg-ai-verify-violation-{uuid.uuid4().hex[:8]}"
    _ai_verify_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    if _ai_verify_incident_engine:
        canonical_incident_emit(record, engine=_ai_verify_incident_engine)


def configure_ai_verify_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for AI Verify violations."""
    global _ai_verify_control_writer
    _ai_verify_control_writer = control_writer


def configure_ai_verify_incident_engine(incident_engine: "IncidentResponseEngine") -> None:
    """Configure the module-level IncidentResponseEngine for canonical incident emit."""
    global _ai_verify_incident_engine
    _ai_verify_incident_engine = incident_engine


# ---------------------------------------------------------------------------
# In-Memory Store
# ---------------------------------------------------------------------------

_ai_verify_results: Dict[str, AIVerifyTestResult] = {}
# Test history by entity_id (extracted from test_id prefix convention or stored)
_ai_verify_history: Dict[str, List[AIVerifyTestResult]] = {}
_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def submit_ai_verify_test(
    test: AIVerifyTestResult,
    *,
    voluntary_mode: bool = True,
) -> None:
    """
    Submit an AI Verify test result.

    In voluntary mode (default), test failures emit advisory violations.
    When voluntary_mode=False, test failures are blocking.

    Args:
        test:           AIVerifyTestResult to submit.
        voluntary_mode: If True, failures are advisory (not blocked).
                        If False, failures are blocking.

    Raises:
        AIVerifyTestFailure: If any test category fails and voluntary_mode is False.
    """
    detected_at = datetime.now(timezone.utc).isoformat()

    # Determine which categories failed
    failed_categories = [
        cat for cat, passed in test.test_categories.items() if not passed
    ]

    with _lock:
        _ai_verify_results[test.test_id] = test

    # Emit submission event
    _emit_ai_verify_submission_event(test=test, voluntary_mode=voluntary_mode)

    if not failed_categories:
        return

    # Emit failure violations for each failed category
    for category in failed_categories:
        _emit_ai_verify_violation(
            test_id=test.test_id,
            entity_id=test.test_id,
            violation_type=f"sg_ai_verify_{category}_failure",
            detected_at=detected_at,
            blocked=not voluntary_mode,
        )

    if not voluntary_mode:
        raise AIVerifyTestFailure(
            f"AI Verify test {test.test_id} failed categories: "
            f"{', '.join(failed_categories)}. "
            f"Blocking mode: mandatory AI Verify compliance required."
        )


def get_ai_verify_results(test_id: str) -> Optional[AIVerifyTestResult]:
    """
    Retrieve AI Verify test result by test ID.

    Args:
        test_id: Test identifier.

    Returns:
        AIVerifyTestResult if found, None otherwise.
    """
    return _ai_verify_results.get(test_id)


def get_test_history(entity_id: str) -> List[AIVerifyTestResult]:
    """
    Retrieve all AI Verify test results for an entity.

    Searches results by matching test IDs that start with the entity_id.

    Args:
        entity_id: Entity identifier.

    Returns:
        List of AIVerifyTestResult for the entity, newest first.
    """
    with _lock:
        results = [
            result for tid, result in _ai_verify_results.items()
            if tid.startswith(entity_id)
        ]
    return sorted(results, key=lambda r: r.test_date, reverse=True)


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_ai_verify_submission_event(
    test: AIVerifyTestResult,
    voluntary_mode: bool,
) -> str:
    """Emit sg_ai_verify_test_submitted to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_ai_verify_test_submitted"
    payload = {
        "test_id": test.test_id,
        "version": test.version,
        "test_date": test.test_date,
        "categories": test.test_categories,
        "voluntary_mode": voluntary_mode,
    }

    return event_log.append_event(
        trace_id=f"sg-ai-verify-{uuid.uuid4().hex[:8]}",
        turn_number=1,
        sequence=1,
        event_type=event_type,
        payload=payload,
        region="SG",
        jurisdiction="SG",
        ai_system_id="obexgate",
    )


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None
