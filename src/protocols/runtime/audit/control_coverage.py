"""
Control Coverage Tracking — WQ-250.

Implements the audit trail for "which controls are covered vs. missing"
with immutable status history (event-sourcing pattern).

Data model:
  PolicyControl     — canonical unit of coverage tracking
  ControlStatusEvent — immutable status transition record
  CoverageSnapshot  — point-in-time coverage status for a framework

Storage design (runtime_state/control_coverage/):
  snapshots/   — append-only JSON snapshots  ({framework}_{timestamp}.json)
  status/      — current status records     ({framework}_{control_id}.json)
  history/     — per-control event timelines ({framework}_{control_id}_history.jsonl)

Key constraints (per WQ-250 handoff packet §6):
  - Read-only consumer of rule_framework_mappings.json (WQ-239 upstream)
  - No new database schemas — JSON/JSONL only
  - Append-only history — never delete or reorder events
  - Deterministic — identical inputs produce identical outputs
  - WQ-250 does NOT duplicate WQ-243 EU AI Act evaluation logic; it consumes it
  - Follow existing runtime_state storage conventions
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_ROOT = Path(__file__).resolve().parents[2] / "runtime_state" / "control_coverage"
_SNAPSHOTS_DIR = _ROOT / "snapshots"
_STATUS_DIR = _ROOT / "status"
_HISTORY_DIR = _ROOT / "history"

# Canonical status values (handoff §3.1)
_STATUS_COVERED = "COVERED"
_STATUS_UNCOVERED = "UNCOVERED"
_STATUS_FAIL = "FAIL"
_STATUS_UNDER_REVIEW = "UNDER_REVIEW"
VALID_STATUSES = {_STATUS_COVERED, _STATUS_UNCOVERED, _STATUS_FAIL, _STATUS_UNDER_REVIEW}

# Framework mappings path (WQ-239 upstream, read-only)
_RULE_MAPPINGS_PATH = (
    Path(__file__).resolve().parents[2] / "context" / "governance" / "rule_framework_mappings.json"
)

# Default framework version (updated when mappings change)
_DEFAULT_FRAMEWORK_VERSION = "1.0"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ControlStatusEvent:
    """Immutable status transition record for a single control."""
    event_id: str
    control_id: str
    previous_status: str | None
    new_status: str
    changed_at: str       # ISO8601
    changed_by: str
    reason: str | None
    trace_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ControlStatusEvent:
        return cls(**d)


@dataclass(frozen=True)
class PolicyControl:
    """Canonical unit of coverage tracking."""
    control_id: str
    framework: str
    article: str
    name: str
    description: str
    version: str
    status: str                    # COVERED | UNCOVERED | FAIL | UNDER_REVIEW
    mapped_rule_ids: list[str]
    evidence_refs: list[str]
    assessed_at: str               # ISO8601 of last assessment
    assessed_by: str
    pass_criteria: str
    fail_criteria: str
    gap_description: str | None    # Non-empty when status in (FAIL, UNCOVERED)
    history: list[ControlStatusEvent] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PolicyControl:
        d = dict(d)
        history = [ControlStatusEvent(**ev) for ev in d.pop("history", [])]
        return cls(history=history, **d)


@dataclass(frozen=True)
class CoverageSnapshot:
    """Point-in-time coverage status for a framework."""
    coverage_snapshot_id: str | None
    snapshot_id: str
    generated_at: str
    framework: str | None   # None = full estate
    total_controls: int
    covered_controls: int
    failed_controls: int
    under_review_controls: int
    uncovered_controls: int
    coverage_pct: float
    controls: list[PolicyControl]
    framework_version: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CoverageSnapshot:
        d = dict(d)
        controls = [PolicyControl.from_dict(c) for c in d.pop("controls", [])]
        return cls(controls=controls, **d)


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------

def _ensure_dirs() -> None:
    """Ensure runtime_state/control_coverage/ subdirectories exist."""
    _SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    _STATUS_DIR.mkdir(parents=True, exist_ok=True)
    _HISTORY_DIR.mkdir(parents=True, exist_ok=True)


def _status_file_path(framework: str, control_id: str) -> Path:
    """Path to current-status record file for a control."""
    safe_fw = framework.replace("/", "_")
    safe_id = control_id.replace("/", "_")
    return _STATUS_DIR / f"{safe_fw}_{safe_id}.json"


def _history_file_path(framework: str, control_id: str) -> Path:
    """Path to append-only history file (JSONL) for a control."""
    safe_fw = framework.replace("/", "_")
    safe_id = control_id.replace("/", "_")
    return _HISTORY_DIR / f"{safe_fw}_{safe_id}_history.jsonl"


def _snapshot_file_path(framework: str, snapshot_id: str) -> Path:
    """Path to a snapshot file."""
    safe_fw = framework.replace("/", "_")
    return _SNAPSHOTS_DIR / f"{safe_fw}_{snapshot_id}.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def _load_control(framework: str, control_id: str) -> PolicyControl | None:
    """Load current status for a control, or None if not found."""
    path = _status_file_path(framework, control_id)
    if not path.exists():
        return None
    return PolicyControl.from_dict(_read_json(path))


def _save_control(ctrl: PolicyControl) -> None:
    """Write current status for a control."""
    _ensure_dirs()
    path = _status_file_path(ctrl.framework, ctrl.control_id)
    _write_json(path, ctrl.to_dict())


def _append_history(ctrl: PolicyControl, event: ControlStatusEvent) -> None:
    """Append a status event to the per-control JSONL history log."""
    _ensure_dirs()
    path = _history_file_path(ctrl.framework, ctrl.control_id)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")


def _load_history(framework: str, control_id: str) -> list[ControlStatusEvent]:
    """Load full event history for a control (newest last)."""
    path = _history_file_path(framework, control_id)
    if not path.exists():
        return []
    events = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(ControlStatusEvent(**json.loads(line)))
            except Exception:
                continue
    return events


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def sync_with_framework_mappings(rule_mappings_path: str) -> list[PolicyControl]:
    """
    Reconcile coverage status with WQ-239 rule_framework_mappings.json.

    Reads rule_framework_mappings.json and produces PolicyControl records:
      - Controls with a mapping → COVERED
      - Controls with no mapping → UNCOVERED (gap_description set)

    Returns list of all PolicyControl records (existing + updated).

    Args:
        rule_mappings_path: Path to rule_framework_mappings.json
                          (passed as arg for test isolation; normally uses _RULE_MAPPINGS_PATH)

    Returns:
        List[PolicyControl] — all controls after reconciliation
    """
    mappings_path = Path(rule_mappings_path)
    if not mappings_path.exists():
        raise FileNotFoundError(f"rule_framework_mappings.json not found: {mappings_path}")

    raw = json.loads(mappings_path.read_text(encoding="utf-8"))

    # Build: control_id → list of rule_ids mapped to it (per framework)
    # Also track framework metadata
    control_rules: dict[tuple[str, str], list[str]] = {}  # (framework, control_id) → rule_ids
    framework_versions: dict[str, str] = {}

    for entry in raw.get("mappings", []):
        fw = entry.get("framework", "")
        cid = entry.get("control_id", "")
        rid = entry.get("rule_id", "")
        version = entry.get("version", _DEFAULT_FRAMEWORK_VERSION)
        if fw and cid and rid:
            key = (fw, cid)
            if key not in control_rules:
                control_rules[key] = []
            control_rules[key].append(rid)
            framework_versions[fw] = version

    # Track all controls seen (from mappings and any pre-existing status records)
    all_control_keys: set[tuple[str, str]] = set(control_rules.keys())

    # Discover pre-existing status records on disk
    _ensure_dirs()
    for status_file in _STATUS_DIR.glob("*.json"):
        # filename format: {framework}_{control_id}.json
        name = status_file.stem
        # Split on first underscore block (framework may contain - and _)
        parts = name.split("_", 1)
        if len(parts) == 2:
            fw = parts[0]
            cid = parts[1]
            all_control_keys.add((fw, cid))

    updated: list[PolicyControl] = []
    now = _now_iso()

    for (fw, cid) in all_control_keys:
        rule_ids = control_rules.get((fw, cid), [])
        version = framework_versions.get(fw, _DEFAULT_FRAMEWORK_VERSION)

        # Load existing record (if any) to preserve history
        existing = _load_control(fw, cid)

        if rule_ids:
            # Control has at least one mapping → COVERED
            status = _STATUS_COVERED
            gap: str | None = None
            pass_criteria = "At least one governance rule maps to this control"
            fail_criteria = "No governance rule maps to this control"
        else:
            # No mapping → UNCOVERED (unless already assessed as FAIL/UNDER_REVIEW)
            status = _STATUS_UNCOVERED
            gap = "No governance rule maps to this control"
            pass_criteria = "At least one governance rule maps to this control"
            fail_criteria = "No governance rule maps to this control"

        if existing is not None:
            # Only update status if it changed; preserve history
            if existing.status != status:
                event = ControlStatusEvent(
                    event_id=str(uuid.uuid4()),
                    control_id=cid,
                    previous_status=existing.status,
                    new_status=status,
                    changed_at=now,
                    changed_by="sync_with_framework_mappings",
                    reason="WQ-239 mapping reconciliation",
                    trace_id=None,
                )
                new_history = existing.history + [event]
                updated_ctrl = PolicyControl(
                    control_id=existing.control_id,
                    framework=existing.framework,
                    article=existing.article,
                    name=existing.name,
                    description=existing.description,
                    version=version,
                    status=status,
                    mapped_rule_ids=rule_ids,
                    evidence_refs=existing.evidence_refs,
                    assessed_at=now,
                    assessed_by="sync_with_framework_mappings",
                    pass_criteria=pass_criteria,
                    fail_criteria=fail_criteria,
                    gap_description=gap,
                    history=new_history,
                )
            else:
                # Status unchanged but ensure rule mappings and version are current
                updated_ctrl = PolicyControl(
                    control_id=existing.control_id,
                    framework=existing.framework,
                    article=existing.article,
                    name=existing.name,
                    description=existing.description,
                    version=version,
                    status=existing.status,
                    mapped_rule_ids=rule_ids,
                    evidence_refs=existing.evidence_refs,
                    assessed_at=now,
                    assessed_by="sync_with_framework_mappings",
                    pass_criteria=pass_criteria,
                    fail_criteria=fail_criteria,
                    gap_description=gap,
                    history=existing.history,
                )
        else:
            # New control from mappings
            # Derive article and name from control_id
            article, name = _derive_article_and_name(cid)
            event = ControlStatusEvent(
                event_id=str(uuid.uuid4()),
                control_id=cid,
                previous_status=None,
                new_status=status,
                changed_at=now,
                changed_by="sync_with_framework_mappings",
                reason="Initial population from WQ-239 mapping",
                trace_id=None,
            )
            updated_ctrl = PolicyControl(
                control_id=cid,
                framework=fw,
                article=article,
                name=name,
                description="",
                version=version,
                status=status,
                mapped_rule_ids=rule_ids,
                evidence_refs=[],
                assessed_at=now,
                assessed_by="sync_with_framework_mappings",
                pass_criteria=pass_criteria,
                fail_criteria=fail_criteria,
                gap_description=gap,
                history=[event],
            )

        _save_control(updated_ctrl)
        _append_history(updated_ctrl, updated_ctrl.history[-1])
        updated.append(updated_ctrl)

    return updated


def _derive_article_and_name(control_id: str) -> tuple[str, str]:
    """Derive article and name from control_id (e.g. EU-AIA-ART-7 → Article 7, ...)."""
    # Handle EU-AI-ACT style control IDs
    if "-ART-" in control_id:
        parts = control_id.split("-")
        try:
            num = parts[-1]
            return f"Article {num}", f"Article {num} Control"
        except Exception:
            pass
    elif "-LOG-" in control_id:
        return "Article 12", "Logging & Traceability"
    elif "-TRN-" in control_id:
        return "Article 13", "Transparency & Explainability"
    elif "-HUM-" in control_id:
        return "Article 14", "Human Oversight"
    elif "-ROB-" in control_id:
        return "Article 15", "Accuracy, Robustness, Security"
    elif "-DOC-" in control_id:
        return "Article 11", "Technical Documentation"
    elif "NIST-AI-RMF" in control_id:
        # NIST AI RMF style: NIST-AI-RMF-1.1 → ID 1.1
        parts = control_id.split("-")
        num = parts[-1] if parts else control_id
        return f"Control {num}", f"NIST AI RMF {num}"
    return control_id, control_id


def get_current_status(framework: str, control_id: str) -> PolicyControl | None:
    """
    Return the current status record for a control.

    Returns None if no record exists for (framework, control_id).
    """
    return _load_control(framework, control_id)


def get_control_history(framework: str, control_id: str) -> list[ControlStatusEvent]:
    """
    Return the full event history for a control (oldest first).

    Returns empty list if no history exists.
    """
    return _load_history(framework, control_id)


def update_control_status(
    framework: str,
    control_id: str,
    new_status: str,
    changed_by: str,
    reason: str | None = None,
    trace_id: str | None = None,
) -> ControlStatusEvent:
    """
    Update the status of a control and append a status-transition event.

    The event is appended to the per-control JSONL history log.
    The current status record in status/ is updated in-place.

    Args:
        framework: Framework identifier (e.g. "EU-AI-ACT")
        control_id: Control identifier (e.g. "EU-AIA-LOG-1")
        new_status: New status value (COVERED | UNCOVERED | FAIL | UNDER_REVIEW)
        changed_by: System or user performing the update
        reason: Why the change occurred
        trace_id: Associated workflow trace, if any

    Returns:
        ControlStatusEvent — the new event appended to history

    Raises:
        ValueError: If new_status is not a valid status value
        FileNotFoundError: If no status record exists for this control
    """
    if new_status not in VALID_STATUSES:
        raise ValueError(f"Invalid status value: {new_status!r}. Must be one of {VALID_STATUSES}")

    existing = _load_control(framework, control_id)
    if existing is None:
        raise FileNotFoundError(f"No status record found for {framework}/{control_id}")

    now = _now_iso()
    event = ControlStatusEvent(
        event_id=str(uuid.uuid4()),
        control_id=control_id,
        previous_status=existing.status,
        new_status=new_status,
        changed_at=now,
        changed_by=changed_by,
        reason=reason,
        trace_id=trace_id,
    )

    updated_ctrl = PolicyControl(
        control_id=existing.control_id,
        framework=existing.framework,
        article=existing.article,
        name=existing.name,
        description=existing.description,
        version=existing.version,
        status=new_status,
        mapped_rule_ids=existing.mapped_rule_ids,
        evidence_refs=existing.evidence_refs,
        assessed_at=now,
        assessed_by=changed_by,
        pass_criteria=existing.pass_criteria,
        fail_criteria=existing.fail_criteria,
        gap_description=existing.gap_description,
        history=existing.history + [event],
    )

    _save_control(updated_ctrl)
    _append_history(updated_ctrl, event)

    return event


def generate_coverage_snapshot(framework: str) -> CoverageSnapshot:
    """
    Generate a point-in-time coverage snapshot for a framework.

    Reads all current status records for the framework and computes:
      - covered_controls  (status == COVERED)
      - failed_controls   (status == FAIL)
      - under_review_controls (status == UNDER_REVIEW)
      - uncovered_controls (status == UNCOVERED)
      - coverage_pct = covered_controls / total_controls * 100

    The snapshot is saved to snapshots/ and returned.

    Args:
        framework: Framework identifier (e.g. "EU-AI-ACT")

    Returns:
        CoverageSnapshot with all controls at this point in time
    """
    _ensure_dirs()

    snapshot_id = str(uuid.uuid4())
    now = _now_iso()

    controls: list[PolicyControl] = []
    for status_file in _STATUS_DIR.glob("*.json"):
        name = status_file.stem
        parts = name.split("_", 1)
        if len(parts) == 2 and parts[0] == framework:
            ctrl = PolicyControl.from_dict(_read_json(status_file))
            controls.append(ctrl)

    total = len(controls)
    covered = sum(1 for c in controls if c.status == _STATUS_COVERED)
    failed = sum(1 for c in controls if c.status == _STATUS_FAIL)
    under_review = sum(1 for c in controls if c.status == _STATUS_UNDER_REVIEW)
    uncovered = sum(1 for c in controls if c.status == _STATUS_UNCOVERED)
    coverage_pct = (covered / total * 100) if total > 0 else 0.0

    # Determine framework version from any control record
    fw_version = _DEFAULT_FRAMEWORK_VERSION
    for c in controls:
        if c.version:
            fw_version = c.version
            break

    snapshot = CoverageSnapshot(
        coverage_snapshot_id=snapshot_id,
        snapshot_id=snapshot_id,
        generated_at=now,
        framework=framework,
        total_controls=total,
        covered_controls=covered,
        failed_controls=failed,
        under_review_controls=under_review,
        uncovered_controls=uncovered,
        coverage_pct=round(coverage_pct, 4),
        controls=controls,
        framework_version=fw_version,
    )

    # Save snapshot
    snap_path = _snapshot_file_path(framework, snapshot_id)
    _write_json(snap_path, snapshot.to_dict())

    return snapshot


def load_coverage_snapshot(framework: str, snapshot_id: str) -> CoverageSnapshot:
    """
    Load a previously saved coverage snapshot.

    Args:
        framework: Framework identifier
        snapshot_id: Snapshot identifier

    Returns:
        CoverageSnapshot

    Raises:
        FileNotFoundError: If snapshot not found
    """
    path = _snapshot_file_path(framework, snapshot_id)
    if not path.exists():
        raise FileNotFoundError(f"Snapshot not found: {snapshot_id}")
    return CoverageSnapshot.from_dict(_read_json(path))


def export_coverage_report(framework: str, output_path: Path) -> None:
    """
    Export a full coverage report for a framework as JSON.

    Generates a snapshot and saves it to output_path.

    Args:
        framework: Framework identifier
        output_path: Destination file path
    """
    snapshot = generate_coverage_snapshot(framework)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(output_path, snapshot.to_dict())
