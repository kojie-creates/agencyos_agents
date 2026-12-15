"""WQ-UNI-3111 Step 0 — registry behavior tests."""
from __future__ import annotations

import pytest


def test_registry_register_and_get_roundtrip():
    from src.protocols.runtime.contracts.registry import ContractRegistry
    from src.protocols.runtime.contracts.evf import EVFDomainLike

    class FakeDomain:
        name = "X"
        value = "x"

    reg = ContractRegistry()
    impl = FakeDomain()
    reg.register(EVFDomainLike, impl)
    assert reg.get(EVFDomainLike) is impl


def test_registry_has_returns_bool():
    from src.protocols.runtime.contracts.registry import ContractRegistry
    from src.protocols.runtime.contracts.evf import EVFDomainLike

    reg = ContractRegistry()
    assert reg.has(EVFDomainLike) is False

    class FakeDomain:
        name = "X"
        value = "x"

    reg.register(EVFDomainLike, FakeDomain())
    assert reg.has(EVFDomainLike) is True


def test_registry_get_unregistered_raises_not_registered():
    from src.protocols.runtime.contracts.registry import ContractRegistry
    from src.protocols.runtime.contracts.errors import NotRegistered
    from src.protocols.runtime.contracts.evf import EVFDomainLike

    reg = ContractRegistry()
    with pytest.raises(NotRegistered):
        reg.get(EVFDomainLike)


def test_registry_register_rejects_non_conforming_impl():
    from src.protocols.runtime.contracts.registry import ContractRegistry
    from src.protocols.runtime.contracts.errors import ContractViolation
    from src.protocols.runtime.contracts.evf import EVFDomainLike

    class BadImpl:
        # missing 'value'
        name = "X"

    reg = ContractRegistry()
    with pytest.raises(ContractViolation):
        reg.register(EVFDomainLike, BadImpl())


def test_default_registry_returns_singleton():
    from src.protocols.runtime.contracts.registry import default_registry

    a = default_registry()
    b = default_registry()
    assert a is b


def test_not_registered_message_includes_protocol_name():
    from src.protocols.runtime.contracts.errors import NotRegistered

    err = NotRegistered("EVFDomainLike")
    assert "EVFDomainLike" in str(err)


def test_public_surface_exports():
    import runtime.contracts as contracts

    expected = {
        "ContractRegistry",
        "default_registry",
        "NotRegistered",
        "ContractViolation",
    }
    missing = expected - set(dir(contracts))
    assert not missing, f"missing exports: {missing}"
