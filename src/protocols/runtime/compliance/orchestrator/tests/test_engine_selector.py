"""WQ-UNI-3110 — engine_selector unit tests (full branch coverage)."""

from __future__ import annotations

from src.protocols.runtime.compliance.orchestrator.decision_context import (
    ComplianceDecisionContext,
    FrameworkDecision,
    FrameworkVerdict,
    TenantComplianceConfig,
)
from src.protocols.runtime.compliance.orchestrator.engine_selector import (
    EngineDescriptor,
    EngineSelector,
    _always_applicable,
)


def _ctx(jurisdiction: str = "EU", tags=()) -> ComplianceDecisionContext:
    return ComplianceDecisionContext(
        trace_id="t", turn_number=1, sequence=2,
        tenant_id="tenant-x", system_id="s", provider_name="p",
        region="EU", jurisdiction=jurisdiction, domain_tags=tuple(tags),
    )


def _pass_eval(_ctx):
    return FrameworkDecision(
        framework_id="x", engine_class="X", verdict=FrameworkVerdict.PASS,
    )


def test_always_applicable_returns_true():
    assert _always_applicable({}, ()) is True


def test_select_tenant_disabled():
    sel = EngineSelector([
        EngineDescriptor(framework_id="gdpr_art22", engine_class="A", evaluate=_pass_eval),
    ])
    cfg = TenantComplianceConfig(tenant_id="t", jurisdiction="EU",
                                 enabled_frameworks=frozenset())
    assert sel.select(context=_ctx(), tenant_config=cfg) == ()


def test_select_jurisdiction_mismatch():
    sel = EngineSelector([
        EngineDescriptor(framework_id="gdpr_art22", engine_class="A", evaluate=_pass_eval),
    ])
    cfg = TenantComplianceConfig(tenant_id="t", jurisdiction="SG",
                                 enabled_frameworks=frozenset({"gdpr_art22"}))
    assert sel.select(context=_ctx(jurisdiction="SG"), tenant_config=cfg) == ()


def test_select_empty_jurisdiction_rejects_all():
    sel = EngineSelector([
        EngineDescriptor(framework_id="gdpr_art22", engine_class="A", evaluate=_pass_eval),
    ])
    cfg = TenantComplianceConfig(tenant_id="t", jurisdiction="",
                                 enabled_frameworks=frozenset({"gdpr_art22"}))
    assert sel.select(context=_ctx(jurisdiction=""), tenant_config=cfg) == ()


def test_select_predicate_rejects():
    sel = EngineSelector([
        EngineDescriptor(
            framework_id="gdpr_art22", engine_class="A", evaluate=_pass_eval,
            predicate=lambda payload, tags: False,
        ),
    ])
    cfg = TenantComplianceConfig(tenant_id="t", jurisdiction="EU",
                                 enabled_frameworks=frozenset({"gdpr_art22"}))
    assert sel.select(context=_ctx(), tenant_config=cfg) == ()


def test_select_predicate_raises_treated_as_not_applicable():
    def boom(_p, _t):
        raise RuntimeError("predicate fault")

    sel = EngineSelector([
        EngineDescriptor(framework_id="gdpr_art22", engine_class="A",
                         evaluate=_pass_eval, predicate=boom),
    ])
    cfg = TenantComplianceConfig(tenant_id="t", jurisdiction="EU",
                                 enabled_frameworks=frozenset({"gdpr_art22"}))
    assert sel.select(context=_ctx(), tenant_config=cfg) == ()


def test_select_all_pass():
    d1 = EngineDescriptor(framework_id="gdpr_art22", engine_class="A", evaluate=_pass_eval)
    d2 = EngineDescriptor(framework_id="eu_ai_act_art9", engine_class="B", evaluate=_pass_eval)
    sel = EngineSelector([d1, d2])
    cfg = TenantComplianceConfig(
        tenant_id="t", jurisdiction="EU",
        enabled_frameworks=frozenset({"gdpr_art22", "eu_ai_act_art9"}),
    )
    out = sel.select(context=_ctx(), tenant_config=cfg)
    assert out == (d1, d2)
