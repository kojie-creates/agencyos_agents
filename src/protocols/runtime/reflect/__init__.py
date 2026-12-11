"""runtime/reflect — drift detection, reviewer monitoring, and trust calibration
per lifecycle steps 29—31.

Reflect reads Witness output and produces trust/ drift artefacts for downstream
consumption.  Asymmetric coupling: Reflect reads from Witness, never writes back
to Witness / Enforce / EVF / PRISM.  Jester operates asynchronously and never
blocks runtime gates.
"""

from src.protocols.runtime.reflect.reader import WitnessStreamReader
from src.protocols.runtime.reflect.drift_detector import Detector
from src.protocols.runtime.reflect.reviewer_monitor import ReviewerMonitor
from src.protocols.runtime.reflect.trust_calibration import TrustCalibrator
from src.protocols.runtime.reflect.incident_review import IncidentReview
from src.protocols.runtime.reflect.policy_feedback import PolicyFeedbackLoop
from src.protocols.runtime.reflect.model_refresh import ModelRefreshGovernance
from src.protocols.runtime.reflect.intelligence import IntelligenceLayer
from src.protocols.runtime.reflect.jester_loop import JesterLoop
from src.protocols.runtime.reflect.agent_registry import AgentRegistry
from src.protocols.runtime.reflect import api
from src.protocols.runtime.reflect.config import (
    VIOLATION_DECAY_FACTOR,
    SUCCESS_INCREMENT_FACTOR,
    TRUST_WINDOW_DAYS,
    DRIFT_DIMENSIONS,
    REVIEWER_DIMENSIONS,
    DRIFT_SEVERITY_THRESHOLD,
)
from src.protocols.runtime.reflect.models import (
    TrustScore,
    DriftSignal,
    ReviewerDriftSignal,
    IncidentRetrospective,
    PolicyFeedback,
    ModelRefreshGovernanceEvent,
    IntelligencePattern,
)
from src.protocols.runtime.reflect.witness_bridge import emit_reflect_event

__all__ = [
    "WitnessStreamReader",
    "Detector",
    "ReviewerMonitor",
    "TrustCalibrator",
    "IncidentReview",
    "PolicyFeedbackLoop",
    "ModelRefreshGovernance",
    "IntelligenceLayer",
    "JesterLoop",
    "AgentRegistry",
    "api",
    "VIOLATION_DECAY_FACTOR",
    "SUCCESS_INCREMENT_FACTOR",
    "TRUST_WINDOW_DAYS",
    "DRIFT_DIMENSIONS",
    "REVIEWER_DIMENSIONS",
    "DRIFT_SEVERITY_THRESHOLD",
    "TrustScore",
    "DriftSignal",
    "ReviewerDriftSignal",
    "IncidentRetrospective",
    "PolicyFeedback",
    "ModelRefreshGovernanceEvent",
    "IntelligencePattern",
    "emit_reflect_event",
]
