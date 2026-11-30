"""Validate YAML frontmatter in InnerLight lifecycle and AgencyOS agent definitions.

Reads all .md files under .claude/agents/innerlight_team/ and .claude/agents/agencyos/,
checking required fields per the WQ-UNI-3492 schema.

Exit codes: 0=all pass, 1=lifecycle violations, 2=AgencyOS violations, 3=mixed.
"""

import os
import sys
import glob

# PyYAML is in requirements.lock — if unavailable, import fails at load time.
import yaml


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

LIFECYCLE_DIR = os.path.join(PROJECT_ROOT, ".claude", "agents", "innerlight_team")
AGENCYOS_DIR = os.path.join(PROJECT_ROOT, ".claude", "agents", "agencyos")

LIFECYCLE_REQUIRED_FIELDS = [
    "mcp_servers",
    "required_skills",
    "disallowed_actions",
    "allowed_write_scopes",
]

AGENCYOS_LIFECYCLE_EXCLUSION = [
    "must not own lifecycle stages",
    "must not close tickets",
    "must not advance Supabase ticket stage",
    "must not override truth validation",
    "must not bypass QA",
]


def extract_frontmatter(path):
    """Extract and parse YAML frontmatter from a markdown file.

    Returns (frontmatter_dict, errors_list). errors_list is empty on success.
    """
    errors = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception as e:
        errors.append(f"cannot read file: {e}")
        return None, errors

    if not raw:
        errors.append("missing frontmatter delimiters")
        return None, errors

    # Normalize line endings
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")

    if not lines or lines[0].strip() != "---":
        errors.append("missing frontmatter delimiters")
        return None, errors

    # Find closing ---
    close_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            close_idx = i
            break

    if close_idx is None:
        errors.append("unclosed frontmatter block")
        return None, errors

    yaml_text = "\n".join(lines[1:close_idx])

    try:
        fm = yaml.safe_load(yaml_text)
    except yaml.YAMLError as e:
        errors.append(f"YAML parse error: {e}")
        return None, errors

    if fm is None:
        fm = {}
    if not isinstance(fm, dict):
        errors.append("YAML parse error: frontmatter is not a mapping")
        return None, errors

    return fm, errors


def get_role_name(fm, filepath):
    """Derive role_name from frontmatter 'name' field, falling back to filename stem."""
    if fm and fm.get("name"):
        return fm["name"]
    return os.path.splitext(os.path.basename(filepath))[0]


def check_list_field(fm, field_name, role_name, path):
    """Check that a field exists and is a list of strings. Returns list of error strings."""
    errors = []
    if field_name not in fm:
        errors.append(f"missing field: {field_name}")
        return errors
    val = fm[field_name]
    if not isinstance(val, list):
        errors.append(f"invalid field type: {field_name} is {type(val).__name__}, expected list")
        return errors
    for i, item in enumerate(val):
        if not isinstance(item, str):
            errors.append(f"invalid field type: {field_name}[{i}] is {type(item).__name__}, expected str")
    return errors


def validate_lifecycle(filepath):
    """Validate a single InnerLight lifecycle agent definition.

    Returns list of error lines (format: '<relative_path>:<role_name>: <error_type>: <detail>').
    """
    errors = []
    fm, extract_errors = extract_frontmatter(filepath)

    relpath = os.path.relpath(filepath, PROJECT_ROOT)
    role_name = get_role_name(fm, filepath) if fm else os.path.splitext(os.path.basename(filepath))[0]

    for err in extract_errors:
        errors.append(f"{relpath}:{role_name}: {err}")

    if extract_errors:
        return errors

    # Required fields presence + type
    for field in LIFECYCLE_REQUIRED_FIELDS:
        field_errors = check_list_field(fm, field, role_name, relpath)
        for fe in field_errors:
            errors.append(f"{relpath}:{role_name}: {fe}")

    # Specific value checks
    if "disallowed_actions" in fm and isinstance(fm["disallowed_actions"], list):
        da = fm["disallowed_actions"]
        filename = os.path.basename(filepath)

        if filename == "qa-tester.md":
            for required in ["Write", "Edit"]:
                if required not in da:
                    errors.append(
                        f"{relpath}:{role_name}: missing required value: "
                        f'"{required}" in disallowed_actions'
                    )

        if filename == "runtime-truth-keeper.md":
            for required in ["Write", "Edit"]:
                if required not in da:
                    errors.append(
                        f"{relpath}:{role_name}: missing required value: "
                        f'"{required}" in disallowed_actions'
                    )

        if filename == "product-steward.md":
            required = "update_ticket(status='closed')"
            if required not in da:
                errors.append(
                    f"{relpath}:{role_name}: missing required value: "
                    f'"{required}" in disallowed_actions'
                )

    return errors


def validate_agencyos(filepath):
    """Validate a single AgencyOS agent definition.

    Returns list of error lines (format: '<relative_path>:<role_name>: <error_type>: <detail>').
    """
    errors = []
    fm, extract_errors = extract_frontmatter(filepath)

    relpath = os.path.relpath(filepath, PROJECT_ROOT)
    role_name = get_role_name(fm, filepath) if fm else os.path.splitext(os.path.basename(filepath))[0]

    for err in extract_errors:
        errors.append(f"{relpath}:{role_name}: {err}")

    if extract_errors:
        return errors

    # disallowed_actions is required for AgencyOS
    if "disallowed_actions" not in fm:
        errors.append(f"{relpath}:{role_name}: missing field: disallowed_actions")
        return errors

    da = fm["disallowed_actions"]
    if not isinstance(da, list):
        errors.append(f"{relpath}:{role_name}: invalid field type: disallowed_actions is {type(da).__name__}, expected list")
        return errors

    # Check all 5 lifecycle-authority exclusion strings
    for exclusion in AGENCYOS_LIFECYCLE_EXCLUSION:
        if exclusion not in da:
            errors.append(
                f"{relpath}:{role_name}: missing required value: "
                f'"{exclusion}" in disallowed_actions'
            )

    return errors


def main():
    """Run frontmatter validation and exit with appropriate code."""
    all_errors = []
    lifecycle_has_errors = False
    agencyos_has_errors = False
    total_files = 0

    # --- Lifecycle validation ---
    lifecycle_glob = os.path.join(LIFECYCLE_DIR, "*.md")
    lifecycle_files = sorted(glob.glob(lifecycle_glob))

    for filepath in lifecycle_files:
        total_files += 1
        file_errors = validate_lifecycle(filepath)
        if file_errors:
            lifecycle_has_errors = True
            all_errors.extend(file_errors)

    # --- AgencyOS validation ---
    agencyos_glob = os.path.join(AGENCYOS_DIR, "*.md")
    agencyos_files = sorted(glob.glob(agencyos_glob))

    for filepath in agencyos_files:
        total_files += 1
        file_errors = validate_agencyos(filepath)
        if file_errors:
            agencyos_has_errors = True
            all_errors.extend(file_errors)

    # --- Report ---
    passed = total_files - len(set(e.split(":")[0] for e in all_errors))
    error_count = len(all_errors)

    for err in all_errors:
        print(err, file=sys.stderr)

    print(f"{passed}/{total_files} files passed, {error_count} error(s)")

    # Exit code
    if lifecycle_has_errors and agencyos_has_errors:
        sys.exit(3)
    elif lifecycle_has_errors:
        sys.exit(1)
    elif agencyos_has_errors:
        sys.exit(2)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
