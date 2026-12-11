"""Tests for runtime/discovery/scanners/sbom.py (WQ-UNI-3211)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from src.protocols.runtime.discovery.scanners.sbom import (
    SbomObservation,
    SbomScanner,
    _iter_manifests,
    _parse_cargo_toml,
    _parse_go_mod,
    _parse_package_json,
    _parse_package_lock,
    _parse_pipfile_lock,
    _parse_pnpm_lock,
    _parse_pyproject,
    _parse_requirements,
    _parse_yarn_lock,
    _select_parser,
)

FIXTURES = Path(__file__).parent / "fixtures" / "sbom"


def test_select_parser_named():
    assert _select_parser("requirements.txt") is _parse_requirements
    assert _select_parser("package.json") is _parse_package_json
    assert _select_parser("Pipfile.lock") is _parse_pipfile_lock
    assert _select_parser("pyproject.toml") is _parse_pyproject
    assert _select_parser("package-lock.json") is _parse_package_lock
    assert _select_parser("yarn.lock") is _parse_yarn_lock
    assert _select_parser("pnpm-lock.yaml") is _parse_pnpm_lock
    assert _select_parser("go.mod") is _parse_go_mod
    assert _select_parser("Cargo.toml") is _parse_cargo_toml


def test_select_parser_requirements_variants():
    assert _select_parser("requirements-dev.txt") is _parse_requirements
    assert _select_parser("requirements.lock") is _parse_requirements
    assert _select_parser("requirements-prod.lock") is _parse_requirements


def test_select_parser_unknown():
    assert _select_parser("README.md") is None


def test_parse_requirements_basic():
    text = (FIXTURES / "python" / "requirements.txt").read_text()
    deps = _parse_requirements(text)
    names = [d[1] for d in deps]
    assert "anthropic" in names
    assert "openai" in names
    assert "langchain_core" in names


def test_parse_requirements_skips_comments_and_flags():
    deps = _parse_requirements("# header\n-r other.txt\n--index-url x\nrequests==2\n")
    assert deps == [("python", "requests", "2")]


def test_parse_pipfile_lock():
    text = (FIXTURES / "python" / "Pipfile.lock").read_text()
    deps = _parse_pipfile_lock(text)
    names = [d[1] for d in deps]
    assert "anthropic" in names
    assert "transformers" in names
    assert "mistralai" in names
    # version stripped of "=="
    anth = next(d for d in deps if d[1] == "anthropic")
    assert anth[2] == "0.25.0"


def test_parse_pipfile_lock_handles_string_meta():
    deps = _parse_pipfile_lock('{"default":{"foo":"bar"},"develop":{}}')
    assert deps == [("python", "foo", None)]


def test_parse_pyproject_pep621_and_poetry():
    text = (FIXTURES / "python" / "pyproject.toml").read_text()
    deps = _parse_pyproject(text)
    names = [d[1] for d in deps]
    assert "anthropic" in names
    assert "openai" in names
    assert "cohere" in names
    # python skipped
    assert "python" not in names


def test_parse_pyproject_dict_dependency_spec():
    text = """
[tool.poetry.dependencies]
foo = {version = "^1.0", optional = true}
bar = {markers = "x"}
"""
    deps = _parse_pyproject(text)
    foo = next(d for d in deps if d[1] == "foo")
    assert foo[2] == "^1.0"
    bar = next(d for d in deps if d[1] == "bar")
    assert bar[2] is None


def test_parse_package_json():
    text = (FIXTURES / "js" / "package.json").read_text()
    deps = _parse_package_json(text)
    names = [d[1] for d in deps]
    assert "@anthropic-ai/sdk" in names
    assert "openai" in names
    assert "@langchain/core" in names


def test_parse_package_lock():
    text = (FIXTURES / "js" / "package-lock.json").read_text()
    deps = _parse_package_lock(text)
    names = [d[1] for d in deps]
    assert "@anthropic-ai/sdk" in names
    assert "openai" in names


def test_parse_yarn_lock():
    text = (FIXTURES / "js" / "yarn.lock").read_text()
    deps = _parse_yarn_lock(text)
    names = [d[1] for d in deps]
    assert "@anthropic-ai/sdk" in names
    assert "openai" in names
    assert "react" in names


def test_parse_requirements_skips_unmatched_regex():
    # A line that survives the comment/flag filters but doesn't match the
    # name-version regex (starts with a non-name character).
    deps = _parse_requirements("===garbage===\nfoo==1\n")
    assert deps == [("python", "foo", "1")]


def test_parse_yarn_lock_skips_unmatched_spec():
    # Header line with a quoted spec lacking the @-version marker
    deps = _parse_yarn_lock('"weird-no-at-sign":\n  version "1.0"\n')
    assert deps == []


def test_parse_yarn_lock_dedupes():
    deps = _parse_yarn_lock('"foo@^1, foo@^2":\n  version "1.0"\n')
    assert deps == [("javascript", "foo", None)]


def test_parse_pnpm_lock():
    text = (FIXTURES / "js" / "pnpm-lock.yaml").read_text()
    deps = _parse_pnpm_lock(text)
    names = [d[1] for d in deps]
    assert "@anthropic-ai/sdk" in names
    assert "openai" in names


def test_parse_pnpm_lock_no_packages_section():
    deps = _parse_pnpm_lock("lockfileVersion: '6.0'\n")
    assert deps == []


def test_parse_pnpm_lock_breaks_on_top_level():
    text = "packages:\n  /foo@1.0:\n    res: x\nsettings:\n  /not_a_pkg@x:\n"
    deps = _parse_pnpm_lock(text)
    names = [d[1] for d in deps]
    assert "foo" in names
    # top-level "settings:" terminates packages block
    assert "not_a_pkg" not in names


def test_parse_pnpm_lock_skips_no_at():
    deps = _parse_pnpm_lock("packages:\n  /no_at_sign:\n    res: x\n")
    assert deps == []


def test_parse_go_mod_block():
    text = (FIXTURES / "go" / "go.mod").read_text()
    deps = _parse_go_mod(text)
    names = [d[1] for d in deps]
    assert "github.com/openai/openai-go" in names
    assert "github.com/anthropic/anthropic-sdk-go" in names


def test_parse_go_mod_block_skips_comments():
    text = "require (\n\t// comment\n\tfoo v1.0.0\n)\n"
    deps = _parse_go_mod(text)
    assert deps == [("go", "foo", "v1.0.0")]


def test_parse_cargo_toml():
    text = (FIXTURES / "rust" / "Cargo.toml").read_text()
    deps = _parse_cargo_toml(text)
    names = [d[1] for d in deps]
    assert "anthropic" in names
    assert "openai" in names
    assert "tokio" in names
    tokio = next(d for d in deps if d[1] == "tokio")
    assert tokio[2] == "1.0"


def test_iter_manifests_skips_directory_with_manifest_name(tmp_path):
    # Defensive: a *directory* literally named "package.json" must not
    # be parsed as a file by the walker.
    weird = tmp_path / "package.json"
    weird.mkdir()
    found = list(_iter_manifests(tmp_path))
    assert found == []


def test_iter_manifests_skips_node_modules(tmp_path):
    (tmp_path / "package.json").write_text('{"dependencies":{}}')
    sub = tmp_path / "node_modules" / "x"
    sub.mkdir(parents=True)
    (sub / "package.json").write_text('{"dependencies":{}}')
    venv = tmp_path / ".venv" / "lib"
    venv.mkdir(parents=True)
    (venv / "requirements.txt").write_text("anthropic==1\n")
    found = list(_iter_manifests(tmp_path))
    rels = [str(p.relative_to(tmp_path)).replace("\\", "/") for p in found]
    assert rels == ["package.json"]


def test_sbom_scanner_emits_for_python_fixture():
    scanner = SbomScanner(FIXTURES / "python")
    results = scanner.scan(environment_id="env-1")
    matched = {a.metadata["matched_signature"] for a in results}
    assert "anthropic" in matched
    assert "openai" in matched
    # langchain alias hit through requirements.txt
    assert "langchain" in matched
    # transformers hit via Pipfile.lock
    assert "transformers" in matched
    for agent in results:
        assert agent.source_provider == "sbom"
        assert agent.metadata["host_id"].startswith("sbom:")
        obs = agent.metadata["observation"]
        assert obs["matched_signature"] == agent.metadata["matched_signature"]


def test_sbom_scanner_drops_non_llm_silently():
    scanner = SbomScanner(FIXTURES / "python")
    results = scanner.scan(environment_id="env-1")
    matched = {a.metadata["matched_signature"] for a in results}
    # requests/flask/pytest/serde all dropped
    assert "requests" not in matched
    assert "flask" not in matched


def test_sbom_scanner_provider_name():
    assert SbomScanner(FIXTURES).provider_name == "sbom"


def test_sbom_scanner_skips_malformed_manifest(tmp_path):
    (tmp_path / "package.json").write_text("{not json")
    (tmp_path / "requirements.txt").write_text("anthropic==1\n")
    results = SbomScanner(tmp_path).scan(environment_id="x")
    matched = [a.metadata["matched_signature"] for a in results]
    assert matched == ["anthropic"]


def test_sbom_scanner_handles_manifest_outside_scope(tmp_path, monkeypatch):
    """relative_to() ValueError fallback: manifest path not under scope root.

    Forces the ValueError branch by monkeypatching _iter_manifests to yield
    a manifest located outside the scope root. The scanner must fall back
    to manifest.name rather than crashing.
    """
    scope = tmp_path / "scope"
    scope.mkdir()
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    manifest = outside / "requirements.txt"
    manifest.write_text("anthropic==1\n")

    from src.protocols.runtime.discovery.scanners import sbom as sbom_mod

    monkeypatch.setattr(sbom_mod, "_iter_manifests", lambda _scope: [manifest])

    results = SbomScanner(scope).scan(environment_id="env-x")
    assert len(results) == 1
    assert results[0].metadata["observation"]["manifest_path"] == "requirements.txt"


def test_sbom_observation_to_dict():
    obs = SbomObservation(
        host_id="sbom:abc",
        manifest_path="requirements.txt",
        ecosystem="python",
        package_name="anthropic",
        declared_version="0.1",
        matched_signature="anthropic",
        first_seen="2026-05-08T00:00:00+00:00",
    )
    d = obs.to_dict()
    assert d["host_id"] == "sbom:abc"
    assert d["matched_signature"] == "anthropic"
