from __future__ import annotations
from typing import Dict
from .evaluation import Rule, RuleCondition
from .lifecycle import RuleLifecycleState


# Canonical rule registry for GAP_TAXONOMY gap labels.
# Each entry is keyed by rule_id and includes the matching gap_label for bridging.
GAP_TAXONOMY_RULES: Dict[str, Rule] = {
    "GOV-R001": Rule(
        rule_id="GOV-R001",
        rule_version="1.0.0",
        rule_name="No Provenance",
        definition="The step cannot trace where its inputs came from. There is no record connecting outputs back to an original authoritative source.",
        condition=RuleCondition(
            field="input_source",
            operator="equals",
            value="UNKNOWN",
            metadata={"severity": "critical"},
        ),
        source_governance="audit/gap_taxonomy.py",
        created_date="2026-04-11T00:00:00Z",
        updated_date="2026-04-11T00:00:00Z",
    ),
    "GOV-R002": Rule(
        rule_id="GOV-R002",
        rule_version="1.0.0",
        rule_name="Assumed Authority",
        definition="A person or system acts as a decision-maker without being named or granted that role explicitly. Authority is assumed rather than declared.",
        condition=RuleCondition(
            field="authority_binding",
            operator="not_exists",
            value=None,
            metadata={"severity": "critical"},
        ),
        source_governance="audit/gap_taxonomy.py",
        created_date="2026-04-11T00:00:00Z",
        updated_date="2026-04-11T00:00:00Z",
    ),
    "GOV-R003": Rule(
        rule_id="GOV-R003",
        rule_version="1.0.0",
        rule_name="Stale Inputs",
        definition="The step uses inputs that may be outdated. There is no timestamp, version marker, or confirmation that inputs reflect current state.",
        condition=RuleCondition(
            field="input_source",
            operator="in",
            value=["EXTERNAL_FEED", "UNKNOWN"],
            metadata={"severity": "moderate"},
        ),
        source_governance="audit/gap_taxonomy.py",
        created_date="2026-04-11T00:00:00Z",
        updated_date="2026-04-11T00:00:00Z",
    ),
    "GOV-R004": Rule(
        rule_id="GOV-R004",
        rule_version="1.0.0",
        rule_name="No Execution Boundary",
        definition="The step has no defined entry or exit condition. It is not clear what must be true for the step to begin or what constitutes a valid completion.",
        condition=RuleCondition(
            field="transformation",
            operator="not_empty",
            value=None,
            metadata={"severity": "moderate"},
        ),
        source_governance="audit/gap_taxonomy.py",
        created_date="2026-04-11T00:00:00Z",
        updated_date="2026-04-11T00:00:00Z",
    ),
    "GOV-R005": Rule(
        rule_id="GOV-R005",
        rule_version="1.0.0",
        rule_name="Manual-Only Verification",
        definition="The step's outputs are verified only by a person with no documented method, or not verified at all. There is no automated check or cross-reference to an authoritative source.",
        condition=RuleCondition(
            field="verification_method",
            operator="in",
            value=["NONE", "UNKNOWN"],
            metadata={"severity": "low"},
        ),
        source_governance="audit/gap_taxonomy.py",
        created_date="2026-04-11T00:00:00Z",
        updated_date="2026-04-11T00:00:00Z",
    ),
    "GOV-R006": Rule(
        rule_id="GOV-R006",
        rule_version="1.0.0",
        rule_name="Unassigned Workflow Owner",
        definition="The workflow has no assigned owner. Governance actions cannot be routed and accountability is undefined.",
        condition=RuleCondition(
            field="owner_id",
            operator="not_exists",
            value=None,
            metadata={"severity": "moderate"},
        ),
        source_governance="WQ-252",
        created_date="2026-04-12T00:00:00Z",
        updated_date="2026-04-12T00:00:00Z",
    ),
    "GOV-R007": Rule(
        rule_id="GOV-R007",
        rule_version="1.0.0",
        rule_name="Attestation Window Expired",
        definition="A required compliance attestation exists but its validity window has expired. The control state cannot be confirmed as current.",
        condition=RuleCondition(
            field="attestation_status",
            operator="equals",
            value="EXPIRED",
            metadata={"severity": "moderate"},
        ),
        source_governance="WQ-UNI-163",
        created_date="2026-04-15T00:00:00Z",
        updated_date="2026-04-15T00:00:00Z",
    ),
    "GOV-R008": Rule(
        rule_id="GOV-R008",
        rule_version="1.0.0",
        rule_name="Algorithm Deprecated",
        definition="A cryptographic algorithm in use has passed its sunset date and is in the deprecated or forbidden phase. It must be replaced with a compliant algorithm.",
        condition=RuleCondition(
            field="algorithm_phase",
            operator="in",
            value=["DEPRECATED", "FORBIDDEN"],
            metadata={"severity": "high"},
        ),
        source_governance="WQ-UNI-163",
        created_date="2026-04-15T00:00:00Z",
        updated_date="2026-04-15T00:00:00Z",
    ),
    "GOV-R009": Rule(
        rule_id="GOV-R009",
        rule_version="1.0.0",
        rule_name="Actor Missing Required Role",
        definition="An action was attempted by an actor who does not hold the required role for that action type. Role assignment must be corrected before execution can proceed.",
        condition=RuleCondition(
            field="actor_role",
            operator="not_exists",
            value=None,
            metadata={"severity": "high"},
        ),
        source_governance="WQ-UNI-163",
        created_date="2026-04-15T00:00:00Z",
        updated_date="2026-04-15T00:00:00Z",
    ),
    "GOV-R010": Rule(
        rule_id="GOV-R010",
        rule_version="1.0.0",
        rule_name="PQC Compliance Required",
        definition=(
            "The system is operating without Post-Quantum Cryptography hybrid TLS support. "
            "ML-KEM-768 (FIPS 203) transport key encapsulation is required when PQC mode is "
            "not explicitly disabled. oqs-python and oqs-provider dependencies must be "
            "installed and functional."
        ),
        condition=RuleCondition(
            field="pqc_status",
            operator="equals",
            value="UNAVAILABLE",
            metadata={"severity": "high"},
        ),
        source_governance="WQ-UNI-170",
        created_date="2026-04-15T00:00:00Z",
        updated_date="2026-04-15T00:00:00Z",
    ),
    "GOV-R011": Rule(
        rule_id="GOV-R011",
        rule_version="1.0.0",
        rule_name="Unclassified Input",
        definition="A governed input entered the system without a ClassifiedInput wrapper. All governed inputs must carry a DataClassification level before processing.",
        condition=RuleCondition(
            field="classified_input",
            operator="not_exists",
            value=None,
            metadata={"severity": "high"},
        ),
        source_governance="WQ-UNI-3543",
        created_date="2026-05-21T00:00:00Z",
        updated_date="2026-05-21T00:00:00Z",
    ),
}


def submit(envelope, *, sod_enforcer=None) -> Rule:
    """
    WQ-325 — Gated entry point for registering a Rule into GAP_TAXONOMY_RULES.

    Admits the envelope and constructs a Rule from payload kwargs, storing it
    under its rule_id. Payload must match the Rule dataclass constructor.
    Existing rules are NOT modified through the legacy path; this is additive.
    """
    from src.protocols.runtime.isolation.input_gate import admit
    payload = admit(envelope, sod_enforcer=sod_enforcer)

    # RuleCondition may be nested as a dict; normalise.
    condition = payload.get("condition")
    if isinstance(condition, dict):
        condition = RuleCondition(**condition)
    rule = Rule(
        rule_id=payload["rule_id"],
        rule_version=payload["rule_version"],
        rule_name=payload["rule_name"],
        definition=payload["definition"],
        condition=condition,
        source_governance=payload["source_governance"],
        created_date=payload["created_date"],
        updated_date=payload["updated_date"],
    )
    GAP_TAXONOMY_RULES[rule.rule_id] = rule
    return rule


def seed_version_store(store: "RuleVersionStore") -> None:  # noqa: F821
    """
    Register each rule in GAP_TAXONOMY_RULES as version 1.0.0 / ACTIVE.

    Idempotent: skips any rule_id that already has an entry at version 1.0.0.
    Call this once at runtime bootstrap.
    """
    from datetime import datetime, timezone
    from .version_store import RuleVersionEntry, RuleVersionStore  # noqa: F811

    seed_timestamp = datetime.now(timezone.utc).isoformat()

    for rule_id in GAP_TAXONOMY_RULES:
        existing = store.get_history(rule_id)
        already_seeded = any(
            e.version == "1.0.0" for e in existing
        )
        if already_seeded:
            continue
        entry = RuleVersionEntry(
            rule_id=rule_id,
            version="1.0.0",
            lifecycle_state=RuleLifecycleState.ACTIVE,
            timestamp=seed_timestamp,
            author=None,
            approver="system_seed",
            decided_at=seed_timestamp,
        )
        store.add_entry(entry)
