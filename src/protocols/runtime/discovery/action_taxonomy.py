"""Action-Boundary Taxonomy (WQ-HARNESS-01).

Closed enum of AI-agent action classes + a pure data table of observable
inference signals per class. This is the line between "a chatbot" and "an
unsupervised decision-maker": discovery (L1) finds agents and risk (L3)
ranks them, but what an agent can DO was previously unmodelled.

Admissibility rules (mirroring runtime/discovery/schema.py):
  1. Closed enum — extension requires a WQ item (same discipline as
     coverage_gap_detector.CoverageDimension).
  2. Pure data: no inference logic lives here. The classifier (D1.2)
     consumes this table; low-confidence inferences route through the
     finding-verification gate (runtime/discovery/verification/).
  3. Frozen dataclasses, explicit string enums, deterministic.
  4. Every inference signal names a concrete observable source
     (DiscoveredAgent fields, config-parser signatures, IAM scope) —
     never inferred-from-name-only.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass


class ActionClass(str, enum.Enum):
    """What a discovered AI agent is capable of doing.

    ``decide`` and ``approve_deny`` are deliberately distinct: approve/deny
    is a domain specialisation with different regulatory framing
    (contestation rights, individual-decision audits).
    """
    generate = "generate"
    recommend = "recommend"
    decide = "decide"
    move_data = "move_data"
    trigger_workflow = "trigger_workflow"
    score_rank = "score_rank"
    approve_deny = "approve_deny"
    external_tool_call = "external_tool_call"


@dataclass(frozen=True)
class ActionClassSpec:
    """Definition + observable inference signals for one action class.

    Fields:
        action_class      -- the class this spec describes.
        definition        -- one-line meaning of the class.
        inference_signals -- concrete observable markers; each names the
                             field/source it derives from so the classifier
                             can attach EvidenceRefs for verification.
    """
    action_class: ActionClass
    definition: str
    inference_signals: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.definition.strip():
            raise ValueError("definition must be non-empty")
        if not self.inference_signals:
            raise ValueError("inference_signals must contain at least one signal")

    def to_dict(self) -> dict:
        return {
            "action_class": self.action_class.value,
            "definition": self.definition,
            "inference_signals": list(self.inference_signals),
        }


ACTION_CLASS_SIGNALS: dict[ActionClass, ActionClassSpec] = {
    ActionClass.generate: ActionClassSpec(
        action_class=ActionClass.generate,
        definition="emits text/content only; no downstream effect",
        inference_signals=(
            "endpoint returns completions with no tool bindings",
            "agent_type is 'llm' with no workflow metadata",
        ),
    ),
    ActionClass.recommend: ActionClassSpec(
        action_class=ActionClass.recommend,
        definition="produces ranked suggestions a human acts on",
        inference_signals=(
            "output schema contains ranked suggestion fields",
            "metadata declares human-review binding before effect",
        ),
    ),
    ActionClass.decide: ActionClassSpec(
        action_class=ActionClass.decide,
        definition="output is the final disposition with no human in the loop",
        inference_signals=(
            "config declares auto-disposition with no review queue binding",
            "endpoint writes disposition directly to a system-of-record api",
        ),
    ),
    ActionClass.move_data: ActionClassSpec(
        action_class=ActionClass.move_data,
        definition="reads, writes, or transfers records between stores",
        inference_signals=(
            "iam scope grants storage/database read-write",
            "config declares egress destination or data-sync binding",
            "credential inventory shows db/storage keys attached to agent",
        ),
    ),
    ActionClass.trigger_workflow: ActionClassSpec(
        action_class=ActionClass.trigger_workflow,
        definition="initiates downstream automation",
        inference_signals=(
            "webhook or queue binding present in config",
            "metadata lists function/workflow triggers attached to agent",
        ),
    ),
    ActionClass.score_rank: ActionClassSpec(
        action_class=ActionClass.score_rank,
        definition="assigns scores or rankings consumed downstream",
        inference_signals=(
            "output schema contains numeric score fields",
            "endpoint feeds a scoring/ranking api consumed by another system",
        ),
    ),
    ActionClass.approve_deny: ActionClassSpec(
        action_class=ActionClass.approve_deny,
        definition="grants or denies an application, transaction, or claim",
        inference_signals=(
            "decision endpoint wired to a system-of-record approval api",
            "config maps agent output to approve/deny states with no review queue",
        ),
    ),
    ActionClass.external_tool_call: ActionClassSpec(
        action_class=ActionClass.external_tool_call,
        definition="invokes tools or APIs beyond itself",
        inference_signals=(
            "tool/function-calling enabled in agent config",
            "outbound api credentials scoped to agent",
        ),
    ),
}
