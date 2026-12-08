"""WQ-UNI-3111 Step 0 — EVF protocol surface (Kojie-owned).

Structural Protocols mirroring the EVF surface that Kojie packages depend on.
Niti concrete classes satisfy these by duck-typing — zero Niti-side change.

This module MUST NOT import the Niti EVF package.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


# ---------------------------------------------------------------------------
# Value-shape protocols
# ---------------------------------------------------------------------------


@runtime_checkable
class EVFDomainLike(Protocol):
    name: str
    value: str


@runtime_checkable
class EVFSchemaLike(Protocol):
    name: str
    version: str


@runtime_checkable
class EVFSubmissionLike(Protocol):
    org_id: str
    submission_id: str
    payload: dict


@runtime_checkable
class EVFSubmissionResultLike(Protocol):
    submission_id: str
    is_admissible: bool
    failures: list


@runtime_checkable
class DomainCompletionLike(Protocol):
    domain: EVFDomainLike
    completion_ratio: float
    missing_fields: list


@runtime_checkable
class BandwidthClassLike(Protocol):
    name: str
    value: str


# ---------------------------------------------------------------------------
# Service protocols
# ---------------------------------------------------------------------------


@runtime_checkable
class EVFDomainCompletionService(Protocol):
    def evaluate(self, submission: EVFSubmissionLike) -> list[DomainCompletionLike]: ...


@runtime_checkable
class EVFSubmissionValidationService(Protocol):
    def validate(self, submission: EVFSubmissionLike) -> EVFSubmissionResultLike: ...


@runtime_checkable
class EVFBandwidthClassifierService(Protocol):
    def classify(self, submission: EVFSubmissionLike) -> BandwidthClassLike: ...

    def derive_admission_policy(self, bandwidth: BandwidthClassLike) -> dict[str, Any]: ...


@runtime_checkable
class EVFSchemaProvider(Protocol):
    def default_schema(self) -> EVFSchemaLike: ...

    def domain_by_name(self, name: str) -> EVFDomainLike: ...


@runtime_checkable
class EVFDomainEnumProvider(Protocol):
    """Architect plan §3.2 escape hatch: where Kojie code needs the enum CLASS
    (e.g. for dict keys / iteration), Niti registers the enum class itself."""

    def domain_enum(self) -> type: ...


# ---------------------------------------------------------------------------
# WQ-UNI-3126 §3 Q1 — Class-providing protocol family
# ---------------------------------------------------------------------------
#
# Where Kojie code must subclass, instantiate, or use the *class object* of a
# Niti type (enum identity, dataclass construction, isinstance checks), Niti
# registers a small adapter object whose accessor returns the live class.
# Registry shape unchanged; no register_class() API.


@runtime_checkable
class EVFVelocityEnumProvider(Protocol):
    """Niti registers the VelocityClass enum class itself."""

    def velocity_enum(self) -> type: ...


@runtime_checkable
class EVFReversibilityEnumProvider(Protocol):
    """Niti registers the ReversibilityClass enum class itself."""

    def reversibility_enum(self) -> type: ...


@runtime_checkable
class EVFBandwidthClassFactory(Protocol):
    """Returns the BandwidthClass concrete class object (for instantiation)."""

    def bandwidth_class(self) -> type: ...


@runtime_checkable
class EVFSubmissionFactory(Protocol):
    """Constructs concrete EVFSubmission values without exposing the class."""

    def make_submission(self, **kwargs: Any) -> EVFSubmissionLike: ...


@runtime_checkable
class EVFDomainCompletionEngineFactory(Protocol):
    """Used only by code that must subclass/inherit from the engine.

    Returns the concrete class object so callers can wire composition or
    perform ``isinstance`` checks via ``factory.engine_class()``.
    """

    def engine_class(self) -> type: ...
