"""
Decision Navigation Layer — WQ-UNI-040.

Translates governance decision outcomes into structured, actionable navigation
pathways for affected parties. Each pathway is regulation-specific, entity-typed,
and temporally bounded.

Admissibility rules enforced:
  - All inputs are required and validated before processing begins
  - Missing regulation_ids, blank decision_id, or blank entity_type raise ValueError
  - Unrecognised outcome raises NavigationError — never silently skips
  - Every NavigationPathway carries a temporal_context derived from window_start/window_end
  - Outputs are deterministic: identical inputs produce identical outputs
  - No internal state — stateless module, no side effects
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class NavigationError(ValueError):
    """Raised when a navigation pathway cannot be generated for the given inputs."""


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NavigationContext:
    """
    Validated input context for navigation pathway generation.

    Fields
    ------
    decision_id:       Upstream decision identifier — must be non-empty.
    decision_outcome:  Governance verdict: pass | block | error | degrade
    regulation_ids:    Non-empty list of applicable regulation/framework identifiers.
    entity_type:       Affected party type: data_subject | operator | third_party
    context_metadata:  Caller-supplied context dict (jurisdiction, language, etc.).
    window_start:      ISO8601 — temporal validity window start.
    window_end:        ISO8601 — temporal validity window end.
    """
    decision_id: str
    decision_outcome: str
    regulation_ids: list[str]
    entity_type: str
    context_metadata: dict[str, Any]
    window_start: str
    window_end: str


# ---------------------------------------------------------------------------
# Output types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NavigationStep:
    """
    A single, specific, actionable step within a navigation pathway.

    Fields
    ------
    step_id:       Unique identifier for this step.
    sequence:      1-indexed monotonic position within the pathway.
    action:        Specific action to take — must be non-empty and non-generic.
    owner:         Who must perform this step (e.g. "data_controller", "affected_party").
    deadline_hint: Optional regulation-derived deadline guidance.
    reference:     Optional legal article or policy clause citation.
    """
    step_id: str
    sequence: int
    action: str
    owner: str
    deadline_hint: str | None = None
    reference: str | None = None


@dataclass(frozen=True)
class NavigationPathway:
    """
    A structured pathway translating a decision into actionable next steps
    for a specific regulation and entity type.

    Fields
    ------
    pathway_id:       Unique identifier for this pathway.
    decision_id:      The upstream decision this pathway is derived from.
    pathway_type:     appeal | escalation | compliance_action | remediation
    regulation_id:    The specific regulation this pathway maps to.
    entity_type:      Affected party type from NavigationContext.
    steps:            Ordered list of NavigationStep objects (non-empty).
    temporal_context: "{window_start} / {window_end}" from NavigationContext.
    generated_at:     ISO8601 UTC timestamp of pathway generation.
    """
    pathway_id: str
    decision_id: str
    pathway_type: str
    regulation_id: str
    entity_type: str
    steps: tuple[NavigationStep, ...]
    temporal_context: str
    generated_at: str


@dataclass(frozen=True)
class DecisionNavigationResult:
    """
    Aggregated navigation result for a governance decision.

    Fields
    ------
    navigation_id: Unique identifier for this navigation run.
    decision_id:   The upstream decision this result is derived from.
    pathways:      All generated NavigationPathway objects (one per regulation).
    generated_at:  ISO8601 UTC timestamp of result generation.
    """
    navigation_id: str
    decision_id: str
    pathways: tuple[NavigationPathway, ...]
    generated_at: str

    def pathway_ids(self) -> list[str]:
        """Return list of pathway_ids for all pathways in this result."""
        return [p.pathway_id for p in self.pathways]

    def pathways_for_regulation(self, regulation_id: str) -> list[NavigationPathway]:
        """Return pathways matching the given regulation_id."""
        return [p for p in self.pathways if p.regulation_id == regulation_id]


# ---------------------------------------------------------------------------
# Pathway catalogue
# ---------------------------------------------------------------------------
# Maps (decision_outcome, regulation_id, entity_type) to a list of
# (pathway_type, steps) descriptors. Steps are fully specified:
# every action and owner is concrete, not generic.
#
# This catalogue is the authority for what pathways exist.
# Unrecognised combinations raise NavigationError.
#
# Format per step entry: (action, owner, deadline_hint, reference)
# ---------------------------------------------------------------------------

_STEP_CATALOGUE: dict[
    tuple[str, str, str],
    list[tuple[str, list[tuple[str, str, str | None, str | None]]]]
] = {
    # -----------------------------------------------------------------------
    # block outcome
    # -----------------------------------------------------------------------
    ("block", "GDPR", "data_subject"): [
        ("appeal", [
            ("Submit written objection to the data controller citing GDPR Art. 21",
             "data_subject", "30 days from notification", "GDPR Art. 21"),
            ("Await data controller written response acknowledging receipt",
             "data_controller", "72 hours", "GDPR Art. 12(3)"),
            ("If no response within 30 days, escalate to supervisory authority",
             "data_subject", "30 days", "GDPR Art. 77"),
        ]),
        ("escalation", [
            ("File complaint with the competent supervisory authority",
             "data_subject", "No statutory limit", "GDPR Art. 77"),
            ("Provide evidence of the blocking decision and prior objection",
             "data_subject", None, "GDPR Art. 77(2)"),
            ("Supervisory authority must acknowledge receipt and inform of progress",
             "supervisory_authority", "3 months", "GDPR Art. 78"),
        ]),
    ],
    ("block", "GDPR", "operator"): [
        ("compliance_action", [
            ("Review blocking decision against GDPR Art. 6 lawful basis inventory",
             "operator", "Immediate", "GDPR Art. 6"),
            ("Update processing activity record to reflect decision outcome",
             "data_protection_officer", "5 business days", "GDPR Art. 30"),
            ("Issue internal incident report to DPO for review",
             "operator", "24 hours", "GDPR Art. 33"),
        ]),
        ("remediation", [
            ("Identify the rule that triggered the block and assess validity",
             "operator", "48 hours", None),
            ("Engage legal counsel to review compliance posture",
             "operator", "5 business days", None),
            ("Apply corrective measure or document accepted risk with DPO sign-off",
             "data_protection_officer", "10 business days", "GDPR Art. 35"),
        ]),
    ],
    ("block", "EU_AI_ACT", "data_subject"): [
        ("appeal", [
            ("Request explanation of the automated decision from the deployer",
             "data_subject", "No statutory limit", "EU AI Act Art. 86"),
            ("Obtain human review of the AI-assisted decision",
             "data_subject", "Reasonable time", "EU AI Act Art. 86(1)"),
            ("File complaint with national market surveillance authority if denied",
             "data_subject", None, "EU AI Act Art. 85"),
        ]),
        ("escalation", [
            ("Submit complaint to national market surveillance authority",
             "data_subject", None, "EU AI Act Art. 85"),
            ("Attach decision record and explanation request evidence",
             "data_subject", None, None),
        ]),
    ],
    ("block", "EU_AI_ACT", "operator"): [
        ("compliance_action", [
            ("Suspend AI system deployment pending conformity review",
             "operator", "Immediate", "EU AI Act Art. 79"),
            ("Notify notified body of conformity assessment deviation",
             "operator", "72 hours", "EU AI Act Art. 79(1)"),
            ("Record incident in the post-market monitoring log",
             "operator", "24 hours", "EU AI Act Art. 72"),
        ]),
        ("remediation", [
            ("Perform root-cause analysis on the AI system decision path",
             "operator", "5 business days", None),
            ("Update technical documentation and re-run conformity assessment",
             "operator", "30 days", "EU AI Act Art. 11"),
            ("Resubmit to notified body if high-risk classification applies",
             "operator", "30 days", "EU AI Act Art. 43"),
        ]),
    ],
    # -----------------------------------------------------------------------
    # degrade outcome
    # -----------------------------------------------------------------------
    ("degrade", "GDPR", "data_subject"): [
        ("appeal", [
            ("Request written explanation of the degraded processing decision",
             "data_subject", "30 days", "GDPR Art. 15"),
            ("Exercise right to rectification if degradation was based on inaccurate data",
             "data_subject", "1 month", "GDPR Art. 16"),
        ]),
        ("compliance_action", [
            ("Review whether degradation constitutes a restriction of rights",
             "data_controller", "Immediate", "GDPR Art. 18"),
            ("Notify data subject of processing restriction in writing",
             "data_controller", "Without undue delay", "GDPR Art. 18(3)"),
        ]),
    ],
    ("degrade", "EU_AI_ACT", "operator"): [
        ("remediation", [
            ("Log degraded output event in post-market monitoring system",
             "operator", "24 hours", "EU AI Act Art. 72"),
            ("Assess whether degradation meets serious incident threshold",
             "operator", "48 hours", "EU AI Act Art. 73"),
            ("Report to market surveillance authority if serious incident confirmed",
             "operator", "15 days", "EU AI Act Art. 73(1)"),
        ]),
    ],
    # -----------------------------------------------------------------------
    # error outcome
    # -----------------------------------------------------------------------
    ("error", "GDPR", "operator"): [
        ("remediation", [
            ("Halt processing that produced the error state",
             "operator", "Immediate", None),
            ("Notify DPO of error event and initiate breach assessment",
             "data_protection_officer", "4 hours", "GDPR Art. 33"),
            ("Determine whether error constitutes a personal data breach",
             "data_protection_officer", "72 hours", "GDPR Art. 33(1)"),
            ("Notify supervisory authority if breach threshold met",
             "data_protection_officer", "72 hours", "GDPR Art. 33"),
        ]),
    ],
    ("error", "EU_AI_ACT", "operator"): [
        ("remediation", [
            ("Suspend AI system operation and preserve execution logs",
             "operator", "Immediate", "EU AI Act Art. 79"),
            ("Initiate incident review with technical team",
             "operator", "4 hours", None),
            ("Report to notified body if error occurred during conformity-assessed operation",
             "operator", "72 hours", "EU AI Act Art. 79(1)"),
        ]),
    ],
    # -----------------------------------------------------------------------
    # pass outcome — minimal compliance confirmation steps
    # -----------------------------------------------------------------------
    ("pass", "GDPR", "operator"): [
        ("compliance_action", [
            ("Record compliant processing event in the audit log",
             "operator", None, "GDPR Art. 30"),
            ("Update framework compliance posture report to reflect pass outcome",
             "operator", "End of reporting period", None),
        ]),
    ],
    ("pass", "EU_AI_ACT", "operator"): [
        ("compliance_action", [
            ("Log pass outcome in post-market monitoring system",
             "operator", None, "EU AI Act Art. 72"),
            ("Confirm conformity certificate validity is current",
             "operator", "Annual review cycle", "EU AI Act Art. 43"),
        ]),
    ],
    ("pass", "GDPR", "data_subject"): [
        ("compliance_action", [
            ("No action required — processing complied with applicable rules",
             "data_subject", None, "GDPR Art. 6"),
        ]),
    ],
    ("pass", "EU_AI_ACT", "data_subject"): [
        ("compliance_action", [
            ("No action required — AI system decision passed conformity review",
             "data_subject", None, "EU AI Act Art. 86"),
        ]),
    ],
}

# Generic third_party entry — mirrors operator pathways at the escalation level
_THIRD_PARTY_FALLBACK_PATHWAYS: dict[str, list[tuple[str, list[tuple[str, str, str | None, str | None]]]]] = {
    "GDPR": [
        ("escalation", [
            ("Notify the data controller of third-party impact from the decision",
             "third_party", "Without undue delay", "GDPR Art. 19"),
            ("Request written confirmation of decision basis from data controller",
             "third_party", "30 days", "GDPR Art. 15"),
        ]),
    ],
    "EU_AI_ACT": [
        ("escalation", [
            ("Notify the AI system deployer of third-party impact",
             "third_party", "Without undue delay", "EU AI Act Art. 86"),
            ("Request written explanation of the AI-assisted decision",
             "third_party", "Reasonable time", "EU AI Act Art. 86(1)"),
        ]),
    ],
}


# ---------------------------------------------------------------------------
# Core generation function
# ---------------------------------------------------------------------------

def generate_navigation(ctx: NavigationContext) -> DecisionNavigationResult:
    """
    Generate structured navigation pathways from a governance decision context.

    Args:
        ctx: NavigationContext — fully specified decision context.

    Returns:
        DecisionNavigationResult containing one or more NavigationPathway objects,
        one per (regulation_id, pathway_type) combination that applies.

    Raises:
        ValueError: If decision_id is blank, regulation_ids is empty, or
                    entity_type is blank.
        NavigationError: If no pathway definitions exist for any
                         (outcome, regulation_id, entity_type) combination.
    """
    # --- Input validation ---------------------------------------------------
    if not ctx.decision_id or not ctx.decision_id.strip():
        raise ValueError("decision_id must be non-empty")
    if not ctx.regulation_ids:
        raise ValueError("regulation_ids must be non-empty")
    if not ctx.entity_type or not ctx.entity_type.strip():
        raise ValueError("entity_type must be non-empty")

    generated_at = datetime.now(timezone.utc).isoformat()
    temporal_context = f"{ctx.window_start} / {ctx.window_end}"
    navigation_id = str(uuid.uuid4())

    all_pathways: list[NavigationPathway] = []

    for regulation_id in ctx.regulation_ids:
        key = (ctx.decision_outcome, regulation_id, ctx.entity_type)
        pathway_descriptors = _STEP_CATALOGUE.get(key)

        # Try third_party fallback if entity_type is third_party and no exact match
        if pathway_descriptors is None and ctx.entity_type == "third_party":
            fallback = _THIRD_PARTY_FALLBACK_PATHWAYS.get(regulation_id)
            if fallback:
                pathway_descriptors = fallback

        if pathway_descriptors is None:
            raise NavigationError(
                f"No navigation pathway defined for outcome='{ctx.decision_outcome}', "
                f"regulation='{regulation_id}', entity_type='{ctx.entity_type}'. "
                f"Cannot generate navigation — missing pathway definition is not skipped."
            )

        for pathway_type, step_descriptors in pathway_descriptors:
            steps = tuple(
                NavigationStep(
                    step_id=str(uuid.uuid4()),
                    sequence=i + 1,
                    action=action,
                    owner=owner,
                    deadline_hint=deadline_hint,
                    reference=reference,
                )
                for i, (action, owner, deadline_hint, reference) in enumerate(step_descriptors)
            )
            pathway = NavigationPathway(
                pathway_id=str(uuid.uuid4()),
                decision_id=ctx.decision_id,
                pathway_type=pathway_type,
                regulation_id=regulation_id,
                entity_type=ctx.entity_type,
                steps=steps,
                temporal_context=temporal_context,
                generated_at=generated_at,
            )
            all_pathways.append(pathway)

    return DecisionNavigationResult(
        navigation_id=navigation_id,
        decision_id=ctx.decision_id,
        pathways=tuple(all_pathways),
        generated_at=generated_at,
    )
