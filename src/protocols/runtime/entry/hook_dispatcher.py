#!/usr/bin/env python3
"""
Runtime lifecycle hook dispatcher for InnerLight.

Fires at two lifecycle checkpoints within handle_user_turn_structured():
  1. pre_model  — called before handle_user_turn() executes
  2. post_turn  — called after TurnResult is assembled

Design constraints:
- Stateless: each call is fully independent, no side effects on router or TurnResult
- Non-mutating: never modifies router state, router attributes, or the caller's return value
- Non-blocking: exceptions are caught internally; hook failure never propagates to the turn

Output file location (deterministic, available for WQ-015 closure logic):
  <state_root>/hooks/hook_pre_model_<utc_iso>.json
  <state_root>/hooks/hook_post_turn_<utc_iso>.json

Timestamp format: YYYYMMDDTHHMMSSZ (UTC, no microseconds)

For command turns, post_turn fires VerifierAgent.verify() and records the VerifierVerdict.
For conversation turns, post_turn records state only — no command contract to evaluate.
Pre_model records a lifecycle checkpoint with input summary and router state snapshot.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ..router.host_router import HostRouter

_HOOKS_SUBDIR: str = "hooks"
_ALLOWED_STATUSES: frozenset[str] = frozenset(
    {"executed", "complete", "blocked", "incomplete", "invalid_command"}
)


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _hooks_dir(state_root: Path) -> Path:
    d = state_root / _HOOKS_SUBDIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_hook_record(state_root: Path, lifecycle: str, record: dict[str, Any]) -> str:
    """Write hook record JSON and return the file path string."""
    ts = _utc_timestamp()
    filename = f"hook_{lifecycle}_{ts}.json"
    path = _hooks_dir(state_root) / filename
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return str(path)


def _router_state_snapshot(router: "HostRouter") -> dict[str, Any]:
    """Non-mutating snapshot of relevant router state fields."""
    event = getattr(router, "last_event_state", None) or {}
    return {
        "command_name": str(event.get("command_name") or ""),
        "execution_status": str(event.get("execution_status") or ""),
        "mode": str(event.get("mode") or ""),
        "blocked_stage": str(event.get("blocked_stage") or ""),
        "target_slug": str(event.get("target_slug") or ""),
    }


def fire_pre_model_hook(
    *,
    state_root: Path,
    router: "HostRouter",
    raw_user_input: str,
    turn_id: str,
) -> str:
    """
    Pre-model lifecycle checkpoint.

    Fires before handle_user_turn() executes.
    Records the incoming input summary and current router state.
    Does not call VerifierAgent (no output exists yet).

    turn_id: shared key passed from handle_user_turn_structured() so pre and
    post hook records for the same turn can be correlated by WQ-015 closure logic.

    Returns the path of the written hook record file.
    On any error, returns "" and suppresses the exception.
    """
    try:
        input_summary = (raw_user_input or "")[:120].replace("\n", " ")
        record: dict[str, Any] = {
            "lifecycle": "pre_model",
            "turn_id": turn_id,
            "timestamp_utc": _utc_timestamp(),
            "input_summary": input_summary,
            "router_state": _router_state_snapshot(router),
            "verifier_called": False,
            "verdict": None,
        }
        return _write_hook_record(state_root, f"pre_model_{turn_id}", record)
    except Exception as exc:
        logger.warning("hook_dispatcher: fire_pre_model_hook failed: %s", exc)
        return ""


def fire_post_turn_hook(
    *,
    state_root: Path,
    router: "HostRouter",
    output: str,
    command_name: str | None,
    execution_status: str,
    mode: str,
    blocked_stage: str,
    target_slug: str,
    turn_id: str,
) -> str:
    """
    Post-turn lifecycle checkpoint.

    Fires after TurnResult is assembled but before it is returned.
    For command turns: calls VerifierAgent.verify() and records the VerifierVerdict.
    For conversation turns: records state only (no command contract to evaluate).

    Returns the path of the written hook record file.
    On any error, returns "" and suppresses the exception.
    """
    try:
        is_command_turn = bool(command_name)
        verdict_record: dict[str, Any] | None = None
        verifier_called = False

        if is_command_turn:
            try:
                from ..agents.verifier_agent import (
                    CandidateOutput,
                    OutputContract,
                    StatePacket,
                    VerifierAgent,
                    VerifierRequest,
                )

                contract = OutputContract(
                    command_name=command_name,
                    required_prefix=f"command: {command_name}\n",
                    allowed_statuses=_ALLOWED_STATUSES,
                    required_order=[],
                    required_fields=[],
                    schema_sections=[],
                )

                # Build StatePacket from available TurnResult fields.
                # Fields not directly available are left as empty strings.
                state = StatePacket(
                    mode=mode,
                    command=command_name,
                    command_category="",
                    target_slug=target_slug,
                    validation_status="",
                    execution_status=execution_status,
                    blocked_stage=blocked_stage,
                    host_probe_results={},
                    packaging_readiness="",
                    execution_readiness="",
                    last_stable_event={},
                )

                candidate = CandidateOutput(response_text=output)

                request = VerifierRequest(
                    output_contract=contract,
                    state_packet=state,
                    candidate_output=candidate,
                    execution_class="command_turn",
                )

                agent = VerifierAgent()
                verdict = agent.verify(request)
                verifier_called = True

                verdict_record = {
                    "ok": verdict.ok,
                    "status": verdict.status,
                    "reason": verdict.reason,
                    "blocked_stage": verdict.blocked_stage,
                    "detail": verdict.detail,
                    "checks": verdict.checks,
                }
            except Exception as exc:
                verdict_record = {
                    "ok": False,
                    "status": "hook_error",
                    "reason": "verifier_agent_unavailable",
                    "detail": str(exc)[:200],
                    "checks": {},
                }

        record: dict[str, Any] = {
            "lifecycle": "post_turn",
            "turn_id": turn_id,
            "timestamp_utc": _utc_timestamp(),
            "command_name": command_name or "",
            "execution_status": execution_status,
            "mode": mode,
            "blocked_stage": blocked_stage,
            "target_slug": target_slug,
            "is_command_turn": is_command_turn,
            "verifier_called": verifier_called,
            "verdict": verdict_record,
        }
        return _write_hook_record(state_root, f"post_turn_{turn_id}", record)
    except Exception as exc:
        logger.warning("hook_dispatcher: fire_post_turn_hook failed: %s", exc)
        return ""
