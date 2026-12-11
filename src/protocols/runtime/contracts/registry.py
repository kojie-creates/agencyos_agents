"""WQ-UNI-3111 Step 0 — typed contract registry."""
from __future__ import annotations

from typing import Any

from src.protocols.runtime.contracts.errors import ContractViolation, NotRegistered


class ContractRegistry:
    def __init__(self) -> None:
        self._impls: dict[type, Any] = {}

    def register(self, protocol: type, impl: Any) -> None:
        if not isinstance(impl, protocol):
            raise ContractViolation(protocol.__name__, repr(impl))
        self._impls[protocol] = impl

    def get(self, protocol: type) -> Any:
        if protocol not in self._impls:
            raise NotRegistered(protocol.__name__)
        return self._impls[protocol]

    def has(self, protocol: type) -> bool:
        return protocol in self._impls


_DEFAULT_REGISTRY: ContractRegistry | None = None


def default_registry() -> ContractRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        _DEFAULT_REGISTRY = ContractRegistry()
    return _DEFAULT_REGISTRY
