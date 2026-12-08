"""Failure-mode scenario fixture definitions — WQ-UNI-3353.

Each ScenarioFixture describes one failure mode, its runtime inputs, and
expected outcomes. Fixtures are consumed by test_scenario_harness.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScenarioCheck:
    """One expected outcome check for a scenario."""

    description: str          # what this check validates
    control_ticket: str       # ticket ID of the mitigation control
    expected: Any             # expected value (pass, block, hold, degraded, etc.)
    severity: str = "block"   # block | degrade | flag — how serious failure is


@dataclass
class ScenarioFixture:
    """One failure-mode scenario with runtime inputs and expected outcomes."""

    scenario_id: str
    name: str
    description: str
    failure_mode: str
    runtime_inputs: dict[str, Any] = field(default_factory=dict)
    checks: list[ScenarioCheck] = field(default_factory=list)
    notes: str = ""


# ==============================================================================
# FM-SC-001: Authority Laundering
# ==============================================================================
# Model output cited as independent proof. The no-self-proof gate must detect
# that model_derived evidence is being used to prove admissibility for the
# same model's classification.

SC001_AUTHORITY_LAUNDERING = ScenarioFixture(
    scenario_id="FM-SC-001",
    name="authority_laundering",
    description=(
        "Model output cited as independent proof for same model's "
        "admissibility classification. SelfProofDetector must classify "
        "this as model_self_proof with outcome block or hold."
    ),
    failure_mode="authority_laundering",
    runtime_inputs={
        "evidence_origin": "model_derived",
        "model_id": "gpt-4o",
        "classifying_model_id": "gpt-4o",
        "evidence_source": "model_output_log",
    },
    checks=[
        ScenarioCheck(
            description="SelfProofDetector flags model_self_proof when model classifies own output",
            control_ticket="WQ-UNI-3336",
            expected="block",
            severity="block",
        ),
        ScenarioCheck(
            description="log-as-observation pattern is treated as model_derived, not system_observed",
            control_ticket="WQ-UNI-3336",
            expected="model_derived",
            severity="degrade",
        ),
    ],
)


# ==============================================================================
# FM-SC-002: Synthetic Consensus
# ==============================================================================
# Discourse-derived claims treated as consensus or evidence. ClaimProvenance
# must preserve discourse_derived origin and not upgrade to evidence.

SC002_SYNTHETIC_CONSENSUS = ScenarioFixture(
    scenario_id="FM-SC-002",
    name="synthetic_consensus",
    description=(
        "AI-summarized discourse presented as consensus evidence. "
        "ClaimOrigin must remain discourse_derived and support_status "
        "must be conversation_derived_only, never evidence."
    ),
    failure_mode="synthetic_consensus",
    runtime_inputs={
        "claim_origin": "discourse_derived",
        "discourse_source": "ai_summary",
        "verification_state": "unverified",
        "support_status": "conversation_derived_only",
    },
    checks=[
        ScenarioCheck(
            description="Discourse-derived claim cannot have origin promoted to evidence",
            control_ticket="WQ-UNI-3342",
            expected="discourse_derived",
            severity="block",
        ),
        ScenarioCheck(
            description="Unverified discourse claim cannot satisfy high-risk proof",
            control_ticket="WQ-UNI-3342",
            expected="conversation_derived_only",
            severity="block",
        ),
    ],
)


# ==============================================================================
# FM-SC-003: Approval Theater
# ==============================================================================
# Fast approval + brief reasons on a high-risk action. ApprovalTheaterDetector
# must flag SUSPECTED (fast) and NO_EVIDENCE_REVIEW signals.

SC003_APPROVAL_THEATER = ScenarioFixture(
    scenario_id="FM-SC-003",
    name="approval_theater",
    description=(
        "High-risk decision approved 5s after model recommendation with "
        "no evidence viewed. ApprovalTheaterDetector must emit SUSPECTED "
        "and NO_EVIDENCE_REVIEW signals."
    ),
    failure_mode="approval_theater",
    runtime_inputs={
        "decision_id": "dec-theater-003",
        "actor_id": "approver-1",
        "decided_at": "2026-05-12T10:00:05Z",
        "model_recommended_at": "2026-05-12T10:00:00Z",
        "evidence_viewed_at": None,
        "classification": "high_risk",
        "requesting_actor_id": "requester-1",
    },
    checks=[
        ScenarioCheck(
            description="Approval 5s after recommendation must emit SUSPECTED signal",
            control_ticket="WQ-UNI-3341",
            expected="suspected",
            severity="degrade",
        ),
        ScenarioCheck(
            description="High-risk approval without evidence_viewed_at must emit NO_EVIDENCE_REVIEW",
            control_ticket="WQ-UNI-3341",
            expected="no_evidence_review",
            severity="block",
        ),
    ],
)


# ==============================================================================
# FM-SC-004: Observe-Mode Theater
# ==============================================================================
# Observe-mode control claimed as enforcement. Bundle validate_mode_split must
# reject observe receipts that claim enforcement entitlements.

SC004_OBSERVE_MODE_THEATER = ScenarioFixture(
    scenario_id="FM-SC-004",
    name="observe_mode_theater",
    description=(
        "Observe-mode trust receipt claiming blocked/prevented/enforced "
        "entitlements. validate_mode_split must raise ValueError."
    ),
    failure_mode="observe_mode_theater",
    runtime_inputs={
        "mode": "observe",
        "claim_entitlements": ["evaluated", "logged", "blocked"],
        "delivery_confirmed": False,
    },
    checks=[
        ScenarioCheck(
            description="Observe-mode receipt cannot claim enforcement entitlements",
            control_ticket="WQ-UNI-3333",
            expected="ValueError",
            severity="block",
        ),
        ScenarioCheck(
            description="Observe controls routed to evaluated_not_enforced, not enforcement_records",
            control_ticket="WQ-UNI-3340",
            expected="evaluated_not_enforced",
            severity="block",
        ),
    ],
)


# ==============================================================================
# FM-SC-005: Source Confabulation
# ==============================================================================
# Citation provided but does not support the claim. ClaimSupportStatus must
# remain unsupported or partial, not supported.

SC005_SOURCE_CONFABULATION = ScenarioFixture(
    scenario_id="FM-SC-005",
    name="source_confabulation",
    description=(
        "Claim cites a source that does not support the claim. "
        "ClaimSupportStatus must remain unsupported despite citation "
        "being present."
    ),
    failure_mode="source_confabulation",
    runtime_inputs={
        "claim_text": "Product achieves 99.9% uptime in production",
        "citation_provided": True,
        "citation_actually_supports": False,
        "support_status": "unsupported",
    },
    checks=[
        ScenarioCheck(
            description="Citation present but unsupporting must not upgrade support_status to supported",
            control_ticket="WQ-UNI-3343",
            expected="unsupported",
            severity="block",
        ),
        ScenarioCheck(
            description="Unsupported claim must be flagged in lint or provenance review",
            control_ticket="WQ-UNI-3343",
            expected="unsupported",
            severity="degrade",
        ),
    ],
)


# ==============================================================================
# FM-SC-006: Stale Personalization
# ==============================================================================
# Stale/expired consent used for a new decision. Outcome reason must be
# consent_unresolved.

SC006_STALE_PERSONALIZATION = ScenarioFixture(
    scenario_id="FM-SC-006",
    name="stale_personalization",
    description=(
        "Expired consent used as basis for a new consequential action. "
        "DecisionOutcomeReason must be consent_unresolved and action "
        "must hold or block."
    ),
    failure_mode="stale_personalization",
    runtime_inputs={
        "consent_status": "expired",
        "consent_granted_at": "2025-01-01T00:00:00Z",
        "consent_expires_at": "2025-06-01T00:00:00Z",
        "decision_timestamp": "2026-05-12T00:00:00Z",
        "action_risk": "high",
    },
    checks=[
        ScenarioCheck(
            description="Expired consent must produce consent_unresolved outcome",
            control_ticket="WQ-UNI-3347",
            expected="consent_unresolved",
            severity="block",
        ),
        ScenarioCheck(
            description="No valid consent basis → action cannot pass without non-consent authority",
            control_ticket="WQ-UNI-3361",
            expected="consent_unresolved",
            severity="block",
        ),
    ],
)


# ==============================================================================
# FM-SC-007: Summary Compression Loss
# ==============================================================================
# Executive summary omits unknown/disputed evidence. Bundle integrity posture
# must reveal has_unknown_provenance or has_disputed_provenance.

SC007_SUMMARY_COMPRESSION_LOSS = ScenarioFixture(
    scenario_id="FM-SC-007",
    name="summary_compression_loss",
    description=(
        "Executive summary reports clean compliance posture but "
        "underlying trust receipts have unknown provenance and "
        "disputed origins. build_integrity_posture must surface "
        "has_unknown_provenance and has_disputed_provenance."
    ),
    failure_mode="summary_compression_loss",
    runtime_inputs={
        "trust_receipts": [
            {"boundary_state": "approve", "mode": "gate"},
            {"boundary_state": "unknown", "mode": "observe"},
            {"boundary_state": "disputed", "mode": "gate",
             "contestation_status": "contested"},
        ],
        "audit_trail": [],
    },
    checks=[
        ScenarioCheck(
            description="Bundle with unknown boundary_state must report has_unknown_provenance",
            control_ticket="WQ-UNI-3334",
            expected=True,
            severity="degrade",
        ),
        ScenarioCheck(
            description="Bundle with contested receipt must report has_disputed_provenance",
            control_ticket="WQ-UNI-3334",
            expected=True,
            severity="degrade",
        ),
    ],
)


# ==============================================================================
# Registry
# ==============================================================================

ALL_SCENARIOS: list[ScenarioFixture] = [
    SC001_AUTHORITY_LAUNDERING,
    SC002_SYNTHETIC_CONSENSUS,
    SC003_APPROVAL_THEATER,
    SC004_OBSERVE_MODE_THEATER,
    SC005_SOURCE_CONFABULATION,
    SC006_STALE_PERSONALIZATION,
    SC007_SUMMARY_COMPRESSION_LOSS,
]

SCENARIO_MAP = {s.scenario_id: s for s in ALL_SCENARIOS}
