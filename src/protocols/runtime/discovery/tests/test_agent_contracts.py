"""WQ-HARNESS-04 — Narrow AI-subagent contract tests.

Four bounded agents (privacy/jurisdiction/evidence-gap/control-design).
Agents emit Finding objects only; structured-output enforcement rejects
zero-evidence narratives and producer spoofing. No agent writes reports;
no agent can mark anything verified (only the D0.3 gate can).
"""
from __future__ import annotations

import dataclasses

import pytest

from src.protocols.runtime.discovery.agent_contracts import (
    AGENT_CONTRACTS,
    AgentContract,
    ContractViolation,
    HarnessAgentKind,
    validate_agent_output,
)
from src.protocols.runtime.discovery.verification import EvidenceRef, Finding


def _finding(kind=HarnessAgentKind.privacy_data_exposure, **overrides) -> Finding:
    base = dict(
        finding_id="f-1",
        claim="agent reads patient records without consent gate",
        severity="high",
        evidence_refs=(EvidenceRef(
            source_type="scan",
            source="scan-1",
            locator="agent-1/iam",
            observed_value="storage.read_write",
        ),),
        reproduction="re-read IAM scope for agent-1 in scan-1",
        producing_agent=kind.value,
    )
    base.update(overrides)
    return Finding(**base)


class TestClosedAgentSet:
    def test_exactly_four_kinds(self):
        assert sorted(k.value for k in HarnessAgentKind) == sorted([
            "privacy_data_exposure",
            "jurisdiction",
            "evidence_gap",
            "control_design",
        ])

    def test_every_kind_has_a_contract(self):
        assert set(AGENT_CONTRACTS) == set(HarnessAgentKind)


class TestContractShape:
    def test_question_and_scope_non_empty(self):
        for contract in AGENT_CONTRACTS.values():
            assert contract.question.strip()
            assert len(contract.out_of_scope) >= 1
            assert len(contract.bounded_inputs) >= 1

    def test_only_control_design_consumes_verified_only(self):
        for kind, contract in AGENT_CONTRACTS.items():
            expected = kind == HarnessAgentKind.control_design
            assert contract.consumes_verified_only is expected, kind

    def test_jurisdiction_binds_to_regulatory_framework(self):
        contract = AGENT_CONTRACTS[HarnessAgentKind.jurisdiction]
        assert contract.ground_truth_binding is not None
        assert "regulatory_framework" in contract.ground_truth_binding

    def test_no_contract_grants_report_authority(self):
        # Agents emit Finding objects only — out_of_scope must say so.
        for contract in AGENT_CONTRACTS.values():
            joined = " ".join(contract.out_of_scope).lower()
            assert "report" in joined

    def test_frozen(self):
        contract = AGENT_CONTRACTS[HarnessAgentKind.evidence_gap]
        with pytest.raises(dataclasses.FrozenInstanceError):
            contract.question = "tampered"

    def test_to_dict(self):
        d = AGENT_CONTRACTS[HarnessAgentKind.control_design].to_dict()
        assert d["kind"] == "control_design"
        assert d["consumes_verified_only"] is True
        assert isinstance(d["out_of_scope"], list)


class TestContractValidation:
    def test_empty_question_rejected(self):
        with pytest.raises(ValueError, match="question"):
            AgentContract(
                kind=HarnessAgentKind.jurisdiction, question="  ",
                bounded_inputs=("x",), out_of_scope=("reports",),
            )

    def test_empty_bounded_inputs_rejected(self):
        with pytest.raises(ValueError, match="bounded_inputs"):
            AgentContract(
                kind=HarnessAgentKind.jurisdiction, question="q?",
                bounded_inputs=(), out_of_scope=("reports",),
            )

    def test_empty_out_of_scope_rejected(self):
        with pytest.raises(ValueError, match="out_of_scope"):
            AgentContract(
                kind=HarnessAgentKind.jurisdiction, question="q?",
                bounded_inputs=("x",), out_of_scope=(),
            )


class TestOutputValidation:
    def test_valid_findings_pass_through(self):
        f = _finding()
        out = validate_agent_output(
            HarnessAgentKind.privacy_data_exposure, (f,)
        )
        assert out == (f,)

    def test_zero_evidence_finding_rejected(self):
        # "a zero-evidence narrative is a contract violation, not a finding"
        f = _finding(evidence_refs=())
        with pytest.raises(ContractViolation, match="evidence"):
            validate_agent_output(HarnessAgentKind.privacy_data_exposure, (f,))

    def test_producer_spoofing_rejected(self):
        f = _finding(producing_agent="control_design")
        with pytest.raises(ContractViolation, match="producing_agent"):
            validate_agent_output(HarnessAgentKind.privacy_data_exposure, (f,))

    def test_empty_output_is_valid(self):
        # An agent that finds nothing returns an empty tuple — legitimate.
        assert validate_agent_output(HarnessAgentKind.jurisdiction, ()) == ()

    def test_violation_names_finding_and_agent(self):
        f = _finding(evidence_refs=())
        with pytest.raises(ContractViolation, match="f-1"):
            validate_agent_output(HarnessAgentKind.privacy_data_exposure, (f,))
