"""
Concurrent Registry Mutation Error
==================================
Governed artifact — do not modify without architectural review.

Defines the typed failure raised when a registry mutation is rejected due to
concurrent modification detected via optimistic concurrency control (OCC).

This exception is raised when:
  - A caller passes `expected_version` to a mutation method
  - The current version of the target entry differs from the expected version
  - This means another writer modified the entry between the read and the write

This is NOT a system error — it is a legitimate race condition that callers
must handle (reload and retry, or propagate to user).
"""

from __future__ import annotations


class ConcurrentRegistryMutationError(Exception):
    """
    Raised when a registry mutation is rejected due to concurrent modification.

    The mutation was attempted with an expected version that no longer matches
    the current version — meaning another writer modified the entry between
    the read and the write.

    This is NOT a system error. It indicates a legitimate race condition that
    the caller must resolve (reload and retry, or surface to user).

    Attributes
    ----------
    registry : str
        Name of the registry (e.g. "exception_registry", "violation_control_map")
    entry_id : str
        Identifier of the conflicting entry (e.g. violation_id, control_id, rule_id)
    expected_version : int
        Version the caller observed at read time
    current_version : int
        Version that exists now at mutation time
    operation : str
        The mutation attempted (e.g. "APPROVE", "REVISE", "REGISTER", "REVOKE")
    """

    def __init__(
        self,
        registry: str,
        entry_id: str,
        expected_version: int,
        current_version: int,
        operation: str,
    ):
        super().__init__(
            f"CONCURRENT_REGISTRY_MUTATION: {registry}.{entry_id} "
            f"(op={operation}, expected={expected_version}, current={current_version})"
        )
        self.registry = registry
        self.entry_id = entry_id
        self.expected_version = expected_version
        self.current_version = current_version
        self.operation = operation

    def __repr__(self) -> str:
        return (
            f"ConcurrentRegistryMutationError("
            f"registry={self.registry!r}, "
            f"entry_id={self.entry_id!r}, "
            f"expected_version={self.expected_version}, "
            f"current_version={self.current_version}, "
            f"operation={self.operation!r}"
            f")"
        )
