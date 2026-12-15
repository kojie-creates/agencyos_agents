"""Unit tests for tools/validate/validate_agent_frontmatter.py.

Uses temporary directories with synthetic fixture files -- does not depend
on the actual agent files being modified.
"""

import os
import sys
import tempfile

import pytest

SRC_DIR = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, SRC_DIR)

import tools.validate.validate_agent_frontmatter as v  # noqa: E402


def _write_file(dirpath, filename, content):
    path = os.path.join(dirpath, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def _make_lifecycle_file(dirpath, name, with_disallowed=None):
    """Create a valid lifecycle agent file with all 4 fields."""
    da = with_disallowed if with_disallowed is not None else "[]"
    content = f"""---
name: {name}
archetype: Test
description: Test role.
tools: Read, Grep
mcp_servers: []
required_skills: []
disallowed_actions: {da}
allowed_write_scopes: []
---
# {name}
"""
    return _write_file(dirpath, f"{name}.md", content)


def _make_agencyos_file(dirpath, name):
    """Create a valid AgencyOS file with all 5 exclusions."""
    content = f"""---
name: agencyos-{name}
archetype: Test
description: Test role.
tools: Read, Grep
disallowed_actions:
  - "must not own lifecycle stages"
  - "must not close tickets"
  - "must not advance Supabase ticket stage"
  - "must not override truth validation"
  - "must not bypass QA"
---
# {name}
"""
    return _write_file(dirpath, f"{name}.md", content)


class TestLifecycleValidation:
    def setup_method(self):
        self.tmp = tempfile.mkdtemp()
        self.il_dir = os.path.join(self.tmp, "innerlight_team")
        self.ao_dir = os.path.join(self.tmp, "agencyos")
        os.makedirs(self.il_dir)
        os.makedirs(self.ao_dir)
        v.LIFECYCLE_DIR = self.il_dir
        v.AGENCYOS_DIR = self.ao_dir

    def test_valid_lifecycle_file_passes(self):
        _make_lifecycle_file(self.il_dir, "test-role")
        _make_agencyos_file(self.ao_dir, "test-ao")
        errors = v.validate_lifecycle(os.path.join(self.il_dir, "test-role.md"))
        assert errors == []

    def test_missing_required_field_reports(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\n---\n")
        errors = v.validate_lifecycle(path)
        assert len(errors) == 4  # all 4 required fields missing
        assert any("mcp_servers" in e for e in errors)
        assert any("required_skills" in e for e in errors)
        assert any("disallowed_actions" in e for e in errors)
        assert any("allowed_write_scopes" in e for e in errors)

    def test_field_wrong_type(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\nmcp_servers: not-a-list\nrequired_skills: []\ndisallowed_actions: []\nallowed_write_scopes: []\n---\n")
        errors = v.validate_lifecycle(path)
        assert any("invalid field type" in e and "mcp_servers" in e for e in errors)

    def test_missing_frontmatter_delimiters(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("# No frontmatter\n")
        errors = v.validate_lifecycle(path)
        assert any("missing frontmatter delimiters" in e for e in errors)

    def test_unclosed_frontmatter_block(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\n")
        errors = v.validate_lifecycle(path)
        assert any("unclosed frontmatter block" in e for e in errors)

    def test_malformed_yaml(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\n[\n---\n")
        errors = v.validate_lifecycle(path)
        assert any("YAML parse error" in e for e in errors)

    def test_empty_file(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("")
        errors = v.validate_lifecycle(path)
        assert any("missing frontmatter delimiters" in e for e in errors)

    def test_qa_tester_must_have_write_and_edit(self):
        _make_lifecycle_file(self.il_dir, "qa-tester", "[]")
        errors = v.validate_lifecycle(os.path.join(self.il_dir, "qa-tester.md"))
        assert any("Write" in e for e in errors)
        assert any("Edit" in e for e in errors)

    def test_rtk_must_have_write_and_edit(self):
        _make_lifecycle_file(self.il_dir, "runtime-truth-keeper", "[]")
        errors = v.validate_lifecycle(os.path.join(self.il_dir, "runtime-truth-keeper.md"))
        assert any("Write" in e for e in errors)
        assert any("Edit" in e for e in errors)

    def test_product_steward_must_have_closure_restriction(self):
        _make_lifecycle_file(self.il_dir, "product-steward", "[]")
        errors = v.validate_lifecycle(os.path.join(self.il_dir, "product-steward.md"))
        assert any("update_ticket(status='closed')" in e for e in errors)


class TestAgencyOSValidation:
    def setup_method(self):
        self.tmp = tempfile.mkdtemp()
        self.il_dir = os.path.join(self.tmp, "innerlight_team")
        self.ao_dir = os.path.join(self.tmp, "agencyos")
        os.makedirs(self.il_dir)
        os.makedirs(self.ao_dir)
        v.LIFECYCLE_DIR = self.il_dir
        v.AGENCYOS_DIR = self.ao_dir

    def test_valid_agencyos_file_passes(self):
        _make_agencyos_file(self.ao_dir, "security")
        errors = v.validate_agencyos(os.path.join(self.ao_dir, "security.md"))
        assert errors == []

    def test_missing_disallowed_actions(self):
        path = os.path.join(self.ao_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\n---\n")
        errors = v.validate_agencyos(path)
        assert any("missing field: disallowed_actions" in e for e in errors)

    def test_missing_exclusion_strings(self):
        path = os.path.join(self.ao_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\ndisallowed_actions: []\n---\n")
        errors = v.validate_agencyos(path)
        assert len(errors) == 5  # all 5 exclusions missing
        for exclusion in v.AGENCYOS_LIFECYCLE_EXCLUSION:
            assert any(exclusion in e for e in errors)

    def test_partial_exclusions_reported(self):
        path = os.path.join(self.ao_dir, "bad.md")
        with open(path, "w") as f:
            f.write('---\nname: bad\ndisallowed_actions:\n  - "must not close tickets"\n  - "must not bypass QA"\n---\n')
        errors = v.validate_agencyos(path)
        assert len(errors) == 3  # 3 missing
        assert any("must not own lifecycle stages" in e for e in errors)
        assert any("must not advance Supabase ticket stage" in e for e in errors)
        assert any("must not override truth validation" in e for e in errors)

    def test_disallowed_actions_wrong_type(self):
        path = os.path.join(self.ao_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\ndisallowed_actions: not-a-list\n---\n")
        errors = v.validate_agencyos(path)
        assert any("invalid field type" in e for e in errors)


class TestExitCodes:
    def setup_method(self):
        self.tmp = tempfile.mkdtemp()
        self.il_dir = os.path.join(self.tmp, "innerlight_team")
        self.ao_dir = os.path.join(self.tmp, "agencyos")
        os.makedirs(self.il_dir)
        os.makedirs(self.ao_dir)
        v.LIFECYCLE_DIR = self.il_dir
        v.AGENCYOS_DIR = self.ao_dir

    def test_all_valid_exits_zero(self):
        _make_lifecycle_file(self.il_dir, "team-lead")
        _make_agencyos_file(self.ao_dir, "security")
        with pytest.raises(SystemExit) as exc:
            v.main()
        assert exc.value.code == 0

    def test_lifecycle_violation_exits_one(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\n---\n")
        _make_agencyos_file(self.ao_dir, "security")
        with pytest.raises(SystemExit) as exc:
            v.main()
        assert exc.value.code == 1

    def test_agencyos_violation_exits_two(self):
        _make_lifecycle_file(self.il_dir, "team-lead")
        path = os.path.join(self.ao_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\nname: bad\n---\n")
        with pytest.raises(SystemExit) as exc:
            v.main()
        assert exc.value.code == 2

    def test_mixed_violations_exit_three(self):
        path_il = os.path.join(self.il_dir, "bad.md")
        path_ao = os.path.join(self.ao_dir, "bad.md")
        with open(path_il, "w") as f:
            f.write("---\nname: bad\n---\n")
        with open(path_ao, "w") as f:
            f.write("---\nname: bad\n---\n")
        with pytest.raises(SystemExit) as exc:
            v.main()
        assert exc.value.code == 3


class TestEdgeCases:
    def setup_method(self):
        self.tmp = tempfile.mkdtemp()
        self.il_dir = os.path.join(self.tmp, "innerlight_team")
        self.ao_dir = os.path.join(self.tmp, "agencyos")
        os.makedirs(self.il_dir)
        os.makedirs(self.ao_dir)
        v.LIFECYCLE_DIR = self.il_dir
        v.AGENCYOS_DIR = self.ao_dir

    def test_windows_line_endings_handled(self):
        _make_lifecycle_file(self.il_dir, "test-role")
        path = os.path.join(self.il_dir, "test-role.md")
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(content.replace("\n", "\r\n"))
        errors = v.validate_lifecycle(path)
        assert errors == []

    def test_only_dash_dash_dash(self):
        path = os.path.join(self.il_dir, "bad.md")
        with open(path, "w") as f:
            f.write("---\n")
        errors = v.validate_lifecycle(path)
        assert any("unclosed frontmatter block" in e for e in errors)

    def test_body_contains_dashes_not_confused(self):
        path = os.path.join(self.il_dir, "test-role.md")
        content = """---
name: test-role
archetype: Test
description: Test.
tools: Read
mcp_servers: []
required_skills: []
disallowed_actions: []
allowed_write_scopes: []
---
# Role

---
## Section
Body content with --- separators.
"""
        with open(path, "w") as f:
            f.write(content)
        errors = v.validate_lifecycle(path)
        assert errors == []

    def test_non_md_file_skipped_silently(self):
        _make_lifecycle_file(self.il_dir, "test-role")
        path = os.path.join(self.il_dir, "notes.txt")
        with open(path, "w") as f:
            f.write("not an md file")
        # Should not produce errors since glob *.md won't match it
        with pytest.raises(SystemExit) as exc:
            v.main()
        assert exc.value.code == 0
