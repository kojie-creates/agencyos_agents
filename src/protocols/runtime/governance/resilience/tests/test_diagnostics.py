"""WQ-UNI-3294 — Tests for governance self-diagnostics.

REQ 3294-R13: >= 25 cases; 100% line coverage of
diagnostics.py + diagnostic_finding.py.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.governance.resilience.diagnostic_finding import (
    DiagnosticCheck,
    DiagnosticContext,
    DiagnosticFinding,
    FindingStatus,
)
from src.protocols.runtime.governance.resilience.diagnostics import (
    SCHEMA_VERSION,
    SEED_CHECKS,
    DiagnosticRegistry,
    DiagnosticReport,
    clear_registry,
    export_audit,
    export_audit_json,
    format_display,
    get_registry,
    list_checks,
    register_check,
    register_seed_checks,
    run_all,
    utcnow_iso,
)
from src.protocols.runtime.governance.resilience.store import ResilienceStore


NOW = "2026-05-17T12:00:00Z"


def _ok_finding(check_id: str = "x", evidence: tuple[str, ...] = ("ref:1",)) -> DiagnosticFinding:
    return DiagnosticFinding(
        check_id=check_id,
        category="cat",
        status=FindingStatus.OK,
        summary="fine",
        evidence_refs=evidence,
        observed_at=NOW,
    )


# ---------------------------------------------------------------------------
# REQ 3294-R1 — FindingStatus enum
# ---------------------------------------------------------------------------


def test_finding_status_has_four_distinct_values():
    values = {s.value for s in FindingStatus}
    assert values == {"ok", "degraded", "absent", "unknown"}
    assert len(FindingStatus) == 4


def test_finding_status_absent_and_unknown_not_collapsed():
    assert FindingStatus.ABSENT is not FindingStatus.UNKNOWN
    assert FindingStatus.ABSENT.value != FindingStatus.UNKNOWN.value


# ---------------------------------------------------------------------------
# REQ 3294-R2 — DiagnosticFinding schema + round-trip
# ---------------------------------------------------------------------------


def test_finding_round_trip_dict():
    f = DiagnosticFinding(
        check_id="cid",
        category="cat",
        status=FindingStatus.DEGRADED,
        summary="bad",
        evidence_refs=("a", "b"),
        observed_at=NOW,
    )
    d = f.to_dict()
    assert d["status"] == "degraded"
    assert d["evidence_refs"] == ["a", "b"]
    f2 = DiagnosticFinding.from_dict(d)
    assert f2 == f


def test_finding_requires_check_id():
    with pytest.raises(ValueError, match="check_id"):
        DiagnosticFinding(
            check_id="",
            category="cat",
            status=FindingStatus.ABSENT,
            summary="",
            evidence_refs=(),
            observed_at=NOW,
        )


def test_finding_requires_category():
    with pytest.raises(ValueError, match="category"):
        DiagnosticFinding(
            check_id="x",
            category="",
            status=FindingStatus.ABSENT,
            summary="",
            evidence_refs=(),
            observed_at=NOW,
        )


def test_finding_status_must_be_enum():
    with pytest.raises(TypeError, match="FindingStatus"):
        DiagnosticFinding(
            check_id="x",
            category="c",
            status="ok",  # type: ignore[arg-type]
            summary="",
            evidence_refs=("r",),
            observed_at=NOW,
        )


def test_finding_requires_observed_at():
    with pytest.raises(ValueError, match="observed_at"):
        DiagnosticFinding(
            check_id="x",
            category="c",
            status=FindingStatus.ABSENT,
            summary="",
            evidence_refs=(),
            observed_at="",
        )


def test_finding_evidence_refs_must_be_tuple():
    with pytest.raises(TypeError, match="tuple"):
        DiagnosticFinding(
            check_id="x",
            category="c",
            status=FindingStatus.ABSENT,
            summary="",
            evidence_refs=["a"],  # type: ignore[arg-type]
            observed_at=NOW,
        )


# REQ 3294-R9 — coverage-honesty rule
def test_finding_ok_requires_evidence():
    with pytest.raises(ValueError, match="coverage-honesty"):
        DiagnosticFinding(
            check_id="x",
            category="c",
            status=FindingStatus.OK,
            summary="ok",
            evidence_refs=(),
            observed_at=NOW,
        )


def test_finding_absent_allows_empty_evidence():
    f = DiagnosticFinding(
        check_id="x",
        category="c",
        status=FindingStatus.ABSENT,
        summary="",
        evidence_refs=(),
        observed_at=NOW,
    )
    assert f.status is FindingStatus.ABSENT


# ---------------------------------------------------------------------------
# REQ 3294-R3 — DiagnosticCheck shape
# ---------------------------------------------------------------------------


def test_check_requires_check_id():
    with pytest.raises(ValueError, match="check_id"):
        DiagnosticCheck(check_id="", category="c", description="", evaluate=lambda ctx: _ok_finding())


def test_check_requires_category():
    with pytest.raises(ValueError, match="category"):
        DiagnosticCheck(check_id="x", category="", description="", evaluate=lambda ctx: _ok_finding())


def test_check_evaluate_must_be_callable():
    with pytest.raises(TypeError, match="callable"):
        DiagnosticCheck(check_id="x", category="c", description="", evaluate="nope")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# REQ 3294-R6 — DiagnosticContext
# ---------------------------------------------------------------------------


def test_context_requires_now():
    with pytest.raises(ValueError, match="now"):
        DiagnosticContext(now="")


def test_context_defaults_are_empty():
    ctx = DiagnosticContext(now=NOW)
    assert ctx.policy_versions == {}
    assert ctx.adapters == {}
    assert ctx.staleness_budget_seconds == 30 * 24 * 3600


# ---------------------------------------------------------------------------
# REQ 3294-R4 — DiagnosticRegistry
# ---------------------------------------------------------------------------


def test_registry_register_and_list_sorted():
    reg = DiagnosticRegistry()
    reg.register_check(DiagnosticCheck("b", "c", "", lambda ctx: _ok_finding("b")))
    reg.register_check(DiagnosticCheck("a", "c", "", lambda ctx: _ok_finding("a")))
    ids = [c.check_id for c in reg.list_checks()]
    assert ids == ["a", "b"]
    assert len(reg) == 2


def test_registry_duplicate_raises():
    reg = DiagnosticRegistry()
    reg.register_check(DiagnosticCheck("x", "c", "", lambda ctx: _ok_finding("x")))
    with pytest.raises(ValueError, match="duplicate"):
        reg.register_check(DiagnosticCheck("x", "c", "", lambda ctx: _ok_finding("x")))


def test_registry_clear():
    reg = DiagnosticRegistry()
    reg.register_check(DiagnosticCheck("x", "c", "", lambda ctx: _ok_finding("x")))
    reg.clear()
    assert reg.list_checks() == ()


def test_module_level_registry_helpers():
    clear_registry()
    assert list_checks() == ()
    chk = DiagnosticCheck("only", "c", "", lambda ctx: _ok_finding("only"))
    register_check(chk)
    assert list_checks() == (chk,)
    assert get_registry() is not None
    clear_registry()


def test_register_seed_checks_is_idempotent():
    clear_registry()
    register_seed_checks()
    register_seed_checks()  # second call no-op
    ids = {c.check_id for c in list_checks()}
    expected = {c.check_id for c in SEED_CHECKS}
    assert ids == expected
    assert len(ids) == 7
    clear_registry()


# ---------------------------------------------------------------------------
# REQ 3294-R5 — seed checks fire / no-fire
# ---------------------------------------------------------------------------


def _ctx(**overrides) -> DiagnosticContext:
    base = dict(
        policy_versions={},
        adapters={},
        evidence_sources={},
        dashboard_claims={},
        deployment_surfaces={},
        coverage_index={},
        now=NOW,
    )
    base.update(overrides)
    return DiagnosticContext(**base)


def _seed(check_id: str) -> DiagnosticCheck:
    return next(c for c in SEED_CHECKS if c.check_id == check_id)


# stale_policy_pack
def test_stale_policy_pack_absent_when_empty():
    f = _seed("stale_policy_pack").evaluate(_ctx())
    assert f.status is FindingStatus.ABSENT


def test_stale_policy_pack_ok_within_budget():
    f = _seed("stale_policy_pack").evaluate(
        _ctx(policy_versions={"core": {"version": "1", "updated_at": "2026-05-17T11:59:00Z"}})
    )
    assert f.status is FindingStatus.OK
    assert f.evidence_refs == ("policy_pack:core",)


def test_stale_policy_pack_degraded_when_old():
    f = _seed("stale_policy_pack").evaluate(
        _ctx(policy_versions={"old": {"version": "1", "updated_at": "2020-01-01T00:00:00Z"}})
    )
    assert f.status is FindingStatus.DEGRADED
    assert "old" in f.summary


def test_stale_policy_pack_degraded_when_no_updated_at():
    f = _seed("stale_policy_pack").evaluate(
        _ctx(policy_versions={"core": {"version": "1"}})
    )
    assert f.status is FindingStatus.DEGRADED
    assert "no-updated_at" in f.summary


# missing_policy_pack
def test_missing_policy_pack_absent_when_empty():
    f = _seed("missing_policy_pack").evaluate(_ctx())
    assert f.status is FindingStatus.ABSENT


def test_missing_policy_pack_degraded_when_required_missing():
    f = _seed("missing_policy_pack").evaluate(
        _ctx(policy_versions={"core": {"version": "1", "updated_at": NOW}})
    )
    assert f.status is FindingStatus.DEGRADED
    assert "eu_ai_act" in f.summary


def test_missing_policy_pack_ok_when_all_required_present():
    f = _seed("missing_policy_pack").evaluate(
        _ctx(
            policy_versions={
                "core": {"version": "1", "updated_at": NOW},
                "eu_ai_act": {"version": "1", "updated_at": NOW},
            }
        )
    )
    assert f.status is FindingStatus.OK


# overtrusted_adapter
def test_overtrusted_adapter_absent_when_empty():
    f = _seed("overtrusted_adapter").evaluate(_ctx())
    assert f.status is FindingStatus.ABSENT


def test_overtrusted_adapter_degraded_when_signed_unverified():
    f = _seed("overtrusted_adapter").evaluate(
        _ctx(adapters={"a1": {"trust_level": "signed", "verified": False}})
    )
    assert f.status is FindingStatus.DEGRADED


def test_overtrusted_adapter_ok_when_verified():
    f = _seed("overtrusted_adapter").evaluate(
        _ctx(adapters={"a1": {"trust_level": "signed", "verified": True}})
    )
    assert f.status is FindingStatus.OK


# weak_evidence_source
def test_weak_evidence_absent_when_empty():
    f = _seed("weak_evidence_source").evaluate(_ctx())
    assert f.status is FindingStatus.ABSENT


def test_weak_evidence_degraded_when_unsigned():
    f = _seed("weak_evidence_source").evaluate(
        _ctx(evidence_sources={"e1": {"strength": "unsigned"}})
    )
    assert f.status is FindingStatus.DEGRADED


def test_weak_evidence_ok_when_strong():
    f = _seed("weak_evidence_source").evaluate(
        _ctx(evidence_sources={"e1": {"strength": "cryptographic"}})
    )
    assert f.status is FindingStatus.OK


# unsupported_dashboard_claim
def test_dashboard_claim_absent_when_empty():
    f = _seed("unsupported_dashboard_claim").evaluate(_ctx())
    assert f.status is FindingStatus.ABSENT


def test_dashboard_claim_degraded_when_unsupported():
    f = _seed("unsupported_dashboard_claim").evaluate(
        _ctx(dashboard_claims={"c1": {"backed_by": ()}})
    )
    assert f.status is FindingStatus.DEGRADED


def test_dashboard_claim_ok_when_backed():
    f = _seed("unsupported_dashboard_claim").evaluate(
        _ctx(dashboard_claims={"c1": {"backed_by": ("src:1",)}})
    )
    assert f.status is FindingStatus.OK


# unsupported_deployment_surface
def test_deployment_surface_absent_when_empty():
    f = _seed("unsupported_deployment_surface").evaluate(_ctx())
    assert f.status is FindingStatus.ABSENT


def test_deployment_surface_degraded_when_unsupported():
    f = _seed("unsupported_deployment_surface").evaluate(
        _ctx(deployment_surfaces={"s1": {"supported": False}})
    )
    assert f.status is FindingStatus.DEGRADED


def test_deployment_surface_ok_when_supported():
    f = _seed("unsupported_deployment_surface").evaluate(
        _ctx(deployment_surfaces={"s1": {"supported": True}})
    )
    assert f.status is FindingStatus.OK


# coverage_honesty_gap
def test_coverage_gap_absent_when_no_surfaces():
    f = _seed("coverage_honesty_gap").evaluate(_ctx())
    assert f.status is FindingStatus.ABSENT


def test_coverage_gap_degraded_when_surface_uncovered():
    f = _seed("coverage_honesty_gap").evaluate(
        _ctx(
            deployment_surfaces={"s1": {"supported": True}},
            coverage_index={},
        )
    )
    assert f.status is FindingStatus.DEGRADED
    assert "s1" in f.summary


def test_coverage_gap_ok_when_surface_covered():
    f = _seed("coverage_honesty_gap").evaluate(
        _ctx(
            deployment_surfaces={"s1": {"supported": True}},
            dashboard_claims={"c1": {"backed_by": ("x",)}},
            coverage_index={"s1": ("chk1",), "c1": ("chk2",)},
        )
    )
    assert f.status is FindingStatus.OK


# ---------------------------------------------------------------------------
# REQ 3294-R7 — exception capture
# ---------------------------------------------------------------------------


def test_run_all_captures_exception_as_unknown():
    reg = DiagnosticRegistry()

    def explode(ctx):
        raise RuntimeError("boom")

    reg.register_check(DiagnosticCheck("explode", "c", "", explode))
    report = run_all(context=_ctx(), registry=reg)
    assert report.findings[0].status is FindingStatus.UNKNOWN
    assert "RuntimeError" in report.findings[0].summary
    assert "boom" in report.findings[0].summary


# ---------------------------------------------------------------------------
# REQ 3294-R8 — DiagnosticReport computed properties
# ---------------------------------------------------------------------------


def test_report_counts_and_coverage_ratio():
    findings = (
        _ok_finding("ok1"),
        _ok_finding("ok2"),
        DiagnosticFinding("d1", "c", FindingStatus.DEGRADED, "", (), NOW),
        DiagnosticFinding("a1", "c", FindingStatus.ABSENT, "", (), NOW),
        DiagnosticFinding("u1", "c", FindingStatus.UNKNOWN, "", (), NOW),
    )
    r = DiagnosticReport(findings=findings, generated_at=NOW)
    assert r.total == 5
    assert r.ok_count == 2
    assert r.degraded_count == 1
    assert r.absent_count == 1
    assert r.unknown_count == 1
    # ok/(total-unknown) = 2/4 = 0.5
    assert r.coverage_ratio == 0.5


def test_report_coverage_ratio_zero_when_all_unknown():
    findings = (
        DiagnosticFinding("u1", "c", FindingStatus.UNKNOWN, "", (), NOW),
    )
    r = DiagnosticReport(findings=findings, generated_at=NOW)
    assert r.coverage_ratio == 0.0


def test_report_coverage_ratio_zero_when_empty():
    r = DiagnosticReport(findings=(), generated_at=NOW)
    assert r.coverage_ratio == 0.0


# ---------------------------------------------------------------------------
# REQ 3294-R10 — format_display contract
# ---------------------------------------------------------------------------


def test_format_display_renders_absent_and_unknown_explicitly():
    findings = (
        _ok_finding("ok1"),
        DiagnosticFinding("a1", "cat", FindingStatus.ABSENT, "missing", (), NOW),
        DiagnosticFinding("u1", "cat", FindingStatus.UNKNOWN, "TypeError: x", (), NOW),
    )
    r = DiagnosticReport(findings=findings, generated_at=NOW)
    rows = format_display(r)
    statuses = [row["status"] for row in rows]
    assert "absent" in statuses
    assert "unknown" in statuses
    assert len(rows) == 3
    assert rows[0]["evidence_refs"] == ["ref:1"]


# ---------------------------------------------------------------------------
# REQ 3294-R11 — export_audit determinism
# ---------------------------------------------------------------------------


def test_export_audit_schema_and_shape():
    r = DiagnosticReport(findings=(_ok_finding(),), generated_at=NOW)
    out = export_audit(r)
    assert out["schema_version"] == SCHEMA_VERSION
    assert out["generated_at"] == NOW
    assert isinstance(out["findings"], list)
    assert out["findings"][0]["check_id"] == "x"


def test_export_audit_json_is_deterministic():
    r1 = DiagnosticReport(findings=(_ok_finding("a"), _ok_finding("b")), generated_at=NOW)
    r2 = DiagnosticReport(findings=(_ok_finding("a"), _ok_finding("b")), generated_at=NOW)
    assert export_audit_json(r1) == export_audit_json(r2)
    # also valid JSON
    json.loads(export_audit_json(r1))


# ---------------------------------------------------------------------------
# REQ 3294-R12 — optional persistence via store
# ---------------------------------------------------------------------------


def test_run_all_persists_when_requested(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path)
    reg = DiagnosticRegistry()
    reg.register_check(
        DiagnosticCheck("only", "c", "", lambda ctx: _ok_finding("only"))
    )
    run_all(context=_ctx(), registry=reg, persist=True, store=store)
    records = list(store.iter_diagnostic_reports())
    assert len(records) == 1
    assert records[0]["schema_version"] == "1"
    assert records[0]["findings"][0]["check_id"] == "only"


def test_run_all_does_not_persist_by_default(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path)
    reg = DiagnosticRegistry()
    reg.register_check(
        DiagnosticCheck("only", "c", "", lambda ctx: _ok_finding("only"))
    )
    run_all(context=_ctx(), registry=reg, store=store)
    assert list(store.iter_diagnostic_reports()) == []


def test_run_all_persist_default_store(tmp_path: Path, monkeypatch):
    # Force the default store onto tmp_path by monkeypatching get_default_store.
    from src.protocols.runtime.governance.resilience import diagnostics as diag_mod

    store = ResilienceStore(base_path=tmp_path)
    monkeypatch.setattr(diag_mod, "get_default_store", lambda: store)
    reg = DiagnosticRegistry()
    reg.register_check(
        DiagnosticCheck("only", "c", "", lambda ctx: _ok_finding("only"))
    )
    run_all(context=_ctx(), registry=reg, persist=True)
    assert len(list(store.iter_diagnostic_reports())) == 1


def test_run_all_uses_default_registry_when_omitted():
    clear_registry()
    register_check(
        DiagnosticCheck("solo", "c", "", lambda ctx: _ok_finding("solo"))
    )
    r = run_all(context=_ctx())
    assert r.findings[0].check_id == "solo"
    clear_registry()


# ---------------------------------------------------------------------------
# Misc — utcnow_iso shape
# ---------------------------------------------------------------------------


def test_utcnow_iso_format():
    s = utcnow_iso()
    # YYYY-MM-DDTHH:MM:SSZ length is 20
    assert len(s) == 20
    assert s.endswith("Z")
