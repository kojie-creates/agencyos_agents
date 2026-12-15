"""WQ-UNI-3126 Step 0b — Niti contract registration tests.

After ``ensure_bootstrapped()`` runs, every protocol cited in 3111 §3 plus
the class-providers added in 3126 §3 Q1 must be resolvable from the default
registry, and the class-provider accessors must return the live Niti
classes (not stand-ins).
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _bootstrap_registry():
    """Reset latch + run the real Niti registration before each test."""
    from src.protocols.runtime.contracts import bootstrap as bs

    bs._reset_for_tests()
    assert bs.ensure_bootstrapped() is True
    yield
    bs._reset_for_tests()


def test_service_protocols_registered():
    from src.protocols.runtime.contracts.evf import (
        EVFBandwidthClassifierService,
        EVFDomainCompletionService,
        EVFSchemaProvider,
        EVFSubmissionValidationService,
    )
    from src.protocols.runtime.contracts.registry import default_registry

    reg = default_registry()
    assert reg.has(EVFDomainCompletionService)
    assert reg.has(EVFSubmissionValidationService)
    assert reg.has(EVFBandwidthClassifierService)
    assert reg.has(EVFSchemaProvider)


def test_class_providers_return_live_niti_classes():
    from src.protocols.runtime.contracts.evf import (
        EVFBandwidthClassFactory,
        EVFDomainCompletionEngineFactory,
        EVFDomainEnumProvider,
        EVFReversibilityEnumProvider,
        EVFSubmissionFactory,
        EVFVelocityEnumProvider,
    )
    from src.protocols.runtime.contracts.registry import default_registry
    from src.protocols.runtime.evf.bandwidth_classifier import (
        BandwidthClass,
        ReversibilityClass,
        VelocityClass,
    )
    from src.protocols.runtime.evf.domain_completion import EVFDomainCompletionEngine
    from src.protocols.runtime.evf.schema import EVFDomain
    from src.protocols.runtime.evf.submission_validator import EVFSubmission

    reg = default_registry()

    assert reg.get(EVFDomainEnumProvider).domain_enum() is EVFDomain
    assert reg.get(EVFVelocityEnumProvider).velocity_enum() is VelocityClass
    assert reg.get(EVFReversibilityEnumProvider).reversibility_enum() is ReversibilityClass
    assert reg.get(EVFBandwidthClassFactory).bandwidth_class() is BandwidthClass
    assert reg.get(EVFDomainCompletionEngineFactory).engine_class() is EVFDomainCompletionEngine

    factory = reg.get(EVFSubmissionFactory)
    sub = factory.make_submission(
        submission_id="s1",
        schema_id="default",
        submitted_by="tester",
        data={},
        submitted_at="2026-05-01T00:00:00+00:00",
    )
    assert isinstance(sub, EVFSubmission)


def test_enum_identity_is_live_not_mirrored():
    """A VelocityClass member resolved via the provider must be == to a member
    obtained from the Niti package directly (i.e. same class identity)."""
    from src.protocols.runtime.contracts.evf import EVFVelocityEnumProvider
    from src.protocols.runtime.contracts.registry import default_registry
    from src.protocols.runtime.evf.bandwidth_classifier import VelocityClass

    enum_cls = default_registry().get(EVFVelocityEnumProvider).velocity_enum()
    assert enum_cls.SUB_SECOND is VelocityClass.SUB_SECOND


def test_bandwidth_classifier_service_round_trips():
    from src.protocols.runtime.contracts.evf import EVFBandwidthClassifierService
    from src.protocols.runtime.contracts.registry import default_registry
    from src.protocols.runtime.evf.submission_validator import EVFSubmission

    sub = EVFSubmission(
        submission_id="s1",
        schema_id="default",
        submitted_by="tester",
        data={"fully_undoable": True},
        submitted_at="2026-05-01T00:00:00+00:00",
    )
    svc = default_registry().get(EVFBandwidthClassifierService)
    bw = svc.classify(sub)
    policy = svc.derive_admission_policy(bw)
    assert "policy" in policy

    # Empty data path → policy default.
    sub_default = EVFSubmission(
        submission_id="s2",
        schema_id="default",
        submitted_by="tester",
        data={},
        submitted_at="2026-05-01T00:00:00+00:00",
    )
    bw_default = svc.classify(sub_default)
    assert bw_default is not None


def test_register_is_idempotent_via_ensure_bootstrapped():
    """Calling ensure_bootstrapped twice does not raise."""
    from src.protocols.runtime.contracts.bootstrap import ensure_bootstrapped

    assert ensure_bootstrapped() is True
    assert ensure_bootstrapped() is True


def test_register_directly_is_idempotent():
    """Calling register() twice (e.g. via reset + re-bootstrap) overwrites cleanly."""
    from src.protocols.runtime.contracts import bootstrap as bs
    from src.protocols.runtime.evf import _contract_registration

    bs._reset_for_tests()
    _contract_registration.register()
    _contract_registration.register()  # must not raise


def test_schema_provider_returns_default_schema():
    from src.protocols.runtime.contracts.evf import EVFSchemaProvider
    from src.protocols.runtime.contracts.registry import default_registry

    schema = default_registry().get(EVFSchemaProvider).default_schema()
    assert schema is not None
    assert hasattr(schema, "schema_id")
    assert hasattr(schema, "version")
