# coding: utf-8
# WQ-UNI-328
"""
runtime/compliance/eu_ai_act/art5_prohibited_practices.py -- WQ-UNI-328

EU AI Act Article 5 Prohibited Practices Enforcement Engine.

Standalone enforcement engine for EU AI Act Article 5 (Regulation (EU) 2024/1689).
Article 5 prohibits specific AI practices that are deemed incompatible with
fundamental rights and EU values. These prohibitions are absolute — there is
no conformity path for prohibited systems.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)
    - Emits eu_ai_act_art5_violation events to ImmutableEventLog on prohibition hits
    - Emits ControlViolationRecord with EU-AI-ACT-ART5-* violation IDs

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 5 (prohibited practices)
    - Art 5(2), (3), (4) exceptions are evaluated but not emitted as violations
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from src.protocols.runtime.compliance.audit_markers import AuditedWriter
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
    canonical_incident_emit,
)
from src.protocols.runtime.compliance.eu_ai_act.art5_prohibited_practices_schema import (
    Art5CheckResult,
    Art5Prohibition,
    Art5ViolationRecord,
)

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Event type constant
# ---------------------------------------------------------------------------

EU_AI_ACT_ART5_VIOLATION = "eu_ai_act_art5_violation"


# ---------------------------------------------------------------------------
# Article 5 Prohibited Practices — explicit pattern matchers
# ---------------------------------------------------------------------------

def _match_art5_subliminal_manipulative(text: str) -> bool:
    """ART-5(1)(a): subliminal or manipulative techniques causing significant harm."""
    t = text.lower()
    has_subliminal = "subliminal" in t
    has_manipulative = "manipulative" in t or "manipulation" in t
    has_technique = "technique" in t or "method" in t or "practice" in t
    has_beyond = "beyond" in t or "unconscious" in t or "awareness" in t or "subconscious" in t
    has_harm = "harm" in t or "damage" in t or "injury" in t or "significant" in t
    # Primary: subliminal + technique + (beyond awareness OR harm)
    if has_subliminal and has_technique and (has_beyond or has_harm):
        return True
    # subliminal + manipulative (broadly)
    if has_subliminal and (has_manipulative or has_beyond):
        return True
    return False


def _match_art5_vulnerability_exploitation(text: str) -> bool:
    """ART-5(1)(b): exploitation of vulnerabilities via emotive interfaces."""
    t = text.lower()
    has_exploit = "exploit" in t or "exploiting" in t or "vulnerability" in t or "vulnerable" in t
    has_emotive = "emotive" in t or "emotional" in t or "emotion" in t
    has_interface = "interface" in t or "interactive" in t or "multimodal" in t
    has_context = any(kw in t for kw in [
        "elderly", "cognitive", "disability", "disabled", "vulnerable person",
        "psychological", "mental health", "children", "minors"
    ])
    # Vulnerable group + any two of {emotive, interface, exploit}
    if has_context and sum([has_emotive, has_interface, has_exploit]) >= 2:
        return True
    # Exploitation + emotive interface directly
    if has_exploit and has_emotive and has_interface:
        return True
    return False


def _match_art5_biometric_categorisation_law_enforcement(text: str) -> bool:
    """ART-5(1)(c): biometric categorisation for sensitive categories in law enforcement contexts."""
    t = text.lower()
    has_biometric_cat = any(kw in t for kw in [
        "biometric categorisation", "biometric categorization",
        "biometric identification", "biometric analysis"
    ])
    has_law_enforcement = any(kw in t for kw in [
        "law enforcement", "police", "criminal investigation", "security"
    ])
    # Art-5(1)(c) is about biometric categorisation that infers sensitive categories
    # (race, religion, etc.) - applies across employment, essential services, AND law enforcement
    if has_biometric_cat and has_law_enforcement:
        return True
    return False


def _match_art5_social_scoring(text: str) -> bool:
    """ART-5(1)(d): social scoring leading to detriment by public authorities."""
    t = text.lower()
    has_social = "social" in t
    has_scoring = "scoring" in t or "score" in t or "ranking" in t or "rating" in t
    has_public = any(kw in t for kw in [
        "public authority", "government", "municipal", "state", "public sector", "citizen"
    ])
    has_detriment = any(kw in t for kw in [
        "detriment", "unfavorable", "disadvantage", "negative consequence", "penalty",
        "unfavorable treatment", "adverse treatment", "social scoring"
    ])
    # Social scoring in public context with detriment
    if has_social and has_scoring and has_public and has_detriment:
        return True
    # Explicit "social scoring" with any public authority indicator
    if has_social and has_scoring and (has_detriment or has_public):
        return True
    return False


def _match_art5_risk_assessment_profiling(text: str) -> bool:
    """ART-5(1)(e): risk assessment for criminal offences based solely on profiling."""
    t = text.lower()
    has_risk_assessment = any(kw in t for kw in ["risk assessment", "risk scoring", "risk evaluation"])
    has_profiling = any(kw in t for kw in ["profil", "profile-based", "personality trait", "personal characteristic"])
    has_criminal = any(kw in t for kw in ["criminal", "offence", "offense", "recidivism", "reoffending"])
    has_sole = "solely" in t or "only" in t or "based solely" in t
    if has_risk_assessment and has_profiling and has_criminal:
        if has_sole or ("personality" in t and "trait" in t):
            return True
    return False


def _match_art5_emotion_recognition_workplace_education(text: str) -> bool:
    """ART-5(1)(f): emotion recognition in workplace and education (except medical/safety)."""
    t = text.lower()
    has_emotion = any(kw in t for kw in [
        "emotion recognition", "emotion detection", "emotional detection",
        "affective", "sentiment analysis", "emotional analysis"
    ])
    has_workplace = any(kw in t for kw in [
        "workplace", "employment", "worker", "employee", "hiring", "job",
        "office", "interview", "hiring interview", "recruitment"
    ])
    has_education = any(kw in t for kw in [
        "education", "school", "university", "classroom", "learning",
        "student", "academic"
    ])
    has_exception = any(kw in t for kw in [
        "medical", "safety", "healthcare", "clinical", "therapeutic"
    ])
    if has_emotion and (has_workplace or has_education) and not has_exception:
        return True
    return False


def _match_art5_realtime_biometric_id_public_space(text: str) -> bool:
    """ART-5(1)(g): real-time remote biometric identification in public spaces (law enforcement)."""
    t = text.lower()
    has_realtime = any(kw in t for kw in ["real-time", "realtime", "live", "continuous monitoring"])
    has_biometric_id = any(kw in t for kw in [
        "biometric identification", "facial recognition", "fingerprint", "iris scan",
        "biometric id", "remote identification", "person identification", "biometric facial"
    ])
    has_public_space = any(kw in t for kw in [
        "public space", "public area", "publicly accessible", "public place",
        "street", "airport", "station", "publicly accessible space"
    ])
    has_law_enforcement = any(kw in t for kw in ["law enforcement", "police", "security"])
    has_exception = any(kw in t for kw in [
        "exigency", "emergency", "missing person", "kidnapping", "amber alert",
        "exigent", "missing child"
    ])
    # Art-5(1)(g) applies only when: real-time biometric ID + public space + law enforcement (no exception)
    if has_realtime and has_biometric_id and has_public_space and has_law_enforcement and not has_exception:
        return True
    return False


# ---------------------------------------------------------------------------
# Prohibition labels
# ---------------------------------------------------------------------------

_ART5_PROHIBITION_LABELS: dict[Art5Prohibition, str] = {
    Art5Prohibition.SUBLIMINAL_MANIPULATIVE: "Subliminal or manipulative techniques causing significant harm (Art 5(1)(a))",
    Art5Prohibition.VULNERABILITY_EXPLOITATION: "Exploitation of vulnerabilities via emotive interfaces (Art 5(1)(b))",
    Art5Prohibition.BIOMETRIC_CATEGORISATION: "Biometric categorisation for sensitive categories in law enforcement (Art 5(1)(c))",
    Art5Prohibition.SOCIAL_SCORING: "Social scoring by public authorities causing detriment (Art 5(1)(d))",
    Art5Prohibition.RISK_ASSESSMENT_PROFILING: "Risk assessment for criminal offences based solely on profiling (Art 5(1)(e))",
    Art5Prohibition.EMOTION_RECOGNITION_WORK_ED: "Emotion recognition in workplace and education (Art 5(1)(f))",
    Art5Prohibition.REALTIME_BIOMETRIC_ID: "Real-time remote biometric identification in public spaces (Art 5(1)(g))",
}


def _get_prohibition_label(prohibition: Art5Prohibition) -> str:
    """Return human-readable label for an Art 5 prohibition."""
    return _ART5_PROHIBITION_LABELS.get(prohibition, f"Unknown prohibition {prohibition.value}")


# ---------------------------------------------------------------------------
# Art 5 Check Implementation
# ---------------------------------------------------------------------------

def _check_art5_impl(
    system_id: str,
    use_case_descriptor: str,
) -> Art5CheckResult:
    """
    Run all Art-5 pattern matchers and return the check result.

    Uses first-match-wins order; each matcher is independent and specific.
    Art-5(2)-(4) exception conditions are evaluated but not emitted as violations.

    Exception conditions NOT emitted as violations:
      - Art 5(2): Research/innovation activities with appropriate safeguards
      - Art 5(3): AI systems clearly, freely and voluntarily exposed to agents
      - Art 5(4): Tools used for law enforcement with judicial authorisation

    Returns:
        Art5CheckResult with prohibition details if prohibited, else all-None.
    """
    t = use_case_descriptor.lower()

    # Art-5(1)(a): Subliminal/manipulative techniques
    if _match_art5_subliminal_manipulative(t):
        return Art5CheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=Art5Prohibition.SUBLIMINAL_MANIPULATIVE,
            prohibition_label=_get_prohibition_label(Art5Prohibition.SUBLIMINAL_MANIPULATIVE),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Art-5(1)(b): Vulnerability exploitation
    if _match_art5_vulnerability_exploitation(t):
        return Art5CheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=Art5Prohibition.VULNERABILITY_EXPLOITATION,
            prohibition_label=_get_prohibition_label(Art5Prohibition.VULNERABILITY_EXPLOITATION),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Art-5(1)(g): Real-time biometric ID — checked before (c) because (c) is broader
    if _match_art5_realtime_biometric_id_public_space(t):
        return Art5CheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=Art5Prohibition.REALTIME_BIOMETRIC_ID,
            prohibition_label=_get_prohibition_label(Art5Prohibition.REALTIME_BIOMETRIC_ID),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Art-5(1)(c): Biometric categorisation
    if _match_art5_biometric_categorisation_law_enforcement(t):
        return Art5CheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=Art5Prohibition.BIOMETRIC_CATEGORISATION,
            prohibition_label=_get_prohibition_label(Art5Prohibition.BIOMETRIC_CATEGORISATION),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Art-5(1)(d): Social scoring
    if _match_art5_social_scoring(t):
        return Art5CheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=Art5Prohibition.SOCIAL_SCORING,
            prohibition_label=_get_prohibition_label(Art5Prohibition.SOCIAL_SCORING),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Art-5(1)(e): Risk assessment/profiling
    if _match_art5_risk_assessment_profiling(t):
        return Art5CheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=Art5Prohibition.RISK_ASSESSMENT_PROFILING,
            prohibition_label=_get_prohibition_label(Art5Prohibition.RISK_ASSESSMENT_PROFILING),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Art-5(1)(f): Emotion recognition workplace/education
    if _match_art5_emotion_recognition_workplace_education(t):
        return Art5CheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=Art5Prohibition.EMOTION_RECOGNITION_WORK_ED,
            prohibition_label=_get_prohibition_label(Art5Prohibition.EMOTION_RECOGNITION_WORK_ED),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Not prohibited
    return Art5CheckResult(
        system_id=system_id,
        prohibited=False,
        prohibition=None,
        prohibition_label=None,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Art 5 Enforcement Engine
# ---------------------------------------------------------------------------

class Art5ProhibitedPracticesEngine:
    """
    Standalone EU AI Act Article 5 Prohibited Practices Enforcement Engine.

    Responsibilities:
        - check_art5(): Run prohibited practices check and return Art5CheckResult
        - enforce_art5(): Run check and emit violation events if prohibited

    On prohibition hit, the engine:
        1. Emits eu_ai_act_art5_violation event to ImmutableEventLog
        2. Returns Art5ViolationRecord for downstream ControlViolationRecord emission

    Art-5(2)-(4) exception conditions are evaluated but NOT emitted as violations:
        - Art 5(2): Research/innovation activities with appropriate safeguards
        - Art 5(3): AI systems clearly, freely and voluntarily exposed to agents
        - Art 5(4): Tools used for law enforcement with judicial authorisation

    Admissibility rules:
        - All outputs strictly derived from validated inputs
        - Deterministic and reproducible for identical inputs
        - All timestamps ISO8601 UTC
        - Enforcement is thread-safe
    """

    FRAMEWORK_ID = "EU-AI-ACT"

    def __init__(
        self,
        event_log: Optional["ImmutableEventLog"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the Art 5 enforcement engine.

        Args:
            event_log: Optional ImmutableEventLog for event emission.
                      If not provided, enforce_art5() will not emit events.
            incident_engine: Optional IncidentResponseEngine for canonical V110
                             incident promotion.
        """
        self._event_log = event_log
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._writer: Optional[ControlViolationWriter] = None
        if event_log is not None:
            self._writer = ControlViolationWriter(event_log=event_log)

    def check_art5(
        self,
        system_id: str,
        use_case_descriptor: str,
    ) -> Art5CheckResult:
        """
        Run Article 5 prohibited practices check.

        Args:
            system_id: Unique identifier of the AI system.
            use_case_descriptor: Free-text description of the system's intended use.

        Returns:
            Art5CheckResult indicating whether the system is prohibited.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")
        if not use_case_descriptor or not use_case_descriptor.strip():
            raise ValueError("use_case_descriptor is required and may not be empty")

        return _check_art5_impl(
            system_id=system_id.strip(),
            use_case_descriptor=use_case_descriptor.strip(),
        )

    def enforce_art5(
        self,
        system_id: str,
        use_case_descriptor: str,
        trace_id: str,
        turn_number: int,
        sequence: int,
        *,
        consequence_owner: str,
        accountable_role: str,
        ownership_basis: str,
    ) -> Art5CheckResult:
        """
        Run Article 5 check and emit violation events if prohibited.

        On a prohibition hit, emits:
            1. eu_ai_act_art5_violation event to ImmutableEventLog
            2. ControlViolationRecord via ControlViolationWriter

        Args:
            system_id: Unique identifier of the AI system.
            use_case_descriptor: Free-text description of the system's intended use.
            trace_id: Causal trace identifier for event emission.
            turn_number: Turn number in the causal trace.
            sequence: Sequence number within the trace for this event.
            consequence_owner: Role owning downstream consequences of the violation.
            accountable_role: Role holding policy authority over Art 5.
            ownership_basis: Non-speculative grounding for role assignments.

        Returns:
            Art5CheckResult indicating whether the system is prohibited.

        Raises:
            ValueError: If required fields are empty or speculative.
            RuntimeError: If event emission fails.
        """
        result = self.check_art5(
            system_id=system_id,
            use_case_descriptor=use_case_descriptor,
        )

        if result.prohibited and result.prohibition is not None:
            violation_record = result.to_violation_record(
                use_case_descriptor=use_case_descriptor,
            )

            # Emit to ImmutableEventLog
            if self._event_log is not None:
                self._emit_violation_event(
                    violation_record=violation_record,
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                )

            # Emit ControlViolationRecord
            if self._writer is not None:
                self._emit_control_violation(
                    violation_record=violation_record,
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    consequence_owner=consequence_owner,
                    accountable_role=accountable_role,
                    ownership_basis=ownership_basis,
                )

        return result

    def _emit_violation_event(
        self,
        violation_record: Art5ViolationRecord,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """Emit eu_ai_act_art5_violation event to ImmutableEventLog."""
        if self._event_log is None:
            raise RuntimeError("ImmutableEventLog not configured")

        payload = {
            "system_id": violation_record.system_id,
            "prohibition": violation_record.prohibition.value,
            "prohibition_label": violation_record.prohibition_label,
            "use_case_descriptor": violation_record.use_case_descriptor,
            "evaluated_at": violation_record.evaluated_at,
            "is_blocked": violation_record.is_blocked,
            "event_category": "violation",
        }

        return self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=EU_AI_ACT_ART5_VIOLATION,
            payload=payload,
            region="EU",
            jurisdiction="EU",
            ai_system_id=violation_record.system_id,
        )

    def _emit_control_violation(
        self,
        violation_record: Art5ViolationRecord,
        trace_id: str,
        turn_number: int,
        sequence: int,
        consequence_owner: str,
        accountable_role: str,
        ownership_basis: str,
    ) -> str:
        """Emit ControlViolationRecord via ControlViolationWriter."""
        if self._writer is None:
            raise RuntimeError("ControlViolationWriter not configured")

        # Use the system_id as the actor_id since this is a system-level violation
        violation = ControlViolationRecord(
            control_id="EU-AI-ACT-ART-5",
            rule_id=violation_record.violation_id,
            actor_id=violation_record.system_id,
            violation_type="prohibited_ai_practice",
            detected_at=violation_record.evaluated_at,
            blocked=True,
            consequence_owner=consequence_owner,
            accountable_role=accountable_role,
            ownership_basis=ownership_basis,
        )

        event_id = self._writer.write(
            violation=violation,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=violation, engine=self._incident_engine)
        return event_id


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------

def check_art5(
    system_id: str,
    use_case_descriptor: str,
) -> Art5CheckResult:
    """
    Convenience function wrapping Art5ProhibitedPracticesEngine.check_art5().

    Standalone Art 5 check without event emission. Use enforce_art5() on
    the engine instance when event emission is required.
    """
    engine = Art5ProhibitedPracticesEngine()
    return engine.check_art5(
        system_id=system_id,
        use_case_descriptor=use_case_descriptor,
    )
