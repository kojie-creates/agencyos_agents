"""
GDPR Art 13-14 Engine — WQ-UNI-400.

Top-level orchestration of the Art 13-14 enforcement pipeline:
  1. Classify scope (Art 13 vs Art 14)
  2. Validate and serve layered notice
  3. Record notice delivery
  4. Create consent record
  5. Generate transparency label
  6. Evaluate enforcement gate

EVF instrument: gdpr-art13-v1

Usage:
    engine = GdprArt13Engine()
    result = engine.process(intake_event)
    # result.passed -> processing may proceed
    # result.blocked -> processing is blocked

Regulatory basis:
  - GDPR Art 13: information to be provided where data collected from subject
  - GDPR Art 14: information to be provided where data not from subject
  - GDPR Art 20: right to data portability
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    EnforcementResult,
    IntakeEvent,
    NoticeDeliveryRecord,
    ArtScopeResult,
    ConsentRecord,
    TransparencyLabel,
    LayeredNotice,
    new_uuid,
    now_iso,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.scope_classifier import ArtScopeClassifier
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.notice_tracker import NoticeTracker
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.layered_notice import (
    LayeredNoticeResolver,
    LayeredNoticeError,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.transparency_label import TransparencyLabelGenerator
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.consent_record import (
    ConsentRecordManager,
    ConsentRecordError,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.enforcement_gate import (
    GdprArt13EnforcementGate,
    TransparencyViolation,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.conditions import GdprArt13Conditions


# ---------------------------------------------------------------------------
# GdprArt13Engine
# ---------------------------------------------------------------------------

class GdprArt13Engine:
    """
    GDPR Art 13-14 Transparency Enforcement Engine.

    Top-level orchestrator that:
      1. Classifies data collection events as Art 13 or Art 14
      2. Manages layered notice serving and acknowledgment
      3. Creates immutable consent records
      4. Generates transparency labels
      5. Evaluates the enforcement gate

    Thread-safe: all internal state is stored in instance-local collections.

    Usage:
        engine = GdprArt13Engine()

        # Register a notice
        engine.register_notice(notice_id="n-001", version="v1", art_scope="art_13", layer1=layer1)

        # Process an intake event
        intake = IntakeEvent(
            event_id="evt-001",
            subject_id="sub-001",
            data_source="direct_from_subject",
            processing_activity_id="pa-001",
            lawful_basis="consent",
        )
        result = engine.process(intake)
    """

    def __init__(
        self,
        notice_tracker: Optional[NoticeTracker] = None,
        layered_notice_resolver: Optional[LayeredNoticeResolver] = None,
        consent_manager: Optional[ConsentRecordManager] = None,
        label_generator: Optional[TransparencyLabelGenerator] = None,
    ) -> None:
        self._notice_tracker = notice_tracker or NoticeTracker()
        self._resolver = layered_notice_resolver or LayeredNoticeResolver()
        self._consent_manager = consent_manager or ConsentRecordManager()
        self._label_generator = label_generator or TransparencyLabelGenerator()
        self._classifier = ArtScopeClassifier()

    def register_notice(
        self,
        notice_id: str,
        version: str,
        art_scope: str,
        layer1,  # Layer1Notice
        layer2=None,  # Layer2Notice | None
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
            Layer1Notice instance.
        layer2:
            Optional Layer2Notice instance.

        Returns
        -------
        LayeredNotice
        """
        return self._resolver.register_notice(
            notice_id=notice_id,
            version=version,
            art_scope=art_scope,
            layer1=layer1,
            layer2=layer2,
        )

    def serve_notice(
        self,
        subject_id: str,
        notice_id: str,
        notice_version: str,
        delivery_format: str = "short_form",
        art_scope: str = "art_13",
        source_attribution: Optional[str] = None,
    ) -> NoticeDeliveryRecord:
        """
        Serve a privacy notice to a data subject.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_id:
            The notice identifier to serve.
        notice_version:
            The notice version.
        delivery_format:
            "short_form" | "full_policy" | "both"
        art_scope:
            "art_13" | "art_14"
        source_attribution:
            Required for Art 14.

        Returns
        -------
        NoticeDeliveryRecord
        """
        # Resolve the notice
        layered_notice = self._resolver.resolve(
            notice_id=notice_id,
            version=notice_version,
            art_scope=art_scope,
        )

        # Record the notice delivery
        record = self._notice_tracker.record_notice_served(
            subject_id=subject_id,
            notice_version_id=notice_version,
            delivery_format=delivery_format,
            art_scope=art_scope,
            source_attribution=source_attribution,
        )

        return record

    def acknowledge_notice(
        self,
        subject_id: str,
        notice_version_id: str,
    ) -> NoticeDeliveryRecord:
        """
        Record a notice acknowledgment from a data subject.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        notice_version_id:
            The notice version that was acknowledged.

        Returns
        -------
        NoticeDeliveryRecord
            The new acknowledgment record.
        """
        return self._notice_tracker.record_notice_acknowledged(
            subject_id=subject_id,
            notice_version_id=notice_version_id,
        )

    def record_consent(
        self,
        subject_id: str,
        art_scope: str,
        notice_version_id: str,
        processing_activity_id: str,
        lawful_basis: str,
        acknowledgment_status: bool = False,
        source_attribution: Optional[str] = None,
    ) -> ConsentRecord:
        """
        Record a consent event.

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        art_scope:
            "art_13" | "art_14"
        notice_version_id:
            Version of notice served.
        processing_activity_id:
            Associated processing activity.
        lawful_basis:
            Art 6 lawful basis.
        acknowledgment_status:
            Whether subject acknowledged the notice.
        source_attribution:
            Required for Art 14.

        Returns
        -------
        ConsentRecord
        """
        return self._consent_manager.create_consent(
            subject_id=subject_id,
            art_scope=art_scope,
            notice_version_id=notice_version_id,
            acknowledgment_status=acknowledgment_status,
            processing_activity_id=processing_activity_id,
            lawful_basis=lawful_basis,
            source_attribution=source_attribution,
        )

    def generate_label(
        self,
        notice_record: NoticeDeliveryRecord,
        layer1,  # Layer1Notice
        consent_record: ConsentRecord,
        processing_activity_id: str,
    ) -> TransparencyLabel:
        """
        Generate a transparency label.

        Parameters
        ----------
        notice_record:
            The notice delivery record (must be acknowledged).
        layer1:
            The Layer1Notice instance.
        consent_record:
            The consent record.
        processing_activity_id:
            Associated processing activity.

        Returns
        -------
        TransparencyLabel
        """
        return self._label_generator.generate(
            notice_record=notice_record,
            layer1=layer1,
            consent_record=consent_record,
            processing_activity_id=processing_activity_id,
        )

    def process(self, intake_event: IntakeEvent) -> EnforcementResult:
        """
        Process a data collection intake event through the full enforcement pipeline.

        This is the main entry point for the engine. It orchestrates:
          1. Scope classification
          2. Notice serving and acknowledgment
          3. Consent recording
          4. Transparency label generation
          5. Enforcement gate evaluation

        Parameters
        ----------
        intake_event:
            The data collection event to process.

        Returns
        -------
        EnforcementResult
            decision: "pass" | "block"
            blockers: list of condition failures
            records: dict of all produced records
        """
        gate = GdprArt13EnforcementGate(
            notice_tracker=self._notice_tracker,
            layered_notice_resolver=self._resolver,
            consent_manager=self._consent_manager,
            label_generator=self._label_generator,
        )
        return gate.evaluate(intake_event)

    def process_full_pipeline(
        self,
        subject_id: str,
        data_source: str,
        processing_activity_id: str,
        lawful_basis: str,
        notice_id: str,
        notice_version: str,
        layer1,  # Layer1Notice
        layer2=None,  # Layer2Notice | None
        source_attribution: Optional[str] = None,
        delivery_format: str = "short_form",
    ) -> EnforcementResult:
        """
        Run the complete Art 13-14 compliance pipeline.

        Convenience method that:
          1. Registers the notice (if not already registered)
          2. Serves the notice
          3. Acknowledges the notice
          4. Records consent
          5. Generates transparency label
          6. Returns the enforcement result

        Parameters
        ----------
        subject_id:
            Pseudonymized subject identifier.
        data_source:
            One of: "direct_from_subject", "third_party_source", etc.
        processing_activity_id:
            Associated processing activity.
        lawful_basis:
            Art 6 lawful basis.
        notice_id:
            The notice identifier.
        notice_version:
            The notice version.
        layer1:
            Layer1Notice instance.
        layer2:
            Optional Layer2Notice instance.
        source_attribution:
            Required for Art 14.
        delivery_format:
            "short_form" | "full_policy" | "both"

        Returns
        -------
        EnforcementResult
        """
        # Determine art_scope from classifier
        art_scope_result = self._classifier.classify(data_source)
        art_scope = art_scope_result.article

        # Register the notice
        self.register_notice(
            notice_id=notice_id,
            version=notice_version,
            art_scope=art_scope,
            layer1=layer1,
            layer2=layer2,
        )

        # Serve the notice
        self.serve_notice(
            subject_id=subject_id,
            notice_id=notice_id,
            notice_version=notice_version,
            delivery_format=delivery_format,
            art_scope=art_scope,
            source_attribution=source_attribution or art_scope_result.source_attribution_default,
        )

        # Acknowledge the notice
        self.acknowledge_notice(
            subject_id=subject_id,
            notice_version_id=notice_version,
        )

        # Record consent
        consent = self.record_consent(
            subject_id=subject_id,
            art_scope=art_scope,
            notice_version_id=notice_version,
            processing_activity_id=processing_activity_id,
            lawful_basis=lawful_basis,
            acknowledgment_status=True,
            source_attribution=source_attribution or art_scope_result.source_attribution_default,
        )

        # Get the acknowledged notice record
        notice_record = self._notice_tracker.get_acknowledged_record(
            subject_id=subject_id,
            notice_version_id=notice_version,
        )

        # Generate transparency label
        label = None
        if notice_record:
            try:
                label = self.generate_label(
                    notice_record=notice_record,
                    layer1=layer1,
                    consent_record=consent,
                    processing_activity_id=processing_activity_id,
                )
            except ValueError:
                # Label generation may fail if notice wasn't acknowledged
                pass

        # Create intake event for gate evaluation
        intake = IntakeEvent(
            event_id=new_uuid(),
            subject_id=subject_id,
            data_source=data_source,
            processing_activity_id=processing_activity_id,
            lawful_basis=lawful_basis,
            source_attribution=source_attribution,
        )

        # Evaluate gate
        return self.process(intake)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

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

    @property
    def instrument_id(self) -> str:
        """EVF instrument identifier."""
        return "gdpr-art13-v1"

    @property
    def instrument_version(self) -> str:
        """EVF instrument version."""
        return "1.0"
