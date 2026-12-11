"""
Tests for WQ-305: Infrastructure-Agnostic Deployment & Isolation Guarantees.

Coverage:
1. DeploymentMode enum values
2. DeploymentContract.is_valid_for_mode() single_org valid
3. DeploymentContract.is_valid_for_mode() multi_org valid when fields correct
4. DeploymentContract.is_valid_for_mode() multi_org invalid when org_isolation=False
5. DeploymentContract.is_valid_for_mode() always False when cross_org_access_allowed=True
6. DeploymentContract.to_dict() round-trip
7. collect_environment_metadata() defaults when env vars absent
8. collect_environment_metadata() reads INNERLIGHT_ENV_ID / MODE / ORG_ID
9. collect_environment_metadata() unrecognised mode defaults to single_org
10. validate_deployment() single_org passes all checks
11. validate_deployment() multi_org with full config passes
12. validate_deployment() multi_org missing org_id fails check 3
13. validate_deployment() multi_org with env_id=default fails check 4
14. validate_deployment() cross_org_access_allowed=True always fails
15. DeploymentValidationResult.to_dict() shape
16. EnvironmentMetadata.to_dict() fields usable as snapshot extra_metadata
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.deployment.contract import DeploymentContract, DeploymentMode
from src.protocols.runtime.deployment.metadata import EnvironmentMetadata, collect_environment_metadata
from src.protocols.runtime.deployment.validator import validate_deployment


# Helpers

def _single_org_contract(**overrides) -> DeploymentContract:
    defaults = dict(
        deployment_mode=DeploymentMode.single_org,
        org_isolation=False,
        data_separation=False,
        environment_scoped=True,
        cross_org_access_allowed=False,
    )
    defaults.update(overrides)
    return DeploymentContract(**defaults)


def _multi_org_contract(**overrides) -> DeploymentContract:
    defaults = dict(
        deployment_mode=DeploymentMode.multi_org,
        org_isolation=True,
        data_separation=True,
        environment_scoped=True,
        cross_org_access_allowed=False,
    )
    defaults.update(overrides)
    return DeploymentContract(**defaults)

def _meta(mode=DeploymentMode.single_org, env_id="default", org_id=None) -> EnvironmentMetadata:
    return EnvironmentMetadata(environment_id=env_id, deployment_mode=mode, org_id=org_id)


# Tests

def test_deployment_mode_values():
    assert DeploymentMode.single_org.value == "single-org"
    assert DeploymentMode.multi_org.value == "multi-org"


def test_single_org_contract_valid():
    assert _single_org_contract().is_valid_for_mode() is True


def test_multi_org_contract_valid():
    assert _multi_org_contract().is_valid_for_mode() is True


def test_multi_org_contract_invalid_missing_org_isolation():
    assert _multi_org_contract(org_isolation=False).is_valid_for_mode() is False


def test_cross_org_access_always_fails():
    for mode in (DeploymentMode.single_org, DeploymentMode.multi_org):
        contract = DeploymentContract(
            deployment_mode=mode,
            org_isolation=True,
            data_separation=True,
            environment_scoped=True,
            cross_org_access_allowed=True,
        )
        assert contract.is_valid_for_mode() is False


def test_contract_to_dict():
    d = _multi_org_contract().to_dict()
    assert d["deployment_mode"] == "multi-org"
    assert d["org_isolation"] is True
    assert d["cross_org_access_allowed"] is False


def test_collect_defaults(monkeypatch):
    monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)
    monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
    monkeypatch.delenv("INNERLIGHT_ORG_ID", raising=False)
    meta = collect_environment_metadata()
    assert meta.environment_id == "default"
    assert meta.deployment_mode == DeploymentMode.single_org
    assert meta.org_id is None


def test_collect_reads_env_vars(monkeypatch):
    monkeypatch.setenv("INNERLIGHT_ENV_ID", "prod-us-1")
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", "multi-org")
    monkeypatch.setenv("INNERLIGHT_ORG_ID", "acme-corp")
    meta = collect_environment_metadata()
    assert meta.environment_id == "prod-us-1"
    assert meta.deployment_mode == DeploymentMode.multi_org
    assert meta.org_id == "acme-corp"


def test_collect_unknown_mode_defaults(monkeypatch):
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", "unknown-mode")
    meta = collect_environment_metadata()
    assert meta.deployment_mode == DeploymentMode.single_org


def test_validate_single_org_passes():
    result = validate_deployment(_single_org_contract(), _meta())
    assert result.passed is True
    assert all(c.passed for c in result.checks)


def test_validate_multi_org_full_config_passes():
    result = validate_deployment(
        _multi_org_contract(),
        _meta(mode=DeploymentMode.multi_org, env_id="prod-eu-1", org_id="tenant-x"),
    )
    assert result.passed is True


def test_validate_multi_org_missing_org_id_fails():
    result = validate_deployment(
        _multi_org_contract(),
        _meta(mode=DeploymentMode.multi_org, env_id="prod-eu-1", org_id=None),
    )
    assert result.passed is False
    assert "org_id_present_if_multi_org" in {c.name for c in result.checks if not c.passed}


def test_validate_multi_org_default_env_id_fails():
    result = validate_deployment(
        _multi_org_contract(),
        _meta(mode=DeploymentMode.multi_org, env_id="default", org_id="tenant-x"),
    )
    assert result.passed is False
    assert "environment_id_not_default_in_multi_org" in {c.name for c in result.checks if not c.passed}


def test_validate_cross_org_allowed_fails():
    contract = DeploymentContract(
        deployment_mode=DeploymentMode.single_org,
        org_isolation=False,
        data_separation=False,
        environment_scoped=True,
        cross_org_access_allowed=True,
    )
    result = validate_deployment(contract, _meta())
    assert result.passed is False
    assert "cross_org_access_forbidden" in {c.name for c in result.checks if not c.passed}


def test_validation_result_to_dict():
    result = validate_deployment(_single_org_contract(), _meta())
    d = result.to_dict()
    assert "passed" in d and "checks" in d and "summary" in d
    for check in d["checks"]:
        assert "name" in check and "passed" in check and "detail" in check


def test_env_metadata_to_dict_usable_as_snapshot_extra_metadata():
    meta = EnvironmentMetadata(
        environment_id="staging-us-2",
        deployment_mode=DeploymentMode.multi_org,
        org_id="tenant-y",
    )
    serialised = json.dumps(meta.to_dict())
    assert "staging-us-2" in serialised
    assert "multi-org" in serialised
    assert "tenant-y" in serialised
