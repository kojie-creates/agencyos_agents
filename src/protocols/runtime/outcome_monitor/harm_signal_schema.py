"""
WQ-391 — Outcome vs Impact Monitoring Layer.

Schema definitions for harm/impact signal monitoring:
  - HarmSeverity: severity classification for a harm signal.
  - HarmSignal: a downstream harm event reported against a decision.
  - DiscrepancyRecord: a detected discrepancy between a compliant decision
    and a harmful real-world outcome.
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


class HarmSeverity(str, enum.Enum):
    """
    Severity classification for a harm signal.

    Values:
        low       — minor adverse outcome; informational.
        moderate  — notable harm that warrants review.
        high      — serious harm requiring prompt response.
        critical  — severe harm requiring immediate escalation.
    """

    low = "low"
    moderate = "moderate"
    high = "high"
    critical = "critical"


@dataclass(frozen=True)
class HarmSignal:
    """
    Immutable record of a detected downstream harm event.

    A HarmSignal is reported by an external observer or adapter when a
    real-world outcome is judged to be harmful, regardless of whether the
    governance decision that preceded it was compliant.

    Fields:
        signal_id:         UUID4 string assigned at record creation.
        decision_id:       Identifier of the governance decision this harm
                           signal is associated with (e.g. "gdec_1_1").
                           Must match the decision_id used in OutcomeStore.
        harm_description:  Human-readable description of the harm or adverse
                           impact observed (e.g. "User denied critical access
                           despite valid exemption — delayed medical response").
        severity:          One of HarmSeverity. Never None.
        detected_at:       ISO8601 UTC timestamp when the harm signal was
                           received or detected by the reporting system.
        source:            Identifier of the system or actor that reported
                           the harm (e.g. "safety-team", "external-auditor",
                           "feedback-adapter").
    """

    signal_id: str
    decision_id: str
    harm_description: str
    severity: HarmSeverity
    detected_at: str
    source: str

    def to_dict(self) -> dict:
        """
        Return a JSON-safe plain dict representation.

        Converts HarmSeverity enum to its string value.
        """
        return {
            "signal_id": self.signal_id,
            "decision_id": self.decision_id,
            "harm_description": self.harm_description,
            "severity": self.severity.value,
            "detected_at": self.detected_at,
            "source": self.source,
        }


@dataclass(frozen=True)
class DiscrepancyRecord:
    """
    Immutable record of a compliance-vs-harm discrepancy.

    A DiscrepancyRecord is emitted by HarmOutcomeMonitor when a governance
    decision was compliant (i.e. the expected action was correctly applied)
    yet a downstream harm signal was still reported.  This indicates that
    the governance rules may be insufficient to prevent real-world harm.

    Fields:
        discrepancy_id:         UUID4 string assigned at record creation.
        decision_id:            The decision_id shared by the compliant
                                decision and the harm signal.
        decision_was_compliant: True when the associated decision has a
                                confirmed VerificationStatus in OutcomeStore;
                                False when the harm signal arrived but no
                                confirmed outcome exists (harm despite unknown
                                compliance state is also flagged).
        harm_signal:            The HarmSignal that triggered this discrepancy.
        flagged_at:             ISO8601 UTC timestamp when the discrepancy was
                                detected by HarmOutcomeMonitor.
    """

    discrepancy_id: str
    decision_id: str
    decision_was_compliant: bool
    harm_signal: HarmSignal
    flagged_at: str

    def to_dict(self) -> dict:
        """
        Return a JSON-safe plain dict representation.

        Recursively serialises nested HarmSignal.
        """
        return {
            "discrepancy_id": self.discrepancy_id,
            "decision_id": self.decision_id,
            "decision_was_compliant": self.decision_was_compliant,
            "harm_signal": self.harm_signal.to_dict(),
            "flagged_at": self.flagged_at,
        }
