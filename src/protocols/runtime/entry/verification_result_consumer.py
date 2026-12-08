#!/usr/bin/env python3
"""
Verification result consumer for InnerLight.

Reads hook output written by hook_dispatcher.py and returns typed results.
Pure reader — no writes, no router access, no state mutation.

Hook file location (produced by hook_dispatcher.py):
  <state_root>/hooks/hook_post_turn_<turn_id>_<timestamp>.json
  <state_root>/hooks/hook_pre_model_<turn_id>_<timestamp>.json
  (hook_dispatcher._write_hook_record appends _{ts} to the lifecycle string)

Usage:
  consumer = VerificationResultConsumer(state_root)
  result = consumer.get_post_turn(turn_id)
  if result is not None and result.ok:
      ...

Returns None when the requested file is absent — never raises on missing files.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_HOOKS_SUBDIR: str = "hooks"


@dataclass(frozen=True)
class VerdictRecord:
    """Typed representation of a VerifierVerdict written by hook_dispatcher."""
    ok: bool
    status: str
    reason: str = ""
    blocked_stage: str = ""
    detail: str = ""
    checks: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class HookResult:
    """
    Typed representation of a hook_post_turn_<turn_id>.json record.

    Fields mirror the JSON structure written by fire_post_turn_hook().
    present: always True when constructed from a real file.
    """
    turn_id: str
    lifecycle: str
    timestamp_utc: str
    command_name: str
    execution_status: str
    mode: str
    blocked_stage: str
    target_slug: str
    is_command_turn: bool
    verifier_called: bool
    verdict: VerdictRecord | None
    # Convenience: True when verifier was called and verdict.ok is True
    ok: bool
    # Raw source path for audit trail
    source_path: str = ""


def _parse_verdict(raw: dict[str, Any] | None) -> VerdictRecord | None:
    if raw is None:
        return None
    return VerdictRecord(
        ok=bool(raw.get("ok", False)),
        status=str(raw.get("status") or ""),
        reason=str(raw.get("reason") or ""),
        blocked_stage=str(raw.get("blocked_stage") or ""),
        detail=str(raw.get("detail") or ""),
        checks=dict(raw.get("checks") or {}),
    )


def _parse_hook_result(data: dict[str, Any], source_path: str) -> HookResult:
    verifier_called = bool(data.get("verifier_called", False))
    verdict = _parse_verdict(data.get("verdict"))
    ok = verifier_called and verdict is not None and verdict.ok

    return HookResult(
        turn_id=str(data.get("turn_id") or ""),
        lifecycle=str(data.get("lifecycle") or ""),
        timestamp_utc=str(data.get("timestamp_utc") or ""),
        command_name=str(data.get("command_name") or ""),
        execution_status=str(data.get("execution_status") or ""),
        mode=str(data.get("mode") or ""),
        blocked_stage=str(data.get("blocked_stage") or ""),
        target_slug=str(data.get("target_slug") or ""),
        is_command_turn=bool(data.get("is_command_turn", False)),
        verifier_called=verifier_called,
        verdict=verdict,
        ok=ok,
        source_path=source_path,
    )


class VerificationResultConsumer:
    """
    Reads hook output files produced by hook_dispatcher.py.

    state_root: the same Path passed to hook_dispatcher (STATE_ROOT in entrypoint).
    """

    def __init__(self, state_root: Path) -> None:
        self._hooks_dir = state_root / _HOOKS_SUBDIR

    def _read_json(self, path: Path) -> dict[str, Any] | None:
        """Return parsed JSON dict, or None if file absent or unreadable."""
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def get_post_turn(self, turn_id: str) -> HookResult | None:
        """
        Return the post-turn hook result for the given turn_id.

        Actual filename: hook_post_turn_<turn_id>_<timestamp>.json
        (hook_dispatcher._write_hook_record appends _{ts} to the lifecycle argument,
        so the full filename is hook_{lifecycle}_{ts}.json where lifecycle=post_turn_{turn_id})

        Uses glob to locate the file by turn_id prefix; takes the first match.
        Returns None if no matching file exists or cannot be parsed.
        """
        if not self._hooks_dir.exists():
            return None
        matches = sorted(self._hooks_dir.glob(f"hook_post_turn_{turn_id}_*.json"))
        if not matches:
            return None
        data = self._read_json(matches[0])
        if data is None:
            return None
        return _parse_hook_result(data, str(matches[0]))

    def get_pre_model(self, turn_id: str) -> dict[str, Any] | None:
        """
        Return the raw pre-model hook record for the given turn_id.

        Returns the raw dict (not a typed dataclass) — pre-model records
        are checkpoints only, not verifier results.
        Returns None if the file does not exist or cannot be parsed.
        """
        if not self._hooks_dir.exists():
            return None
        matches = sorted(self._hooks_dir.glob(f"hook_pre_model_{turn_id}_*.json"))
        if not matches:
            return None
        return self._read_json(matches[0])

    def latest_post_turn(self) -> HookResult | None:
        """
        Return the most recent post-turn hook result by filename sort.

        Useful when turn_id is not known. For correlated lookups, prefer get_post_turn().
        Returns None if no post-turn files exist.
        """
        if not self._hooks_dir.exists():
            return None
        files = sorted(self._hooks_dir.glob("hook_post_turn_*.json"))
        if not files:
            return None
        data = self._read_json(files[-1])
        if data is None:
            return None
        return _parse_hook_result(data, str(files[-1]))
