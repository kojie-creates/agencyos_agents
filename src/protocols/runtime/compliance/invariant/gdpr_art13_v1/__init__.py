"""
GDPR Art 13-14 Transparency Enforcement Engine — WQ-UNI-400.

Module: runtime.compliance.invariant.gdpr_art13_v1

This module implements the GDPR Art 13-14 Transparency Enforcement Engine,
providing:
  1. Privacy Notice Delivery Tracker (NoticeDeliveryRecord)
  2. Layered Notice Support (Layer1Notice / Layer2Notice)
  3. Art 13 vs Art 14 Scope Differentiator (ArtScopeClassifier)
  4. Transparency Label Generation (TransparencyLabel)
  5. Consent Record (ConsentRecord / ConsentRecordAnnotation)

EVF instrument: gdpr-art13-v1

Regulatory basis:
  - GDPR Art 13 — information to be provided where personal data are collected from the data subject
  - GDPR Art 14 — information to be provided where personal data have not been obtained from the data subject
  - GDPR Art 20 — right to data portability
"""

from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.schema import (
    NoticeDeliveryRecord,
    LayeredNotice,
    Layer1Notice,
    Layer2Notice,
    ArtScopeResult,
    TransparencyLabel,
    MachineReadableLabel,
    HumanReadableLabel,
    ConsentRecord,
    ConsentRecordAnnotation,
    EnforcementResult,
    IntakeEvent,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.scope_classifier import (
    ArtScopeClassifier,
    DATA_SOURCE_DIRECT_FROM_SUBJECT,
    DATA_SOURCE_THIRD_PARTY,
    DATA_SOURCE_PUBLICLY_AVAILABLE,
    DATA_SOURCE_DERIVED,
    DATA_SOURCE_INFERRED,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.notice_tracker import (
    NoticeTracker,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.layered_notice import (
    LayeredNoticeResolver,
    LayeredNoticeError,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.transparency_label import (
    TransparencyLabelGenerator,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.consent_record import (
    ConsentRecordManager,
    ConsentRecordError,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.conditions import (
    GdprArt13Conditions,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.enforcement_gate import (
    GdprArt13EnforcementGate,
)
from src.protocols.runtime.compliance.invariant.gdpr_art13_v1.engine import (
    GdprArt13Engine,
)

__all__ = [
    # Schema
    "NoticeDeliveryRecord",
    "LayeredNotice",
    "Layer1Notice",
    "Layer2Notice",
    "ArtScopeResult",
    "TransparencyLabel",
    "MachineReadableLabel",
    "HumanReadableLabel",
    "ConsentRecord",
    "ConsentRecordAnnotation",
    "EnforcementResult",
    "IntakeEvent",
    # Scope classifier
    "ArtScopeClassifier",
    "DATA_SOURCE_DIRECT_FROM_SUBJECT",
    "DATA_SOURCE_THIRD_PARTY",
    "DATA_SOURCE_PUBLICLY_AVAILABLE",
    "DATA_SOURCE_DERIVED",
    "DATA_SOURCE_INFERRED",
    # Notice tracker
    "NoticeTracker",
    # Layered notice
    "LayeredNoticeResolver",
    "LayeredNoticeError",
    # Transparency label
    "TransparencyLabelGenerator",
    # Consent record
    "ConsentRecordManager",
    "ConsentRecordError",
    # Conditions
    "GdprArt13Conditions",
    # Enforcement gate
    "GdprArt13EnforcementGate",
    # Engine
    "GdprArt13Engine",
]
