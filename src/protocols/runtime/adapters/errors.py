"""Adapter registry exceptions - WQ-UNI-3258."""


class AdapterError(Exception):
    """Base exception for adapter registry operations."""


class AdapterNotRegistered(AdapterError, LookupError):
    """Raised when an adapter_id is not found in the registry."""


class AdapterAlreadyRegistered(AdapterError):
    """Raised when attempting to register a duplicate adapter_id."""
