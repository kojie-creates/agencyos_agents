"""
Transparency Label Generation — WQ-UNI-400.

Generates machine-readable and human-readable transparency labels
from notice delivery records, layered notices, and consent records.

Machine-readable labels are PRISM-parseable JSON with fixed schemas.
Human-readable labels are natural language summaries.

Label generation is required for every NoticeDeliveryRecord with
acknowledgment_event == True.

Regulatory basis:
  - GDPR Art 13(1): information requirements for direct collection
  - GDPR Art 14(1): information requirements for third-party collection
  - GDPR Art 20: right to data portability
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    TransparencyLabel,
    MachineReadableLabel,
    HumanReadableLabel,
    NoticeDeliveryRecord,
    Layer1Notice,
    ConsentRecord,
    new_uuid,
    now_iso,
)


# ---------------------------------------------------------------------------
# TransparencyLabelGenerator
# ---------------------------------------------------------------------------

class TransparencyLabelGenerator:
    """
    Generates transparency labels from notice delivery, layered notice, and consent records.

    Combines the notice delivery record, Layer 1 notice, and consent record
    into a TransparencyLabel with both machine-readable and human-readable forms.

    Usage:
        generator = TransparencyLabelGenerator()
        label = generator.generate(
            notice_record=notice_record,
            layer1=layer1,
            consent_record=consent_record,
            processing_activity_id="pa-001",
        )
    """

    def generate(
        self,
        notice_record: NoticeDeliveryRecord,
        layer1: Layer1Notice,
        consent_record: ConsentRecord,
        processing_activity_id: str,
        *,
        label_id_fn=None,
        now_fn=None,
    ) -> TransparencyLabel:
        """
        Generate a TransparencyLabel from notice, layer1, and consent records.

        Parameters
        ----------
        notice_record:
            The notice delivery record (must have acknowledgment_event=True).
        layer1:
            The Layer 1 short form notice.
        consent_record:
            The consent record.
        processing_activity_id:
            Identifier of the associated processing activity.
        label_id_fn:
            Override for testing.
        now_fn:
            Override for testing.

        Returns
        -------
        TransparencyLabel
            Composite label with machine_readable and human_readable components.

        Raises
        ------
        ValueError
            If notice_record.acknowledgment_event is not True.
        """
        if not notice_record.acknowledgment_event:
            raise ValueError(
                "TransparencyLabel can only be generated for acknowledged notices. "
                "notice_record.acknowledgment_event must be True."
            )

        _new_id = label_id_fn if label_id_fn is not None else new_uuid
        _now = now_fn if now_fn is not None else now_iso

        # Build machine-readable label
        machine_readable = MachineReadableLabel(
            what_collected=self._extract_what_collected(layer1),
            why_purpose=layer1.purpose_of_processing,
            why_lawful_basis=layer1.lawful_basis,
            retention=layer1.retention_period_or_criteria,
            recipients=self._extract_recipients(layer1.recipients_category),
            rights=self._extract_rights(layer1.data_subject_rights),
            complaint_how=layer1.right_to_lodge_complaint,
            third_country_transfer=layer1.third_country_transfer_intent,
        )

        # Build human-readable label
        human_readable = HumanReadableLabel(
            what_collected=self._summarize_what_collected(layer1),
            why_purpose=layer1.purpose_of_processing,
            lawful_basis=layer1.lawful_basis,
            retention=layer1.retention_period_or_criteria,
            recipients=layer1.recipients_category,
            rights=layer1.data_subject_rights,
            complaint_how=layer1.right_to_lodge_complaint,
            third_country_transfer=layer1.third_country_transfer_intent,
        )

        return TransparencyLabel(
            label_id=_new_id(),
            processing_activity_id=processing_activity_id,
            machine_readable=machine_readable,
            human_readable=human_readable,
            generated_at=_now(),
        )

    @staticmethod
    def _extract_what_collected(layer1: Layer1Notice) -> list[str]:
        """
        Extract data categories from Layer1Notice purpose description.

        Returns a list of data categories mentioned in the purpose field.
        In a full implementation, this would parse structured purpose data.
        """
        # For PRISM parseability, we encode purpose as a structured list
        # In practice, purpose_of_processing would be structured data
        # For now, we extract categories from the purpose text
        purpose_lower = layer1.purpose_of_processing.lower()
        categories = []

        # Simple keyword-based extraction
        if "personal" in purpose_lower or "identity" in purpose_lower:
            categories.append("personal_identity_data")
        if "contact" in purpose_lower or "address" in purpose_lower:
            categories.append("contact_data")
        if "financial" in purpose_lower or "payment" in purpose_lower:
            categories.append("financial_data")
        if "behavior" in purpose_lower or "usage" in purpose_lower:
            categories.append("behavioral_data")
        if "technical" in purpose_lower or "device" in purpose_lower:
            categories.append("technical_data")
        if "health" in purpose_lower or "medical" in purpose_lower:
            categories.append("health_data")
        if "biometric" in purpose_lower or "facial" in purpose_lower:
            categories.append("biometric_data")
        if "genetic" in purpose_lower:
            categories.append("genetic_data")
        if "location" in purpose_lower or "gps" in purpose_lower:
            categories.append("location_data")

        # If no specific categories found, use a general category
        if not categories:
            categories.append("personal_data")

        return categories

    @staticmethod
    def _extract_recipients(recipients_category: str) -> list[str]:
        """
        Extract recipient categories from the recipients text.

        Returns a list of recipient categories.
        """
        recipients_lower = recipients_category.lower()
        recipients = []

        if "controller" in recipients_lower:
            recipients.append("data_controller")
        if "processor" in recipients_lower or "processors" in recipients_lower:
            recipients.append("data_processor")
        if "third party" in recipients_lower or "third-party" in recipients_lower:
            recipients.append("third_party")
        if "public" in recipients_lower or "government" in recipients_lower:
            recipients.append("public_authority")
        if "none" in recipients_lower or "not shared" in recipients_lower:
            recipients.append("no_recipients")
        if "affiliates" in recipients_lower or "group" in recipients_lower:
            recipients.append("affiliated_entities")

        if not recipients:
            recipients.append("other_recipients")

        return recipients

    @staticmethod
    def _extract_rights(data_subject_rights: str) -> list[str]:
        """
        Extract enumerated Art 15-22 rights from the rights text.

        Returns a list of right identifiers.
        """
        rights_lower = data_subject_rights.lower()
        rights = []

        # Art 15 - Right of access
        if "access" in rights_lower or "art 15" in rights_lower:
            rights.append("art15_right_of_access")

        # Art 16 - Right to rectification
        if "rectification" in rights_lower or "correct" in rights_lower or "art 16" in rights_lower:
            rights.append("art16_right_to_rectification")

        # Art 17 - Right to erasure ("right to be forgotten")
        if "erasure" in rights_lower or "forgotten" in rights_lower or "deletion" in rights_lower or "art 17" in rights_lower:
            rights.append("art17_right_to_erasure")

        # Art 18 - Right to restriction of processing
        if "restriction" in rights_lower or "restrict" in rights_lower or "art 18" in rights_lower:
            rights.append("art18_right_to_restriction")

        # Art 20 - Right to data portability
        if "portability" in rights_lower or "portable" in rights_lower or "art 20" in rights_lower:
            rights.append("art20_right_to_portability")

        # Art 21 - Right to object
        if "objection" in rights_lower or "object" in rights_lower or "art 21" in rights_lower:
            rights.append("art21_right_to_object")

        # Art 22 - Automated decision-making / profiling
        if "automated" in rights_lower or "profiling" in rights_lower or "art 22" in rights_lower:
            rights.append("art22_automated_decision")

        return rights

    @staticmethod
    def _summarize_what_collected(layer1: Layer1Notice) -> str:
        """
        Generate a natural language summary of data collected.

        Returns a human-readable string describing what data is collected.
        """
        purpose = layer1.purpose_of_processing
        # Simple summarization - in practice this could be more sophisticated
        return f"Data collected for the purpose of: {purpose}"
