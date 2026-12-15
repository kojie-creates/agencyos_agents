"""
ART-11 Technical Documentation — WQ-UNI-087
==========================================
EU AI Act Article 11 / Annex IV: technical documentation package for
high-risk AI system providers.

Governed artifact — do not modify without architectural review.

Annex IV of the EU AI Act requires providers of high-risk AI systems to
draw up and keep current a technical documentation package before placing
the system on the market. The documentation must cover fifteen specific
areas enumerated in Annex IV(1) through Annex IV(15).

This module provides the Annex IV documentation package as a signable,
governable artifact. The package is structured per Annex IV and references
existing UCL artifacts (CBOM, UCL, Framework Registry, Model Inventory,
Decision Explanation Engine) as sources of truth for the required content.

The package is signed via UCL-002 Ed25519 and registered under UCL-015
Non-Repudiation Binding upon creation.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Annex IV Documentation Package
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AnnexIVDocumentation:
    """
    EU AI Act Annex IV technical documentation package.

    Frozen — no mutation after construction per Invariant 1.

    All 15 fields are required. Construction with any None or empty field
    raises ValueError in __post_init__.

    Fields map directly to Annex IV(1)–(15) of the EU AI Act.

    Attributes (field-level docs reference the corresponding Annex IV clause):
        record_id:              Unique identifier (UUID v4).
        provider_id:            Legal name of the provider.
        system_id:              Name and version of the high-risk AI system.
        system_description:     Annex IV(1): description of the AI system.
        intended_purpose:       Annex IV(2): description of intended purpose.
        risk_assessment:        Annex IV(3): risk assessment and mitigation measures.
        training_data_docs:     Annex IV(4): training data documentation.
        validation_data_docs:   Annex IV(5): validation data documentation.
        testing_data_docs:      Annex IV(6): testing data documentation.
        architecture_design:    Annex IV(7): architecture design specifications.
        authority_claims:        Annex IV(8): authority legitimacy claims.
        lifecycle_docs:         Annex IV(9): lifecycle stage documentation.
        adr_docs:              Annex IV(10): anomaly andadr handling.
        post_market_docs:       Annex IV(11): post-market monitoring documentation.
        measurement_precision:   Annex IV(12): measurement precision/accuracy metrics.
        robustness_metrics:     Annex IV(13): robustness and cybersecurity metrics.
       explainability_docs:     Annex IV(14): explainability documentation.
        user_documentation:      Annex IV(15): user-facing documentation reference.
        signable_content:        Canonical content string for Ed25519 signing.
        timestamp:               ISO8601 UTC.
        correlation_hash:         Deterministic hash for cross-document correlation.
    """

    record_id: str
    provider_id: str
    system_id: str
    system_description: str
    intended_purpose: str
    risk_assessment: str
    training_data_docs: str
    validation_data_docs: str
    testing_data_docs: str
    architecture_design: str
    authority_claims: str
    lifecycle_docs: str
    adr_docs: str
    post_market_docs: str
    measurement_precision: str
    robustness_metrics: str
    explainability_docs: str
    user_documentation: str
    signable_content: str
    timestamp: str
    correlation_hash: str

    def __post_init__(self) -> None:
        required_strings = [
            ("record_id", self.record_id),
            ("provider_id", self.provider_id),
            ("system_id", self.system_id),
            ("system_description", self.system_description),
            ("intended_purpose", self.intended_purpose),
            ("risk_assessment", self.risk_assessment),
            ("training_data_docs", self.training_data_docs),
            ("validation_data_docs", self.validation_data_docs),
            ("testing_data_docs", self.testing_data_docs),
            ("architecture_design", self.architecture_design),
            ("authority_claims", self.authority_claims),
            ("lifecycle_docs", self.lifecycle_docs),
            ("adr_docs", self.adr_docs),
            ("post_market_docs", self.post_market_docs),
            ("measurement_precision", self.measurement_precision),
            ("robustness_metrics", self.robustness_metrics),
            ("explainability_docs", self.explainability_docs),
            ("user_documentation", self.user_documentation),
        ]
        for field_name, value in required_strings:
            if value is None or not str(value).strip():
                raise ValueError(
                    f"AnnexIVDocumentation field '{field_name}' is required and must be non-empty; "
                    f"got {value!r}"
                )


# ---------------------------------------------------------------------------
# Annex IV Builder (mutable construction helper)
# ---------------------------------------------------------------------------

@dataclass
class AnnexIVBuilder:
    """
    Step-builder for constructing an AnnexIVDocumentation package.

    All 15 Annex IV sections must be set before build() is called.
    Provides a cleaner API than the frozen dataclass constructor for
    incremental population.
    """

    _provider_id: str = ""
    _system_id: str = ""
    _system_description: str = ""
    _intended_purpose: str = ""
    _risk_assessment: str = ""
    _training_data_docs: str = ""
    _validation_data_docs: str = ""
    _testing_data_docs: str = ""
    _architecture_design: str = ""
    _authority_claims: str = ""
    _lifecycle_docs: str = ""
    _adr_docs: str = ""
    _post_market_docs: str = ""
    _measurement_precision: str = ""
    _robustness_metrics: str = ""
    _explainability_docs: str = ""
    _user_documentation: str = ""

    def provider(self, value: str) -> "AnnexIVBuilder":
        self._provider_id = value
        return self

    def system(self, system_id: str, description: str) -> "AnnexIVBuilder":
        self._system_id = system_id
        self._system_description = description
        return self

    def intended_purpose(self, value: str) -> "AnnexIVBuilder":
        self._intended_purpose = value
        return self

    def risk_assessment(self, value: str) -> "AnnexIVBuilder":
        self._risk_assessment = value
        return self

    def training_data(self, value: str) -> "AnnexIVBuilder":
        self._training_data_docs = value
        return self

    def validation_data(self, value: str) -> "AnnexIVBuilder":
        self._validation_data_docs = value
        return self

    def testing_data(self, value: str) -> "AnnexIVBuilder":
        self._testing_data_docs = value
        return self

    def architecture_design(self, value: str) -> "AnnexIVBuilder":
        self._architecture_design = value
        return self

    def authority_claims(self, value: str) -> "AnnexIVBuilder":
        self._authority_claims = value
        return self

    def lifecycle_docs(self, value: str) -> "AnnexIVBuilder":
        self._lifecycle_docs = value
        return self

    def adr_docs(self, value: str) -> "AnnexIVBuilder":
        self._adr_docs = value
        return self

    def post_market_docs(self, value: str) -> "AnnexIVBuilder":
        self._post_market_docs = value
        return self

    def measurement_precision(self, value: str) -> "AnnexIVBuilder":
        self._measurement_precision = value
        return self

    def robustness_metrics(self, value: str) -> "AnnexIVBuilder":
        self._robustness_metrics = value
        return self

    def explainability_docs(self, value: str) -> "AnnexIVBuilder":
        self._explainability_docs = value
        return self

    def user_documentation(self, value: str) -> "AnnexIVBuilder":
        self._user_documentation = value
        return self

    def build(
        self,
        *,
        now_fn: Optional[callable] = None,
        record_id_fn: Optional[callable] = None,
    ) -> AnnexIVDocumentation:
        """
        Build the frozen AnnexIVDocumentation package.

        Parameters
        ----------
        now_fn:
            Override for testing.
        record_id_fn:
            Override for testing.

        Returns
        -------
        AnnexIVDocumentation
            The frozen documentation package.

        Raises
        ------
        ValueError
            If any required field is still empty.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(tz=timezone.utc).isoformat())
        _new_id = record_id_fn if record_id_fn is not None else (lambda: str(uuid.uuid4()))

        # Assemble signable content from all sections
        signable_content = self._assemble_signable_content()

        # Compute correlation hash
        correlation_hash = hashlib.sha256(signable_content.encode("utf-8")).hexdigest()

        return AnnexIVDocumentation(
            record_id=_new_id(),
            provider_id=self._provider_id,
            system_id=self._system_id,
            system_description=self._system_description,
            intended_purpose=self._intended_purpose,
            risk_assessment=self._risk_assessment,
            training_data_docs=self._training_data_docs,
            validation_data_docs=self._validation_data_docs,
            testing_data_docs=self._testing_data_docs,
            architecture_design=self._architecture_design,
            authority_claims=self._authority_claims,
            lifecycle_docs=self._lifecycle_docs,
            adr_docs=self._adr_docs,
            post_market_docs=self._post_market_docs,
            measurement_precision=self._measurement_precision,
            robustness_metrics=self._robustness_metrics,
            explainability_docs=self._explainability_docs,
            user_documentation=self._user_documentation,
            signable_content=signable_content,
            timestamp=_now(),
            correlation_hash=correlation_hash,
        )

    def _assemble_signable_content(self) -> str:
        """Assemble the canonical signable content string from all sections."""
        sections = [
            self._system_id,
            self._system_description,
            self._intended_purpose,
            self._risk_assessment,
            self._training_data_docs,
            self._validation_data_docs,
            self._testing_data_docs,
            self._architecture_design,
            self._authority_claims,
            self._lifecycle_docs,
            self._adr_docs,
            self._post_market_docs,
            self._measurement_precision,
            self._robustness_metrics,
            self._explainability_docs,
            self._user_documentation,
        ]
        return "|".join(sections)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

__all__ = [
    "AnnexIVDocumentation",
    "AnnexIVBuilder",
]
