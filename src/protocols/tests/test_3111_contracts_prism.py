"""WQ-UNI-3111 Step 0 — PRISM protocol contract tests."""
from __future__ import annotations


def test_prism_module_imports_clean():
    import runtime.contracts.prism as prism_mod

    expected = {
        "PRISMDomainLike",
        "EvidenceGapLike",
        "PRISMDecisionPackageLike",
        "FeedbackRecordLike",
        "PRISMPipelineService",
        "PRISMReportService",
    }
    missing = expected - set(dir(prism_mod))
    assert not missing, f"missing exports: {missing}"


def test_prism_value_protocols_runtime_checkable():
    from src.protocols.runtime.contracts.prism import (
        PRISMDomainLike,
        EvidenceGapLike,
        PRISMDecisionPackageLike,
        FeedbackRecordLike,
    )

    for proto in (
        PRISMDomainLike,
        EvidenceGapLike,
        PRISMDecisionPackageLike,
        FeedbackRecordLike,
    ):
        assert getattr(proto, "_is_runtime_protocol", False)


def test_prism_domain_like_structural_match():
    from src.protocols.runtime.contracts.prism import PRISMDomainLike

    class FakeDomain:
        name = "FAIRNESS"
        value = "fair"

    assert isinstance(FakeDomain(), PRISMDomainLike)


def test_evidence_gap_like_structural_match():
    from src.protocols.runtime.contracts.prism import EvidenceGapLike

    class FakeDomain:
        name = "X"
        value = "x"

    class FakeGap:
        gap_id = "g-1"
        domain = FakeDomain()
        severity = "HIGH"
        type = "MISSING_EVIDENCE"

    assert isinstance(FakeGap(), EvidenceGapLike)


def test_decision_package_like_structural_match():
    from src.protocols.runtime.contracts.prism import PRISMDecisionPackageLike

    class FakePackage:
        package_id = "p-1"
        org_id = "org-1"
        gaps: list = []
        summary: dict = {}

    assert isinstance(FakePackage(), PRISMDecisionPackageLike)


def test_feedback_record_like_structural_match():
    from src.protocols.runtime.contracts.prism import FeedbackRecordLike

    class FakeRecord:
        record_id = "r-1"
        package_id = "p-1"
        payload: dict = {}

    assert isinstance(FakeRecord(), FeedbackRecordLike)


def test_service_protocols_declare_methods():
    from src.protocols.runtime.contracts.prism import PRISMPipelineService, PRISMReportService

    assert hasattr(PRISMPipelineService, "run")
    assert hasattr(PRISMReportService, "generate")


def test_contracts_module_does_not_import_runtime_prism():
    import runtime.contracts.prism as prism_mod
    src_path = prism_mod.__file__
    with open(src_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert "from src.protocols.runtime.prism" not in src
    assert "import runtime.prism" not in src
