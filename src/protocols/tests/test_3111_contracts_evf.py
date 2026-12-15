"""WQ-UNI-3111 Step 0 — EVF protocol contract tests.

Verifies the protocol surface in runtime.contracts.evf:
- runtime_checkable Protocols exist with expected attributes/methods
- structural typing works for known concrete shapes
"""
from __future__ import annotations

import typing


def test_evf_module_imports_clean():
    import runtime.contracts.evf as evf_mod

    expected = {
        "EVFDomainLike",
        "EVFSchemaLike",
        "EVFSubmissionLike",
        "EVFSubmissionResultLike",
        "DomainCompletionLike",
        "BandwidthClassLike",
        "EVFDomainCompletionService",
        "EVFSubmissionValidationService",
        "EVFBandwidthClassifierService",
        "EVFSchemaProvider",
        "EVFDomainEnumProvider",
    }
    missing = expected - set(dir(evf_mod))
    assert not missing, f"missing exports: {missing}"


def test_evf_value_protocols_are_runtime_checkable():
    from src.protocols.runtime.contracts.evf import (
        EVFDomainLike,
        EVFSubmissionLike,
        EVFSubmissionResultLike,
        DomainCompletionLike,
        BandwidthClassLike,
        EVFSchemaLike,
    )

    for proto in (
        EVFDomainLike,
        EVFSubmissionLike,
        EVFSubmissionResultLike,
        DomainCompletionLike,
        BandwidthClassLike,
        EVFSchemaLike,
    ):
        # runtime_checkable Protocols expose _is_runtime_protocol = True
        assert getattr(proto, "_is_runtime_protocol", False), (
            f"{proto.__name__} must be @runtime_checkable"
        )


def test_evf_domain_like_structural_match():
    from src.protocols.runtime.contracts.evf import EVFDomainLike

    class FakeDomain:
        name = "EXECUTION_BOUNDARY_OWNERSHIP"
        value = "ebo"

    assert isinstance(FakeDomain(), EVFDomainLike)


def test_evf_submission_like_structural_match():
    from src.protocols.runtime.contracts.evf import EVFSubmissionLike

    class FakeSubmission:
        org_id = "org-1"
        submission_id = "sub-1"
        payload: dict = {}

    assert isinstance(FakeSubmission(), EVFSubmissionLike)


def test_evf_submission_result_like_structural_match():
    from src.protocols.runtime.contracts.evf import EVFSubmissionResultLike

    class FakeResult:
        submission_id = "sub-1"
        is_admissible = True
        failures: list = []

    assert isinstance(FakeResult(), EVFSubmissionResultLike)


def test_domain_completion_like_structural_match():
    from src.protocols.runtime.contracts.evf import DomainCompletionLike, EVFDomainLike

    class FakeDomain:
        name = "X"
        value = "x"

    class FakeCompletion:
        domain = FakeDomain()
        completion_ratio = 0.5
        missing_fields: list = []

    inst = FakeCompletion()
    assert isinstance(inst, DomainCompletionLike)
    assert isinstance(inst.domain, EVFDomainLike)


def test_bandwidth_class_like_structural_match():
    from src.protocols.runtime.contracts.evf import BandwidthClassLike

    class FakeBW:
        name = "HIGH"
        value = "high"

    assert isinstance(FakeBW(), BandwidthClassLike)


def test_service_protocols_declare_methods():
    from src.protocols.runtime.contracts.evf import (
        EVFDomainCompletionService,
        EVFSubmissionValidationService,
        EVFBandwidthClassifierService,
        EVFSchemaProvider,
        EVFDomainEnumProvider,
    )

    assert hasattr(EVFDomainCompletionService, "evaluate")
    assert hasattr(EVFSubmissionValidationService, "validate")
    assert hasattr(EVFBandwidthClassifierService, "classify")
    assert hasattr(EVFBandwidthClassifierService, "derive_admission_policy")
    assert hasattr(EVFSchemaProvider, "default_schema")
    assert hasattr(EVFSchemaProvider, "domain_by_name")
    # Enum-class-provider per architect plan §3.2 note
    assert hasattr(EVFDomainEnumProvider, "domain_enum")


def test_contracts_module_does_not_import_runtime_evf():
    """The contracts module must not import from src.protocols.runtime.evf at top-level."""
    import runtime.contracts.evf as evf_mod
    src_path = evf_mod.__file__
    with open(src_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert "from src.protocols.runtime.evf" not in src
    assert "import runtime.evf" not in src
