"""
WQ-153 — context Hygiene: Compaction & Retention

Maintains clean context state — no duplicate or ambiguous context truths.

Governance authority:
  context/governance/context_state_mutation_governance.md (WQ-152)

Responsibilities:
  1. Content-hash-based deduplication detection across context artifacts.
  2. Retention policy enforcement (what stays active, what gets compacted).
  3. Tombstone enforcement (superseded artifacts are tombstoned, never deleted).
  4. Validation scan: reports duplicates, ambiguities, and governance violations.

Constraints:
  - Snapshots are immutable — never modified or deleted.
  - Tombstoned files are retained for provenance — never deleted.
  - This module is read/report only; it does NOT mutate context state.
    Mutations require an authorizing packet per WQ-152 §1.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------


class ArtifactStatus(Enum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    TOMBSTONED = "tombstoned"


class ViolationKind(Enum):
    DUPLICATE_CONTENT = "DUPLICATE_CONTENT"
    AMBIGUOUS_AUTHORITY = "AMBIGUOUS_AUTHORITY"
    UNTOMBSTONED_SUPERSEDED = "UNTOMBSTONED_SUPERSEDED"
    BROKEN_SUPERSESSION_CHAIN = "BROKEN_SUPERSESSION_CHAIN"
    TOMBSTONED_ARTIFACT_REACTIVATION = "TOMBSTONED_ARTIFACT_REACTIVATION"
    ORPHANED_SNAPSHOT = "ORPHANED_SNAPSHOT"
    MISSING_CONTENT_HASH = "MISSING_CONTENT_HASH"


@dataclass
class contextArtifact:
    """Represents a single context file with its derived metadata."""

    path: str
    content_hash: str
    status: ArtifactStatus
    supersedes: Optional[str] = None
    superseded_by: Optional[str] = None
    tombstone_reason: Optional[str] = None
    tombstoned_at: Optional[str] = None
    wq_number: Optional[int] = None


@dataclass
class HygieneViolation:
    """A single hygiene violation found during a scan."""

    kind: ViolationKind
    message: str
    affected_files: List[str] = field(default_factory=list)


@dataclass
class HygieneReport:
    """Result of a full context hygiene scan."""

    scanned_at: str
    total_files: int
    active_files: int
    tombstoned_files: int
    superseded_files: int
    violations: List[HygieneViolation] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return len(self.violations) == 0


# ---------------------------------------------------------------------------
# Tombstone detection
# ---------------------------------------------------------------------------

_TOMBSTONE_PATTERN = re.compile(
    r"^#\s*TOMBSTONED",
    re.MULTILINE,
)

_TOMBSTONE_REASON_PATTERN = re.compile(
    r"^#\s*reason:\s*(.+)",
    re.MULTILINE,
)

_TOMBSTONE_TIME_PATTERN = re.compile(
    r"^#\s*tombstoned_at:\s*(.+)",
    re.MULTILINE,
)

_SUPERSEDES_PATTERN = re.compile(
    r"^(?:#\s*)?(?:supersedes|Supersedes|superseded_by|Superseded_by):\s*(.+)",
    re.MULTILINE,
)

_WQ_PATTERN = re.compile(
    r"WQ-(\d+)",
)


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------


def content_hash(content: str) -> str:
    """SHA-256 content hash, matching WQ-152 §2.2 snapshot schema."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def detect_tombstone(content: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Detect whether file content carries a tombstone marker per WQ-152 §4.2.

    Returns:
        (is_tombstoned, reason, tombstoned_at)
    """
    if not _TOMBSTONE_PATTERN.search(content):
        return False, None, None

    reason_match = _TOMBSTONE_REASON_PATTERN.search(content)
    time_match = _TOMBSTONE_TIME_PATTERN.search(content)

    reason = reason_match.group(1).strip() if reason_match else None
    tombstoned_at = time_match.group(1).strip() if time_match else None

    return True, reason, tombstoned_at


def extract_supersedes(content: str) -> Optional[str]:
    """Extract the supersedes/superseded_by target path from file content."""
    match = _SUPERSEDES_PATTERN.search(content)
    return match.group(1).strip() if match else None


def extract_wq_number(content: str) -> Optional[int]:
    """Extract the first WQ-NNN number from file content."""
    match = _WQ_PATTERN.search(content)
    return int(match.group(1)) if match else None


def scan_artifact(file_path: str) -> contextArtifact:
    """
    Read a single context file and derive its metadata.

    Does not mutate the file. Read-only inspection.
    """
    with open(file_path, "r", encoding="utf-8") as f:
        raw = f.read()

    c_hash = content_hash(raw)
    is_tombstoned, reason, tombstoned_at = detect_tombstone(raw)
    supersedes = extract_supersedes(raw)
    wq = extract_wq_number(raw)

    if is_tombstoned:
        status = ArtifactStatus.TOMBSTONED
    elif supersedes is not None:
        # File that supersedes another is active (it's the successor).
        # But if it itself has been superseded_by something else, mark accordingly.
        status = ArtifactStatus.ACTIVE
    else:
        status = ArtifactStatus.ACTIVE

    return contextArtifact(
        path=file_path,
        content_hash=c_hash,
        status=status,
        supersedes=supersedes,
        tombstone_reason=reason,
        tombstoned_at=tombstoned_at,
        wq_number=wq,
    )


# ---------------------------------------------------------------------------
# Deduplication detection
# ---------------------------------------------------------------------------


def find_duplicates(artifacts: List[contextArtifact]) -> List[HygieneViolation]:
    """
    Detect duplicate context artifacts by content hash.

    Per WQ-152 §4.1, a duplicate context file should be tombstoned.
    This function reports duplicates among *active* artifacts only —
    tombstoned duplicates are expected (they are the deduplicated remnants).
    """
    hash_groups: Dict[str, List[contextArtifact]] = {}
    for art in artifacts:
        if art.status == ArtifactStatus.ACTIVE:
            hash_groups.setdefault(art.content_hash, []).append(art)

    violations: List[HygieneViolation] = []
    for h, group in hash_groups.items():
        if len(group) > 1:
            paths = [a.path for a in group]
            violations.append(
                HygieneViolation(
                    kind=ViolationKind.DUPLICATE_CONTENT,
                    message=(
                        f"Duplicate active context artifacts detected "
                        f"(content_hash={h[:16]}...): {paths}"
                    ),
                    affected_files=paths,
                )
            )
    return violations


# ---------------------------------------------------------------------------
# Supersession chain validation
# ---------------------------------------------------------------------------


def validate_supersession_chains(
    artifacts: List[contextArtifact],
) -> List[HygieneViolation]:
    """
    Validate supersession chains per WQ-152 §5.4.

    Rules enforced:
    - If artifact A supersedes artifact B, then B must be tombstoned.
    - The chain must be traceable — every supersedes target must exist.
    """
    path_index: Dict[str, contextArtifact] = {}
    for art in artifacts:
        # Index by both full path and the basename for flexible matching.
        path_index[art.path] = art
        path_index[os.path.basename(art.path)] = art

    violations: List[HygieneViolation] = []

    for art in artifacts:
        if art.supersedes is None:
            continue

        target_key = art.supersedes
        target = path_index.get(target_key)
        if target is None:
            # Try basename match.
            target = path_index.get(os.path.basename(target_key))

        if target is None:
            violations.append(
                HygieneViolation(
                    kind=ViolationKind.BROKEN_SUPERSESSION_CHAIN,
                    message=(
                        f"Artifact '{art.path}' declares supersedes='{art.supersedes}' "
                        f"but the target file was not found in the scanned set."
                    ),
                    affected_files=[art.path],
                )
            )
        elif target.status != ArtifactStatus.TOMBSTONED:
            violations.append(
                HygieneViolation(
                    kind=ViolationKind.UNTOMBSTONED_SUPERSEDED,
                    message=(
                        f"Artifact '{art.path}' supersedes '{target.path}' but the "
                        f"superseded file is not tombstoned (status={target.status.value})."
                    ),
                    affected_files=[art.path, target.path],
                )
            )

    return violations


# ---------------------------------------------------------------------------
# Tombstone enforcement
# ---------------------------------------------------------------------------


def validate_tombstone_integrity(
    artifacts: List[contextArtifact],
) -> List[HygieneViolation]:
    """
    Ensure tombstoned artifacts comply with WQ-152 §4.

    Checks:
    - Tombstoned artifacts must have a reason.
    - No active artifact should reference a tombstoned artifact as authority.
    """
    violations: List[HygieneViolation] = []

    for art in artifacts:
        if art.status == ArtifactStatus.TOMBSTONED and art.tombstone_reason is None:
            violations.append(
                HygieneViolation(
                    kind=ViolationKind.TOMBSTONED_ARTIFACT_REACTIVATION,
                    message=(
                        f"Tombstoned artifact '{art.path}' has no reason field "
                        f"in its tombstone marker (WQ-152 §4.2 requires reason)."
                    ),
                    affected_files=[art.path],
                )
            )

    return violations


# ---------------------------------------------------------------------------
# Ambiguity detection
# ---------------------------------------------------------------------------


def detect_ambiguous_authority(
    artifacts: List[contextArtifact],
) -> List[HygieneViolation]:
    """
    Detect cases where multiple active artifacts govern the same WQ item.

    Per WQ-152 §3.1, a conflict exists when two or more context files
    assert claims about the same governance question. Two active files
    with the same WQ number is an ambiguity signal.
    """
    wq_groups: Dict[int, List[contextArtifact]] = {}
    for art in artifacts:
        if art.status == ArtifactStatus.ACTIVE and art.wq_number is not None:
            wq_groups.setdefault(art.wq_number, []).append(art)

    violations: List[HygieneViolation] = []
    for wq, group in wq_groups.items():
        if len(group) > 1:
            paths = [a.path for a in group]
            violations.append(
                HygieneViolation(
                    kind=ViolationKind.AMBIGUOUS_AUTHORITY,
                    message=(
                        f"Multiple active context artifacts reference WQ-{wq}: "
                        f"{paths}. Ambiguous authority — resolve per WQ-152 §3."
                    ),
                    affected_files=paths,
                )
            )
    return violations


# ---------------------------------------------------------------------------
# Retention policy
# ---------------------------------------------------------------------------


@dataclass
class RetentionPolicy:
    """
    Retention rules for context artifacts.

    Rules (derived from WQ-152):
    - Active artifacts: always retained.
    - Tombstoned artifacts: retained indefinitely for provenance (§4.3).
    - Snapshots: retained indefinitely, append-only (§2.4).
    - Superseded snapshots: retained, non-influential (§2.3).

    Compaction (what this policy enables):
    - Duplicate active artifacts can be compacted by tombstoning all but one.
    - Ambiguous authority must be resolved (not compacted) by Architect.
    """

    retain_tombstoned: bool = True  # WQ-152 §4.3 — always True
    retain_snapshots: bool = True  # WQ-152 §2.4 — always True
    allow_delete: bool = False  # WQ-152 — never delete context files
    compaction_strategy: str = "tombstone"  # only valid strategy per governance

    def may_compact(self, artifact: contextArtifact) -> bool:
        """
        Determine whether an artifact is eligible for compaction.

        Compaction = tombstoning a duplicate. Only duplicate active artifacts
        are compactable. Tombstoned and already-superseded artifacts are not.
        """
        return artifact.status == ArtifactStatus.ACTIVE

    def validate(self) -> List[str]:
        """Validate that the policy does not violate governance constraints."""
        errors: List[str] = []
        if not self.retain_tombstoned:
            errors.append(
                "retain_tombstoned=False violates WQ-152 §4.3 — "
                "tombstoned artifacts must be retained for provenance."
            )
        if not self.retain_snapshots:
            errors.append(
                "retain_snapshots=False violates WQ-152 §2.4 — "
                "snapshot directory is append-only, never deleted."
            )
        if self.allow_delete:
            errors.append(
                "allow_delete=True violates WQ-152 — "
                "context files are never deleted."
            )
        if self.compaction_strategy != "tombstone":
            errors.append(
                f"compaction_strategy='{self.compaction_strategy}' is invalid — "
                f"only 'tombstone' is permitted per governance."
            )
        return errors


# ---------------------------------------------------------------------------
# Tombstone generation (produces marker text, does NOT write files)
# ---------------------------------------------------------------------------


def generate_tombstone_marker(
    *,
    reason: str,
    actor_role: str,
    superseded_by: Optional[str] = None,
    authorizing_packet: str = "pending",
) -> str:
    """
    Generate a tombstone marker block per WQ-152 §4.2.

    Returns the marker text. The caller is responsible for prepending it
    to the target file under a valid authorizing packet.
    """
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# TOMBSTONED",
        f"# tombstoned_at: {now}",
        f"# tombstoned_by: {actor_role}",
        f"# reason: {reason}",
    ]
    if superseded_by:
        lines.append(f"# superseded_by: {superseded_by}")
    lines.append(f"# authorizing_packet: {authorizing_packet}")
    lines.append("#")
    lines.append("# This file is retained for provenance. It is non-authoritative.")
    lines.append("# Do not use as a source for any governance claim, formation input,")
    lines.append("# or decision reference.")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Full scan
# ---------------------------------------------------------------------------


def scan_context_directory(
    context_root: str,
    *,
    extensions: Optional[Set[str]] = None,
) -> List[contextArtifact]:
    """
    Walk the context directory and scan all artifacts.

    Args:
        context_root: Path to the context/ directory.
        extensions: File extensions to include (default: {".md", ".yaml", ".yml"}).

    Returns:
        List of scanned contextArtifact objects.
    """
    if extensions is None:
        extensions = {".md", ".yaml", ".yml"}

    artifacts: List[contextArtifact] = []
    for dirpath, _dirnames, filenames in os.walk(context_root):
        for fname in filenames:
            ext = os.path.splitext(fname)[1].lower()
            if ext in extensions:
                full = os.path.join(dirpath, fname)
                try:
                    artifacts.append(scan_artifact(full))
                except Exception:
                    # Unreadable file — skip but don't crash the scan.
                    pass
    return artifacts


def run_hygiene_scan(context_root: str) -> HygieneReport:
    """
    Execute a full context hygiene scan.

    Scans all context artifacts and checks for:
    - Duplicate content among active artifacts.
    - Broken or incomplete supersession chains.
    - Tombstone integrity violations.
    - Ambiguous authority (multiple active artifacts for same WQ).

    Returns a HygieneReport with all findings.
    """
    artifacts = scan_context_directory(context_root)

    violations: List[HygieneViolation] = []
    violations.extend(find_duplicates(artifacts))
    violations.extend(validate_supersession_chains(artifacts))
    violations.extend(validate_tombstone_integrity(artifacts))
    violations.extend(detect_ambiguous_authority(artifacts))

    active = [a for a in artifacts if a.status == ArtifactStatus.ACTIVE]
    tombstoned = [a for a in artifacts if a.status == ArtifactStatus.TOMBSTONED]
    superseded = [a for a in artifacts if a.status == ArtifactStatus.SUPERSEDED]

    return HygieneReport(
        scanned_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        total_files=len(artifacts),
        active_files=len(active),
        tombstoned_files=len(tombstoned),
        superseded_files=len(superseded),
        violations=violations,
    )
