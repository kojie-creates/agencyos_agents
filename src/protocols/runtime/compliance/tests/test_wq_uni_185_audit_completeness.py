"""
WQ-UNI-185 — Audit Completeness CI Gate Tests

Three checks:
1. Registry Completeness Scan — every marked surface has registry entry
2. Emission Path Verification — every registered surface has append_event() path
3. Unmarked Surface Detection — no writer-like classes without markers

Failure modes:
- AUDIT_REGISTRY_INCOMPLETE — marked surface lacks registry entry
- AUDIT_EMISSION_PATH_MISSING — registered surface lacks emission
- UNMARKED_WRITER_DETECTED — writer-like class without marker

Authority: context/governance/audit_completeness_invariant.md
"""

import ast
import re
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.audit_surface_registry import (
    MUST_LOG_SURFACES,
    MustLogSurface,
    get_active_surfaces,
    is_registered,
)
from src.protocols.runtime.compliance.audit_markers import discover_marked_surfaces


# ---------------------------------------------------------------------------
# Check 1: Registry Completeness Scan
# ---------------------------------------------------------------------------

def test_all_marked_surfaces_are_registered():
    """
    Check 1: Every surface marked with @must_emit or AuditedWriter
    must have a corresponding entry in MUST_LOG_SURFACES.

    Failure: AUDIT_REGISTRY_INCOMPLETE
    """
    # Scan the full runtime directory for marked surfaces
    runtime_root = Path(__file__).parent.parent.parent  # runtime/
    marked = discover_marked_surfaces(runtime_root)
    registered = {s.surface_id for s in MUST_LOG_SURFACES}

    unregistered = marked - registered

    assert not unregistered, (
        f"AUDIT_REGISTRY_INCOMPLETE: "
        f"Marked surfaces without registry entries: {unregistered}"
    )


def test_registry_entries_have_valid_event_types():
    """
    Verify all registry entries reference valid EventType enum values or N/A for exempt.

    Failure: INVALID_EVENT_TYPE
    """
    # Import EventType to validate against
    from src.protocols.runtime.state.immutable_event_log import EventType

    valid_types = {e.value for e in EventType}
    # Allow N/A for exempt surfaces
    valid_types.add("N/A")

    invalid = []
    for surface in MUST_LOG_SURFACES:
        if surface.required_event_type not in valid_types:
            invalid.append(
                f"{surface.surface_id}: {surface.required_event_type}"
            )

    assert not invalid, (
        f"INVALID_EVENT_TYPE: "
        f"Registry entries with invalid event_type: {invalid}"
    )


# ---------------------------------------------------------------------------
# Check 2: Emission Path Verification
# ---------------------------------------------------------------------------

def test_all_active_surfaces_have_emission_path():
    """
    Check 2: Every active registered surface must have a working
    emission path (method exists and contains append_event() call).

    Failure: AUDIT_EMISSION_PATH_MISSING
    """
    # Root is runtime/compliance/ since that's where our writers live
    runtime_root = Path(__file__).parent.parent.parent  # runtime/

    for surface in get_active_surfaces():
        # Parse emission_contract to get class and method
        # Format: "ClassName.method_name"
        contract_parts = surface.emission_contract.split(".")
        if len(contract_parts) != 2:
            assert False, (
                f"AUDIT_EMISSION_PATH_MISSING: "
                f"Invalid emission_contract format for {surface.surface_id}: "
                f"{surface.emission_contract}"
            )

        class_name = contract_parts[0]
        method_name = contract_parts[1]

        # The surface_id format is "<directory>_<module>.ClassName" or "<module>.ClassName"
        # For modules in subdirectories, we use dir_module.ClassName format
        # e.g., "attribution_writer.AttributionWriter" -> attribution/writer.py
        surface_parts = surface.surface_id.split(".")
        if len(surface_parts) >= 2:
            module_id = surface_parts[0]
            actual_class_name = ".".join(surface_parts[1:])
        else:
            module_id = surface_parts[0]
            actual_class_name = class_name

        # Map surface_id prefix to directory/module
        # The discover function uses module filename (e.g., "writer.AttributionWriter" for attribution/writer.py)
        # We need to search all known directories for the module
        # Note: Some directories have the same module name (e.g., attribution/writer.py, boundary/writer.py)
        # so we need to find the file that contains the expected class
        module_locations = [
            ("compliance", module_id),
            ("compliance/invariant", module_id),
            ("compliance/invariant/writers", module_id),
            ("determinism", module_id),
            ("sod", module_id),
            ("attribution", module_id),
            ("boundary", module_id),
            ("incident", module_id),
            ("state", module_id),
            ("governance", module_id),
        ]

        # For 3-part surface_ids (e.g. supply_chain.engine.ClassName),
        # also search subdirectory paths: compliance/<part0>/<part1>.py
        if len(surface_parts) >= 3:
            subdir = surface_parts[0]
            submodule = surface_parts[1]
            actual_class_name = surface_parts[2]
            for top_dir in ("compliance", "governance"):
                subdir_locations = [(f"{top_dir}/{subdir}", submodule)]
                module_locations = subdir_locations + module_locations

        module_path = None
        for location, module_name in module_locations:
            candidate = runtime_root / location / f"{module_name}.py"
            if candidate.exists():
                # Verify this file contains the expected class
                try:
                    source = candidate.read_text(encoding="utf-8")
                    tree = ast.parse(source)
                    for node in ast.walk(tree):
                        if isinstance(node, ast.ClassDef) and node.name == actual_class_name:
                            module_path = candidate
                            break
                    if module_path is not None:
                        break
                except (SyntaxError, UnicodeDecodeError):
                    continue

        if module_path is None:
            assert False, (
                f"AUDIT_EMISSION_PATH_MISSING: "
                f"Cannot find module for {surface.surface_id} "
                f"(looked for {module_id}.py containing {actual_class_name})"
            )

        # Parse and verify method exists with append_event call
        source = module_path.read_text(encoding="utf-8")
        tree = ast.parse(source)

        method_found = False
        has_append_event = False

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == actual_class_name:
                # Look for the method in this class
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name == method_name:
                        method_found = True
                        # Check for append_event call in method body
                        # Writers using AuditedWriter base class call self._emit() which internally calls append_event
                        # Writers not using base class call self._log.append_event() or self._event_log.append_event() directly
                        # IncidentLogWriter uses append_trace_events()
                        for child in ast.walk(item):
                            if isinstance(child, ast.Call) and \
                               isinstance(child.func, ast.Attribute):
                                attr_name = child.func.attr
                                if attr_name == "append_event":
                                    has_append_event = True
                                    break
                                if attr_name in ("_emit", "_emit_posture_event",
                                                 "_emit_chain_event", "_emit_incident_event",
                                                 "_emit_catalog_event", "_emit_register_event"):
                                    # Internal emit helpers that wrap the audit emission path
                                    has_append_event = True
                                    break
                                # Supply-chain emitters accumulate events via
                                # self._audit_events.append(event) before delivery
                                if attr_name == "append" and isinstance(
                                    child.func, ast.Attribute
                                ) and isinstance(child.func.value, ast.Attribute) and \
                                        child.func.value.attr == "_audit_events":
                                    has_append_event = True
                                    break
                                if attr_name == "append_trace_events":
                                    # IncidentLogWriter uses append_trace_events
                                    has_append_event = True
                                    break
                        break

        assert method_found, (
            f"AUDIT_EMISSION_PATH_MISSING: "
            f"Method {method_name} not found in class {actual_class_name} "
            f"({module_path})"
        )
        assert has_append_event, (
            f"AUDIT_EMISSION_PATH_MISSING: "
            f"Method {method_name} in {actual_class_name} "
            f"does not call append_event() or _emit()"
        )


# ---------------------------------------------------------------------------
# Check 3: Unmarked Surface Detection
# ---------------------------------------------------------------------------

WRITER_PATTERNS = [
    r".*Writer$",      # Ends with Writer
    r".*Emitter$",     # Ends with Emitter
    r".*LogWriter$",   # Ends with LogWriter
    r".*EventWriter$", # Ends with EventWriter
]

# Abstract base classes that should not be flagged as unmarked writers
ABSTRACT_BASE_CLASSES = {
    "AuditedWriter",  # Base class for audit markers
}


def test_no_unmarked_writers_exist():
    """
    Check 3: No writer-like classes exist without markers.

    Scans for classes matching WRITER_PATTERNS and verifies
    they have @must_emit, extend AuditedWriter, or are exempt.

    Failure: UNMARKED_WRITER_DETECTED
    """
    runtime_root = Path(__file__).parent.parent.parent  # runtime/
    unmarked = []

    for py_file in runtime_root.rglob("*.py"):
        if "test_" in py_file.name or py_file.name.startswith("_"):
            continue

        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source)

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    class_name = node.name

                    # Skip abstract base classes
                    if class_name in ABSTRACT_BASE_CLASSES:
                        continue

                    # Check if matches writer pattern
                    is_writer = any(
                        re.match(pattern, class_name)
                        for pattern in WRITER_PATTERNS
                    )

                    if not is_writer:
                        continue

                    # Check for markers
                    has_decorator = False
                    has_base_class = False
                    is_exempt = False

                    # Check for @must_emit on methods
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef):
                            for dec in item.decorator_list:
                                if isinstance(dec, ast.Call) and \
                                   isinstance(dec.func, ast.Name) and \
                                   dec.func.id == "must_emit":
                                    has_decorator = True

                    # Check for AuditedWriter base class
                    for base in node.bases:
                        if isinstance(base, ast.Name) and \
                           base.id == "AuditedWriter":
                            has_base_class = True

                    # Check for exemption in registry
                    # A surface is exempt from the unmarked-writer check when:
                    # (a) it has status="exempt" in the registry, OR
                    # (b) it is registered as an active surface (registry_entry IS the marker)
                    module = py_file.stem
                    surface_id = f"{module}.{class_name}"
                    if is_registered(surface_id):
                        is_exempt = True

                    if not (has_decorator or has_base_class or is_exempt):
                        unmarked.append(f"{py_file}:{class_name}")

        except (SyntaxError, UnicodeDecodeError):
            continue

    assert not unmarked, (
        f"UNMARKED_WRITER_DETECTED: "
        f"Writer-like classes without markers: {unmarked}"
    )


# ---------------------------------------------------------------------------
# Exemption Validation
# ---------------------------------------------------------------------------

def test_all_exemptions_have_justification():
    """
    Verify all exempt surfaces have recorded justification.

    Failure: INVALID_EXEMPTION
    """
    missing = []
    for surface in MUST_LOG_SURFACES:
        if surface.status == "exempt" and not surface.exemption_justification:
            missing.append(surface.surface_id)

    assert not missing, (
        f"INVALID_EXEMPTION: "
        f"Exempt surfaces without justification: {missing}"
    )


# ---------------------------------------------------------------------------
# Coverage Report
# ---------------------------------------------------------------------------

def test_coverage_report(capsys):
    """
    Generate coverage report for Truth Keeper review.

    This test prints the coverage report. Truth Keeper must
    review and confirm all known writers are registered.
    """
    registered = {s.surface_id for s in get_active_surfaces()}
    discovered = discover_marked_surfaces()
    exempt = {s.surface_id for s in MUST_LOG_SURFACES if s.status == "exempt"}

    print("\n" + "=" * 50)
    print("Audit Completeness Coverage Report")
    print("=" * 50)
    print("Generated: 2026-04-15")
    print()
    print(f"Registered Active Surfaces: {len(registered)}")
    for sid in sorted(registered):
        print(f"  - {sid}")
    print()
    print(f"Marked Surfaces (code): {len(discovered)}")
    for sid in sorted(discovered):
        print(f"  - {sid}")
    print()
    print(f"Exempt Surfaces: {len(exempt)}")
    for sid in sorted(exempt):
        print(f"  - {sid}")
    print()

    missing = registered - discovered
    unregistered = discovered - registered

    print(f"Missing (registered but not marked): {len(missing)}")
    for sid in sorted(missing):
        print(f"  - {sid}")
    print()

    print(f"Unregistered (marked but not registered): {len(unregistered)}")
    for sid in sorted(unregistered):
        print(f"  - {sid}")
    print()

    overall = "PASS" if not missing and not unregistered else "FAIL"
    print(f"OVERALL: {overall}")
    print("=" * 50)

    assert True  # Report generated; assertions in other tests enforce pass/fail
