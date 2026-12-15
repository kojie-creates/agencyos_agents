"""WQ-UNI-3111 Step 0 — registry exceptions."""
from __future__ import annotations


class NotRegistered(LookupError):
    def __init__(self, protocol_name: str) -> None:
        super().__init__(f"contract not registered: {protocol_name}")
        self.protocol_name = protocol_name


class ContractViolation(TypeError):
    def __init__(self, protocol_name: str, impl_repr: str) -> None:
        super().__init__(
            f"impl does not satisfy {protocol_name}: {impl_repr}"
        )
        self.protocol_name = protocol_name
