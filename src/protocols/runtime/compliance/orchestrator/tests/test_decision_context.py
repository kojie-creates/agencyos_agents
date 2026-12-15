"""WQ-UNI-3110 — decision_context unit tests (100% coverage target)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.orchestrator.decision_context import (
    AggregatedComplianceResult,
    ComplianceDecisionContext,
    FrameworkDecision,
    FrameworkVerdict,
    PRECEDENCE_RANK,
    TenantComplianceConfig,
    _coerce_frozenset,
    load_tenant_config,
    precedence_key,
)


def test_framework_verdict_enum_values():
    assert FrameworkVerdict.PASS.value == "pass"
    assert FrameworkVerdict.BLOCK.value == "block"
    assert FrameworkVerdict.ADVISORY.value == "advisory"
    assert FrameworkVerdict.ERROR.value == "error"


def test_compliance_decision_context_defaults():
    ctx = ComplianceDecisionContext(
        trace_id="t", turn_number=1, sequence=2,
        tenant_id="x", system_id="s", provider_name="p",
        region="EU", jurisdiction="EU",
    )
    assert ctx.domain_tags == ()
    assert ctx.decision_payload == {}
    assert ctx.ucl_control_id == ""


def test_tenant_config_defaults():
    cfg = TenantComplianceConfig(tenant_id="t", jurisdiction="EU")
    assert cfg.enabled_frameworks == frozenset()
    assert cfg.block_on_engine_error is True
    assert cfg.per_engine_timeout_ms == 200


def test_framework_decision_to_dict():
    fd = FrameworkDecision(
        framework_id="gdpr_art22",
        engine_class="Art22Engine",
        verdict=FrameworkVerdict.BLOCK,
        cvr_emitted=True,
        details={"reason": "automated"},
    )
    out = fd.to_dict()
    assert out == {
        "framework_id": "gdpr_art22",
        "engine_class": "Art22Engine",
        "verdict": "block",
        "cvr_emitted": True,
        "details": {"reason": "automated"},
    }


def test_aggregated_result_to_dict():
    fd = FrameworkDecision(
        framework_id="x", engine_class="X", verdict=FrameworkVerdict.PASS,
    )
    agg = AggregatedComplianceResult(
        overall_state="allowed",
        contributing_decisions=(fd,),
        blocked_by=(),
        quarantined=(),
        evaluated_at="2026-04-30T00:00:00+00:00",
        latency_ms_per_engine={"x": 1},
    )
    d = agg.to_dict()
    assert d["overall_state"] == "allowed"
    assert d["contributing_decisions"][0]["framework_id"] == "x"
    assert d["latency_ms_per_engine"] == {"x": 1}


def test_precedence_rank_known_frameworks():
    # art4 added as rank 1 pushed art5 to rank 2
    assert precedence_key("eu_ai_act_art5") == (2, "eu_ai_act_art5")
    assert precedence_key("gdpr_art22") == (12, "gdpr_art22")
    assert precedence_key("ftc_section5") == (18, "ftc_section5")


def test_precedence_rank_unknown_framework_alphabetical():
    a = precedence_key("aaa_other")
    b = precedence_key("bbb_other")
    assert a == (1000, "aaa_other")
    assert b == (1000, "bbb_other")
    assert a < b


def test_precedence_static_dict_unchanged():
    # Lock the rank table so QA can detect unintended changes.
    assert PRECEDENCE_RANK["eu_ai_act_art5"] == 2
    assert PRECEDENCE_RANK["fda_samd_class3"] == 16


def test_coerce_frozenset_none():
    assert _coerce_frozenset(None) == frozenset()


def test_coerce_frozenset_list():
    assert _coerce_frozenset(["a", "b"]) == frozenset({"a", "b"})


def test_coerce_frozenset_set():
    assert _coerce_frozenset({"a"}) == frozenset({"a"})


def test_coerce_frozenset_invalid_type():
    with pytest.raises(TypeError):
        _coerce_frozenset(42)


def test_load_tenant_config_missing_file_returns_empty(tmp_path: Path):
    cfg = load_tenant_config("ghost", config_dir=tmp_path)
    assert cfg.tenant_id == "ghost"
    assert cfg.enabled_frameworks == frozenset()
    assert cfg.jurisdiction == ""


def test_load_tenant_config_existing_file(tmp_path: Path):
    payload = {
        "tenant_id": "ida-nz",
        "jurisdiction": "NZ",
        "enabled_frameworks": ["nz_ipps", "gdpr_art22"],
        "domain_profiles": ["healthcare"],
        "block_on_engine_error": True,
        "per_engine_timeout_ms": 250,
    }
    (tmp_path / "ida-nz.json").write_text(json.dumps(payload), encoding="utf-8")
    cfg = load_tenant_config("ida-nz", config_dir=tmp_path)
    assert cfg.tenant_id == "ida-nz"
    assert cfg.jurisdiction == "NZ"
    assert cfg.enabled_frameworks == frozenset({"nz_ipps", "gdpr_art22"})
    assert cfg.domain_profiles == frozenset({"healthcare"})
    assert cfg.per_engine_timeout_ms == 250


def test_load_tenant_config_alias_frameworks_enabled(tmp_path: Path):
    payload = {"tenant_id": "x", "jurisdiction": "EU",
               "frameworks_enabled": ["gdpr_art22"]}
    (tmp_path / "x.json").write_text(json.dumps(payload), encoding="utf-8")
    cfg = load_tenant_config("x", config_dir=tmp_path)
    assert cfg.enabled_frameworks == frozenset({"gdpr_art22"})


def test_load_tenant_config_default_dir_resolution(tmp_path: Path, monkeypatch):
    """Cover the `config_dir is None` branch by patching the DEFAULT_TENANT_CONFIG_DIR."""
    from src.protocols.runtime.compliance.orchestrator import compliance_orchestrator as co
    monkeypatch.setattr(co, "DEFAULT_TENANT_CONFIG_DIR", tmp_path)
    cfg = load_tenant_config("absent")  # missing file → empty
    assert cfg.enabled_frameworks == frozenset()
