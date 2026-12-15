"""
Art 13 vs Art 14 Scope Differentiator — WQ-UNI-400.

Stateless classifier that determines whether GDPR Art 13 or Art 14 applies
to a given data collection event based on the data source classification.

Decision table:
  direct_from_subject   -> Art 13, no source attribution required
  third_party_source    -> Art 14, source_attribution required
  publicly_available    -> Art 14, source_attribution with public source description
  derived               -> Art 14, source_attribution = "derived from subject data"
  inferred              -> Art 14, source_attribution = "inferred/profiled from subject data"

Regulatory basis:
  - GDPR Art 13: data collected directly from the data subject
  - GDPR Art 14: data not obtained from the data subject
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    ArtScopeResult,
    new_uuid,
    now_iso,
)


# ---------------------------------------------------------------------------
# Data source constants
# ---------------------------------------------------------------------------

DATA_SOURCE_DIRECT_FROM_SUBJECT = "direct_from_subject"
DATA_SOURCE_THIRD_PARTY = "third_party_source"
DATA_SOURCE_PUBLICLY_AVAILABLE = "publicly_available"
DATA_SOURCE_DERIVED = "derived"
DATA_SOURCE_INFERRED = "inferred"

_VALID_DATA_SOURCES = {
    DATA_SOURCE_DIRECT_FROM_SUBJECT,
    DATA_SOURCE_THIRD_PARTY,
    DATA_SOURCE_PUBLICLY_AVAILABLE,
    DATA_SOURCE_DERIVED,
    DATA_SOURCE_INFERRED,
}


# ---------------------------------------------------------------------------
# Default attribution map
# ---------------------------------------------------------------------------

_SOURCE_ATTRIBUTION_DEFAULTS = {
    DATA_SOURCE_DIRECT_FROM_SUBJECT: None,
    DATA_SOURCE_THIRD_PARTY: "third-party source",
    DATA_SOURCE_PUBLICLY_AVAILABLE: "publicly available source",
    DATA_SOURCE_DERIVED: "derived from subject data",
    DATA_SOURCE_INFERRED: "inferred/profiled from subject data",
}


# ---------------------------------------------------------------------------
# ArtScopeClassifier
# ---------------------------------------------------------------------------

class ArtScopeClassifier:
    """
    Stateless Art 13 vs Art 14 scope classifier.

    Same input always yields same output. No side effects.
    Decision hash provides audit trail.

    Usage:
        classifier = ArtScopeClassifier()
        result = classifier.classify("direct_from_subject")
        # result.article == "art_13"
    """

    def classify(self, data_source: str) -> ArtScopeResult:
        """
        Classify the data source and return an ArtScopeResult.

        Parameters
        ----------
        data_source:
            One of the five data source classification strings:
              "direct_from_subject"
              "third_party_source"
              "publicly_available"
              "derived"
              "inferred"

        Returns
        -------
        ArtScopeResult
            article: "art_13" | "art_14"
            source_required: True for Art 14
            source_attribution_default: Default attribution label or None
            decision_hash: SHA-256 of inputs for audit trail
            classification_timestamp: ISO 8601 UTC

        Raises
        ------
        ValueError
            If data_source is not a recognized classification string.
        """
        if data_source not in _VALID_DATA_SOURCES:
            raise ValueError(
                f"Unknown data_source classification: {data_source!r}. "
                f"Expected one of: {sorted(_VALID_DATA_SOURCES)}"
            )

        article = "art_13" if data_source == DATA_SOURCE_DIRECT_FROM_SUBJECT else "art_14"
        source_required = article == "art_14"
        source_attribution_default = _SOURCE_ATTRIBUTION_DEFAULTS.get(data_source)

        decision_hash = self._compute_hash(data_source, article)
        classification_timestamp = now_iso()

        return ArtScopeResult(
            article=article,
            source_required=source_required,
            source_attribution_default=source_attribution_default,
            decision_hash=decision_hash,
            classification_timestamp=classification_timestamp,
        )

    @staticmethod
    def _compute_hash(data_source: str, article: str) -> str:
        """Compute SHA-256 hash of the classification decision for audit trail."""
        signable = f"{data_source}|{article}"
        return hashlib.sha256(signable.encode("utf-8")).hexdigest()

    def classify_with_attribution(
        self,
        data_source: str,
        source_attribution: str | None = None,
    ) -> ArtScopeResult:
        """
        Classify with explicit source attribution (optional for Art 13).

        For Art 14 classifications, if source_attribution is not provided,
        the default from _SOURCE_ATTRIBUTION_DEFAULTS is used.

        Parameters
        ----------
        data_source:
            One of the five data source classification strings.
        source_attribution:
            Explicit source attribution string. If None for Art 14,
            the default attribution is used.

        Returns
        -------
        ArtScopeResult
        """
        result = self.classify(data_source)

        if result.article == "art_14" and source_attribution is None:
            source_attribution = result.source_attribution_default

        # Return a new result with the explicit attribution if provided
        if source_attribution is not None and result.article == "art_14":
            return ArtScopeResult(
                article=result.article,
                source_required=result.source_required,
                source_attribution_default=source_attribution,
                decision_hash=result.decision_hash,
                classification_timestamp=result.classification_timestamp,
            )

        return result
