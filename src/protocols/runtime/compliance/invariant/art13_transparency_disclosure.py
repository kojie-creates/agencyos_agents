"""
ART-13 Transparency & Instructions for Use — WQ-UNI-088
========================================================
EU AI Act Article 13: transparency and instructions for use for
high-risk AI system deployers.

Governed artifact — do not modify without architectural review.

Article 13(1) requires that high-risk AI systems be designed to ensure
that their operation is sufficiently transparent to enable deployers to:
  (a) understand the system's outputs
  (b) use the system appropriately

Article 13(2) requires that high-risk AI systems be accompanied by
instructions for use in a relevant digital or physical format.

This module provides the TransparencyDisclosure document — a governable
artifact that attests to the transparency and instructions-for-use
requirements of Article 13. The disclosure references the Decision
Explanation Engine (WQ-UNI-005) as the primary explainability mechanism.

The disclosure does not modify UCL-017 enforcement logic; it creates the
required existence artifact so that the art13_transparency_violation
can be resolved.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Transparency Disclosure
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TransparencyDisclosure:
    """
    EU AI Act Article 13 transparency disclosure and instructions for use.

    Frozen — no mutation after construction per Invariant 1.

    Attributes:
        record_id:              Unique identifier (UUID v4).
        system_id:             Name and version of the AI system.
        provider_id:           Legal name of the provider.
        system_capabilities:   Human-readable description of what the system can do.
        system_limitations:    Known limitations and conditions for appropriate use.
        decision_explanation_reference:  Reference to the Decision Explanation Engine
                               (WQ-UNI-005) that provides output interpretation.
        appropriate_use_conditions:  Conditions under which the system should and
                           should not be used (instructions for use).
        known_misuse_scenarios:  Known foreseeable misuse scenarios to warn against.
        human_oversight_measures:  Description of human oversight and intervention
                           mechanisms available to deployers.
        output_interpretation_guide:  Guidance for interpreting system outputs.
        manufacturer_contact:   Contact information for the provider.
        timestamp:             ISO8601 UTC.
        jurisdiction:          Jurisdiction identifier (default "EU").
        framework:             Compliance framework (default "EU_AI_ACT").
        correlation_hash:      Deterministic hash for cross-record correlation.
    """

    record_id: str
    system_id: str
    provider_id: str
    system_capabilities: str
    system_limitations: str
    decision_explanation_reference: str
    appropriate_use_conditions: str
    known_misuse_scenarios: str
    human_oversight_measures: str
    output_interpretation_guide: str
    manufacturer_contact: str
    timestamp: str
    jurisdiction: str
    framework: str
    correlation_hash: str

    def __post_init__(self) -> None:
        required_strings = [
            ("record_id", self.record_id),
            ("system_id", self.system_id),
            ("provider_id", self.provider_id),
            ("system_capabilities", self.system_capabilities),
            ("system_limitations", self.system_limitations),
            ("decision_explanation_reference", self.decision_explanation_reference),
            ("appropriate_use_conditions", self.appropriate_use_conditions),
            ("known_misuse_scenarios", self.known_misuse_scenarios),
            ("human_oversight_measures", self.human_oversight_measures),
            ("output_interpretation_guide", self.output_interpretation_guide),
            ("manufacturer_contact", self.manufacturer_contact),
        ]
        for field_name, value in required_strings:
            if value is None or not str(value).strip():
                raise ValueError(
                    f"TransparencyDisclosure field '{field_name}' is required and must be non-empty; "
                    f"got {value!r}"
                )


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

@dataclass
class TransparencyDisclosureBuilder:
    """
    Step-builder for constructing a TransparencyDisclosure.

    All fields must be set before build() is called.
    """

    _system_id: str = ""
    _provider_id: str = ""
    _system_capabilities: str = ""
    _system_limitations: str = ""
    _decision_explanation_reference: str = ""
    _appropriate_use_conditions: str = ""
    _known_misuse_scenarios: str = ""
    _human_oversight_measures: str = ""
    _output_interpretation_guide: str = ""
    _manufacturer_contact: str = ""

    def system(self, system_id: str, provider_id: str) -> "TransparencyDisclosureBuilder":
        self._system_id = system_id
        self._provider_id = provider_id
        return self

    def capabilities(self, value: str) -> "TransparencyDisclosureBuilder":
        self._system_capabilities = value
        return self

    def limitations(self, value: str) -> "TransparencyDisclosureBuilder":
        self._system_limitations = value
        return self

    def decision_explanation_reference(self, value: str) -> "TransparencyDisclosureBuilder":
        self._decision_explanation_reference = value
        return self

    def appropriate_use_conditions(self, value: str) -> "TransparencyDisclosureBuilder":
        self._appropriate_use_conditions = value
        return self

    def known_misuse_scenarios(self, value: str) -> "TransparencyDisclosureBuilder":
        self._known_misuse_scenarios = value
        return self

    def human_oversight_measures(self, value: str) -> "TransparencyDisclosureBuilder":
        self._human_oversight_measures = value
        return self

    def output_interpretation_guide(self, value: str) -> "TransparencyDisclosureBuilder":
        self._output_interpretation_guide = value
        return self

    def manufacturer_contact(self, value: str) -> "TransparencyDisclosureBuilder":
        self._manufacturer_contact = value
        return self

    def build(
        self,
        *,
        jurisdiction: str = "EU",
        framework: str = "EU_AI_ACT",
        now_fn: Optional[callable] = None,
        record_id_fn: Optional[callable] = None,
    ) -> TransparencyDisclosure:
        """
        Build the frozen TransparencyDisclosure.

        Parameters
        ----------
        jurisdiction:
            Jurisdiction identifier (default "EU").
        framework:
            Compliance framework (default "EU_AI_ACT").
        now_fn:
            Override for testing.
        record_id_fn:
            Override for testing.

        Returns
        -------
        TransparencyDisclosure
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(tz=timezone.utc).isoformat())
        _new_id = record_id_fn if record_id_fn is not None else (lambda: str(uuid.uuid4()))

        signable_content = self._assemble_signable_content()
        correlation_hash = hashlib.sha256(signable_content.encode("utf-8")).hexdigest()

        return TransparencyDisclosure(
            record_id=_new_id(),
            system_id=self._system_id,
            provider_id=self._provider_id,
            system_capabilities=self._system_capabilities,
            system_limitations=self._system_limitations,
            decision_explanation_reference=self._decision_explanation_reference,
            appropriate_use_conditions=self._appropriate_use_conditions,
            known_misuse_scenarios=self._known_misuse_scenarios,
            human_oversight_measures=self._human_oversight_measures,
            output_interpretation_guide=self._output_interpretation_guide,
            manufacturer_contact=self._manufacturer_contact,
            timestamp=_now(),
            jurisdiction=jurisdiction,
            framework=framework,
            correlation_hash=correlation_hash,
        )

    def _assemble_signable_content(self) -> str:
        return "|".join([
            self._system_id,
            self._system_capabilities,
            self._system_limitations,
            self._decision_explanation_reference,
            self._appropriate_use_conditions,
            self._known_misuse_scenarios,
            self._human_oversight_measures,
            self._output_interpretation_guide,
        ])


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

__all__ = [
    "TransparencyDisclosure",
    "TransparencyDisclosureBuilder",
]
