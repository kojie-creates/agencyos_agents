# InnerLight — Skill Schema

Status: Canonical
Owner: InnerLight OS
Authority: This document defines the SKILL.md field contract. The skill loader
(`runtime/skills/skill_loader.py`) validates parsed content against this schema.

---

## Purpose

Defines the structure of SKILL.md files in InnerLight's skill layer.
A SKILL.md file declares a skill's identity, description, and optional tool
access restrictions. The skill loader parses and validates SKILL.md files at
load time; the dispatch layer (host_router.py) will use parsed metadata to
enforce per-skill constraints when wired (WQ-042).

---

## File Format

SKILL.md files use YAML frontmatter followed by optional Markdown content.
The frontmatter block is delimited by `---` lines at the top of the file.

```
---
name: skill-name
description: "Short description of the skill's purpose."
version: "1.0.0"
allowed-tools:
  - ToolNameA
  - ToolNameB
---

# Optional skill documentation follows here.
```

---

## Schema Definition

```yaml
skill:
  name: ""         # required — unique identifier, lowercase, hyphen-separated
  description: ""  # required — human-readable purpose statement (non-empty)
  version: ""      # optional — semver string (default: "1.0.0" if absent)
  allowed-tools: []  # optional — list of permitted tool names (default: unrestricted)
```

---

## Field Authority

### `name` (required)
- Must be present and non-empty.
- Lowercase, hyphen-separated identifier (e.g., `memory-filter`, `skill-gate`).
- Uniqueness is enforced by the registry; duplicate names are a loader error.
- Must not contain slashes or spaces.

### `description` (required)
- Must be present and non-empty.
- Human-readable statement of what the skill does.
- Not a docstring — written for operators and maintainers.

### `version` (optional)
- Semver string (e.g., `"1.0.0"`, `"2.1.0"`).
- Default: `"1.0.0"` when absent.
- Used for audit and change tracking.

### `allowed-tools` (optional)
- List of tool name strings the skill is permitted to invoke.
- **Default: absent means unrestricted** — the skill may use any available tool.
- When present: a non-empty list of exact tool name strings.
- Enforcement of this field is implemented in WQ-042. In WQ-052 (this ticket),
  the field is parsed and stored only — no enforcement logic is present.
- An empty list (`allowed-tools: []`) means NO tools are allowed. This is a
  valid declaration; it is distinct from absent (unrestricted).

---

## Validation Rules

The skill loader must reject a SKILL.md file if:

1. The frontmatter block is absent or malformed (cannot be parsed as YAML).
2. `name` is absent or empty.
3. `description` is absent or empty.
4. `allowed-tools` is present but not a list.
5. Any element of `allowed-tools` is not a non-empty string.

The skill loader must accept a SKILL.md file if:

1. Frontmatter is valid YAML.
2. `name` is a non-empty string.
3. `description` is a non-empty string.
4. `version` is absent (use default) or a non-empty string.
5. `allowed-tools` is absent (unrestricted default) or a list of non-empty strings.

---

## Placement

SKILL.md files live inside their skill directory. The loader is called with
the path to the SKILL.md file and returns a `SkillMetadata` object. Skill
directories are located by the caller; the loader does not scan.

```
runtime/skills/<skill-name>/SKILL.md   ← SKILL.md lives here
runtime/skills/skill_loader.py          ← loader parses + validates
```

---

## Constraints

- Do not add behavioral logic to SKILL.md files — they are declarations only.
- Do not store runtime state in SKILL.md fields.
- Do not extend this schema without an explicit governance decision.
- `allowed-tools` enforcement is intentionally absent until WQ-042.
