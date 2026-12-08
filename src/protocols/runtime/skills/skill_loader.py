"""
InnerLight — Skill Loader

Parses and validates SKILL.md files against the context skill schema.
Returns structured SkillMetadata or raises SkillLoadError on invalid input.

Schema authority: context/schemas/skill_schema.md
Enforcement:      allowed-tools gating is NOT implemented here (WQ-042).

Public API:
    SkillMetadata                   — parsed skill declaration
    SkillLoadError                  — raised when a SKILL.md file is invalid
    load_skill(path) -> SkillMetadata  — parse and validate a SKILL.md file
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Sentinel for unrestricted tool access (allowed-tools field absent)
# ---------------------------------------------------------------------------

#: Returned as allowed_tools when the field is absent from SKILL.md.
#: Distinct from an empty list (which means no tools allowed).
UNRESTRICTED: frozenset[str] = frozenset()

_ABSENT = object()  # internal sentinel — field was not present in frontmatter


# ---------------------------------------------------------------------------
# Output type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SkillMetadata:
    """
    Parsed and validated SKILL.md declaration.

    Attributes:
        name:          Unique skill identifier (required).
        description:   Human-readable purpose statement (required).
        version:       Semver version string (default: "1.0.0" when absent).
        allowed_tools: Frozenset of permitted tool names, or UNRESTRICTED
                       sentinel (frozenset()) when the field was absent.
        tools_restricted: True when allowed-tools was explicitly declared
                          (including empty list). False when field was absent.
        source_path:   Absolute path to the parsed SKILL.md file.
    """

    name: str
    description: str
    version: str
    allowed_tools: frozenset[str]
    tools_restricted: bool
    source_path: str


# ---------------------------------------------------------------------------
# Error type
# ---------------------------------------------------------------------------


class SkillLoadError(ValueError):
    """
    Raised when a SKILL.md file cannot be loaded or fails validation.

    The message carries the specific validation failure and the path to the
    offending file.
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_FRONTMATTER_RE = re.compile(
    r"^---\s*\n(.*?)\n---\s*(?:\n|$)",
    re.DOTALL,
)


def _extract_frontmatter(content: str, path: str) -> dict[str, Any]:
    """
    Extract and parse the YAML frontmatter block from a SKILL.md file.

    Raises SkillLoadError if the block is absent or cannot be parsed.
    """
    match = _FRONTMATTER_RE.match(content)
    if not match:
        raise SkillLoadError(
            f"skill_schema_violation — missing or malformed frontmatter block "
            f"in '{path}'; file must begin with a '---' delimited YAML block"
        )

    raw_yaml = match.group(1)

    try:
        import yaml  # type: ignore[import]

        parsed = yaml.safe_load(raw_yaml)
    except Exception:
        # yaml not available or parse failure — fall back to minimal parser
        parsed = _minimal_yaml_parse(raw_yaml, path)

    if not isinstance(parsed, dict):
        raise SkillLoadError(
            f"skill_schema_violation — frontmatter did not parse to a mapping "
            f"in '{path}'"
        )

    return parsed


def _minimal_yaml_parse(raw: str, path: str) -> dict[str, Any]:
    """
    Minimal YAML parser for simple key: value and list frontmatter.

    Handles only the subset used by SKILL.md files:
    - scalar string values: key: value
    - inline quoted strings: key: "value"
    - block lists:
        key:
          - item1
          - item2

    Does not support nested mappings, anchors, or multi-line scalars.
    Used when the PyYAML library is unavailable.
    """
    result: dict[str, Any] = {}
    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        # Skip blank lines
        if not line.strip():
            i += 1
            continue
        # List item continuation from a previous key
        if line.startswith("  - "):
            i += 1
            continue
        # Key: value or Key: (list follows)
        if ":" in line and not line.startswith(" "):
            key, _, rest = line.partition(":")
            key = key.strip()
            rest = rest.strip().strip('"').strip("'")
            if rest:
                result[key] = rest
            else:
                # Collect list items on following indented lines
                items: list[str] = []
                j = i + 1
                while j < len(lines) and lines[j].startswith("  - "):
                    items.append(lines[j][4:].strip().strip('"').strip("'"))
                    j += 1
                result[key] = items if items else _ABSENT
                i = j
                continue
        i += 1
    return result


def _require_string(data: dict[str, Any], key: str, path: str) -> str:
    """
    Extract a required non-empty string field. Raises SkillLoadError if absent/empty.
    """
    value = data.get(key, _ABSENT)
    if value is _ABSENT or value is None:
        raise SkillLoadError(
            f"skill_schema_violation — required field '{key}' is absent " f"in '{path}'"
        )
    if not isinstance(value, str) or not value.strip():
        raise SkillLoadError(
            f"skill_schema_violation — required field '{key}' must be a "
            f"non-empty string in '{path}'; got: {value!r}"
        )
    return value.strip()


def _optional_string(data: dict[str, Any], key: str, default: str) -> str:
    """
    Extract an optional string field, returning default when absent.
    """
    value = data.get(key, _ABSENT)
    if value is _ABSENT or value is None:
        return default
    if not isinstance(value, str) or not value.strip():
        return default
    return value.strip()


def _parse_allowed_tools(
    data: dict[str, Any], path: str
) -> tuple[frozenset[str], bool]:
    """
    Parse the optional allowed-tools field.

    Returns:
        (UNRESTRICTED sentinel, False) when field is absent.
        (frozenset of tool names, True) when field is present and valid.

    Raises SkillLoadError when field is present but malformed.
    """
    raw = data.get("allowed-tools", _ABSENT)

    if raw is _ABSENT:
        return UNRESTRICTED, False

    if not isinstance(raw, list):
        raise SkillLoadError(
            f"skill_schema_violation — 'allowed-tools' must be a list "
            f"in '{path}'; got: {type(raw).__name__}"
        )

    tools: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise SkillLoadError(
                f"skill_schema_violation — each element of 'allowed-tools' "
                f"must be a non-empty string in '{path}'; got: {item!r}"
            )
        tools.append(item.strip())

    return frozenset(tools), True


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_skill(path: str | Path) -> SkillMetadata:
    """
    Parse and validate a SKILL.md file.

    Reads the file at `path`, extracts the YAML frontmatter block, validates
    all required fields, and returns a SkillMetadata instance.

    Args:
        path: Absolute or relative path to a SKILL.md file.

    Returns:
        SkillMetadata with all fields populated.

    Raises:
        SkillLoadError: If the file cannot be read, frontmatter is malformed,
                        or any validation rule from skill_schema.md is violated.
        FileNotFoundError: If the path does not exist (not wrapped — surfaces as-is).
    """
    resolved = Path(path).resolve()
    str_path = str(resolved)

    try:
        content = resolved.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise SkillLoadError(
            f"skill_load_error — could not read '{str_path}': {exc}"
        ) from exc

    data = _extract_frontmatter(content, str_path)

    name = _require_string(data, "name", str_path)
    description = _require_string(data, "description", str_path)
    version = _optional_string(data, "version", "1.0.0")
    allowed_tools, tools_restricted = _parse_allowed_tools(data, str_path)

    return SkillMetadata(
        name=name,
        description=description,
        version=version,
        allowed_tools=allowed_tools,
        tools_restricted=tools_restricted,
        source_path=str_path,
    )
