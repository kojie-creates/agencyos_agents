"""
INVARIANT Violation Control Map — WQ-UNI-161
=============================================
Governed artifact — do not modify without architectural review.

Maps GOV-Rule IDs (from the rule engine's GAP_TAXONOMY_RULES) to their
corresponding UCL control_id and ResolutionType for use by the
EnforcementGate wiring layer in HostRouter.

This module is the wiring layer only — it does not contain enforcement logic.
The enforcement gate itself is in enforcement_gate.py.

Design constraints:
  - Keys are GOV-Rxxx rule IDs as defined in runtime/rule_engine/registry.py.
  - Values are (control_id, ResolutionType) pairs.
  - control_id must be registered in ucl_criticality_registry.py.
  - Fail-closed: callers must treat an unmapped rule_id as BLOCKED_HARD.
    Use get_mapping() which raises UnmappedRuleError on missing keys.

Mapping rationale:
  GOV-R001 No Provenance       → UCL-012 External Grounding    / EXISTENCE
      Provenance absence means there is no grounding record to trace inputs.
      An EXISTENCE violation — the grounding record must be created.

  GOV-R002 Assumed Authority   → UCL-013 Authority Legitimacy  / AUTHORITY
      Acting without a declared role violates the authority legitimacy gate.
      An AUTHORITY violation — the actor/role assignment must change.

  GOV-R003 Stale Inputs        → UCL-012 External Grounding    / VALIDITY
      Stale inputs mean existing grounding records are out of date.
      A VALIDITY violation — the grounding record exists but is in invalid state.

  GOV-R004 No Execution Boundary → UCL-011 Admissibility Gate  / EXISTENCE
      Absence of defined entry/exit conditions violates admissibility scope.
      An EXISTENCE violation — the boundary condition must be created.

  GOV-R005 Manual-Only Verification → UCL-014 Immutable Audit  / EXISTENCE
      No automated verification means the audit trail cannot be completed.
      An EXISTENCE violation — the verification method must be created.

  GOV-R006 Unassigned Workflow Owner → UCL-013 Authority Legitimacy / AUTHORITY
      No owner means no declared authority over the workflow.
      An AUTHORITY violation — the actor/role assignment must change.
"""

from __future__ import annotations

import threading

from dataclasses import dataclass
from typing import NamedTuple, Optional

from src.protocols.runtime.compliance.invariant.enforcement_gate import ConditionType, ResolutionType
from src.protocols.runtime.compliance.invariant.concurrent_registry_error import (
    ConcurrentRegistryMutationError,
)


# ---------------------------------------------------------------------------
# Error type
# ---------------------------------------------------------------------------

class UnmappedRuleError(KeyError):
    """
    Raised when a rule_id has no entry in VIOLATION_CONTROL_MAP.

    Callers receiving this error must treat the violation as BLOCKED_HARD
    (fail-closed). The rule_id and a recommended action are embedded in the
    exception message for observability.
    """


# ---------------------------------------------------------------------------
# Unblocking condition template
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class UnblockingConditionTemplate:
    """
    Template for generating an UnblockingCondition for a specific violation.
    Parameter values that depend on runtime context use placeholder keys
    (e.g. "{{control_id}}", "{{actor_id}}") — the dispatch layer substitutes
    actual values from the violation context before constructing the condition.
    """
    condition_type: ConditionType
    parameter_template: dict  # dict[str, str]; may contain {{placeholder}} values
    description_template: str  # human-readable, may contain placeholders


# ---------------------------------------------------------------------------
# Mapping entry
# ---------------------------------------------------------------------------

class ViolationControlEntry(NamedTuple):
    """Maps a single GOV-Rule to its UCL control and resolution type."""
    control_id: str
    resolution_type: ResolutionType
    unblocking_condition_templates: tuple = ()  # tuple[UnblockingConditionTemplate, ...]


# ---------------------------------------------------------------------------
# Canonical map (static, module-level — read-only after construction)
# ---------------------------------------------------------------------------

VIOLATION_CONTROL_MAP: dict[str, ViolationControlEntry] = {
    "GOV-R001": ViolationControlEntry(
        control_id="UCL-012",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R002": ViolationControlEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.AUTHORITY,
    ),
    "GOV-R003": ViolationControlEntry(
        control_id="UCL-012",
        resolution_type=ResolutionType.VALIDITY,
    ),
    "GOV-R004": ViolationControlEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R005": ViolationControlEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R006": ViolationControlEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.AUTHORITY,
    ),
    # --- T2/T3 rules introduced in WQ-UNI-163 — produce BLOCKED_WITH_PATH ----
    "GOV-R007": ViolationControlEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.VALIDITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.ATTESTATION_NONEXPIRED,
                parameter_template={
                    "control_id": "UCL-015",
                    "system_id": "{{system_id}}",
                },
                description_template=(
                    "A non-expired attestation for UCL-015 must exist for system {{system_id}}"
                ),
            ),
        ),
    ),
    "GOV-R008": ViolationControlEntry(
        control_id="UCL-004",
        resolution_type=ResolutionType.VALIDITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.ALGORITHM_COMPLIANT,
                parameter_template={
                    "algorithm_id": "{{algorithm_id}}",
                },
                description_template=(
                    "Algorithm {{algorithm_id}} must be in ACTIVE phase (not DEPRECATED or FORBIDDEN)"
                ),
            ),
        ),
    ),
    "GOV-R009": ViolationControlEntry(
        control_id="UCL-016",
        resolution_type=ResolutionType.AUTHORITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.ACTOR_ROLE_ASSIGNED,
                parameter_template={
                    "actor_id": "{{actor_id}}",
                    "required_role": "{{required_role}}",
                },
                description_template=(
                    "Actor {{actor_id}} must be assigned role {{required_role}}"
                ),
            ),
        ),
    ),
    # --- WQ-UNI-170: PQC Active Enforcement — T2/VALIDITY → BLOCKED_WITH_PATH ----
    # UCL-010 (Anomaly Detection) is T2 in the criticality registry.
    # INNERLIGHT_PQC_TLS=disabled suppresses pqc_status=UNAVAILABLE upstream,
    # so the rule never fires when PQC is explicitly opted out.
    "GOV-R010": ViolationControlEntry(
        control_id="UCL-010",
        resolution_type=ResolutionType.VALIDITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.ALGORITHM_COMPLIANT,
                parameter_template={
                    "algorithm_id": "ML-KEM-768",
                },
                description_template=(
                    "ML-KEM-768 (FIPS 203) must be in ACTIVE phase — "
                    "install oqs-python>=0.8.0 and oqs-provider"
                ),
            ),
        ),
    ),
    # --- WQ-UNI-176: Consequence Ownership Binding — T1/AUTHORITY → BLOCKED_EXCEPTION ----
    # UCL-020 is the authority-binding control that requires every action/violation
    # to carry a resolvable consequence_owner and accountable_role.
    "GOV-R011": ViolationControlEntry(
        control_id="UCL-020",
        resolution_type=ResolutionType.AUTHORITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.ACTOR_ROLE_ASSIGNED,
                parameter_template={
                    "actor_id": "{{actor_id}}",
                    "required_role": "{{consequence_owner}}",
                },
                description_template=(
                    "Actor {{actor_id}} must declare consequence_owner "
                    "and accountable_role resolvable against "
                    "role_descriptions.md before admission"
                ),
            ),
        ),
    ),
    # --- WQ-UNI-192: Governance Plane Authorization — T1/AUTHORITY → BLOCKED_EXCEPTION ----
    # UCL-021 is the governance-plane access control: every governance mutation must be
    # authorized against the authorization matrix before proceeding.
    # The primary enforcement is the UNAUTHORIZED_GOVERNANCE_MUTATION construction-time
    # check in governance_authorization_gate(). GOV-R012 is registered for completeness
    # and audit traceability.
    "GOV-R012": ViolationControlEntry(
        control_id="UCL-021",
        resolution_type=ResolutionType.AUTHORITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.ACTOR_ROLE_ASSIGNED,
                parameter_template={
                    "actor_id": "{{actor}}",
                    "required_role": "{{required_role}}",
                },
                description_template=(
                    "Actor {{actor_id}} must be authorized for the requested governance "
                    "mutation on {{registry}} per governance_authorization_contract.md"
                ),
            ),
        ),
    ),

    # --- WQ-UNI-288: Pillar 5 Admission Gate Controls ---
    # UCL-030..UCL-036 registered in ucl_criticality_registry.py lines 409-519
    # Design used GOV-R007..GOV-R013; GOV-R013..GOV-R019 assigned here because
    # GOV-R007..GOV-R012 were already claimed by existing UCL-004/010/015/016/020/021.
    # Mapping: GOV-R013=UCL-030, GOV-R014=UCL-031, GOV-R015=UCL-032, GOV-R016=UCL-033,
    #          GOV-R017=UCL-034, GOV-R018=UCL-035, GOV-R019=UCL-036
    "GOV-R013": ViolationControlEntry(
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R014": ViolationControlEntry(
        control_id="UCL-031",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    "GOV-R015": ViolationControlEntry(
        control_id="UCL-032",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R016": ViolationControlEntry(
        control_id="UCL-033",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R017": ViolationControlEntry(
        control_id="UCL-034",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R018": ViolationControlEntry(
        control_id="UCL-035",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "GOV-R019": ViolationControlEntry(
        control_id="UCL-036",
        resolution_type=ResolutionType.VALIDITY,
    ),

    # --- WQ-UNI-1000: EU AI Act Domain Enforcement (GOV-R020 through GOV-R026) ---
    # Per-system domains 11-15: Training Data Governance, Technical Documentation,
    # Logging/Content Adequacy, Provider/Deployer Transparency, Technical Robustness
    # Org-wide domains 16-17: AI Literacy, FRIA
    "GOV-R020": ViolationControlEntry(
        control_id="UCL-037",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.DATA_GOVERNANCE_COMPLIANT,
                parameter_template={
                    "control_id": "UCL-037",
                    "system_index": "{{system_index}}",
                },
                description_template=(
                    "Training data governance for system {{system_index}} "
                    "must demonstrate provider data disclosure and bias assessment"
                ),
            ),
        ),
    ),
    "GOV-R021": ViolationControlEntry(
        control_id="UCL-038",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.TECHNICAL_DOC_COMPLIANT,
                parameter_template={
                    "control_id": "UCL-038",
                    "system_index": "{{system_index}}",
                },
                description_template=(
                    "Technical documentation for system {{system_index}} "
                    "must meet Annex IV completeness requirements"
                ),
            ),
        ),
    ),
    "GOV-R022": ViolationControlEntry(
        control_id="UCL-039",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.LOGGING_COMPLIANT,
                parameter_template={
                    "control_id": "UCL-039",
                    "system_index": "{{system_index}}",
                },
                description_template=(
                    "Logging and monitoring adequacy for system {{system_index}} "
                    "must meet Article 12 retention and audit-readiness requirements"
                ),
            ),
        ),
    ),
    "GOV-R023": ViolationControlEntry(
        control_id="UCL-043",
        resolution_type=ResolutionType.VALIDITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.TRANSPARENCY_COMPLIANT,
                parameter_template={
                    "control_id": "UCL-043",
                    "system_index": "{{system_index}}",
                },
                description_template=(
                    "Provider/deployer transparency for system {{system_index}} "
                    "must demonstrate provider disclosure and automation bias documentation"
                ),
            ),
        ),
    ),
    "GOV-R024": ViolationControlEntry(
        control_id="UCL-044",
        resolution_type=ResolutionType.VALIDITY,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.TECHNICAL_ROBUSTNESS_COMPLIANT,
                parameter_template={
                    "control_id": "UCL-044",
                    "system_index": "{{system_index}}",
                },
                description_template=(
                    "Technical robustness and cybersecurity for system {{system_index}} "
                    "must demonstrate accuracy metrics and adversarial testing"
                ),
            ),
        ),
    ),
    "GOV-R025": ViolationControlEntry(
        control_id="UCL-045",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_condition_templates=(
            UnblockingConditionTemplate(
                condition_type=ConditionType.AI_LITERACY_COMPLIANT,
                parameter_template={
                    "control_id": "UCL-045",
                },
                description_template=(
                    "AI literacy baselines and training coverage must be demonstrated "
                    "per Article 4 requirements"
                ),
            ),
        ),
    ),
    "GOV-R026": ViolationControlEntry(
        control_id="UCL-027",
        resolution_type=ResolutionType.VALIDITY,
        unblocking_condition_templates=(),
    ),
}


# ---------------------------------------------------------------------------
# Module-level lock and version counter — WQ-UNI-195
# ---------------------------------------------------------------------------

_map_lock = threading.RLock()
_map_version: int = 2  # Incremented on every mutation of the map; v2 adds GOV-R020-R026


# ---------------------------------------------------------------------------
# Public accessor — always prefer this over direct dict access
# ---------------------------------------------------------------------------

def get_mapping(
    rule_id: str,
    expected_version: int | None = None,  # WQ-UNI-195: OCC version check
) -> ViolationControlEntry:
    """
    Return the ViolationControlEntry for the given rule_id.

    Parameters
    ----------
    rule_id:
        A GOV-Rule ID (e.g. "GOV-R001").
    expected_version:
        WQ-UNI-195: If provided, the current map version must match this value,
        otherwise raise ConcurrentRegistryMutationError. Used by callers that
        read the map and later need to detect if it changed under them.

    Returns
    -------
    ViolationControlEntry
        The (control_id, resolution_type) pair for this rule.

    Raises
    ------
    UnmappedRuleError
        If rule_id is not in VIOLATION_CONTROL_MAP. Callers must treat this
        as a fail-closed BLOCKED_HARD condition.
    ConcurrentRegistryMutationError
        WQ-UNI-195: If expected_version is provided but does not match
        the current map version (concurrent modification detected).
    """
    with _map_lock:
        if expected_version is not None and _map_version != expected_version:
            raise ConcurrentRegistryMutationError(
                registry="violation_control_map",
                entry_id=rule_id,
                expected_version=expected_version,
                current_version=_map_version,
                operation="GET_MAPPING",
            )
        try:
            return VIOLATION_CONTROL_MAP[rule_id]
        except KeyError:
            raise UnmappedRuleError(
                f"Rule '{rule_id}' has no entry in VIOLATION_CONTROL_MAP. "
                f"This is a fail-closed condition — treat as BLOCKED_HARD. "
                f"Add a mapping entry to violation_control_map.py to resolve. "
                f"Known rules: {sorted(VIOLATION_CONTROL_MAP.keys())}"
            ) from None


def get_map_version() -> int:
    """Return the current version of the violation control map. WQ-UNI-195."""
    with _map_lock:
        return _map_version


def _increment_map_version() -> None:
    """Increment the map version. Call under _map_lock. Internal use only."""
    global _map_version
    _map_version += 1
