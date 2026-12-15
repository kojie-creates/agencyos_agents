"""Narrow AI-Subagent Contracts (WQ-HARNESS-04).

Bounded definitions for the four harness reasoning agents, plus
structured-output enforcement. The Glasswing/Cloudflare lesson: narrow
parallel agents beat one general agent. Each agent is a fabrication
surface, so each is bounded and every output routes through the D0.3
finding-verification gate (runtime/discovery/verification/) before it
counts.

Hard rules encoded here:
  - Agents emit ``Finding`` objects only — never report text. A
    zero-evidence narrative is a ContractViolation, not a finding.
  - ``producing_agent`` must match the dispatched agent kind (no spoofing).
  - No agent can mark anything verified: ``Finding`` carries no
    verification status by construction; only ``verify_finding`` (D0.3)
    produces a ``VerificationResult``.
  - Control-Design consumes only CONFIRMED findings from the other three
    (``consumes_verified_only`` — wired by the D0.5 orchestrator).
  - Jurisdiction binds to the existing regulatory-framework mappings as
    ground truth rather than free reasoning, to cut hallucination.

Admissibility rules (mirroring runtime/discovery/schema.py): frozen
dataclasses, explicit string enums, pure data + validation, deterministic.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.discovery.verification import Finding


class HarnessAgentKind(str, enum.Enum):
    """The four narrow harness reasoning agents. Closed set — extension
    requires a WQ item."""
    privacy_data_exposure = "privacy_data_exposure"
    jurisdiction = "jurisdiction"
    evidence_gap = "evidence_gap"
    control_design = "control_design"


class ContractViolation(ValueError):
    """Raised when an agent's output breaks its contract. Fail-loud: the
    offending output never reaches triage or a report."""


@dataclass(frozen=True)
class AgentContract:
    """Bounded definition for one harness agent.

    Fields:
        kind                   -- which agent this contract binds.
        question               -- the single question the agent answers.
        bounded_inputs         -- the only input slices the agent receives.
        out_of_scope           -- what the agent must NOT do (explicit).
        consumes_verified_only -- True when the agent may only consume
                                  CONFIRMED findings (Control-Design).
        ground_truth_binding   -- module path the agent must treat as
                                  ground truth (None when not applicable).
    """
    kind: HarnessAgentKind
    question: str
    bounded_inputs: tuple[str, ...]
    out_of_scope: tuple[str, ...]
    consumes_verified_only: bool = False
    ground_truth_binding: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.question.strip():
            raise ValueError("question must be non-empty")
        if not self.bounded_inputs:
            raise ValueError("bounded_inputs must name at least one slice")
        if not self.out_of_scope:
            raise ValueError("out_of_scope must be explicit, not implied")

    def to_dict(self) -> dict:
        return {
            "kind": self.kind.value,
            "question": self.question,
            "bounded_inputs": list(self.bounded_inputs),
            "out_of_scope": list(self.out_of_scope),
            "consumes_verified_only": self.consumes_verified_only,
            "ground_truth_binding": self.ground_truth_binding,
        }


AGENT_CONTRACTS: dict[HarnessAgentKind, AgentContract] = {
    HarnessAgentKind.privacy_data_exposure: AgentContract(
        kind=HarnessAgentKind.privacy_data_exposure,
        question="what sensitive data does this agent touch?",
        bounded_inputs=(
            "DiscoveredAgent",
            "ActionProfile (move_data assessments)",
            "data-store references in scope",
        ),
        out_of_scope=(
            "legal conclusions",
            "writing report sections",
            "remediation design",
        ),
    ),
    HarnessAgentKind.jurisdiction: AgentContract(
        kind=HarnessAgentKind.jurisdiction,
        question="which regimes apply (EU AI Act / GDPR / sector rules)?",
        bounded_inputs=(
            "data classes from privacy findings",
            "deployment region",
        ),
        out_of_scope=(
            "control design",
            "writing report sections",
            "free reasoning beyond the bound framework mappings",
        ),
        ground_truth_binding="runtime/compliance/regulatory_framework/",
    ),
    HarnessAgentKind.evidence_gap: AgentContract(
        kind=HarnessAgentKind.evidence_gap,
        question="can the org prove what happened, what applied, who authorised?",
        bounded_inputs=(
            "receipt/audit presence signals",
            "DiscoveredAgent",
        ),
        out_of_scope=(
            "remediation",
            "writing report sections",
            "jurisdiction analysis",
        ),
    ),
    HarnessAgentKind.control_design: AgentContract(
        kind=HarnessAgentKind.control_design,
        question="which OBEXGATE gate is missing (allow/deny/hold/escalate/receipt)?",
        bounded_inputs=(
            "CONFIRMED findings from privacy_data_exposure, jurisdiction, evidence_gap",
        ),
        out_of_scope=(
            "enforcement implementation",
            "writing report sections",
            "designing controls for unverified risk",
        ),
        consumes_verified_only=True,
    ),
}


def validate_agent_output(
    kind: HarnessAgentKind,
    findings: tuple[Finding, ...],
) -> tuple[Finding, ...]:
    """Structured-output enforcement for a dispatched agent's return.

    Rejects (ContractViolation, fail-loud):
      - any finding without at least one evidence ref — a zero-evidence
        narrative is a contract violation, not a finding;
      - any finding whose producing_agent is not the dispatched kind
        (spoofing another agent's authority).

    An empty tuple is valid — an agent that finds nothing returns nothing.
    Returns the findings unchanged on success; verification (D0.3) still
    happens downstream — this gate only enforces output *shape*.
    """
    for finding in findings:
        if not finding.evidence_refs:
            raise ContractViolation(
                f"{kind.value}: finding {finding.finding_id} carries no "
                "evidence refs — zero-evidence narratives are rejected"
            )
        if finding.producing_agent != kind.value:
            raise ContractViolation(
                f"{kind.value}: finding {finding.finding_id} claims "
                f"producing_agent={finding.producing_agent!r} — producer "
                "spoofing rejected"
            )
    return findings
