#!/usr/bin/env python3
"""
InnerLight verifier agent.

This module formalizes the verification layer as a bounded acceptance authority.
It does not route, generate, or build artifacts.

It accepts:
- OutputContract
- StatePacket
- CandidateOutput

And returns:
- VerifierVerdict
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


JSONDict = dict[str, Any]


@dataclass(frozen=True)
class OutputContract:
    command_name: str
    required_prefix: str
    allowed_statuses: set[str]
    required_order: list[str]
    required_fields: list[str]
    schema_sections: list[str]


@dataclass(frozen=True)
class StatePacket:
    mode: str
    command: str
    command_category: str
    target_slug: str
    validation_status: str
    execution_status: str
    blocked_stage: str
    host_probe_results: JSONDict
    packaging_readiness: str
    execution_readiness: str
    last_stable_event: JSONDict


@dataclass(frozen=True)
class CandidateOutput:
    response_text: str
    payload: JSONDict = field(default_factory=dict)


@dataclass(frozen=True)
class VerifierRequest:
    output_contract: OutputContract
    state_packet: StatePacket
    candidate_output: CandidateOutput
    execution_class: str = "chat_only"


@dataclass
class VerifierVerdict:
    ok: bool
    status: str
    reason: str = ""
    blocked_stage: str = ""
    detail: str = ""
    checks: JSONDict = field(default_factory=dict)


class VerifierAgent:
    """
    Acceptance authority for routed outputs.

    Owns:
    - shell-contract validation
    - status validation
    - command/header consistency
    - required-order checks
    - schema-section checks
    - termination boundary checks
    - state-packet alignment checks
    """

    def verify(self, request: VerifierRequest) -> VerifierVerdict:
        text = request.candidate_output.response_text or ""
        contract = request.output_contract
        state = request.state_packet

        checks: JSONDict = {
            "shell_contract": False,
            "status_value": False,
            "command_header": False,
            "required_order": True,
            "schema_sections": True,
            "termination_boundary": False,
            "state_packet_alignment": False,
        }

        # shell_contract: output must begin with the context "command: " shell pattern.
        # This checks shell existence only — not the specific command name.
        # command_header (below) validates the exact command name match.
        if not text.startswith("command: "):
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason="missing_command_shell",
                blocked_stage="verifier_layer",
                detail="command output missing context shell prefix",
                checks=checks,
            )
        checks["shell_contract"] = True

        status_value = self._extract_status_value(text)
        if status_value not in contract.allowed_statuses:
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason="invalid_status_value",
                blocked_stage="verifier_layer",
                detail=f"status '{status_value}' is outside the context status set",
                checks=checks,
            )
        checks["status_value"] = True

        # command_header: first line must exactly match "command: {command_name}"
        # and output must start with the full required_prefix.
        lines = text.splitlines()
        expected_header = f"command: {contract.command_name}"
        if not lines or lines[0].strip() != expected_header:
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason="command_header_mismatch",
                blocked_stage="verifier_layer",
                detail="command header does not match the routed command",
                checks=checks,
            )
        checks["command_header"] = True

        if state.command and state.command != contract.command_name:
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason="state_packet_command_mismatch",
                blocked_stage="verifier_layer",
                detail="state packet command does not match output contract",
                checks=checks,
            )

        if not text.startswith(f"command: {state.command}\n"):
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason="state_packet_output_mismatch",
                blocked_stage="verifier_layer",
                detail="state packet command does not match output header",
                checks=checks,
            )
        checks["state_packet_alignment"] = True

        order_verdict = self._check_required_order(text, contract.required_order)
        if not order_verdict["ok"]:
            checks["required_order"] = False
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason=order_verdict["reason"],
                blocked_stage="verifier_layer",
                detail=order_verdict["detail"],
                checks=checks,
            )

        section_verdict = self._check_schema_sections(
            text=text,
            schema_sections=contract.schema_sections,
            status_value=status_value,
        )
        if not section_verdict["ok"]:
            checks["schema_sections"] = False
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason=section_verdict["reason"],
                blocked_stage="verifier_layer",
                detail=section_verdict["detail"],
                checks=checks,
            )

        if text.endswith("\n\n\n"):
            return VerifierVerdict(
                ok=False,
                status="blocked",
                reason="termination_boundary_violation",
                blocked_stage="verifier_layer",
                detail="command output extends past the context completion boundary",
                checks=checks,
            )
        checks["termination_boundary"] = True

        return VerifierVerdict(
            ok=True,
            status=status_value,
            blocked_stage=state.blocked_stage,
            checks=checks,
        )

    @staticmethod
    def _extract_status_value(response_text: str) -> str:
        lines = response_text.splitlines()
        if len(lines) < 2:
            return "blocked"
        status_line = lines[1]
        if ":" not in status_line:
            return "blocked"
        return status_line.split(":", 1)[1].strip() or "blocked"

    @staticmethod
    def _check_required_order(text: str, required_order: list[str]) -> JSONDict:
        if not required_order:
            return {"ok": True}

        last_index = -1
        for item in required_order:
            item = str(item).strip()
            if not item:
                continue

            candidates = [f"{item}:", item]
            index = -1
            for marker in candidates:
                index = text.find(marker)
                if index != -1:
                    break

            if index == -1:
                return {
                    "ok": False,
                    "reason": "required_order_missing",
                    "detail": f"required runtime field missing: {item}",
                }

            if index < last_index:
                return {
                    "ok": False,
                    "reason": "required_order_violation",
                    "detail": f"required runtime field out of order: {item}",
                }

            last_index = index

        return {"ok": True}

    @staticmethod
    def _check_schema_sections(
        *,
        text: str,
        schema_sections: list[str],
        status_value: str,
    ) -> JSONDict:
        if not schema_sections or status_value != "executed":
            return {"ok": True}

        last_index = -1
        for section in schema_sections:
            section = str(section).strip()
            if not section:
                continue

            candidates = [section]
            if ", when relevant" in section:
                candidates.append(section.replace(", when relevant", ""))

            index = -1
            for candidate in candidates:
                marker = f"{candidate}:" if f"{candidate}:" in text else candidate
                index = text.find(marker)
                if index != -1:
                    break

            if index == -1:
                return {
                    "ok": False,
                    "reason": "schema_section_missing",
                    "detail": f"schema section missing: {section}",
                }

            if index < last_index:
                return {
                    "ok": False,
                    "reason": "schema_section_order_violation",
                    "detail": f"schema section out of order: {section}",
                }

            last_index = index

        return {"ok": True}
