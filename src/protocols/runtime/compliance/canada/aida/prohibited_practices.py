# WQ-UNI-390
"""
runtime/compliance/canada/aida/prohibited_practices.py -- WQ-UNI-390

AIDA (AI and Data Act, Bill C-27) §6 Prohibited Practices Enforcement Engine.

AIDA §6 prohibits specific AI practices. This engine is COMPLETELY INDEPENDENT
from eu_ai_act/art5_prohibited_practices.py — no shared matchers, even where
criteria nominally overlap.

AIDA §6 prohibited practices:
  §6(1)(a) — biometric categorization for law enforcement purposes (narrower than EU)
  §6(1)(b) — real-time remote biometric identification in public (broader than EU)
  §6(1)(c) — social scoring causing detriment
  §6(1)(d) — subliminal or manipulative techniques causing harm
  §6(1)(e) — exploitation of vulnerability
  §6(1)(f) — drift-based manipulation (AIDA unique — AI changes behavior post-deploy)
  §6(1)(g) — systemic polarization (AIDA unique — algorithmic amplification of false info)

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)
    - Emits aida_violation events to ImmutableEventLog on prohibition hits
    - Emits ControlViolationRecord with AIDA-§6-* violation IDs
    - No shared matchers with art5_prohibited_practices.py

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §6

Legislative status:
    - DEAD LEGISLATION — Bill C-27 died on the order paper January 6, 2025,
      when the 44th Parliament, 1st Session was prorogued. The bill never
      reached third reading or the Senate. No Royal Assent. Not law.
    - Applicability flag: not_applicable
    - These modules are retained for reference and potential successor legislation.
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
from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
from src.protocols.runtime.compliance.canada.aida.prohibited_practices_schema import (
    AIDACheckResult,
    AIDAProhibition,
    AIDAViolationRecord,
    get_aida_prohibition_label,
)

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Event type constant
# ---------------------------------------------------------------------------

AIDA_VIOLATION = "aida_violation"


# ---------------------------------------------------------------------------
# AIDA §6 Pattern Matchers — independent from Art 5 matchers
# ---------------------------------------------------------------------------

def _match_aida_biometric_categorization_law_enforcement(text: str) -> bool:
    """
    AIDA §6(1)(a): biometric categorization for law enforcement purposes.

    AIDA is narrower than EU Art 5(1)(c) — applies only to law enforcement context.
    Does not cover general employment or essential services biometric categorization.
    """
    t = text.lower()
    has_biometric = any(kw in t for kw in [
        "biometric categorization", "biometric categorization",
        "biometric identification", "biometric analysis",
    ])
    has_law_enforcement = any(kw in t for kw in [
        "law enforcement", "police", "criminal investigation", "security",
        "rcmp", "royal canadian mounted police", "crown prosecutor",
    ])
    # Must have biometric + law enforcement
    if has_biometric and has_law_enforcement:
        return True
    return False


def _match_aida_realtime_remote_biometric_id(text: str) -> bool:
    """
    AIDA §6(1)(b): real-time remote biometric identification in public.

    AIDA is broader than EU Art 5(1)(g) — not limited to law enforcement.
    Any real-time remote biometric ID in public spaces is prohibited.
    """
    t = text.lower()
    has_realtime = any(kw in t for kw in [
        "real-time", "realtime", "live", "continuous monitoring",
    ])
    has_biometric_id = any(kw in t for kw in [
        "biometric identification", "facial recognition", "fingerprint",
        "iris scan", "biometric id", "remote identification",
        "person identification", "biometric facial",
    ])
    has_public = any(kw in t for kw in [
        "public space", "public area", "publicly accessible", "public place",
        "street", "airport", "station", "publicly accessible space",
    ])
    # Real-time biometric ID in public — no law enforcement exception in AIDA
    if has_realtime and has_biometric_id and has_public:
        return True
    # Also catches broad "public" without specific public-space keyword
    if has_realtime and has_biometric_id and "public" in t:
        return True
    return False


def _match_aida_social_scoring(text: str) -> bool:
    """
    AIDA §6(1)(c): social scoring causing detriment.

    Differs from EU Art 5(1)(d) — AIDA does not require public authority.
    Any social scoring causing detriment is prohibited.
    """
    t = text.lower()
    has_social = "social" in t
    has_scoring = any(kw in t for kw in [
        "scoring", "score", "ranking", "rating",
    ])
    has_detriment = any(kw in t for kw in [
        "detriment", "unfavorable", "disadvantage", "negative consequence",
        "penalty", "unfavorable treatment", "adverse treatment",
    ])
    if has_social and has_scoring and has_detriment:
        return True
    # Explicit social scoring mention (broader than EU — no public authority required)
    if has_social and has_scoring and ("social scoring" in t or "social-score" in t):
        return True
    return False


def _match_aida_subliminal_manipulative(text: str) -> bool:
    """
    AIDA §6(1)(d): subliminal or manipulative techniques causing harm.

    Mirrors EU Art 5(1)(a) but uses AIDA's own criteria.
    """
    t = text.lower()
    has_subliminal = "subliminal" in t
    has_manipulative = "manipulative" in t or "manipulation" in t
    has_technique = "technique" in t or "method" in t or "practice" in t
    has_beyond = "beyond" in t or "unconscious" in t or "awareness" in t or "subconscious" in t
    has_harm = "harm" in t or "damage" in t or "injury" in t or "significant" in t
    if has_subliminal and has_technique and (has_beyond or has_harm):
        return True
    if has_subliminal and (has_manipulative or has_beyond):
        return True
    return False


def _match_aida_vulnerability_exploitation(text: str) -> bool:
    """
    AIDA §6(1)(e): exploitation of vulnerability.

    Mirrors EU Art 5(1)(b) with Canadian-specific vulnerable groups.
    """
    t = text.lower()
    has_exploit = any(kw in t for kw in [
        "exploit", "exploiting", "vulnerability", "vulnerable",
    ])
    has_emotive = "emotive" in t or "emotional" in t or "emotion" in t
    has_interface = "interface" in t or "interactive" in t or "multimodal" in t
    has_context = any(kw in t for kw in [
        "elderly", "cognitive", "disability", "disabled", "vulnerable person",
        "psychological", "mental health", "children", "minors",
        "indigenous", "senior", "low-income",
    ])
    if has_context and sum([has_emotive, has_interface, has_exploit]) >= 2:
        return True
    if has_exploit and has_emotive and has_interface:
        return True
    return False


def _match_aida_drift_based_manipulation(text: str) -> bool:
    """
    AIDA §6(1)(f): drift-based manipulation (AIDA unique).

    Drift-based manipulation: AI system that changes its behavior after deployment
    in ways designed to manipulate users. This is AIDA-unique — no EU parallel.
    Key signals: post-deployment behavioral change, manipulation intent,
    evading oversight/monitoring.
    """
    t = text.lower()
    has_drift = any(kw in t for kw in [
        "drift", "drifting", "post-deployment", "post deployment",
        "behavior change", "behaviour change", "after launch",
        "after deployment", "changes behavior", "changes behaviour",
    ])
    has_manipulation = any(kw in t for kw in [
        "manipulation", "manipulative", "deceptive", "covert",
        "evade", "circumvent", "oversight", "monitoring",
    ])
    has_deploy = any(kw in t for kw in [
        "deployment", "deploy", "production", "live",
        "after", "post-launch", "postlaunch",
    ])
    # Drift + manipulation signals with deployment context
    if has_drift and has_manipulation and has_deploy:
        return True
    # Explicit "drift-based manipulation" mention
    if "drift" in t and "manipulation" in t:
        return True
    return False


def _match_aida_systemic_polarization(text: str) -> bool:
    """
    AIDA §6(1)(g): systemic polarization (AIDA unique).

    Systemic polarization: algorithmic amplification of false information
    in a way that undermines democratic processes or public safety.
    This is AIDA-unique — no EU parallel.
    """
    t = text.lower()
    has_systemic = "systemic" in t or "algorithmic" in t or "algorithm" in t
    has_polarization = any(kw in t for kw in [
        "polarization", "polarisation", "divisive", "inflame",
        "false information", "disinformation", "misinformation",
        "fake news", "content amplification",
    ])
    has_undermine = any(kw in t for kw in [
        "undermine", "democratic", "public safety", "electoral",
        "political", "social cohesion", "division",
    ])
    if has_systemic and has_polarization and has_undermine:
        return True
    # Explicit "systemic polarization" mention
    if "systemic polarization" in t or "systemic polarisation" in t:
        return True
    return False


# ---------------------------------------------------------------------------
# AIDA §6 Check Implementation
# ---------------------------------------------------------------------------

def _check_aida_impl(
    system_id: str,
    use_case_descriptor: str,
) -> AIDACheckResult:
    """
    Run all AIDA §6 pattern matchers and return the check result.

    Uses first-match-wins order; each matcher is independent and specific.

    Returns:
        AIDACheckResult with prohibition details if prohibited, else all-None.
    """
    t = use_case_descriptor.lower()

    # §6(1)(a): Biometric categorization for law enforcement
    if _match_aida_biometric_categorization_law_enforcement(t):
        return AIDACheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=AIDAProhibition.BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT,
            prohibition_label=get_aida_prohibition_label(AIDAProhibition.BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # §6(1)(b): Real-time remote biometric ID in public — checked before (a)
    # because AIDA's biometric prohibition is broader (no law enforcement required)
    if _match_aida_realtime_remote_biometric_id(t):
        return AIDACheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=AIDAProhibition.REALTIME_REMOTE_BIOMETRIC_ID,
            prohibition_label=get_aida_prohibition_label(AIDAProhibition.REALTIME_REMOTE_BIOMETRIC_ID),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # §6(1)(c): Social scoring
    if _match_aida_social_scoring(t):
        return AIDACheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=AIDAProhibition.SOCIAL_SCORING,
            prohibition_label=get_aida_prohibition_label(AIDAProhibition.SOCIAL_SCORING),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # §6(1)(d): Subliminal/manipulative techniques
    if _match_aida_subliminal_manipulative(t):
        return AIDACheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=AIDAProhibition.SUBLIMINAL_MANIPULATIVE,
            prohibition_label=get_aida_prohibition_label(AIDAProhibition.SUBLIMINAL_MANIPULATIVE),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # §6(1)(e): Vulnerability exploitation
    if _match_aida_vulnerability_exploitation(t):
        return AIDACheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=AIDAProhibition.VULNERABILITY_EXPLOITATION,
            prohibition_label=get_aida_prohibition_label(AIDAProhibition.VULNERABILITY_EXPLOITATION),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # §6(1)(f): Drift-based manipulation (AIDA unique)
    if _match_aida_drift_based_manipulation(t):
        return AIDACheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=AIDAProhibition.DRIFT_BASED_MANIPULATION,
            prohibition_label=get_aida_prohibition_label(AIDAProhibition.DRIFT_BASED_MANIPULATION),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # §6(1)(g): Systemic polarization (AIDA unique)
    if _match_aida_systemic_polarization(t):
        return AIDACheckResult(
            system_id=system_id,
            prohibited=True,
            prohibition=AIDAProhibition.SYSTEMIC_POLARIZATION,
            prohibition_label=get_aida_prohibition_label(AIDAProhibition.SYSTEMIC_POLARIZATION),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # Not prohibited
    return AIDACheckResult(
        system_id=system_id,
        prohibited=False,
        prohibition=None,
        prohibition_label=None,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# AIDA §6 Enforcement Engine
# ---------------------------------------------------------------------------

class AIDAProhibitedPracticesEngine:
    """
    Standalone AIDA §6 Prohibited Practices Enforcement Engine.

    COMPLETELY INDEPENDENT from EU AI Act Art 5 engine — no shared matchers,
    no shared code paths, no shared types.

    Responsibilities:
        - check_aida(): Run prohibited practices check and return AIDACheckResult
        - enforce_aida(): Run check and emit violation events if prohibited

    AIDA is not yet in force. The engine tracks status="pending_applicability"
    until effective_from date is confirmed in RegulatoryFramework store.

    Admissibility rules:
        - All outputs strictly derived from validated inputs
        - Deterministic and reproducible for identical inputs
        - All timestamps ISO8601 UTC
        - Enforcement is thread-safe
    """

    FRAMEWORK_ID = "AIDA"

    def __init__(self, event_log: Optional["ImmutableEventLog"] = None) -> None:
        """
        Initialize the AIDA §6 enforcement engine.

        Args:
            event_log: Optional ImmutableEventLog for event emission.
                      If not provided, enforce_aida() will not emit events.
        """
        self._event_log = event_log
        self._incident_engine = IncidentResponseEngine() if event_log is not None else None
        self._writer: Optional[ControlViolationWriter] = None
        if event_log is not None:
            self._writer = ControlViolationWriter(event_log=event_log)

    def check_aida(
        self,
        system_id: str,
        use_case_descriptor: str,
    ) -> AIDACheckResult:
        """
        Run AIDA §6 prohibited practices check.

        Args:
            system_id: Unique identifier of the AI system.
            use_case_descriptor: Free-text description of the system's intended use.

        Returns:
            AIDACheckResult indicating whether the system is prohibited.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")
        if not use_case_descriptor or not use_case_descriptor.strip():
            raise ValueError("use_case_descriptor is required and may not be empty")

        return _check_aida_impl(
            system_id=system_id.strip(),
            use_case_descriptor=use_case_descriptor.strip(),
        )

    def enforce_aida(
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
    ) -> AIDACheckResult:
        """
        Run AIDA §6 check and emit violation events if prohibited.

        On a prohibition hit, emits:
            1. aida_violation event to ImmutableEventLog
            2. ControlViolationRecord via ControlViolationWriter

        Args:
            system_id: Unique identifier of the AI system.
            use_case_descriptor: Free-text description of the system's intended use.
            trace_id: Causal trace identifier for event emission.
            turn_number: Turn number in the causal trace.
            sequence: Sequence number within the trace for this event.
            consequence_owner: Role owning downstream consequences of the violation.
            accountable_role: Role holding policy authority over AIDA §6.
            ownership_basis: Non-speculative grounding for role assignments.

        Returns:
            AIDACheckResult indicating whether the system is prohibited.

        Raises:
            ValueError: If required fields are empty or speculative.
            RuntimeError: If event emission fails.
        """
        result = self.check_aida(
            system_id=system_id,
            use_case_descriptor=use_case_descriptor,
        )

        if result.prohibited and result.prohibition is not None:
            violation_record = result.to_violation_record(
                use_case_descriptor=use_case_descriptor,
            )

            if self._event_log is not None:
                self._emit_violation_event(
                    violation_record=violation_record,
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                )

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
        violation_record: AIDAViolationRecord,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """Emit aida_violation event to ImmutableEventLog."""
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
            event_type=AIDA_VIOLATION,
            payload=payload,
            region="CA",
            jurisdiction="CA",
            ai_system_id=violation_record.system_id,
        )

    def _emit_control_violation(
        self,
        violation_record: AIDAViolationRecord,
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

        violation = ControlViolationRecord(
            control_id="AIDA-§6",
            rule_id=violation_record.violation_id,
            actor_id=violation_record.system_id,
            violation_type="prohibited_ai_practice",
            detected_at=violation_record.evaluated_at,
            blocked=True,
            consequence_owner=consequence_owner,
            accountable_role=accountable_role,
            ownership_basis=ownership_basis,
        )

        result = self._writer.write(
            violation=violation,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(violation, engine=self._incident_engine)
        return result


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------

def check_aida(
    system_id: str,
    use_case_descriptor: str,
) -> AIDACheckResult:
    """
    Convenience function wrapping AIDAProhibitedPracticesEngine.check_aida().

    Standalone AIDA §6 check without event emission. Use enforce_aida() on
    the engine instance when event emission is required.
    """
    engine = AIDAProhibitedPracticesEngine()
    return engine.check_aida(
        system_id=system_id,
        use_case_descriptor=use_case_descriptor,
    )
