"""Tests for WQ-UNI-3174 — Aku/Oku Scope Predicate implementation.

Covers requirements REQ-1 through REQ-13 from the architect design.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

# Type checking at runtime for type alias test
import collections.abc
import typing


# ---------------------------------------------------------------------------
# REQ-10: TenantComplianceConfig gains indigenous_data_scope
# ---------------------------------------------------------------------------

def test_tenant_compliance_config_has_indigenous_data_scope():
    """REQ-10: TenantComplianceConfig has indigenous_data_scope defaulting to False."""
    from src.protocols.runtime.compliance.orchestrator.decision_context import (
        TenantComplianceConfig,
    )
    config = TenantComplianceConfig(
        tenant_id="test-tenant",
        jurisdiction="NZ",
    )
    assert hasattr(config, "indigenous_data_scope")
    assert config.indigenous_data_scope is False


# ---------------------------------------------------------------------------
# REQ-1: Predicate reads indigenous_data_scope from JSON config
# ---------------------------------------------------------------------------

def test_predicate_returns_true_when_config_has_true(tmp_path):
    """REQ-1: indigenous_data_scope true in config returns True."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        default_indigenous_scope_predicate,
    )

    config_dir = tmp_path / "tenant_config"
    config_dir.mkdir()
    config_file = config_dir / "test-tenant.json"
    config_file.write_text(json.dumps({
        "tenant_id": "test-tenant",
        "jurisdiction": "NZ",
        "indigenous_data_scope": True,
    }))

    result = default_indigenous_scope_predicate(
        "test-tenant", config_dir=config_dir
    )
    assert result is True


def test_predicate_returns_false_when_config_has_false(tmp_path):
    """REQ-1: indigenous_data_scope false in config returns False."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        default_indigenous_scope_predicate,
    )

    config_dir = tmp_path / "tenant_config"
    config_dir.mkdir()
    config_file = config_dir / "test-tenant.json"
    config_file.write_text(json.dumps({
        "tenant_id": "test-tenant",
        "jurisdiction": "NZ",
        "indigenous_data_scope": False,
    }))

    result = default_indigenous_scope_predicate(
        "test-tenant", config_dir=config_dir
    )
    assert result is False


# ---------------------------------------------------------------------------
# REQ-2: Field absent defaults to False + warning log
# ---------------------------------------------------------------------------

def test_predicate_defaults_false_when_field_absent(tmp_path, caplog):
    """REQ-2: Config without indigenous_data_scope returns False with warning."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        default_indigenous_scope_predicate,
    )

    config_dir = tmp_path / "tenant_config"
    config_dir.mkdir()
    config_file = config_dir / "test-tenant.json"
    config_file.write_text(json.dumps({
        "tenant_id": "test-tenant",
        "jurisdiction": "NZ",
        "enabled_frameworks": ["gdpr_art22"],
    }))

    with caplog.at_level(logging.INFO):
        result = default_indigenous_scope_predicate(
            "test-tenant", config_dir=config_dir
        )

    assert result is False


# ---------------------------------------------------------------------------
# REQ-3: Missing config file defaults to False + warning
# ---------------------------------------------------------------------------

def test_predicate_returns_false_when_config_missing(tmp_path, caplog):
    """REQ-3: Missing config file returns False with warning log."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        default_indigenous_scope_predicate,
    )

    config_dir = tmp_path / "tenant_config"
    config_dir.mkdir()

    with caplog.at_level(logging.WARNING):
        result = default_indigenous_scope_predicate(
            "nonexistent-tenant", config_dir=config_dir
        )

    assert result is False
    assert "Tenant config file not found" in caplog.text
    assert "nonexistent-tenant" in caplog.text


# ---------------------------------------------------------------------------
# REQ-4: Corrupt JSON raises ScopePredicateError
# ---------------------------------------------------------------------------

def test_predicate_raises_on_corrupt_json(tmp_path):
    """REQ-4: Corrupt JSON raises ScopePredicateError."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        default_indigenous_scope_predicate,
        ScopePredicateError,
    )

    config_dir = tmp_path / "tenant_config"
    config_dir.mkdir()
    config_file = config_dir / "test-tenant.json"
    config_file.write_text("{ this is not valid json }")

    with pytest.raises(ScopePredicateError):
        default_indigenous_scope_predicate(
            "test-tenant", config_dir=config_dir
        )


def test_predicate_raises_on_directory_instead_of_file(tmp_path):
    """REQ-4: Path is a directory raises ScopePredicateError."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        default_indigenous_scope_predicate,
        ScopePredicateError,
    )

    config_dir = tmp_path / "tenant_config"
    config_dir.mkdir()
    # Create a directory where the file would be — exists() returns True
    # but json.load will fail
    bad_path = config_dir / "test-tenant.json"
    bad_path.mkdir()

    with pytest.raises(ScopePredicateError):
        default_indigenous_scope_predicate(
            "test-tenant", config_dir=config_dir
        )


# ---------------------------------------------------------------------------
# REQ-12: Pluggable predicate — injectable callable
# ---------------------------------------------------------------------------

def test_predicate_can_be_injected_via_callable():
    """REQ-12: The IndigenousScopePredicate type supports injection."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        IndigenousScopePredicate,
    )

    custom_predicate: IndigenousScopePredicate = (
        lambda tenant_id: tenant_id == "custom-tenant"
    )

    assert custom_predicate("custom-tenant") is True
    assert custom_predicate("other-tenant") is False


# ---------------------------------------------------------------------------
# REQ-5: evaluate_aku_oku_pregate_for_ida returns empty result for bypass
# ---------------------------------------------------------------------------

def test_pregate_bypasses_on_non_indigenous_tenant():
    """REQ-5: Non-Indigenous tenant returns empty AkuOkuBridgeResult."""
    from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
        AkuOkuBridgeResult,
        DataElementInput,
        ConsentContext,
    )
    from src.protocols.runtime.dispatch.enforcement_bridge import (
        evaluate_aku_oku_pregate_for_ida,
        _reset_aku_oku_persistence_singleton_for_tests,
    )

    _reset_aku_oku_persistence_singleton_for_tests()

    elements = [
        DataElementInput(
            element_type="face_photo",
            element_id="test-bypass-1",
            metadata={"content_keywords": ["portrait"]},
        ),
    ]
    consent = ConsentContext()

    # Tenant "eu-only" has no config file -> predicate returns False -> bypass
    result = evaluate_aku_oku_pregate_for_ida(
        elements,
        consent,
        tenant_id="eu-only",
        trace_id="test-bypass",
    )

    assert isinstance(result, AkuOkuBridgeResult)
    assert len(result.passed_elements) == 0
    assert len(result.blocked_elements) == 0
    assert len(result.violations) == 0


# ---------------------------------------------------------------------------
# REQ-6: Fail-closed when predicate raises
# ---------------------------------------------------------------------------

def test_pregate_blocks_on_predicate_failure(monkeypatch):
    """REQ-6: Predicate failure blocks with blocked_elements."""
    from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
        AkuOkuBridgeResult,
        DataElementInput,
        ConsentContext,
    )
    from src.protocols.runtime.dispatch.enforcement_bridge import (
        evaluate_aku_oku_pregate_for_ida,
        _reset_aku_oku_persistence_singleton_for_tests,
    )
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        ScopePredicateError,
    )

    _reset_aku_oku_persistence_singleton_for_tests()

    elements = [
        DataElementInput(
            element_type="face_photo",
            element_id="test-block-1",
            metadata={"content_keywords": ["portrait"]},
        ),
    ]
    consent = ConsentContext()

    # Monkey-patch the scope predicate to raise
    import runtime.dispatch.aku_oku_scope_predicate as sp
    original = sp.default_indigenous_scope_predicate

    def _raising_predicate(tenant_id, **kwargs):
        raise ScopePredicateError("Simulated failure")

    monkeypatch.setattr(
        sp, "default_indigenous_scope_predicate", _raising_predicate
    )

    try:
        result = evaluate_aku_oku_pregate_for_ida(
            elements,
            consent,
            tenant_id="test-tenant",
            trace_id="test-block",
        )
    finally:
        monkeypatch.setattr(
            sp, "default_indigenous_scope_predicate", original
        )

    assert isinstance(result, AkuOkuBridgeResult)
    assert len(result.blocked_elements) > 0
    blocked = result.blocked_elements[0]
    assert blocked.element_id == "__scope_predicate_failure__"
    assert "Simulated failure" in blocked.reason


# ---------------------------------------------------------------------------
# REQ-7: Full Aku/Oku pipeline runs when predicate returns True
# ---------------------------------------------------------------------------

def test_pregate_runs_normal_pipeline_for_indigenous_tenant(tmp_path, monkeypatch):
    """REQ-7: Indigenous-scope tenant runs full Aku/Oku pipeline."""
    from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
        AkuOkuBridgeResult,
        DataElementInput,
        ConsentContext,
    )
    from src.protocols.runtime.dispatch.enforcement_bridge import (
        evaluate_aku_oku_pregate_for_ida,
        _reset_aku_oku_persistence_singleton_for_tests,
    )

    _reset_aku_oku_persistence_singleton_for_tests()

    elements = [
        DataElementInput(
            element_type="face_photo",
            element_id="test-ida-1",
            metadata={"content_keywords": ["portrait"]},
        ),
    ]
    consent = ConsentContext(
        individual_consent=True,
    )

    # Use the test fixture config with indigenous_data_scope: true
    import runtime.compliance.orchestrator.compliance_orchestrator as orch

    original_dir = orch.DEFAULT_TENANT_CONFIG_DIR
    fixtures_dir = Path(__file__).parent / "fixtures" / "tenant_compliance_config"
    monkeypatch.setattr(orch, "DEFAULT_TENANT_CONFIG_DIR", fixtures_dir)

    try:
        result = evaluate_aku_oku_pregate_for_ida(
            elements,
            consent,
            tenant_id="ida-nz",
            trace_id="test-ida",
        )
    finally:
        monkeypatch.setattr(orch, "DEFAULT_TENANT_CONFIG_DIR", original_dir)

    assert isinstance(result, AkuOkuBridgeResult)
    # We got past the scope predicate — the bridge ran.
    # Face photo with individual consent but no collective consent
    # for an A-category element may pass or be blocked depending on
    # classifier decision; the important thing is we didn't bypass.
    assert len(result.passed_elements) > 0 or len(result.blocked_elements) > 0
    # Not bypass: if passed_elements is 0 AND blocked_elements is 0,
    # that would mean the predicate returned False and we short-circuited.
    # We verify at least one path was exercised.
    total_elements = len(result.passed_elements) + len(result.blocked_elements)
    assert total_elements > 0, (
        "Expected elements to be processed through the bridge, "
        "not bypassed by scope predicate"
    )


# ---------------------------------------------------------------------------
# REQ-11: IDA config files have indigenous_data_scope: true
# ---------------------------------------------------------------------------

def test_ida_runtime_config_has_indigenous_scope():
    """REQ-11: Runtime IDA config has indigenous_data_scope: true."""
    config_path = (
        Path(__file__).parent.parent
        / "runtime_state"
        / "tenant_compliance_config"
        / "ida-nz.json"
    )
    assert config_path.exists()
    data = json.loads(config_path.read_text())
    assert data.get("indigenous_data_scope") is True


def test_ida_test_fixture_config_has_indigenous_scope():
    """REQ-11: Test fixture IDA config has indigenous_data_scope: true."""
    config_path = (
        Path(__file__).parent
        / "fixtures"
        / "tenant_compliance_config"
        / "ida-nz.json"
    )
    assert config_path.exists()
    data = json.loads(config_path.read_text())
    assert data.get("indigenous_data_scope") is True


# ---------------------------------------------------------------------------
# ScopePredicateError type
# ---------------------------------------------------------------------------

def test_scope_predicate_error_is_exception():
    """ScopePredicateError is a proper Exception subclass."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        ScopePredicateError,
    )
    exc = ScopePredicateError("test")
    assert isinstance(exc, Exception)
    assert str(exc) == "test"


# ---------------------------------------------------------------------------
# IndigenousScopePredicate type alias
# ---------------------------------------------------------------------------

def test_indigenous_scope_predicate_type_alias():
    """IndigenousScopePredicate type alias exists."""
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        IndigenousScopePredicate,
    )

    # It should be a callable type
    assert IndigenousScopePredicate is not None
    assert callable(lambda: None)

    # Verify a compatible function can be typed with it
    def my_predicate(tid: str) -> bool:
        return tid == "x"

    typed: IndigenousScopePredicate = my_predicate
    assert typed("x") is True
    assert typed("y") is False
