"""
WQ-164 — Vocabulary Consistency Enforcement

context authority: context/governance/terminology_consistency_enforcement.md
                     context/schemas/runtime_terminology.md

Provides:
  - context_VOCABULARY: registry mapping context term -> TermEntry
  - SYNONYM_MAP: known synonyms/variants -> context term
  - validate_term(): check if a string is a context term
  - resolve_synonym(): map a synonym/variant to its context form
  - scan_text_for_violations(): detect non-context term usage in text
  - scan_file_for_violations(): scan a file for vocabulary violations
  - scan_directory_for_violations(): scan a directory tree
  - vocabulary_report(): produce a structured report of all violations

Enforcement scope (WQ-142 §1.1):
  - Governance documentation
  - Schema definitions
  - Runtime output strings (log messages, event names, output text)
  - Proof emission artifacts
  - Handoff packets
  - Work queue entries
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TermEntry:
    """
    A context vocabulary entry.

    Fields:
        context_term:  The context form of the term.
        definition:      What this term means in the InnerLight system.
        allowed_contexts: Where this term may appear (e.g., "schema", "log",
                         "documentation", "code", "ui", "all").
        prohibited_uses: Specific phrasings that are prohibited (WQ-142 §2).
    """

    context_term: str
    definition: str
    allowed_contexts: frozenset[str]
    prohibited_uses: tuple[str, ...] = ()


@dataclass
class VocabularyViolation:
    """
    A detected vocabulary violation.

    Fields:
        location:        File path or "<text>" for inline checks.
        line_number:      Line number (0 if not applicable).
        offending_term:  The non-context term or prohibited phrase found.
        violation_type:  Category of violation.
        context_form:  The context term that should be used, if known.
        context_snippet: Surrounding text for human review.
    """

    location: str
    line_number: int
    offending_term: str
    violation_type: str  # synonym_drift | prohibited_use | unknown_term
    context_form: Optional[str] = None
    context_snippet: str = ""


# ---------------------------------------------------------------------------
# context Vocabulary Registry
#
# Extracted from:
#   context/governance/admissibility_schema.md (WQ-146)
#   context/governance/denial_as_artifact.md (WQ-147)
#   context/governance/terminology_consistency_enforcement.md (WQ-142)
#   context/governance/governance_router.md
#   context/governance/escalation_rules.md
#   context/schemas/runtime_terminology.md
#   runtime/signal/signal_engine.py
# ---------------------------------------------------------------------------

context_VOCABULARY: dict[str, TermEntry] = {
    # --- Admissibility outcomes (WQ-146 §4.1) ---
    "admissible": TermEntry(
        context_term="admissible",
        definition="All authority fields valid AND state evaluated and cleared AND consequence bounds within range. Execution proceeds.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "inadmissible": TermEntry(
        context_term="inadmissible",
        definition="Any authority field invalid OR state unevaluated/blocked OR consequence out of bounds. Non-event; no state mutation.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "unresolved": TermEntry(
        context_term="unresolved",
        definition="Required field absent or evaluation raises exception. Fails closed to inadmissible.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    # --- Governance signals (governance_router.md §3) ---
    "implementation": TermEntry(
        context_term="implementation",
        definition="context signal: scoped technical work to be executed by Engineering.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "structural_design": TermEntry(
        context_term="structural_design",
        definition="context signal: architecture-level design work owned by Architect.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "validation": TermEntry(
        context_term="validation",
        definition="context signal: correctness verification owned by QA Tester.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "resolution": TermEntry(
        context_term="resolution",
        definition="context signal: conflict or ambiguity resolution.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    # --- Signal categories (signal_engine.py) ---
    "decision": TermEntry(
        context_term="decision",
        definition="Signal category: user facing a choice or fork. Archetype: Sovereign.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "boundary": TermEntry(
        context_term="boundary",
        definition="Signal category: user encountering or needing to set a limit. Archetype: Protector.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "creation": TermEntry(
        context_term="creation",
        definition="Signal category: user building or launching something. Archetype: Weaver.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "care": TermEntry(
        context_term="care",
        definition="Signal category: user in need of rest, recovery, or self-tending. Archetype: Steward.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "insight": TermEntry(
        context_term="insight",
        definition="Signal category: user seeking understanding or pattern recognition. Archetype: Mystic.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Response types (signal_engine.py §9) ---
    "clarify": TermEntry(
        context_term="clarify",
        definition="Response type: ask one clarifying question when dominant signal is not yet clear.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "reflect": TermEntry(
        context_term="reflect",
        definition="Response type: short restatement of the signal before resolving.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "resolve": TermEntry(
        context_term="resolve",
        definition="Response type: clear directional response after signal is confirmed.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Denial / non-event (WQ-147) ---
    "denial_artifact": TermEntry(
        context_term="denial_artifact",
        definition="A provable non-event at the execution boundary with external verifiability. Proves no token issued, no execution path entered.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "non_event": TermEntry(
        context_term="non_event",
        definition="A blocked transition that produced no state mutation. Equivalent to denial at the execution boundary.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "admissibility_denial": TermEntry(
        context_term="admissibility_denial",
        definition="Event type for denial record emission in the runtime event log.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Bind points (WQ-145/147) ---
    "pre_routing": TermEntry(
        context_term="pre_routing",
        definition="Bind point: evaluated once per route() call before signal resolution.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "commit_boundary": TermEntry(
        context_term="commit_boundary",
        definition="Bind point: evaluated after signal resolution before state mutation or dispatch.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "execution_boundary": TermEntry(
        context_term="execution_boundary",
        definition="Bind point: the final enforcement boundary before _dispatch() is reachable.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Authority schema (WQ-146 §1) ---
    "authority": TermEntry(
        context_term="authority",
        definition="Structural relationship between a caller and a permission set at a specific bind point. Not identity.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    "permission_decision": TermEntry(
        context_term="permission_decision",
        definition="Result of permission_check() for an action. Values: allow, deny, ask, None (unevaluated).",
        allowed_contexts=frozenset({"schema", "code", "all"}),
    ),
    # --- Turn classes (WQ-146 §1.1) ---
    "command": TermEntry(
        context_term="command",
        definition="Turn class: user issued a recognized command.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "conversation": TermEntry(
        context_term="conversation",
        definition="Turn class: non-command conversational input.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "command_followup": TermEntry(
        context_term="command_followup",
        definition="Turn class: follow-up input after a command execution.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "system_query": TermEntry(
        context_term="system_query",
        definition="Turn class: internal system query, not user-initiated.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Execution status values (runtime_terminology.md) ---
    "executed": TermEntry(
        context_term="executed",
        definition="Execution status: command completed successfully.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "blocked": TermEntry(
        context_term="blocked",
        definition="Execution status: execution was blocked at a named stage.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "incomplete": TermEntry(
        context_term="incomplete",
        definition="Execution status: execution did not finish.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Dispatch / token model (WQ-145/147) ---
    "dispatch_cleared": TermEntry(
        context_term="dispatch_cleared",
        definition="Boolean gate: True only when admissibility passes and execution may proceed. Token model.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "token_issued": TermEntry(
        context_term="token_issued",
        definition="Structural invariant in DenialRecord: always False on block paths. Type-level guarantee.",
        allowed_contexts=frozenset({"schema", "code", "all"}),
    ),
    # --- Terminology enforcement (WQ-142 §2.4) ---
    "replayable_admissibility": TermEntry(
        context_term="replayable_admissibility",
        definition="Preferred term for the system's admissibility evidence capability. Not formal mathematical proof.",
        allowed_contexts=frozenset({"documentation", "all"}),
    ),
    "admissibility_evidence_record": TermEntry(
        context_term="admissibility_evidence_record",
        definition="Documentation term for the structured result of admissibility evaluation. Replaces 'proof' in non-schema contexts.",
        allowed_contexts=frozenset({"documentation", "all"}),
    ),
    # --- Escalation (escalation_rules.md) ---
    "unexpected_output": TermEntry(
        context_term="unexpected_output",
        definition="Escalation trigger: output does not conform to stop_condition or exceeds task_goal scope.",
        allowed_contexts=frozenset({"schema", "code", "log", "documentation", "all"}),
    ),
    # --- Role chain (governance_router.md §7) ---
    "product_steward": TermEntry(
        context_term="product_steward",
        definition="Role: classifies and routes work items. Owns work_queue.md.",
        allowed_contexts=frozenset({"schema", "documentation", "all"}),
    ),
    "architect": TermEntry(
        context_term="architect",
        definition="Role: structural design when required.",
        allowed_contexts=frozenset({"schema", "documentation", "all"}),
    ),
    "engineering": TermEntry(
        context_term="engineering",
        definition="Role: implements scoped technical changes.",
        allowed_contexts=frozenset({"schema", "documentation", "all"}),
    ),
    "qa_tester": TermEntry(
        context_term="qa_tester",
        definition="Role: validates implementation correctness.",
        allowed_contexts=frozenset({"schema", "documentation", "all"}),
    ),
    "runtime_truth_keeper": TermEntry(
        context_term="runtime_truth_keeper",
        definition="Role: confirms claims are supported by evidence. Owns outcome validation.",
        allowed_contexts=frozenset({"schema", "documentation", "all"}),
    ),
    "distribution_packager": TermEntry(
        context_term="distribution_packager",
        definition="Role: packages deliverables when packaging is required.",
        allowed_contexts=frozenset({"schema", "documentation", "all"}),
    ),
    # --- Drift detection (WQ-103) ---
    "drift_detected": TermEntry(
        context_term="drift_detected",
        definition="Drift condition: context source and runpack contents diverge.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "release_blocked": TermEntry(
        context_term="release_blocked",
        definition="Drift consequence: release is hard-blocked when drift is detected.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Blocked stages (WQ-147 §4.2) ---
    "admissibility_gate_pre_routing": TermEntry(
        context_term="admissibility_gate_pre_routing",
        definition="Blocked stage: gate blocks at evaluate_pre_routing().",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "admissibility_gate_commit_boundary": TermEntry(
        context_term="admissibility_gate_commit_boundary",
        definition="Blocked stage: gate blocks at evaluate_commit_boundary().",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "execution_lock": TermEntry(
        context_term="execution_lock",
        definition="Blocked stage: command_mode_active=True re-entrant call.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "outcome_validation": TermEntry(
        context_term="outcome_validation",
        definition="Blocked stage: output failed outcome validation before release.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    # --- Artifact lifecycle states (outcome_boundary.md §4) ---
    "staged": TermEntry(
        context_term="staged",
        definition="Artifact lifecycle: artifact is staged for rendering.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "rendered": TermEntry(
        context_term="rendered",
        definition="Artifact lifecycle: artifact has been rendered.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "packaged": TermEntry(
        context_term="packaged",
        definition="Artifact lifecycle: artifact has been packaged for delivery.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "outcome_validated": TermEntry(
        context_term="outcome_validated",
        definition="Artifact lifecycle: packaged output has passed outcome validation and is cleared for delivery.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
    "handed_off": TermEntry(
        context_term="handed_off",
        definition="Artifact lifecycle: artifact has been handed off for delivery.",
        allowed_contexts=frozenset({"schema", "code", "log", "all"}),
    ),
}


# ---------------------------------------------------------------------------
# Synonym Map — known non-context variants -> context form
#
# Any term appearing as a key here is a synonym drift violation when found
# in code, logs, schemas, or documentation.
# ---------------------------------------------------------------------------

SYNONYM_MAP: dict[str, str] = {
    # --- Admissibility outcome synonyms ---
    "admitted": "admissible",
    "allowed": "admissible",
    "passed": "admissible",
    "approved": "admissible",
    "rejected": "inadmissible",
    "denied": "inadmissible",
    "failed": "inadmissible",
    "disallowed": "inadmissible",
    "not_admissible": "inadmissible",
    "pending": "unresolved",
    "unknown": "unresolved",
    "undetermined": "unresolved",
    # --- Signal name synonyms ---
    "implementation_task": "implementation",
    "implementation_normalization": "implementation",
    "impl": "implementation",
    "design": "structural_design",
    "architecture": "structural_design",
    "structural_design_task": "structural_design",
    "verification": "validation",
    "test": "validation",
    "testing": "validation",
    "validation_task": "validation",
    "conflict_resolution": "resolution",
    "resolution_task": "resolution",
    # --- Signal category synonyms ---
    "choice": "decision",
    "choosing": "decision",
    "limit": "boundary",
    "protection": "boundary",
    "build": "creation",
    "making": "creation",
    "support": "care",
    "nurture": "care",
    "understanding": "insight",
    "awareness": "insight",
    # --- Response type synonyms ---
    "question": "clarify",
    "clarification": "clarify",
    "restate": "reflect",
    "mirror": "reflect",
    "direct": "resolve",
    "answer": "resolve",
    # --- Denial synonyms ---
    "rejection_artifact": "denial_artifact",
    "block_record": "denial_artifact",
    "denial_record": "denial_artifact",
    "no_op": "non_event",
    "noop": "non_event",
    "no_event": "non_event",
    "null_event": "non_event",
    # --- Bind point synonyms ---
    "pre_route": "pre_routing",
    "before_routing": "pre_routing",
    "commit_gate": "commit_boundary",
    "execution_gate": "execution_boundary",
    "exec_boundary": "execution_boundary",
    # --- Terminology enforcement synonyms (WQ-142 §2) ---
    "proof": "replayable_admissibility",
    "formal_proof": "replayable_admissibility",
    "cryptographic_proof": "replayable_admissibility",
    "admissibility_proof_record": "admissibility_evidence_record",
    # --- Role name synonyms ---
    "steward": "product_steward",
    "dev": "engineering",
    "developer": "engineering",
    "tester": "qa_tester",
    "truth_keeper": "runtime_truth_keeper",
    "rtk": "runtime_truth_keeper",
    "packager": "distribution_packager",
    # --- Lifecycle synonyms ---
    "ready": "packaged",
    "validated": "outcome_validated",
    "delivered": "handed_off",
}


# ---------------------------------------------------------------------------
# Prohibited phrases — these must never appear in their stated contexts
# (WQ-142 §2)
# ---------------------------------------------------------------------------

_PROHIBITED_PHRASES: list[tuple[str, str, str]] = [
    # (phrase_pattern, violation_type, context_replacement)
    (
        r"cryptographic\s+proof\s+of\s+admissibility",
        "prohibited_use",
        "admissibility_evidence_record",
    ),
    (
        r"proof\s+guarantees?\s+the\s+state",
        "prohibited_use",
        "admissibility_evidence_record",
    ),
    (r"proof\s+of\s+correctness", "prohibited_use", "replayable_admissibility"),
    (
        r"complete\s+enforcement(?!\s+at\s+the)",
        "prohibited_use",
        "scoped enforcement (specify dimension)",
    ),
    (
        r"full\s+governance(?!\s+dimension)",
        "prohibited_use",
        "scoped governance (specify dimension)",
    ),
    (
        r"complete\s+admissibility\s+coverage",
        "prohibited_use",
        "scoped admissibility coverage (specify dimension)",
    ),
    (
        r"verification\s+proves?\s+the\s+system",
        "prohibited_use",
        "verification confirms (specific property)",
    ),
    (
        r"guaranteed?\s+(?!within\b)(?!at\b)(?!to\s+be\s+blocked)",
        "prohibited_use",
        "guarantee (scoped with invariant, boundary, evidence)",
    ),
]

# Compiled prohibited patterns (case-insensitive)
_PROHIBITED_COMPILED: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(pat, re.IGNORECASE), vtype, replacement)
    for pat, vtype, replacement in _PROHIBITED_PHRASES
]


# ---------------------------------------------------------------------------
# Validation functions
# ---------------------------------------------------------------------------


def validate_term(term: str) -> tuple[bool, Optional[TermEntry]]:
    """
    Check if a term is in the context vocabulary.

    Returns:
        (is_context, entry) — entry is None if not found.
    """
    normalized = term.lower().strip()
    entry = context_VOCABULARY.get(normalized)
    return (entry is not None, entry)


def resolve_synonym(term: str) -> tuple[bool, str, Optional[TermEntry]]:
    """
    Attempt to resolve a non-context term to its context form.

    Returns:
        (is_synonym, context_term, entry)
        - is_synonym=True, context_term set, entry set: known synonym resolved
        - is_synonym=False, context_term="", entry=None: not a known synonym
    """
    normalized = term.lower().strip()

    # Already context?
    if normalized in context_VOCABULARY:
        return False, normalized, context_VOCABULARY[normalized]

    # Known synonym?
    context = SYNONYM_MAP.get(normalized)
    if context is not None:
        return True, context, context_VOCABULARY.get(context)

    return False, "", None


def scan_text_for_violations(
    text: str,
    *,
    location: str = "<text>",
    check_synonyms: bool = True,
    check_prohibited: bool = True,
) -> list[VocabularyViolation]:
    """
    Scan a block of text for vocabulary violations.

    Detects:
      1. Known synonyms used instead of context terms (synonym_drift)
      2. Prohibited phrases per WQ-142 §2 (prohibited_use)

    Args:
        text:             The text to scan.
        location:         Label for violation reports (e.g., file path).
        check_synonyms:   Whether to check for synonym drift.
        check_prohibited: Whether to check for prohibited phrases.

    Returns:
        List of VocabularyViolation instances.
    """
    violations: list[VocabularyViolation] = []
    lines = text.splitlines()

    if check_synonyms:
        for line_num, line in enumerate(lines, start=1):
            line_lower = line.lower()
            for synonym, context in SYNONYM_MAP.items():
                # Word-boundary match to avoid false positives
                pattern = r"\b" + re.escape(synonym) + r"\b"
                if re.search(pattern, line_lower):
                    # Exclude matches inside schema field names
                    # (e.g., admissibility_proof is allowed as a field name)
                    if _is_schema_field_context(line, synonym):
                        continue
                    violations.append(
                        VocabularyViolation(
                            location=location,
                            line_number=line_num,
                            offending_term=synonym,
                            violation_type="synonym_drift",
                            context_form=context,
                            context_snippet=line.strip()[:120],
                        )
                    )

    if check_prohibited:
        for line_num, line in enumerate(lines, start=1):
            for compiled_pat, vtype, replacement in _PROHIBITED_COMPILED:
                match = compiled_pat.search(line)
                if match:
                    violations.append(
                        VocabularyViolation(
                            location=location,
                            line_number=line_num,
                            offending_term=match.group(0),
                            violation_type=vtype,
                            context_form=replacement,
                            context_snippet=line.strip()[:120],
                        )
                    )

    return violations


def _is_schema_field_context(line: str, term: str) -> bool:
    """
    Check if a term appears in a schema field name context where it is
    permitted (e.g., admissibility_proof as a field name per WQ-142 §2.1).
    """
    # Allow "proof" inside known schema field names
    if term == "proof":
        schema_fields = {
            "admissibility_proof",
            "proof_integrity",
            "proof_hash",
            "proof_emitter",
            "proof_report",
        }
        line_lower = line.lower()
        for sf in schema_fields:
            if sf in line_lower:
                return True
    return False


def scan_file_for_violations(
    file_path: Path,
    *,
    check_synonyms: bool = True,
    check_prohibited: bool = True,
) -> list[VocabularyViolation]:
    """
    Scan a single file for vocabulary violations.

    Supports .py, .md, and .txt files. Binary files are skipped.

    Returns:
        List of VocabularyViolation instances.
    """
    if file_path.suffix not in {".py", ".md", ".txt", ".yaml", ".yml", ".json"}:
        return []

    try:
        text = file_path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, PermissionError, FileNotFoundError):
        return []

    return scan_text_for_violations(
        text,
        location=str(file_path),
        check_synonyms=check_synonyms,
        check_prohibited=check_prohibited,
    )


def scan_directory_for_violations(
    directory: Path,
    *,
    extensions: Optional[set[str]] = None,
    check_synonyms: bool = True,
    check_prohibited: bool = True,
    exclude_dirs: Optional[set[str]] = None,
) -> list[VocabularyViolation]:
    """
    Recursively scan a directory for vocabulary violations.

    Args:
        directory:        Root directory to scan.
        extensions:       File extensions to include (default: .py, .md).
        check_synonyms:   Whether to check for synonym drift.
        check_prohibited: Whether to check for prohibited phrases.
        exclude_dirs:     Directory names to skip (default: __pycache__, .git).

    Returns:
        List of VocabularyViolation instances across all scanned files.
    """
    if extensions is None:
        extensions = {".py", ".md"}
    if exclude_dirs is None:
        exclude_dirs = {"__pycache__", ".git", ".claude", "node_modules"}

    all_violations: list[VocabularyViolation] = []

    if not directory.is_dir():
        return all_violations

    for child in sorted(directory.rglob("*")):
        if child.is_dir():
            continue
        # Skip excluded directories
        if any(exc in child.parts for exc in exclude_dirs):
            continue
        if child.suffix not in extensions:
            continue

        file_violations = scan_file_for_violations(
            child,
            check_synonyms=check_synonyms,
            check_prohibited=check_prohibited,
        )
        all_violations.extend(file_violations)

    return all_violations


def vocabulary_report(
    violations: list[VocabularyViolation],
) -> dict[str, object]:
    """
    Produce a structured report from a list of violations.

    Returns:
        {
            "total_violations": int,
            "by_type": {"synonym_drift": int, "prohibited_use": int, ...},
            "by_location": {"<path>": int, ...},
            "violations": [
                {
                    "location": str,
                    "line": int,
                    "term": str,
                    "type": str,
                    "context": str | None,
                    "snippet": str,
                },
                ...
            ],
        }
    """
    by_type: dict[str, int] = {}
    by_location: dict[str, int] = {}
    entries: list[dict[str, object]] = []

    for v in violations:
        by_type[v.violation_type] = by_type.get(v.violation_type, 0) + 1
        by_location[v.location] = by_location.get(v.location, 0) + 1
        entries.append(
            {
                "location": v.location,
                "line": v.line_number,
                "term": v.offending_term,
                "type": v.violation_type,
                "context": v.context_form,
                "snippet": v.context_snippet,
            }
        )

    return {
        "total_violations": len(violations),
        "by_type": by_type,
        "by_location": by_location,
        "violations": entries,
    }
