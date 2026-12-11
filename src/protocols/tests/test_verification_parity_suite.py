"""
WQ-102 — Verification Parity Suite

context authority: context/schemas/verification_parity_suite.md
Contract authority:  context/schemas/verification_engine_interface.md (WQ-099)

8 deterministic conformance cases (VPS-001 through VPS-008).
All cases must pass for the suite to clear. No partial pass threshold.

Expected outcomes are fixed — do not adjust to match engine output.
If engine output diverges from expected: engine has drifted from contract.
"""

from __future__ import annotations

import sys
import os

# Allow running from project root or tests/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.agents.verifier_agent import (
    CandidateOutput,
    OutputContract,
    StatePacket,
    VerifierAgent,
    VerifierRequest,
    VerifierVerdict,
)

# ---------------------------------------------------------------------------
# Shared fixtures (WQ-102 §context test corpus)
# ---------------------------------------------------------------------------

BASE_CONTRACT = OutputContract(
    command_name="test_cmd",
    required_prefix="command: test_cmd\n",
    allowed_statuses={"executed", "incomplete"},
    required_order=["Section A", "Section B"],
    required_fields=[],
    schema_sections=[],
)

BASE_STATE = StatePacket(
    mode="command",
    command="test_cmd",
    command_category="dev",
    target_slug="",
    validation_status="pass",
    execution_status="executed",
    blocked_stage="",
    host_probe_results={},
    packaging_readiness="",
    execution_readiness="",
    last_stable_event={},
)

_agent = VerifierAgent()


def _verify(
    response_text: str, contract=BASE_CONTRACT, state=BASE_STATE
) -> VerifierVerdict:
    return _agent.verify(
        VerifierRequest(
            output_contract=contract,
            state_packet=state,
            candidate_output=CandidateOutput(response_text=response_text),
        )
    )


# ---------------------------------------------------------------------------
# VPS-001 — Full valid output (PASS)
# ---------------------------------------------------------------------------


def test_vps_001_full_valid_output():
    """VPS-001: Full valid output — all checks pass."""
    verdict = _verify("command: test_cmd\nstatus: executed\n\nSection A\nSection B\n")
    assert verdict.ok is True, f"VPS-001: expected ok=True, got {verdict.ok}"
    assert (
        verdict.status == "executed"
    ), f"VPS-001: expected status='executed', got {verdict.status!r}"
    assert (
        verdict.checks.get("shell_contract") is True
    ), "VPS-001: shell_contract must pass"
    assert verdict.checks.get("status_value") is True, "VPS-001: status_value must pass"
    assert (
        verdict.checks.get("command_header") is True
    ), "VPS-001: command_header must pass"
    assert (
        verdict.checks.get("state_packet_alignment") is True
    ), "VPS-001: state_packet_alignment must pass"
    assert (
        verdict.checks.get("required_order") is True
    ), "VPS-001: required_order must pass"
    assert (
        verdict.checks.get("schema_sections") is True
    ), "VPS-001: schema_sections must pass"
    assert (
        verdict.checks.get("termination_boundary") is True
    ), "VPS-001: termination_boundary must pass"


# ---------------------------------------------------------------------------
# VPS-002 — shell_contract failure (FAIL)
# ---------------------------------------------------------------------------


def test_vps_002_shell_contract_failure():
    """VPS-002: Wrong prefix — shell_contract fails, dependents cascade."""
    verdict = _verify("WRONG_PREFIX\nstatus: executed\n")
    assert verdict.ok is False, "VPS-002: expected ok=False"
    assert (
        verdict.status == "blocked"
    ), f"VPS-002: expected status='blocked', got {verdict.status!r}"
    assert (
        verdict.reason == "missing_command_shell"
    ), f"VPS-002: expected reason='missing_command_shell', got {verdict.reason!r}"
    assert (
        verdict.blocked_stage == "verifier_layer"
    ), f"VPS-002: expected blocked_stage='verifier_layer', got {verdict.blocked_stage!r}"
    assert (
        verdict.checks.get("shell_contract") is False
    ), "VPS-002: shell_contract must fail"
    assert (
        verdict.checks.get("status_value") is False
    ), "VPS-002: status_value must fail (dependency)"
    assert (
        verdict.checks.get("command_header") is False
    ), "VPS-002: command_header must fail (dependency)"
    assert (
        verdict.checks.get("state_packet_alignment") is False
    ), "VPS-002: state_packet_alignment must fail (dependency)"


# ---------------------------------------------------------------------------
# VPS-003 — status_value failure (FAIL)
# ---------------------------------------------------------------------------


def test_vps_003_status_value_failure():
    """VPS-003: Invalid status value."""
    verdict = _verify("command: test_cmd\nstatus: INVALID\n\n")
    assert verdict.ok is False, "VPS-003: expected ok=False"
    assert (
        verdict.status == "blocked"
    ), f"VPS-003: expected status='blocked', got {verdict.status!r}"
    assert (
        verdict.reason == "invalid_status_value"
    ), f"VPS-003: expected reason='invalid_status_value', got {verdict.reason!r}"
    assert (
        verdict.blocked_stage == "verifier_layer"
    ), "VPS-003: blocked_stage must be 'verifier_layer'"
    assert (
        verdict.checks.get("shell_contract") is True
    ), "VPS-003: shell_contract must pass"
    assert (
        verdict.checks.get("status_value") is False
    ), "VPS-003: status_value must fail"
    assert (
        verdict.checks.get("command_header") is False
    ), "VPS-003: command_header must fail (dependency on status_value)"
    assert (
        verdict.checks.get("state_packet_alignment") is False
    ), "VPS-003: state_packet_alignment must fail (dependency)"


# ---------------------------------------------------------------------------
# VPS-004 — command_header failure (FAIL)
# ---------------------------------------------------------------------------


def test_vps_004_command_header_failure():
    """VPS-004: command header doesn't match expected command name."""
    verdict = _verify("command: wrong_cmd\nstatus: executed\n\n")
    assert verdict.ok is False, "VPS-004: expected ok=False"
    assert (
        verdict.status == "blocked"
    ), f"VPS-004: expected status='blocked', got {verdict.status!r}"
    assert (
        verdict.reason == "command_header_mismatch"
    ), f"VPS-004: expected reason='command_header_mismatch', got {verdict.reason!r}"
    assert (
        verdict.blocked_stage == "verifier_layer"
    ), "VPS-004: blocked_stage must be 'verifier_layer'"
    assert (
        verdict.checks.get("shell_contract") is True
    ), "VPS-004: shell_contract must pass"
    assert verdict.checks.get("status_value") is True, "VPS-004: status_value must pass"
    assert (
        verdict.checks.get("command_header") is False
    ), "VPS-004: command_header must fail"
    assert (
        verdict.checks.get("state_packet_alignment") is False
    ), "VPS-004: state_packet_alignment must fail (dependency)"


# ---------------------------------------------------------------------------
# VPS-005 — state_packet_alignment failure / command mismatch (FAIL)
# ---------------------------------------------------------------------------


def test_vps_005_state_packet_alignment_failure():
    """VPS-005: State packet command differs from contract command."""
    mismatched_state = StatePacket(
        mode="command",
        command="other_cmd",
        command_category="dev",
        target_slug="",
        validation_status="pass",
        execution_status="executed",
        blocked_stage="",
        host_probe_results={},
        packaging_readiness="",
        execution_readiness="",
        last_stable_event={},
    )
    verdict = _verify(
        "command: test_cmd\nstatus: executed\n\n",
        state=mismatched_state,
    )
    assert verdict.ok is False, "VPS-005: expected ok=False"
    assert (
        verdict.status == "blocked"
    ), f"VPS-005: expected status='blocked', got {verdict.status!r}"
    assert (
        verdict.reason == "state_packet_command_mismatch"
    ), f"VPS-005: expected reason='state_packet_command_mismatch', got {verdict.reason!r}"
    assert (
        verdict.blocked_stage == "verifier_layer"
    ), "VPS-005: blocked_stage must be 'verifier_layer'"
    assert (
        verdict.checks.get("shell_contract") is True
    ), "VPS-005: shell_contract must pass"
    assert verdict.checks.get("status_value") is True, "VPS-005: status_value must pass"
    assert (
        verdict.checks.get("command_header") is True
    ), "VPS-005: command_header must pass"
    assert (
        verdict.checks.get("state_packet_alignment") is False
    ), "VPS-005: state_packet_alignment must fail"


# ---------------------------------------------------------------------------
# VPS-006 — required_order failure (FAIL)
# ---------------------------------------------------------------------------


def test_vps_006_required_order_failure():
    """VPS-006: Sections appear in wrong order."""
    # Section B before Section A — violates required_order
    verdict = _verify("command: test_cmd\nstatus: executed\n\nSection B\nSection A\n")
    assert verdict.ok is False, "VPS-006: expected ok=False"
    assert (
        verdict.status == "blocked"
    ), f"VPS-006: expected status='blocked', got {verdict.status!r}"
    assert (
        "required_order" in verdict.reason or "order" in verdict.reason
    ), f"VPS-006: reason must contain 'required_order' or 'order', got {verdict.reason!r}"
    assert (
        verdict.blocked_stage == "verifier_layer"
    ), "VPS-006: blocked_stage must be 'verifier_layer'"
    assert (
        verdict.checks.get("shell_contract") is True
    ), "VPS-006: shell_contract must pass"
    assert verdict.checks.get("status_value") is True, "VPS-006: status_value must pass"
    assert (
        verdict.checks.get("command_header") is True
    ), "VPS-006: command_header must pass"
    assert (
        verdict.checks.get("state_packet_alignment") is True
    ), "VPS-006: state_packet_alignment must pass"
    assert (
        verdict.checks.get("required_order") is False
    ), "VPS-006: required_order must fail"


# ---------------------------------------------------------------------------
# VPS-007 — termination_boundary failure (FAIL)
# ---------------------------------------------------------------------------


def test_vps_007_termination_boundary_failure():
    """VPS-007: Output ends with triple newline — past context boundary."""
    verdict = _verify(
        "command: test_cmd\nstatus: executed\n\nSection A\nSection B\n\n\n"
    )
    assert verdict.ok is False, "VPS-007: expected ok=False"
    assert (
        verdict.status == "blocked"
    ), f"VPS-007: expected status='blocked', got {verdict.status!r}"
    assert (
        verdict.reason == "termination_boundary_violation"
    ), f"VPS-007: expected reason='termination_boundary_violation', got {verdict.reason!r}"
    assert (
        verdict.blocked_stage == "verifier_layer"
    ), "VPS-007: blocked_stage must be 'verifier_layer'"
    assert (
        verdict.checks.get("shell_contract") is True
    ), "VPS-007: shell_contract must pass"
    assert verdict.checks.get("status_value") is True, "VPS-007: status_value must pass"
    assert (
        verdict.checks.get("command_header") is True
    ), "VPS-007: command_header must pass"
    assert (
        verdict.checks.get("state_packet_alignment") is True
    ), "VPS-007: state_packet_alignment must pass"
    assert (
        verdict.checks.get("required_order") is True
    ), "VPS-007: required_order must pass"
    assert (
        verdict.checks.get("schema_sections") is True
    ), "VPS-007: schema_sections must pass"
    assert (
        verdict.checks.get("termination_boundary") is False
    ), "VPS-007: termination_boundary must fail"


# ---------------------------------------------------------------------------
# VPS-008 — empty response (FAIL)
# ---------------------------------------------------------------------------


def test_vps_008_empty_response():
    """VPS-008: Empty response text — shell_contract fails immediately."""
    verdict = _verify("")
    assert verdict.ok is False, "VPS-008: expected ok=False"
    assert (
        verdict.status == "blocked"
    ), f"VPS-008: expected status='blocked', got {verdict.status!r}"
    assert (
        verdict.reason == "missing_command_shell"
    ), f"VPS-008: expected reason='missing_command_shell', got {verdict.reason!r}"
    assert (
        verdict.blocked_stage == "verifier_layer"
    ), "VPS-008: blocked_stage must be 'verifier_layer'"
    assert (
        verdict.checks.get("shell_contract") is False
    ), "VPS-008: shell_contract must fail"


# ---------------------------------------------------------------------------
# Suite runner
# ---------------------------------------------------------------------------

CASES = [
    test_vps_001_full_valid_output,
    test_vps_002_shell_contract_failure,
    test_vps_003_status_value_failure,
    test_vps_004_command_header_failure,
    test_vps_005_state_packet_alignment_failure,
    test_vps_006_required_order_failure,
    test_vps_007_termination_boundary_failure,
    test_vps_008_empty_response,
]


def run_suite() -> dict:
    """Run all 8 VPS cases. Returns results dict with pass/fail per case."""
    results = {}
    for case_fn in CASES:
        name = case_fn.__name__
        try:
            case_fn()
            results[name] = "PASS"
        except AssertionError as e:
            results[name] = f"FAIL: {e}"
        except Exception as e:
            results[name] = f"ERROR: {type(e).__name__}: {e}"

    passed = sum(1 for v in results.values() if v == "PASS")
    total = len(CASES)
    results["__summary__"] = f"{passed}/{total} cases passed"
    results["__cleared__"] = passed == total
    return results


if __name__ == "__main__":
    results = run_suite()
    for case, outcome in results.items():
        print(f"  {case}: {outcome}")
    cleared = results.get("__cleared__", False)
    sys.exit(0 if cleared else 1)
