"""
GDPR Art 13-14 Conditions — WQ-UNI-400.

EVF condition definitions for the Art 13-14 transparency enforcement gate.

Conditions:
  scope_classification_made: Every intake event has an ArtScopeResult.
  layered_notice_served: Every subject received Layer 1 before processing begins.
  source_attribution_present: Art 14 records carry non-null source_attribution.
  consent_record_created: Every notice served has a corresponding ConsentRecord.
  label_generated: Every acknowledged notice has a TransparencyLabel.

Regulatory basis:
  - GDPR Art 13(1): information to be provided at time of collection
  - GDPR Art 14(1): information to be provided when data not from subject
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
        NoticeDeliveryRecord,
        ArtScopeResult,
        ConsentRecord,
        TransparencyLabel,
    )
    from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.scope_classifier import ArtScopeClassifier


# ---------------------------------------------------------------------------
# GdprArt13Conditions
# ---------------------------------------------------------------------------

class GdprArt13Conditions:
    """
    Static condition methods for GDPR Art 13-14 transparency enforcement.

    These conditions are evaluated by the enforcement gate to determine
    whether processing may proceed or must be blocked.
    """

    @staticmethod
    def scope_classification_made(intake_event) -> bool:
        """
        Every intake event has an ArtScopeResult.

        Returns True if the intake event has an art_scope_result attribute
        that is not None.
        """
        return hasattr(intake_event, 'art_scope_result') and intake_event.art_scope_result is not None

    @staticmethod
    def layered_notice_served(notice_record) -> bool:
        """
        Every subject received Layer 1 (short form) before processing begins.

        Returns True if:
          - delivery_format is "short_form" or "both"
          - acknowledgment_event is True
        """
        if notice_record is None:
            return False
        return (
            notice_record.delivery_format in ("short_form", "both")
            and notice_record.acknowledgment_event is True
        )

    @staticmethod
    def source_attribution_present(record) -> bool:
        """
        Art 14 records carry non-null source_attribution.

        Art 13 records always satisfy this condition.
        Art 14 records require non-null source_attribution.
        """
        if record is None:
            return False
        if record.art_scope == "art_13":
            return True
        return record.source_attribution is not None

    @staticmethod
    def consent_record_created(consent_record) -> bool:
        """
        Every notice served has a corresponding ConsentRecord.

        Returns True if the consent_record is not None.
        """
        return consent_record is not None

    @staticmethod
    def label_generated(label) -> bool:
        """
        Every acknowledged notice has a TransparencyLabel.

        Returns True if the label is not None.
        """
        return label is not None

    @staticmethod
    def is_art13(record) -> bool:
        """Return True if the record is under Art 13 scope."""
        return record.art_scope == "art_13"

    @staticmethod
    def is_art14(record) -> bool:
        """Return True if the record is under Art 14 scope."""
        return record.art_scope == "art_14"
