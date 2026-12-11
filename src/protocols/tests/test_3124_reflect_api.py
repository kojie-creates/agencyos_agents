"""WQ-UNI-3124 — Reflect facade (runtime.reflect.api) tests."""

from __future__ import annotations

import pytest

from src.protocols.runtime.reflect.agent_registry import AgentRegistry
from src.protocols.runtime.reflect import api as reflect_api


@pytest.fixture(autouse=True)
def _reset_facade():
    reflect_api.reset_default_registry()
    yield
    reflect_api.reset_default_registry()


def test_register_before_bind_raises():
    with pytest.raises(reflect_api.ReflectAPIError):
        reflect_api.register_agent("a")


def test_unregister_before_bind_raises():
    with pytest.raises(reflect_api.ReflectAPIError):
        reflect_api.unregister_agent("a")


def test_get_default_registry_before_bind_raises():
    with pytest.raises(reflect_api.ReflectAPIError):
        reflect_api.get_default_registry()


def test_bind_then_register_unregister():
    r = AgentRegistry()
    reflect_api.bind_default_registry(r)
    assert reflect_api.register_agent("a") is True
    assert reflect_api.register_agent("a") is False
    assert "a" in r
    assert reflect_api.unregister_agent("a") is True
    assert reflect_api.unregister_agent("a") is False


def test_rebind_replaces_registry():
    r1 = AgentRegistry()
    r2 = AgentRegistry()
    reflect_api.bind_default_registry(r1)
    reflect_api.register_agent("a")
    reflect_api.bind_default_registry(r2)
    reflect_api.register_agent("b")
    assert "a" in r1 and "b" not in r1
    assert "b" in r2 and "a" not in r2
    assert reflect_api.get_default_registry() is r2


def test_reset_default_registry_unbinds():
    reflect_api.bind_default_registry(AgentRegistry())
    reflect_api.reset_default_registry()
    with pytest.raises(reflect_api.ReflectAPIError):
        reflect_api.get_default_registry()
