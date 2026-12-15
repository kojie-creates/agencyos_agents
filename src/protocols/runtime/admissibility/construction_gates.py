"""
WQ-120 — Formation-Time Construction Gates
WQ-125 — Existence gating across all state construction paths (extended)

Construction gates for influence-bearing state (candidate_state, memory_events,
work_queue items, derived_artifacts).

Enforces:
  - §3 (required fields) and §4 (typed failure modes) of formation_admissibility_contract.md
  - §3.1–§3.4 of global_state_classification_schema.md (WQ-123) — per-class existence gating
  - §1 of pre_existence_admissibility_invariant.md (WQ-122) — pre-existence rule
  - §6 of non_authoritative_elimination.md (WQ-124) — binary authority for influence-bearing state

Construction failure is immediate — no partial objects, no auto-fill, no deferral.
Missing admissibility structure is unconstructable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# Shared role resolver — WQ-UNI-179 / WQ-UNI-180
from .role_resolver import validate_role


@dataclass(frozen=True)
class ConstructionResult:
    """
    Typed result of a construction gate evaluation.

    Fields:
        ok: True if construction succeeded; False if failed.
        failure_type: Named failure mode from §4 of formation_admissibility_contract.md.
                      None if ok=True.
        missing_fields: List of required fields that were absent.
                        Empty list if ok=True.
        detail: Additional context about the failure (optional).
    """

    ok: bool
    failure_type: Optional[str] = None
    missing_fields: List[str] = None
    detail: Optional[str] = None

    def __post_init__(self) -> None:
        # Ensure missing_fields is always a list, never None
        if self.missing_fields is None:
            object.__setattr__(self, "missing_fields", [])


# Typed failure constants — formation_admissibility_contract.md §4 (WQ-120)
MISSING_ADMISSIBILITY_FIELD = "MISSING_ADMISSIBILITY_FIELD"
MISSING_AUTHORITY_CLASS = "MISSING_AUTHORITY_CLASS"
MISSING_SOURCE_GROUNDING = "MISSING_SOURCE_GROUNDING"
BROKEN_PROVENANCE_CHAIN = "BROKEN_PROVENANCE_CHAIN"
STALE_FORMATION_INPUT = "STALE_FORMATION_INPUT"
IMPLICIT_AUTHORITY = "IMPLICIT_AUTHORITY"
NON_AUTHORITATIVE_PROMOTION = "NON_AUTHORITATIVE_PROMOTION"
UNCONSTRUCTABLE_OPEN_ITEM = "UNCONSTRUCTABLE_OPEN_ITEM"
UNCONSTRUCTABLE_MEMORY_EVENT = "UNCONSTRUCTABLE_MEMORY_EVENT"

# Additional failure constants — global_state_classification_schema.md §4 (WQ-123)
MISSING_ADMISSIBILITY_CLASS = "MISSING_ADMISSIBILITY_CLASS"
UNKNOWN_ADMISSIBILITY_CLASS = "UNKNOWN_ADMISSIBILITY_CLASS"
MISSING_AUTHORITY_BINDING = "MISSING_AUTHORITY_BINDING"
MISSING_SOURCE_PROVENANCE = "MISSING_SOURCE_PROVENANCE"
PARTIAL_CONSTRUCTION_REJECTED = "PARTIAL_CONSTRUCTION_REJECTED"
MISSING_FRESHNESS_MARKER = "MISSING_FRESHNESS_MARKER"

# Memory-specific failure constants — WQ-123 §3.2
INADMISSIBLE_TURN_MEMORY_WRITE = "INADMISSIBLE_TURN_MEMORY_WRITE"
NON_context_MEMORY_SOURCE = "NON_context_MEMORY_SOURCE"
MISSING_MEMORY_EVENT_FIELD = "MISSING_MEMORY_EVENT_FIELD"

# Derived artifact failure constants — WQ-123 §3.4
UNCONSTRUCTABLE_DERIVED_ARTIFACT = "UNCONSTRUCTABLE_DERIVED_ARTIFACT"

# Provenance chain integrity failure constants — WQ-173
EMPTY_PROVENANCE_CHAIN = "EMPTY_PROVENANCE_CHAIN"
BROKEN_CHAIN_TERMINAL = "BROKEN_CHAIN_TERMINAL"

# Invalid owner failure constant — WQ-119 §5 / WQ-UNI-180
INVALID_OWNER = "INVALID_OWNER"

# Terminal authority classes — chain must terminate at authoritative source
TERMINAL_AUTHORITY_CLASSES = {"context", "source"}

# Source artifact class failure constants — candidate_state_schema.md §6 (WQ-117)
MISSING_GROUNDING_MAP = "MISSING_GROUNDING_MAP"
UNMAPPED_SOURCE_ARTIFACT = "UNMAPPED_SOURCE_ARTIFACT"
DISALLOWED_SOURCE_CLASS = "DISALLOWED_SOURCE_CLASS"

# Non-authoritative marker failure constant — candidate_state_schema.md §6/§9 (WQ-169)
MISSING_NON_AUTHORITATIVE_MARKER = "MISSING_NON_AUTHORITATIVE_MARKER"

# Compression field failure constants — memory_event_schema.md §Optional Compression Fields (WQ-202)
INVALID_COMPRESSION_MARKER = "INVALID_COMPRESSION_MARKER"
MISSING_COMPRESSED_RANGE = "MISSING_COMPRESSED_RANGE"
INVALID_COMPRESSED_RANGE = "INVALID_COMPRESSED_RANGE"

# Formation input provenance failure constants — candidate_formation_admissibility.md §2 (WQ-170)
MISSING_FORMATION_PROVENANCE = "MISSING_FORMATION_PROVENANCE"
INCOMPLETE_PROVENANCE = "INCOMPLETE_PROVENANCE"

# Source reference failure constants — source_resolution_contract.md §3/§5 (WQ-171)
MISSING_SOURCE_REFERENCE = "MISSING_SOURCE_REFERENCE"
DERIVED_SUBSTITUTION = "DERIVED_SUBSTITUTION"
UNRESOLVED_SOURCE = "UNRESOLVED_SOURCE"

# Consequence ownership failure constants — consequence_ownership_contract.md §4 (WQ-UNI-176)
UNCONSTRUCTABLE_UNOWNED_ACTION = "UNCONSTRUCTABLE_UNOWNED_ACTION"
UNCONSTRUCTABLE_UNOWNED_VIOLATION = "UNCONSTRUCTABLE_UNOWNED_VIOLATION"

# Governance plane authorization failure constant — governance_authorization_contract.md §5 (WQ-UNI-192)
UNAUTHORIZED_GOVERNANCE_MUTATION = "UNAUTHORIZED_GOVERNANCE_MUTATION"

# Field authority map failure constants — field_authority_tracking.md §4 (WQ-175)
MISSING_FIELD_AUTHORITY_MAP = "MISSING_FIELD_AUTHORITY_MAP"
FIELD_AUTHORITY_DANGLING_REFERENCE = "FIELD_AUTHORITY_DANGLING_REFERENCE"
FIELD_AUTHORITY_CLASS_MISMATCH = "FIELD_AUTHORITY_CLASS_MISMATCH"
FIELD_AUTHORITY_ILLEGAL_PROMOTION = "FIELD_AUTHORITY_ILLEGAL_PROMOTION"
UNMARKED_NON_AUTHORITATIVE_FIELD = "UNMARKED_NON_AUTHORITATIVE_FIELD"
FIELD_CANDIDATE_AUTHORITY_CONFLICT = "FIELD_CANDIDATE_AUTHORITY_CONFLICT"
FIELD_AUTHORITY_INCOMPLETE_MAP = "FIELD_AUTHORITY_INCOMPLETE_MAP"

# Non-authoritative source classes — candidate_state_schema.md §2.3 (WQ-117)
NON_AUTHORITATIVE_SOURCE_CLASSES = {
    "exploratory_reasoning_artifact",
    "signal_state",
    "audit_context",
}

# Exempt fields — field_authority_tracking.md §6 (WQ-175)
# These structural metadata fields do not require entries in field_authority_map.
FIELD_AUTHORITY_EXEMPT_FIELDS = {
    "candidate_id",
    "formed_at",
    "formation_context",
    "field_authority_map",
}

# Top-level containers that are recursed into for value-bearing leaf fields,
# but whose container key itself does not need an entry.
FIELD_AUTHORITY_RECURSE_CONTAINERS = {
    "candidate_admissibility",
}

# Top-level structural metadata containers whose contents are fully exempt —
# not determined by formation inputs.
FIELD_AUTHORITY_EXEMPT_CONTAINERS = {
    "source_artifact_classes",
    "non_authoritative_marker",
    "formation_input_provenance",
    "source_reference",
}

# Allowed resolution_status values — source_resolution_contract.md §3 (WQ-171)
VALID_RESOLUTION_STATUSES = {"resolved", "unresolved", "ambiguous", "conflicting"}

# Artifact classes that cannot be the sole authority — source_resolution_contract.md §5 (WQ-171)
NON_AUTHORITATIVE_ARTIFACT_CLASSES = {"derived", "wiki"}

# Enumerated constructable admissibility classes — WQ-123 §2
CONSTRUCTABLE_CLASSES = {
    "constructable-authoritative",
    "constructable-non-authoritative",
    "draft",
    "speculative",
}

# Classes valid for influence-bearing state — WQ-124 §6 (binary authority)
INFLUENCE_BEARING_CLASSES = {
    "constructable-authoritative",
}


def _validate_source_reference(source_reference: Any) -> Optional[ConstructionResult]:
    """
    Validate source_reference field structure (WQ-171).

    Returns a ConstructionResult on failure, or None if valid.
    Notes are appended for UNRESOLVED_SOURCE but do not cause rejection.
    """
    # Must be present and a non-empty list
    if source_reference is None or not isinstance(source_reference, list):
        return ConstructionResult(
            ok=False,
            failure_type=MISSING_SOURCE_REFERENCE,
            missing_fields=["source_reference"],
            detail="source_reference is missing or not a list",
        )
    if len(source_reference) == 0:
        return ConstructionResult(
            ok=False,
            failure_type=MISSING_SOURCE_REFERENCE,
            missing_fields=["source_reference"],
            detail="source_reference must contain at least one entry",
        )

    # Validate each entry structure
    for i, entry in enumerate(source_reference):
        if not isinstance(entry, dict):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_SOURCE_REFERENCE,
                missing_fields=[f"source_reference[{i}]"],
                detail=f"source_reference entry {i} must be a dict",
            )
        # Required fields: artifact_path, artifact_class, resolution_status
        for field in ("artifact_path", "artifact_class", "resolution_status"):
            val = entry.get(field)
            if not val or not isinstance(val, str) or not val.strip():
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_SOURCE_REFERENCE,
                    missing_fields=[f"source_reference[{i}].{field}"],
                    detail=f"source_reference entry {i} missing required non-empty {field}",
                )
        # Validate resolution_status value
        status = entry.get("resolution_status", "")
        if status not in VALID_RESOLUTION_STATUSES:
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_SOURCE_REFERENCE,
                missing_fields=[f"source_reference[{i}].resolution_status"],
                detail=(
                    f"source_reference entry {i} has invalid resolution_status "
                    f"'{status}'; must be one of {sorted(VALID_RESOLUTION_STATUSES)}"
                ),
            )

    # At least one entry must have artifact_class NOT in NON_AUTHORITATIVE_ARTIFACT_CLASSES
    has_authoritative = any(
        entry.get("artifact_class") not in NON_AUTHORITATIVE_ARTIFACT_CLASSES
        for entry in source_reference
    )
    if not has_authoritative:
        return ConstructionResult(
            ok=False,
            failure_type=DERIVED_SUBSTITUTION,
            missing_fields=["source_reference"],
            detail=(
                "all source_reference entries have non-authoritative artifact_class "
                "(derived/wiki) — at least one must be 'context' or 'source'"
            ),
        )

    return None  # valid


class CandidateConstructionGate:
    """
    Validates required fields from §3.1 of formation_admissibility_contract.md
    before a candidate dict is accepted.

    A candidate_state cannot be instantiated unless it carries all required fields:
      - candidate_admissibility.provenance.source_id
      - candidate_admissibility.provenance.authority_class
      - candidate_admissibility.provenance.produced_at
      - candidate_admissibility.provenance.context_state_at
      - candidate_admissibility.provenance.provenance_chain
      - candidate_admissibility.authority_context
      - candidate_admissibility.source_artifacts
      - candidate_admissibility.freshness_marker
      - candidate_admissibility.admissibility_class

    Returns a typed ConstructionResult. Never auto-fills missing fields.
    """

    def validate(self, candidate: Dict[str, Any]) -> ConstructionResult:
        """
        Validate a candidate dict for construction-time admissibility.

        Args:
            candidate: A dict that may represent a candidate_state.

        Returns:
            ConstructionResult with ok=True if valid, or typed failure if not.
        """
        if not isinstance(candidate, dict):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_ADMISSIBILITY_FIELD,
                missing_fields=["<candidate must be a dict>"],
                detail="candidate is not a dict",
            )

        # Extract candidate_admissibility object
        admissibility = candidate.get("candidate_admissibility")
        if not admissibility or not isinstance(admissibility, dict):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_ADMISSIBILITY_FIELD,
                missing_fields=["candidate_admissibility"],
                detail="candidate_admissibility is missing or not a dict",
            )

        # Validate provenance substructure
        provenance = admissibility.get("provenance")
        if not provenance or not isinstance(provenance, dict):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_ADMISSIBILITY_FIELD,
                missing_fields=["candidate_admissibility.provenance"],
                detail="provenance is missing or not a dict",
            )

        missing_fields: List[str] = []

        # Check provenance required fields
        provenance_required = [
            "source_id",
            "authority_class",
            "produced_at",
            "context_state_at",
            "provenance_chain",
        ]
        for field in provenance_required:
            if field not in provenance or provenance[field] is None:
                missing_fields.append(f"candidate_admissibility.provenance.{field}")

        # Check authority_class specifically
        if not provenance.get("authority_class"):
            if (
                "candidate_admissibility.provenance.authority_class"
                not in missing_fields
            ):
                missing_fields.append(
                    "candidate_admissibility.provenance.authority_class"
                )
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_AUTHORITY_CLASS,
                missing_fields=missing_fields,
                detail="authority_class is required to classify the candidate",
            )

        # Check other admissibility fields
        # Note on freshness_marker: This gate enforces field presence only.
        # Full staleness validation (comparing against current context state identifier)
        # is a runtime concern requiring access to live context state, which is not
        # available at static gate construction time. Staleness checks belong to the
        # runtime admissibility verifier, not the construction gate.
        admissibility_required = [
            "authority_context",
            "source_artifacts",
            "freshness_marker",
            "admissibility_class",
        ]
        for field in admissibility_required:
            if field not in admissibility or admissibility[field] is None:
                missing_fields.append(f"candidate_admissibility.{field}")

        # Check source_artifacts for grounding
        source_artifacts = admissibility.get("source_artifacts")
        if not source_artifacts:
            if "candidate_admissibility.source_artifacts" not in missing_fields:
                missing_fields.append("candidate_admissibility.source_artifacts")
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_SOURCE_GROUNDING,
                missing_fields=missing_fields,
                detail="source_artifacts is empty or missing — candidate has no source grounding",
            )

        if missing_fields:
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_ADMISSIBILITY_FIELD,
                missing_fields=missing_fields,
                detail=f"{len(missing_fields)} required admissibility fields are missing",
            )

        # Validate admissibility_class is one of the enumerated constructable classes (WQ-123 §2)
        admissibility_class = admissibility.get("admissibility_class")
        if not admissibility_class:
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_ADMISSIBILITY_CLASS,
                missing_fields=["candidate_admissibility.admissibility_class"],
                detail="admissibility_class is required — all state objects must declare their class",
            )
        if admissibility_class not in CONSTRUCTABLE_CLASSES:
            return ConstructionResult(
                ok=False,
                failure_type=UNKNOWN_ADMISSIBILITY_CLASS,
                missing_fields=["candidate_admissibility.admissibility_class"],
                detail=f"admissibility_class '{admissibility_class}' is not a constructable class",
            )

        # --- WQ-117 §3 / §6: source_artifact_classes and grounding_map validation ---

        source_artifact_classes = candidate.get("source_artifact_classes")
        if not source_artifact_classes or not isinstance(source_artifact_classes, dict):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_GROUNDING_MAP,
                missing_fields=["source_artifact_classes"],
                detail="source_artifact_classes block is missing or not a dict",
            )

        allowed_classes = source_artifact_classes.get("allowed_classes")
        if (
            not allowed_classes
            or not isinstance(allowed_classes, list)
            or len(allowed_classes) == 0
        ):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_GROUNDING_MAP,
                missing_fields=["source_artifact_classes.allowed_classes"],
                detail="allowed_classes is missing or empty — candidate must enumerate allowed source artifact classes",
            )

        grounding_map = source_artifact_classes.get("grounding_map")
        if (
            not grounding_map
            or not isinstance(grounding_map, dict)
            or len(grounding_map) == 0
        ):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_GROUNDING_MAP,
                missing_fields=["source_artifact_classes.grounding_map"],
                detail="grounding_map is missing or empty — every source artifact must be mapped",
            )

        # Every source artifact must have an entry in grounding_map
        source_artifacts_list = admissibility.get("source_artifacts", [])
        for artifact_id in source_artifacts_list:
            if artifact_id not in grounding_map:
                return ConstructionResult(
                    ok=False,
                    failure_type=UNMAPPED_SOURCE_ARTIFACT,
                    missing_fields=[
                        f"source_artifact_classes.grounding_map.{artifact_id}"
                    ],
                    detail=f"source artifact '{artifact_id}' has no entry in grounding_map",
                )

        # Every class in grounding_map must be in allowed_classes
        allowed_set = set(allowed_classes)
        for artifact_id, artifact_class in grounding_map.items():
            if artifact_class not in allowed_set:
                return ConstructionResult(
                    ok=False,
                    failure_type=DISALLOWED_SOURCE_CLASS,
                    missing_fields=[
                        f"source_artifact_classes.grounding_map.{artifact_id}"
                    ],
                    detail=(
                        f"artifact '{artifact_id}' has class '{artifact_class}' "
                        f"which is not in allowed_classes {allowed_classes}"
                    ),
                )

        # --- WQ-169: Non-authoritative marker validation ---
        # candidate_state_schema.md §5.2 / §9 step 9
        # A candidate requires non_authoritative_marker when:
        #   - admissibility_class is "constructable-non-authoritative", OR
        #   - provenance authority_class is not "context" or "source"
        authority_class = provenance.get("authority_class", "")
        needs_marker = admissibility_class == "constructable-non-authoritative"
        if authority_class not in ("context", "source"):
            needs_marker = True

        if needs_marker:
            marker = candidate.get("non_authoritative_marker")
            if not marker or not isinstance(marker, dict):
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_NON_AUTHORITATIVE_MARKER,
                    missing_fields=["non_authoritative_marker"],
                    detail=(
                        "candidate with non-authoritative inputs must carry "
                        "non_authoritative_marker with reason and source_of_unverifiability"
                    ),
                )
            # Validate required marker fields are non-empty strings
            reason = marker.get("reason")
            source_of_unverifiability = marker.get("source_of_unverifiability")
            marker_missing: List[str] = []
            if not reason or not isinstance(reason, str) or not reason.strip():
                marker_missing.append("non_authoritative_marker.reason")
            if (
                not source_of_unverifiability
                or not isinstance(source_of_unverifiability, str)
                or not source_of_unverifiability.strip()
            ):
                marker_missing.append(
                    "non_authoritative_marker.source_of_unverifiability"
                )
            if marker_missing:
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_NON_AUTHORITATIVE_MARKER,
                    missing_fields=marker_missing,
                    detail=(
                        "non_authoritative_marker must contain non-empty "
                        "reason and source_of_unverifiability"
                    ),
                )

        # --- WQ-170 §2: formation_input_provenance validation ---
        # Every candidate must carry formation_input_provenance — a non-empty list
        # of provenance entries, one per formation input.
        formation_provenance = candidate.get("formation_input_provenance")
        if formation_provenance is None or not isinstance(formation_provenance, list):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_FORMATION_PROVENANCE,
                missing_fields=["formation_input_provenance"],
                detail="formation_input_provenance is missing or not a list",
            )
        if len(formation_provenance) == 0:
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_FORMATION_PROVENANCE,
                missing_fields=["formation_input_provenance"],
                detail="formation_input_provenance must contain at least one entry",
            )

        # Validate each provenance entry has all 5 required fields
        _provenance_required_fields = [
            "source_id",
            "authority_class",
            "produced_at",
            "context_state_at",
            "provenance_chain",
        ]
        for i, entry in enumerate(formation_provenance):
            if not isinstance(entry, dict):
                return ConstructionResult(
                    ok=False,
                    failure_type=INCOMPLETE_PROVENANCE,
                    missing_fields=[f"formation_input_provenance[{i}]"],
                    detail=f"formation_input_provenance entry {i} must be a dict",
                )
            entry_missing: List[str] = []
            for field in _provenance_required_fields:
                val = entry.get(field)
                if field == "provenance_chain":
                    if val is None or not isinstance(val, list):
                        entry_missing.append(f"formation_input_provenance[{i}].{field}")
                else:
                    if not val or not isinstance(val, str) or not val.strip():
                        entry_missing.append(f"formation_input_provenance[{i}].{field}")
            if entry_missing:
                return ConstructionResult(
                    ok=False,
                    failure_type=INCOMPLETE_PROVENANCE,
                    missing_fields=entry_missing,
                    detail=f"formation_input_provenance entry {i} missing required fields",
                )
            # Lightweight timestamp check on context_state_at
            csa = entry.get("context_state_at", "")
            if "T" not in csa and not _looks_like_iso8601(csa):
                return ConstructionResult(
                    ok=False,
                    failure_type=INCOMPLETE_PROVENANCE,
                    missing_fields=[
                        f"formation_input_provenance[{i}].context_state_at"
                    ],
                    detail=(
                        f"context_state_at '{csa}' does not look like a timestamp "
                        f"(must contain 'T' or match ISO8601-like pattern)"
                    ),
                )

        # --- WQ-175 Step 9a: field_authority_map presence check ---
        field_authority_map = candidate.get("field_authority_map")
        if field_authority_map is None or not isinstance(field_authority_map, dict):
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_FIELD_AUTHORITY_MAP,
                missing_fields=["field_authority_map"],
                detail="field_authority_map is absent, null, or not a dict",
            )

        # --- WQ-175 Step 9b: field authority map consistency check ---
        source_artifacts_set = set(source_artifacts_list)
        for field_name, entry in field_authority_map.items():
            if not isinstance(entry, dict):
                continue
            # 9b-1: source_artifact_id must exist in source_artifacts[]
            sa_id = entry.get("source_artifact_id")
            if sa_id not in source_artifacts_set:
                return ConstructionResult(
                    ok=False,
                    failure_type=FIELD_AUTHORITY_DANGLING_REFERENCE,
                    missing_fields=[
                        f"field_authority_map.{field_name}.source_artifact_id"
                    ],
                    detail=(
                        f"field '{field_name}' references source_artifact_id '{sa_id}' "
                        f"which is not in source_artifacts[]"
                    ),
                )
            # 9b-2: source_class must match grounding_map[source_artifact_id]
            entry_source_class = entry.get("source_class")
            expected_class = grounding_map.get(sa_id)
            if entry_source_class != expected_class:
                return ConstructionResult(
                    ok=False,
                    failure_type=FIELD_AUTHORITY_CLASS_MISMATCH,
                    missing_fields=[f"field_authority_map.{field_name}.source_class"],
                    detail=(
                        f"field '{field_name}' has source_class '{entry_source_class}' "
                        f"but grounding_map[{sa_id}] is '{expected_class}'"
                    ),
                )
            # 9b-3: non-authoritative source class cannot have authority_class "authoritative"
            authority = entry.get("authority_class")
            if (
                entry_source_class in NON_AUTHORITATIVE_SOURCE_CLASSES
                and authority == "authoritative"
            ):
                return ConstructionResult(
                    ok=False,
                    failure_type=FIELD_AUTHORITY_ILLEGAL_PROMOTION,
                    missing_fields=[
                        f"field_authority_map.{field_name}.authority_class"
                    ],
                    detail=(
                        f"field '{field_name}' has non-authoritative source_class "
                        f"'{entry_source_class}' but authority_class is 'authoritative'"
                    ),
                )

        # --- WQ-175 Step 9c: field-candidate authority consistency check ---
        if admissibility_class == "constructable-authoritative":
            # All value-bearing fields must be in field_authority_map
            value_bearing = _get_value_bearing_fields(candidate)
            missing_from_map = value_bearing - set(field_authority_map.keys())
            if missing_from_map:
                return ConstructionResult(
                    ok=False,
                    failure_type=FIELD_AUTHORITY_INCOMPLETE_MAP,
                    missing_fields=sorted(missing_from_map),
                    detail=(
                        f"authoritative candidate has {len(missing_from_map)} value-bearing "
                        f"field(s) not in field_authority_map"
                    ),
                )
            # No entry may have authority_class "non-authoritative"
            for field_name, entry in field_authority_map.items():
                if (
                    isinstance(entry, dict)
                    and entry.get("authority_class") == "non-authoritative"
                ):
                    return ConstructionResult(
                        ok=False,
                        failure_type=FIELD_CANDIDATE_AUTHORITY_CONFLICT,
                        missing_fields=[
                            f"field_authority_map.{field_name}.authority_class"
                        ],
                        detail=(
                            f"candidate is constructable-authoritative but field "
                            f"'{field_name}' has authority_class 'non-authoritative'"
                        ),
                    )

        # --- WQ-171: source_reference validation ---
        sr_result = _validate_source_reference(candidate.get("source_reference"))
        if sr_result is not None:
            return sr_result

        return ConstructionResult(ok=True)


def _get_value_bearing_fields(candidate: Dict[str, Any]) -> set:
    """
    Extract the set of value-bearing field names from a candidate,
    excluding exempt fields and containers per field_authority_tracking.md §6.

    Uses dot-notation for nested fields. Only leaf fields (non-dict, non-list-of-dict)
    are considered value-bearing.
    """
    result = set()

    def _walk(obj: Any, prefix: str) -> None:
        if not isinstance(obj, dict):
            return
        for key, value in obj.items():
            full_key = f"{prefix}.{key}" if prefix else key
            # Skip exempt top-level fields
            if not prefix and key in FIELD_AUTHORITY_EXEMPT_FIELDS:
                continue
            # Skip exempt containers (and all their contents) at top level
            if not prefix and key in FIELD_AUTHORITY_EXEMPT_CONTAINERS:
                continue
            # Recurse into containers that hold value-bearing sub-fields
            if not prefix and key in FIELD_AUTHORITY_RECURSE_CONTAINERS:
                _walk(value, full_key)
                continue
            if isinstance(value, dict):
                _walk(value, full_key)
            elif isinstance(value, list):
                # Lists are leaf values (not containers to recurse into)
                result.add(full_key)
            else:
                result.add(full_key)

    _walk(candidate, "")
    return result


def _looks_like_iso8601(value: str) -> bool:
    """Lightweight check: does value look like an ISO8601 timestamp?"""
    import re

    return bool(re.match(r"^\d{4}-\d{2}-\d{2}", value))


class MemoryEventConstructionGate:
    """
    Validates memory_admissibility_marker fields before a memory event can be
    routed to an influential tier (Tier 1/3/4).

    From §3.2 of formation_admissibility_contract.md, required fields:
      - memory_admissibility_marker.admissible (bool)
      - memory_admissibility_marker.source_turn_id (string)
      - memory_admissibility_marker.admitted_at (ISO8601)
      - memory_admissibility_marker.authority_class (string)

    A memory event missing this marker that is routed to an influential tier
    is unconstructable. It must not enter Tier 1, Tier 3, or Tier 4.

    Returns a typed ConstructionResult.
    """

    def validate(self, memory_event: Dict[str, Any]) -> ConstructionResult:
        """
        Validate a memory event for influential-tier construction.

        Args:
            memory_event: A dict that may represent a memory_event.

        Returns:
            ConstructionResult with ok=True if valid, or typed failure if not.
        """
        if not isinstance(memory_event, dict):
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_MEMORY_EVENT,
                missing_fields=["<memory_event must be a dict>"],
                detail="memory_event is not a dict",
            )

        # Extract memory_admissibility_marker
        marker = memory_event.get("memory_admissibility_marker")
        if not marker or not isinstance(marker, dict):
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_MEMORY_EVENT,
                missing_fields=["memory_admissibility_marker"],
                detail="memory_admissibility_marker is missing or not a dict — cannot route to influential tier",
            )

        missing_fields: List[str] = []

        # WQ-123 §3.2: admissible must be True — check this first so the failure
        # type is INADMISSIBLE_TURN_MEMORY_WRITE (not the generic missing-field type)
        # when admissible is present but False or None.
        admissible_value = marker.get("admissible")
        if admissible_value is None and "admissible" not in marker:
            missing_fields.append("memory_admissibility_marker.admissible")
        elif admissible_value is not True:
            return ConstructionResult(
                ok=False,
                failure_type=INADMISSIBLE_TURN_MEMORY_WRITE,
                missing_fields=["memory_admissibility_marker.admissible"],
                detail=(
                    "memory event cannot be written from a non-admissible turn — "
                    "memory_admissibility_marker.admissible must be True"
                ),
            )

        # Check remaining required marker fields
        marker_required = ["source_turn_id", "admitted_at", "authority_class"]
        for field in marker_required:
            if field not in marker or marker[field] is None:
                missing_fields.append(f"memory_admissibility_marker.{field}")

        if missing_fields:
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_MEMORY_EVENT,
                missing_fields=missing_fields,
                detail=f"memory event missing {len(missing_fields)} required marker fields",
            )

        # WQ-123 §3.2: authority_class must be "context" for memory events
        if marker.get("authority_class") != "context":
            return ConstructionResult(
                ok=False,
                failure_type=NON_context_MEMORY_SOURCE,
                missing_fields=["memory_admissibility_marker.authority_class"],
                detail=(
                    f"memory event authority_class must be 'context'; "
                    f"got '{marker.get('authority_class')}'"
                ),
            )

        # WQ-123 §3.2: check required memory event body fields
        body_required = ["what", "when", "why", "who", "where", "how"]
        missing_body: List[str] = []
        for field in body_required:
            value = memory_event.get(field)
            if value is None or (isinstance(value, (str, list)) and len(value) == 0):
                missing_body.append(field)
        if missing_body:
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_MEMORY_EVENT_FIELD,
                missing_fields=missing_body,
                detail=f"memory event missing required body fields: {missing_body}",
            )

        # WQ-202: Optional compression fields validation
        compression_marker = memory_event.get("compression_marker")
        compressed_range = memory_event.get("compressed_range")

        if compression_marker is not None or compressed_range is not None:
            # Co-dependency: both must be present together
            if compression_marker is not None and compressed_range is None:
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_COMPRESSED_RANGE,
                    missing_fields=["compressed_range"],
                    detail="compression_marker is present but compressed_range is missing — both must appear together",
                )
            if compressed_range is not None and compression_marker is None:
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_COMPRESSED_RANGE,
                    missing_fields=["compression_marker"],
                    detail="compressed_range is present but compression_marker is missing — both must appear together",
                )

            # Validate compression_marker value
            if compression_marker != "summary":
                return ConstructionResult(
                    ok=False,
                    failure_type=INVALID_COMPRESSION_MARKER,
                    missing_fields=["compression_marker"],
                    detail=f"compression_marker must be 'summary'; got '{compression_marker}'",
                )

            # Validate compressed_range structure
            if not isinstance(compressed_range, dict):
                return ConstructionResult(
                    ok=False,
                    failure_type=INVALID_COMPRESSED_RANGE,
                    missing_fields=["compressed_range"],
                    detail="compressed_range must be a dict",
                )

            range_start = compressed_range.get("start")
            range_end = compressed_range.get("end")
            source_count = compressed_range.get("source_count")

            range_errors: List[str] = []
            if not isinstance(range_start, str) or len(range_start) == 0:
                range_errors.append("compressed_range.start")
            if not isinstance(range_end, str) or len(range_end) == 0:
                range_errors.append("compressed_range.end")
            if not isinstance(source_count, int) or source_count < 1:
                range_errors.append("compressed_range.source_count")

            if range_errors:
                return ConstructionResult(
                    ok=False,
                    failure_type=INVALID_COMPRESSED_RANGE,
                    missing_fields=range_errors,
                    detail=f"compressed_range has invalid or missing fields: {range_errors}",
                )

        return ConstructionResult(ok=True)


class QueueItemConstructionGate:
    """
    Validates required fields from §3.3 of formation_admissibility_contract.md
    and §1 of work_queue_item_schema.md before a queue item can be set to
    `status: open`.

    Required fields for open items:
      - source (string, non-speculative)
      - date (ISO8601)
      - priority (P0|P1|P2|P3)
      - signal (context signal type)
      - primary_owner (string, defined role)
      - goal (string, bounded objective)
      - success_criteria (string[], observable conditions)
      - constraints (string[], actionable rules)
      - admissibility_basis (string, traceable to source)

    Items missing any of these fields cannot be assigned `status: open`.
    Structurally incomplete items are drafts only.

    Returns a typed ConstructionResult.
    """

    # context signal types from work_queue_item_schema.md §1.3
    context_SIGNALS = {"structural_design", "implementation", "validation", "resolution"}

    def validate(self, queue_item: Dict[str, Any]) -> ConstructionResult:
        """
        Validate a queue item for open-state construction.

        Args:
            queue_item: A dict that may represent a work_queue_item.

        Returns:
            ConstructionResult with ok=True if valid, or typed failure if not.
        """
        if not isinstance(queue_item, dict):
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                missing_fields=["<queue_item must be a dict>"],
                detail="queue_item is not a dict",
            )

        missing_fields: List[str] = []

        # Core required fields from §3.3 and §1
        # Check at root level since queue items are flat structures
        required_fields = [
            "source",
            "date",
            "priority",
            "signal",
            "primary_owner",
            "goal",
            "success_criteria",
            "constraints",
            "admissibility_basis",
        ]

        # Check for presence and non-emptiness
        for field in required_fields:
            value = queue_item.get(field)
            if value is None or (isinstance(value, (list, str)) and len(value) == 0):
                missing_fields.append(field)

        if missing_fields:
            # Distinguish between source missing (source grounding)
            # and admissibility_basis missing (admissibility field)
            if "source" in missing_fields:
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_SOURCE_GROUNDING,
                    missing_fields=["source"],
                    detail="queue item is missing source grounding — cannot trace to event",
                )

            if "admissibility_basis" in missing_fields:
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_ADMISSIBILITY_FIELD,
                    missing_fields=["admissibility_basis"],
                    detail="queue item is missing admissibility_basis — no authority explanation",
                )

            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                missing_fields=missing_fields,
                detail=f"queue item missing {len(missing_fields)} required fields for open status",
            )

        # --- WQ-UNI-180: Validate primary_owner against role_descriptions.md ---
        # Per WQ-119 §1.3, primary_owner must be a defined role from role_descriptions.md
        # Per WQ-119 §5, INVALID_OWNER is a typed construction failure
        primary_owner = queue_item.get("primary_owner")
        if primary_owner and not validate_role(primary_owner):
            return ConstructionResult(
                ok=False,
                failure_type=INVALID_OWNER,
                missing_fields=["primary_owner"],
                detail=(
                    f"primary_owner '{primary_owner}' is not a defined role in "
                    f"knowledge/wiki/raw/role_descriptions.md. Valid roles: "
                    f"Product Steward, Architect, Engineering, qa-tester, "
                    f"runtime-truth-keeper, distribution-packager"
                ),
            )

        # Validate signal is context
        signal = queue_item.get("signal")
        if signal and signal not in self.context_SIGNALS:
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                missing_fields=["signal"],
                detail=f"signal '{signal}' is not a context signal type",
            )

        # WQ-123 §3.3 / WQ-124 §6: open items must be constructable-authoritative
        # Non-authoritative influence-bearing state is eliminated (WQ-124)
        admissibility_class = queue_item.get("admissibility_class")
        if admissibility_class is not None:
            if admissibility_class not in CONSTRUCTABLE_CLASSES:
                return ConstructionResult(
                    ok=False,
                    failure_type=UNKNOWN_ADMISSIBILITY_CLASS,
                    missing_fields=["admissibility_class"],
                    detail=f"admissibility_class '{admissibility_class}' is not a constructable class",
                )
            if admissibility_class not in INFLUENCE_BEARING_CLASSES:
                return ConstructionResult(
                    ok=False,
                    failure_type=NON_AUTHORITATIVE_PROMOTION,
                    missing_fields=["admissibility_class"],
                    detail=(
                        f"open queue items must be constructable-authoritative; "
                        f"got '{admissibility_class}' — non-authoritative influence-bearing state is eliminated (WQ-124)"
                    ),
                )

        # --- WQ-171: source_reference validation ---
        sr_result = _validate_source_reference(queue_item.get("source_reference"))
        if sr_result is not None:
            return sr_result

        return ConstructionResult(ok=True)


class DerivedArtifactConstructionGate:
    """
    Validates required fields from global_state_classification_schema.md §3.4 (WQ-123)
    before a derived artifact can be constructed.

    Required fields:
      - object_id (string)
      - created_at (ISO8601)
      - admissibility_class (one of CONSTRUCTABLE_CLASSES)
      - source_provenance.source_id (string)
      - source_provenance.authority_class ("context" | "derived" | "non-authoritative")
      - source_provenance.produced_at (ISO8601)
      - artifact_type (one of ARTIFACT_TYPES)
      - source_artifacts (non-empty list)
      - derivation_method (string)

    Additionally, if authority_class is "derived", provenance_chain must be non-empty.

    Returns a typed ConstructionResult. Never auto-fills missing fields.
    """

    # Valid artifact types from WQ-123 §3.4
    ARTIFACT_TYPES = {
        "handoff_packet",
        "summary",
        "wiki_entry",
        "computed_output",
    }

    # Valid authority classes for derived artifacts
    VALID_AUTHORITY_CLASSES = {"context", "derived", "non-authoritative"}

    def validate(self, artifact: Dict[str, Any]) -> ConstructionResult:
        """
        Validate a derived artifact dict for construction-time admissibility.

        Args:
            artifact: A dict that may represent a derived_artifact.

        Returns:
            ConstructionResult with ok=True if valid, or typed failure if not.
        """
        if not isinstance(artifact, dict):
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_DERIVED_ARTIFACT,
                missing_fields=["<artifact must be a dict>"],
                detail="artifact is not a dict",
            )

        missing_fields: List[str] = []

        # Check root-level required fields
        root_required = [
            "object_id",
            "created_at",
            "admissibility_class",
            "artifact_type",
            "source_artifacts",
            "derivation_method",
        ]
        for field in root_required:
            value = artifact.get(field)
            if value is None or (isinstance(value, (str, list)) and len(value) == 0):
                missing_fields.append(field)

        # Check source_provenance block
        provenance = artifact.get("source_provenance")
        if not provenance or not isinstance(provenance, dict):
            missing_fields.append("source_provenance")
        else:
            for field in ["source_id", "authority_class", "produced_at"]:
                if not provenance.get(field):
                    missing_fields.append(f"source_provenance.{field}")

        if missing_fields:
            # Distinguish source provenance absence specifically
            if "source_provenance" in missing_fields or any(
                f.startswith("source_provenance.") for f in missing_fields
            ):
                return ConstructionResult(
                    ok=False,
                    failure_type=MISSING_SOURCE_PROVENANCE,
                    missing_fields=missing_fields,
                    detail="derived artifact missing required source_provenance structure",
                )
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_DERIVED_ARTIFACT,
                missing_fields=missing_fields,
                detail=f"derived artifact missing {len(missing_fields)} required fields",
            )

        # Validate admissibility_class is enumerated (WQ-123 §2)
        admissibility_class = artifact.get("admissibility_class")
        if admissibility_class not in CONSTRUCTABLE_CLASSES:
            return ConstructionResult(
                ok=False,
                failure_type=UNKNOWN_ADMISSIBILITY_CLASS,
                missing_fields=["admissibility_class"],
                detail=f"admissibility_class '{admissibility_class}' is not a constructable class",
            )

        # Validate artifact_type
        artifact_type = artifact.get("artifact_type")
        if artifact_type not in self.ARTIFACT_TYPES:
            return ConstructionResult(
                ok=False,
                failure_type=UNCONSTRUCTABLE_DERIVED_ARTIFACT,
                missing_fields=["artifact_type"],
                detail=f"artifact_type '{artifact_type}' is not a valid derived artifact type",
            )

        # Validate authority_class value
        authority_class = (provenance or {}).get("authority_class")
        if authority_class not in self.VALID_AUTHORITY_CLASSES:
            return ConstructionResult(
                ok=False,
                failure_type=MISSING_AUTHORITY_CLASS,
                missing_fields=["source_provenance.authority_class"],
                detail=f"authority_class '{authority_class}' is not a valid class",
            )

        # If authority_class is "derived", provenance_chain must be non-empty (WQ-123 §3.4)
        if authority_class == "derived":
            chain = (provenance or {}).get("provenance_chain")
            if not chain or (isinstance(chain, list) and len(chain) == 0):
                return ConstructionResult(
                    ok=False,
                    failure_type=BROKEN_PROVENANCE_CHAIN,
                    missing_fields=["source_provenance.provenance_chain"],
                    detail=(
                        "derived artifact with authority_class='derived' must carry "
                        "a non-empty provenance_chain"
                    ),
                )

        # --- WQ-173: Provenance chain integrity validation ---
        # Validate provenance_chain structure when present
        chain = (provenance or {}).get("provenance_chain")
        if chain is not None:
            # provenance_chain must be a non-empty list
            if not isinstance(chain, list) or len(chain) == 0:
                return ConstructionResult(
                    ok=False,
                    failure_type=EMPTY_PROVENANCE_CHAIN,
                    missing_fields=["source_provenance.provenance_chain"],
                    detail="provenance_chain must be a non-empty list",
                )

            # Each entry must have source_id (non-empty string) and authority_class (non-empty string)
            for i, entry in enumerate(chain):
                if not isinstance(entry, dict):
                    return ConstructionResult(
                        ok=False,
                        failure_type=EMPTY_PROVENANCE_CHAIN,
                        missing_fields=[f"source_provenance.provenance_chain[{i}]"],
                        detail=f"provenance_chain entry {i} must be a dict with source_id and authority_class",
                    )
                sid = entry.get("source_id")
                if not sid or not isinstance(sid, str) or len(sid.strip()) == 0:
                    return ConstructionResult(
                        ok=False,
                        failure_type=EMPTY_PROVENANCE_CHAIN,
                        missing_fields=[
                            f"source_provenance.provenance_chain[{i}].source_id"
                        ],
                        detail=f"provenance_chain entry {i} missing required non-empty source_id",
                    )
                ac = entry.get("authority_class")
                if not ac or not isinstance(ac, str) or len(ac.strip()) == 0:
                    return ConstructionResult(
                        ok=False,
                        failure_type=EMPTY_PROVENANCE_CHAIN,
                        missing_fields=[
                            f"source_provenance.provenance_chain[{i}].authority_class"
                        ],
                        detail=f"provenance_chain entry {i} missing required non-empty authority_class",
                    )

            # Terminal entry (last in chain) must have authority_class in {"context", "source"}
            terminal = chain[-1]
            terminal_ac = terminal.get("authority_class", "")
            if terminal_ac not in TERMINAL_AUTHORITY_CLASSES:
                return ConstructionResult(
                    ok=False,
                    failure_type=BROKEN_CHAIN_TERMINAL,
                    missing_fields=[
                        f"source_provenance.provenance_chain[{len(chain) - 1}].authority_class"
                    ],
                    detail=(
                        f"provenance_chain terminal entry must have authority_class "
                        f"in {TERMINAL_AUTHORITY_CLASSES}; got '{terminal_ac}'"
                    ),
                )

        return ConstructionResult(ok=True)
