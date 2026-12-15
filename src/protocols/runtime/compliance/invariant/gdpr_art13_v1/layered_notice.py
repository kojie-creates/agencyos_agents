"""
Layered Notice Support — WQ-UNI-400.

Layer 1 (short form) and Layer 2 (full policy) notice management.
Provides completeness validation before notice_served gate is opened.

Completeness criteria:
  - art_scope == "art_13": all 7 Art 13(1) elements present and non-empty
  - art_scope == "art_14": all 8 Art 14(1) elements present and non-empty
  - No element contains a placeholder or deferral string
  - right_to_withdraw_consent is present for consent-based lawful basis

Regulatory basis:
  - GDPR Art 13(1)(a)-(f): minimum information for direct collection
  - GDPR Art 14(1)(a)-(f): minimum information when data not from subject
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    LayeredNotice,
    Layer1Notice,
    Layer2Notice,
    new_uuid,
)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class LayeredNoticeError(Exception):
    """Raised when layered notice validation or resolution fails."""
    pass


# ---------------------------------------------------------------------------
# LayeredNoticeResolver
# ---------------------------------------------------------------------------

class LayeredNoticeResolver:
    """
    Resolves and validates layered notices for Art 13-14 compliance.

    Provides notice version resolution and completeness validation
    before the notice_served gate is opened.

    Usage:
        resolver = LayeredNoticeResolver()
        resolver.register_notice(notice_id="n-001", version="v1", art_scope="art_13", layer1=layer1, layer2=layer2)
        resolved = resolver.resolve(notice_id="n-001", version="v1", art_scope="art_13")
    """

    def __init__(self) -> None:
        self._notices: dict[str, dict[str, LayeredNotice]] = {}  # notice_id -> version -> LayeredNotice

    def register_notice(
        self,
        notice_id: str,
        version: str,
        art_scope: str,
        layer1: Layer1Notice,
        layer2: Layer2Notice | None = None,
    ) -> LayeredNotice:
        """
        Register a layered notice for later resolution.

        Parameters
        ----------
        notice_id:
            Unique identifier for the notice.
        version:
            Version string.
        art_scope:
            "art_13" | "art_14" | "both"
        layer1:
            Layer 1 short form.
        layer2:
            Layer 2 full policy reference or None.

        Returns
        -------
        LayeredNotice
            The registered notice.

        Raises
        ------
        LayeredNoticeError
            If layer1 is not complete for the declared art_scope.
        """
        if notice_id not in self._notices:
            self._notices[notice_id] = {}

        # Validate completeness before registering
        if art_scope == "art_14":
            if not layer1.is_complete_for_art14():
                raise LayeredNoticeError(
                    "Layer 1 is not complete for Art 14: all 8 Art 14(1) elements "
                    "must be present and non-empty, including source_of_data"
                )
        elif art_scope in ("art_13", "both"):
            if not layer1.is_complete_for_art13():
                raise LayeredNoticeError(
                    "Layer 1 is not complete for Art 13: all 7 Art 13(1) elements "
                    "must be present and non-empty"
                )

        notice = LayeredNotice(
            notice_id=notice_id,
            version=version,
            art_scope=art_scope,
            layer1=layer1,
            layer2=layer2,
        )
        self._notices[notice_id][version] = notice
        return notice

    def resolve(
        self,
        notice_id: str,
        version: str,
        art_scope: str,
    ) -> LayeredNotice:
        """
        Resolve a layered notice by notice_id, version, and art_scope.

        Parameters
        ----------
        notice_id:
            The notice identifier.
        version:
            The notice version.
        art_scope:
            "art_13" | "art_14"

        Returns
        -------
        LayeredNotice

        Raises
        ------
        LayeredNoticeError
            If the notice is not found or completeness validation fails.
        """
        if notice_id not in self._notices:
            raise LayeredNoticeError(f"No notice found with notice_id={notice_id!r}")

        versions = self._notices[notice_id]
        if version not in versions:
            raise LayeredNoticeError(
                f"No notice version {version!r} found for notice_id={notice_id!r}. "
                f"Available versions: {sorted(versions.keys())}"
            )

        notice = versions[version]

        # Validate completeness for the requested art_scope
        if art_scope == "art_14":
            if not notice.layer1.is_complete_for_art14():
                raise LayeredNoticeError(
                    "Layer 1 is not complete for Art 14 at resolution time"
                )
        else:
            if not notice.layer1.is_complete_for_art13():
                raise LayeredNoticeError(
                    "Layer 1 is not complete for Art 13 at resolution time"
                )

        return notice

    def exists(self, notice_id: str, version: str) -> bool:
        """Check if a notice version exists."""
        return notice_id in self._notices and version in self._notices[notice_id]

    def get_registered_versions(self, notice_id: str) -> list[str]:
        """Get all registered versions for a notice_id."""
        if notice_id not in self._notices:
            return []
        return sorted(self._notices[notice_id].keys())


def build_layer1(
    *,
    controller_identity: str,
    controller_contact: str,
    purpose_of_processing: str,
    lawful_basis: str,
    recipients_category: str,
    retention_period_or_criteria: str,
    data_subject_rights: str,
    right_to_withdraw_consent: str,
    right_to_lodge_complaint: str,
    third_country_transfer_intent: str | None = None,
    source_of_data: str | None = None,
) -> Layer1Notice:
    """
    Convenience builder for Layer1Notice.

    Parameters
    ----------
    All Layer1Notice fields.

    Returns
    -------
    Layer1Notice
    """
    return Layer1Notice(
        controller_identity=controller_identity,
        controller_contact=controller_contact,
        purpose_of_processing=purpose_of_processing,
        lawful_basis=lawful_basis,
        recipients_category=recipients_category,
        retention_period_or_criteria=retention_period_or_criteria,
        data_subject_rights=data_subject_rights,
        right_to_withdraw_consent=right_to_withdraw_consent,
        right_to_lodge_complaint=right_to_lodge_complaint,
        third_country_transfer_intent=third_country_transfer_intent,
        source_of_data=source_of_data,
    )


def build_layer2(
    *,
    full_policy_text: str | None = None,
    full_policy_url: str | None = None,
    version_of_layer1_applied: str,
) -> Layer2Notice:
    """
    Convenience builder for Layer2Notice.

    Parameters
    ----------
    All Layer2Notice fields (full_policy_text or full_policy_url required).

    Returns
    -------
    Layer2Notice
    """
    return Layer2Notice(
        full_policy_text=full_policy_text,
        full_policy_url=full_policy_url,
        version_of_layer1_applied=version_of_layer1_applied,
    )
