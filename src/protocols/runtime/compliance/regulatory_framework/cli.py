# WQ-UNI-3545
"""
MVP CLI for manual framework ingestion.

Usage:
    python -m runtime.compliance.regulatory_framework.cli ingest <json_file>
    python -m runtime.compliance.regulatory_framework.cli map <json_file>
    python -m runtime.compliance.regulatory_framework.cli staleness
    python -m runtime.compliance.regulatory_framework.cli list
    python -m runtime.compliance.regulatory_framework.cli list-versions <framework_id>
    python -m runtime.compliance.regulatory_framework.cli diff <v1> <v2>
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from src.protocols.runtime.compliance.regulatory_framework.ingestion import (
    IngestionEngine,
    _mk_ts,
)
from src.protocols.runtime.compliance.regulatory_framework.mapping import MappingEngine
from src.protocols.runtime.compliance.regulatory_framework.schema import (
    Control,
    ControlCategory,
    ControlMapping,
    FrameworkDefinition,
    FrameworkVersion,
    MappingType,
    StalenessStatus,
)
from src.protocols.runtime.compliance.regulatory_framework.staleness import StalenessDetector

# Module-level engine instances (in-memory, lifetime = process)
_ingestion = IngestionEngine()
_mapping = MappingEngine()
_detector = StalenessDetector(_ingestion, _mapping)


def _parse_control(data: dict) -> Control:
    return Control(
        control_id=data["control_id"],
        framework_id=data["framework_id"],
        version_id=data["version_id"],
        control_ref=data["control_ref"],
        title=data["title"],
        description=data["description"],
        category=ControlCategory(data["category"]),
    )


def _parse_controls(controls_data: list[dict]) -> tuple[Control, ...]:
    return tuple(_parse_control(c) for c in controls_data)


def _cmd_ingest(filepath: str) -> None:
    """Ingest a framework version from a JSON file."""
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        print(f"ERROR: File not found: {filepath}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON: {e}")
        sys.exit(1)

    fw_data = data.get("framework")
    ver_data = data.get("version")

    if not fw_data or not ver_data:
        print(
            "ERROR: JSON must contain 'framework' and 'version' top-level keys."
        )
        sys.exit(1)

    # Register framework if not already registered
    framework_id = fw_data["framework_id"]
    try:
        _ingestion.get_framework(framework_id)
    except KeyError:
        framework = FrameworkDefinition(
            framework_id=fw_data["framework_id"],
            name=fw_data["name"],
            jurisdiction=fw_data["jurisdiction"],
            authority=fw_data["authority"],
            description=fw_data.get("description", ""),
            created_at=_mk_ts(),
            updated_at=_mk_ts(),
        )
        _ingestion.register_framework(framework)
        print(f"Registered framework: {framework_id}")

    # Build version
    controls = _parse_controls(
        ver_data.pop("controls", [])
    )
    version = FrameworkVersion(
        version_id=ver_data["version_id"],
        framework_id=framework_id,
        version_label=ver_data.get("version_label", ""),
        published_date=ver_data.get("published_date", _mk_ts()),
        effective_date=ver_data.get("effective_date", _mk_ts()),
        controls=controls,
        change_summary=ver_data.get("change_summary", ""),
        source_ref=ver_data.get("source_ref", ""),
        is_latest=True,
        ingested_at=_mk_ts(),
    )

    report = _ingestion.ingest_version(version)
    print(f"Ingested version: {report.version_id}")
    print(f"  Controls: {report.controls_ingested}")
    print(f"  New framework: {report.is_new_framework}")
    print(f"  Prior version: {report.prior_version_id or 'none'}")
    if report.diff_from_prior:
        print(f"  Diff: {report.diff_from_prior.summary}")


def _cmd_map(filepath: str) -> None:
    """Create mappings from a JSON file."""
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        print(f"ERROR: File not found: {filepath}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON: {e}")
        sys.exit(1)

    mappings_data = data.get("mappings", [])
    if not isinstance(mappings_data, list):
        print("ERROR: JSON must contain a 'mappings' array.")
        sys.exit(1)

    created = 0
    for md in mappings_data:
        mapping = ControlMapping(
            mapping_id=md["mapping_id"],
            framework_id=md["framework_id"],
            version_id=md["version_id"],
            control_id=md["control_id"],
            internal_rule_id=md["internal_rule_id"],
            mapping_type=MappingType(md["mapping_type"]),
            rationale=md.get("rationale", ""),
            mapped_by=md.get("mapped_by", "cli"),
            staleness=StalenessStatus(md.get("staleness", "current")),
            created_at=_mk_ts(),
            updated_at=_mk_ts(),
        )
        try:
            _mapping.create_mapping(mapping)
            created += 1
            print(f"Created mapping: {mapping.mapping_id}")
        except ValueError as e:
            print(f"ERROR: {e}")
            sys.exit(1)

    print(f"Total mappings created: {created}")


def _cmd_list() -> None:
    """List all registered frameworks."""
    frameworks = _ingestion.list_frameworks()
    if not frameworks:
        print("No frameworks registered.")
        return
    for fw in frameworks:
        try:
            latest = _ingestion.get_latest_version(fw.framework_id)
            ver_info = latest.version_id
        except KeyError:
            ver_info = "no versions"
        print(f"  {fw.framework_id} — {fw.name} ({fw.jurisdiction}) [{ver_info}]")


def _cmd_list_versions(framework_id: str) -> None:
    """List all versions for a framework."""
    versions = _ingestion.list_versions(framework_id)  # pragma: no cover — list_versions uses .get() never raises KeyError

    if not versions:
        print(f"No versions for framework '{framework_id}'.")
        return
    for v in versions:
        marker = " [LATEST]" if v.is_latest else ""
        print(f"  {v.version_id} — {v.version_label}{marker}")
        print(f"    Controls: {len(v.controls)} | "
              f"Published: {v.published_date} | "
              f"Ingested: {v.ingested_at}")


def _cmd_diff(version_id_a: str, version_id_b: str) -> None:
    """Diff two framework versions."""
    try:
        diff = _ingestion.get_diff(version_id_a, version_id_b)
    except (KeyError, ValueError) as e:
        print(f"ERROR: {e}")
        sys.exit(1)

    print(f"Diff: {diff.version_id_a} → {diff.version_id_b}")
    print(f"  Summary: {diff.summary}")
    if diff.controls_added:
        print(f"  Added ({len(diff.controls_added)}):")
        for c in diff.controls_added:
            print(f"    + {c.control_id} ({c.control_ref}): {c.title}")
    if diff.controls_removed:
        print(f"  Removed ({len(diff.controls_removed)}):")
        for c in diff.controls_removed:
            print(f"    - {c.control_id} ({c.control_ref}): {c.title}")
    if diff.controls_modified:
        print(f"  Modified ({len(diff.controls_modified)}):")
        for c in diff.controls_modified:
            print(f"    ~ {c.control_id} ({c.control_ref}): {c.title}")


def _cmd_staleness() -> None:
    """Run staleness check and print report."""
    report = _detector.check_staleness()
    print(f"Staleness Report: {report.report_id}")
    print(f"  Generated: {report.generated_at}")
    print(f"  Framework: {report.framework_id or 'all'}")
    print(f"  Total mappings: {report.total_mappings}")
    print(f"  Stale: {report.stale_count}")
    print(f"  Under review: {report.under_review_count}")
    print(f"  Superseded: {report.superseded_count}")
    if report.stale_mappings:
        print(f"  Stale mappings:")
        for m in report.stale_mappings:
            print(
                f"    {m.mapping_id} — version {m.version_id} "
                f"→ status: {m.staleness.value}"
            )
    else:
        print("  No stale mappings detected.")


def main() -> None:
    """Entry point for python -m runtime.compliance.regulatory_framework.cli"""
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    command = sys.argv[1]

    if command == "ingest":
        if len(sys.argv) < 3:
            print("ERROR: ingest requires a JSON file path.", file=sys.stderr)
            print("Usage: python -m runtime.compliance.regulatory_framework.cli ingest <json_file>")
            sys.exit(1)
        _cmd_ingest(sys.argv[2])

    elif command == "map":
        if len(sys.argv) < 3:
            print("ERROR: map requires a JSON file path.", file=sys.stderr)
            print("Usage: python -m runtime.compliance.regulatory_framework.cli map <json_file>")
            sys.exit(1)
        _cmd_map(sys.argv[2])

    elif command == "list":
        _cmd_list()

    elif command == "list-versions":
        if len(sys.argv) < 3:
            print("ERROR: list-versions requires a framework_id.", file=sys.stderr)
            print("Usage: python -m runtime.compliance.regulatory_framework.cli list-versions <framework_id>")
            sys.exit(1)
        _cmd_list_versions(sys.argv[2])

    elif command == "diff":
        if len(sys.argv) < 4:
            print("ERROR: diff requires two version IDs.", file=sys.stderr)
            print("Usage: python -m runtime.compliance.regulatory_framework.cli diff <v1> <v2>")
            sys.exit(1)
        _cmd_diff(sys.argv[2], sys.argv[3])

    elif command == "staleness":
        _cmd_staleness()

    elif command in ("--help", "-h", "help"):
        print(__doc__)

    else:
        print(f"ERROR: Unknown command '{command}'.", file=sys.stderr)
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":  # pragma: no cover
    main()
