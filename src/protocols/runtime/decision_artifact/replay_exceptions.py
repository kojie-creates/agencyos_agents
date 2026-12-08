"""
Replay exceptions — WQ-292.

Exception hierarchy for the decision replay system.
All replay errors inherit from ReplayError to allow callers to catch
any replay-related failure with a single except clause.
"""

from __future__ import annotations


class ReplayError(Exception):
    """
    Base exception for all replay-related errors.

    Subclasses:
        DecisionArtifactNotFound — decision_id not in artifact store
        ReplayDependencyMissing  — rule version or trace dependency unavailable
        ReplayEngineError        — WQ-262 ReplayEngine raised an error
    """

    pass


class DecisionArtifactNotFound(ReplayError):
    """
    Raised when no CanonicalDecisionArtifact exists for the requested decision_id.

    Corresponds to HTTP 404.
    """

    decision_id: str

    def __init__(self, decision_id: str) -> None:
        self.decision_id = decision_id
        super().__init__(f"Decision artifact not found: {decision_id}")


class ReplayDependencyMissing(ReplayError):
    """
    Raised when a required dependency (rule version, trace record) is not available
    at replay time, preventing deterministic replay.

    Corresponds to HTTP 409.

    Attributes:
        missing_dependency: Identifier of the missing dependency
                            (e.g. rule_id, trace_id, or a descriptive label).
    """

    missing_dependency: str

    def __init__(self, missing_dependency: str) -> None:
        self.missing_dependency = missing_dependency
        super().__init__(f"Replay blocked — missing dependency: {missing_dependency}")


class ReplayEngineError(ReplayError):
    """
    Raised when the underlying WQ-262 ReplayEngine fails
    (e.g., ReplayNotFound, ReplayBlocker).

    The original WQ-262 exception is chained via __cause__.
    """

    def __init__(self, message: str, cause: Exception) -> None:
        super().__init__(message)
        self.__cause__ = cause