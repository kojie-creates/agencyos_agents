"""
runtime/context — context hygiene and enforcement.

WQ-153 — context hygiene: compaction, retention, and deduplication.
WQ-164 — Vocabulary consistency enforcement.
"""

from .hygiene import (
    ArtifactStatus,
    contextArtifact,
    HygieneReport,
    HygieneViolation,
    RetentionPolicy,
    ViolationKind,
    content_hash,
    detect_tombstone,
    find_duplicates,
    generate_tombstone_marker,
    run_hygiene_scan,
    scan_artifact,
    scan_context_directory,
    validate_supersession_chains,
    validate_tombstone_integrity,
    detect_ambiguous_authority,
)

from .vocabulary import (
    context_VOCABULARY,
    SYNONYM_MAP,
    TermEntry,
    VocabularyViolation,
    validate_term,
    resolve_synonym,
    scan_text_for_violations,
    scan_file_for_violations,
    scan_directory_for_violations,
    vocabulary_report,
)

__all__ = [
    # hygiene (WQ-153)
    "ArtifactStatus",
    "contextArtifact",
    "HygieneReport",
    "HygieneViolation",
    "RetentionPolicy",
    "ViolationKind",
    "content_hash",
    "detect_tombstone",
    "find_duplicates",
    "generate_tombstone_marker",
    "run_hygiene_scan",
    "scan_artifact",
    "scan_context_directory",
    "validate_supersession_chains",
    "validate_tombstone_integrity",
    "detect_ambiguous_authority",
    # vocabulary (WQ-164)
    "context_VOCABULARY",
    "SYNONYM_MAP",
    "TermEntry",
    "VocabularyViolation",
    "validate_term",
    "resolve_synonym",
    "scan_text_for_violations",
    "scan_file_for_violations",
    "scan_directory_for_violations",
    "vocabulary_report",
]
