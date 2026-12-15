"""
Dispatch Invariant Ledger — genesis entry bodies (WQ-UNI-295.1).

Module-level constants G_META, G1..G7 carry the verbatim bodies ratified
by the Product Steward in Architect Artifact A §4 and §5.

Authoring discipline:
    - entry_signature and public_key are empty strings here. WQ-UNI-295.2
      populates them at signing time.
    - prev_hash is "<computed>" placeholder except for G_META, which is
      the chain genesis (prev_hash = "").
    - entry_hash is "<computed>" placeholder; set by sign_entry() at
      chain assembly time.
    - created_at is "<populated at signing time by 295.2>".

G7 predicate representation:
    Encoded as a single predicate dict whose args carry two logical arms:
    (1) must_contain_section with anchor_label + single_delimited_block +
    each_item_requires, and (2) blacklist_terms_case_insensitive. This
    keeps the predicate schema flat (kind + args) while expressing both
    obligations under one invariant_id.

Chain order (for 295.2 signing):
    G_META → G1 → G2 → G3 → G4 → G5 → G6 → G7
"""

from __future__ import annotations


G_META = {
    "invariant_id": "G-meta",
    "invariant_type": "meta",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_contain_section",
        "args": {
            "asserts": (
                "G1 through G7 constitute the genesis invariant set of the "
                "Dispatch Invariant Ledger and are accepted as the operative "
                "floor for all dispatch-stratum governance."
            ),
            "ratifies_entries": ["G1", "G2", "G3", "G4", "G5", "G6", "G7"],
        },
    },
    "violation_class": "n/a",
    "rationale_link": "memory:project_meta_governance_principle.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


G1 = {
    "invariant_id": "G1",
    "invariant_type": "attestation_field",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_contain_field",
        "args": {
            "section": "§4.5 Step 1",
            "fields": [
                "clean_env_verified",
                "clean_env_scope",
                "coverage_pct",
                "test_files",
                "evidence_paths",
            ],
        },
    },
    "violation_class": "attestation_field_absent",
    "rationale_link": "memory:feedback_lane_b_attestation_pattern.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "<computed at chain assembly>",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


G2 = {
    "invariant_id": "G2",
    "invariant_type": "attestation_field",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_contain_field",
        "args": {"fields": ["clean_env_verified", "clean_env_scope"]},
    },
    "violation_class": "clean_env_gap",
    "rationale_link": "memory:feedback_attestation_clean_env_pattern.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "<computed at chain assembly>",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


G3 = {
    "invariant_id": "G3",
    "invariant_type": "scope_fence",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_contain_section",
        "args": {"section": "DO NOT", "non_empty": True},
    },
    "violation_class": "implicit_constraint_expansion",
    "rationale_link": "memory:feedback_implicit_constraints_invariant.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "<computed at chain assembly>",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


G4 = {
    "invariant_id": "G4",
    "invariant_type": "coverage_threshold",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_equal_numeric",
        "args": {
            "field": "coverage_pct",
            "value": 100,
            "waiver_path_allowed_if": "pragma_bridge_present",
        },
    },
    "violation_class": "coverage_below_floor",
    "rationale_link": "memory:feedback_coverage_policy.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "<computed at chain assembly>",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


# G5 authoring-pattern exception (R4): firewall-definition artifacts may
# enumerate the banned tokens. This is the sole location in this module
# where those tokens appear.
G5 = {
    "invariant_id": "G5",
    "invariant_type": "vocabulary_firewall",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_not_contain_term",
        "args": {
            "terms_case_insensitive": [
                "OM",
                "Ontology Manager",
                "PCS",
                "Persistent Constraint Store",
                "admission layer",
                "admission gate",
                "deterministic execution boundary",
                "reduces what the system is allowed to become",
                "upstream formation and persistence",
            ],
            "scope": "authored_artifacts",
        },
    },
    "violation_class": "firewall_violation",
    "rationale_link": "memory:project_dispatch_layer_derivation.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "<computed at chain assembly>",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


G6 = {
    "invariant_id": "G6",
    "invariant_type": "brief_format_structural",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_contain_section",
        "args": {
            "sections": [
                "GROUND TRUTH",
                "JOB",
                "ATTESTATION TEMPLATE",
                "READ DISCIPLINE",
                "DO NOT",
                "DONE WHEN",
            ]
        },
    },
    "violation_class": "brief_format_nonconformance",
    "rationale_link": "memory:feedback_pre_digested_briefs.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "<computed at chain assembly>",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


G7 = {
    "invariant_id": "G7",
    "invariant_type": "dispatch_completeness",
    "stratum": "dispatch",
    "predicate": {
        "kind": "must_contain_section",
        "args": {
            "section": "AUTHORITATIVE INPUTS ENUMERATED UP FRONT",
            "anchor_label": "authoritative inputs enumerated up front",
            "single_delimited_block": True,
            "each_item_requires": ["path", "purpose"],
            "blacklist_terms_case_insensitive": [
                "drip-feed",
                "we'll clarify in review",
                "more context to follow",
                "additional inputs forthcoming",
                "TBD at architect review",
            ],
        },
    },
    "violation_class": "dispatch_incompleteness",
    "rationale_link": "memory:feedback_architect_dispatch_protocol.md",
    "created_by": {"role": "product_steward", "public_key": ""},
    "created_at": "<populated at signing time by 295.2>",
    "supersedes": None,
    "prev_hash": "<computed at chain assembly>",
    "entry_hash": "<computed at signing>",
    "entry_signature": "",
    "public_key": "",
}


GENESIS_CHAIN_ORDER = (G_META, G1, G2, G3, G4, G5, G6, G7)
