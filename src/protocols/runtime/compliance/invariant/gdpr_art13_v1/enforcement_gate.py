"""
GDPR Art 13-14 Enforcement Gate — WQ-UNI-400.

Orchestrates all 5 components at intake to produce an EnforcementResult.
Evaluates stop conditions and blocks processing when conditions are not met.

Gate passes when:
  1. scope_classification_made == True
  2. layered_notice_served == True (acknowledgment required before processing)
  3. source_attribution_present == True (for Art 14)
  4. consent_record_created == True
  5. label_generated == True

Gate blocks if any condition fails. Block produces a transparency_violation record.

Regulatory basis:
  - GDPR Art 13(1): information to be provided at time of collection
  - GDPR Art 14(1): information to be provided when data not from subject
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    EnforcementResult,
    IntakeEvent,
    NoticeDeliveryRecord,
    ArtScopeResult,
    ConsentRecord,
    TransparencyLabel,
    new_uuid,
    now_iso,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.scope_classifier import ArtScopeClassifier
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.notice_tracker import NoticeTracker
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.layered_notice import LayeredNoticeResolver
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.transparency_label import TransparencyLabelGenerator
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.consent_record import ConsentRecordManager
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.conditions import GdprArt13Conditions


# ---------------------------------------------------------------------------
# Violation record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TransparencyViolation:
    """
    Record of a transparency condition failure.

    Produced when the enforcement gate blocks processing.
    """
    violation_id: str
    condition_name: str
    detail: str
    subject_id: str
    processing_activity_id: str
    occurred_at: str


# ---------------------------------------------------------------------------
# GdprArt13EnforcementGate
# ---------------------------------------------------------------------------

class GdprArt13EnforcementGate:
    """
    GDPR Art 13-14 transparency enforcement gate.

    Orchestrates the 5-component pipeline and evaluates stop conditions.
    Deterministic: same input always yields same output.

    Usage:
        gate = GdprArt13EnforcementGate()
        result = gate.evaluate(intake_event)
        if result.passed:
            # processing may proceed
        else:
            # processing is blocked
    """

    def __init__(
        self,
        notice_tracker: NoticeTracker | None = None,
        layered_notice_resolver: LayeredNoticeResolver | None = None,
        consent_manager: ConsentRecordManager | None = None,
        label_generator: TransparencyLabelGenerator | None = None,
    ) -> None:
        self._notice_tracker = notice_tracker or NoticeTracker()
        self._resolver = layered_notice_resolver or LayeredNoticeResolver()
        self._consent_manager = consent_manager or ConsentRecordManager()
        self._label_generator = label_generator or TransparencyLabelGenerator()
        self._classifier = ArtScopeClassifier()

    def evaluate(self, intake_event: IntakeEvent) -> EnforcementResult:
        """
        Evaluate an intake event against the Art 13-14 enforcement gate.

        Parameters
        ----------
        intake_event:
            The data collection event to evaluate.

        Returns
        -------
        EnforcementResult
            decision: "pass" | "block"
            blockers: list of condition failures
            records: dict of all produced records
        """
        blockers: list[str] = []
        records: dict = {}

        gate_timestamp = now_iso()

        # Step 1: Classify scope
        art_scope_result = self._classifier.classify(intake_event.data_source)

        # Attach the scope result to a copy of the event for condition checking
        # We use a simple approach: store it in records dict
        records["art_scope_result"] = art_scope_result

        # Check condition 1: scope_classification_made
        if not GdprArt13Conditions.scope_classification_made(intake_event):
            blockers.append("scope_classification_not_made")

        # For Art 14, we need to use the provided source_attribution or the default
        source_attribution = intake_event.source_attribution
        if source_attribution is None and art_scope_result.article == "art_14":
            source_attribution = art_scope_result.source_attribution_default

        # Step 2: Layered notice validation
        # We need to check if the notice was properly served and acknowledged
        # For this, we look at the notice tracker records
        notice_record = self._notice_tracker.get_latest_record(
            subject_id=intake_event.subject_id,
        )

        # If no notice record exists yet, this is a new intake - we need to create one
        if notice_record is None:
            # This is a new notice serving event
            # Check that we have a registered notice for this scope
            notice_id = intake_event.processing_activity_id
            notice_version = "v1"  # Default version

            try:
                layered_notice = self._resolver.resolve(
                    notice_id=notice_id,
                    version=notice_version,
                    art_scope=art_scope_result.article,
                )
                records["layered_notice"] = layered_notice

                # Check condition 2: layered_notice_served
                if not GdprArt13Conditions.layered_notice_served(notice_record) if notice_record else True:
                    # The notice hasn't been acknowledged yet
                    blockers.append("layered_notice_not_served")

            except Exception:
                # No registered notice found - this is a pre-notice intake
                blockers.append("layered_notice_not_served")
        else:
            records["notice_record"] = notice_record

            # Check condition 2: layered_notice_served
            if not GdprArt13Conditions.layered_notice_served(notice_record):
                blockers.append("layered_notice_not_served")

        # Check condition 3: source_attribution_present
        if art_scope_result.article == "art_14":
            # For Art 14, we need source attribution
            if source_attribution is None:
                blockers.append("source_attribution_missing")
        records["source_attribution"] = source_attribution

        # Step 3: Check consent record exists
        subject_consents = self._consent_manager.get_subject_records(intake_event.subject_id)
        latest_consent = subject_consents[-1] if subject_consents else None

        if latest_consent is None:
            # Create a consent record for this intake
            try:
                latest_consent = self._consent_manager.create_consent(
                    subject_id=intake_event.subject_id,
                    art_scope=art_scope_result.article,
                    notice_version_id=intake_event.processing_activity_id,
                    acknowledgment_status=notice_record.acknowledgment_event if notice_record else False,
                    processing_activity_id=intake_event.processing_activity_id,
                    lawful_basis=intake_event.lawful_basis,
                    source_attribution=source_attribution,
                )
                records["consent_record"] = latest_consent
            except Exception as e:
                blockers.append(f"consent_record_creation_failed: {e}")
        else:
            records["consent_record"] = latest_consent

        # Check condition 4: consent_record_created
        if not GdprArt13Conditions.consent_record_created(latest_consent):
            blockers.append("consent_record_missing")

        # Step 4: Generate transparency label if notice is acknowledged
        label: TransparencyLabel | None = None
        if notice_record and notice_record.acknowledgment_event and latest_consent:
            try:
                layered_notice = records.get("layered_notice")
                if layered_notice:
                    label = self._label_generator.generate(
                        notice_record=notice_record,
                        layer1=layered_notice.layer1,
                        consent_record=latest_consent,
                        processing_activity_id=intake_event.processing_activity_id,
                    )
                    records["transparency_label"] = label
            except Exception:
                # Label generation failed - this is a blocker
                blockers.append("label_generation_failed")

        # Check condition 5: label_generated
        if notice_record and notice_record.acknowledgment_event:
            if not GdprArt13Conditions.label_generated(label):
                blockers.append("transparency_label_not_generated")

        # Determine gate decision
        decision = "pass" if len(blockers) == 0 else "block"

        # If blocked, create violation records
        if decision == "block":
            violation_records = []
            for blocker in blockers:
                violation = TransparencyViolation(
                    violation_id=new_uuid(),
                    condition_name=blocker,
                    detail=f"Transparency condition not met: {blocker}",
                    subject_id=intake_event.subject_id,
                    processing_activity_id=intake_event.processing_activity_id,
                    occurred_at=gate_timestamp,
                )
                violation_records.append(violation)
            records["violations"] = violation_records

        return EnforcementResult(
            decision=decision,
            blockers=blockers,
            records=records,
            gate_timestamp=gate_timestamp,
            intake_event=intake_event,
        )

    @property
    def notice_tracker(self) -> NoticeTracker:
        """Return the notice tracker instance."""
        return self._notice_tracker

    @property
    def consent_manager(self) -> ConsentRecordManager:
        """Return the consent manager instance."""
        return self._consent_manager

    @property
    def layered_notice_resolver(self) -> LayeredNoticeResolver:
        """Return the layered notice resolver instance."""
        return self._resolver

    @property
    def label_generator(self) -> TransparencyLabelGenerator:
        """Return the label generator instance."""
        return self._label_generator

    @property
    def classifier(self) -> ArtScopeClassifier:
        """Return the scope classifier instance."""
        return self._classifier
