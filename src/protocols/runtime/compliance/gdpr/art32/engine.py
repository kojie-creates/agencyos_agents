"""
WQ-UNI-449 — GDPR Art 32 Security of Processing — Unified Orchestrator.

Art 32 requires controllers and processors to implement appropriate technical
and organisational measures to ensure a level of security appropriate to the
risk. The article explicitly names:
  (a) pseudonymisation and encryption of personal data;
  (b) ability to ensure ongoing confidentiality, integrity, availability,
      and resilience of processing systems and services;
  (c) ability to restore the availability and access to personal data in a
      timely manner in the event of a physical or technical incident;
  (d) a process for regularly testing, assessing, and evaluating the
      effectiveness of technical and organisational measures.

This engine is the authoritative Art 32 gate. It aggregates the six existing
partial-coverage modules by delegation — it does not duplicate their logic.

Delegated modules:
  - runtime.compliance.crypto_compliance_binding (Art 32(1)(a) crypto/
    pseudonymisation) — CryptoComplianceBinder.report()
  - runtime.compliance.availability.engine (Art 32(1)(b)/(c) resilience)
    — AvailabilityEngine
  - runtime.compliance.incident_response.engine (Art 32(1)(c)/(d))
    — IncidentResponseEngine
  - runtime.compliance.security_training.engine (organisational measures)
    — SecurityTrainingEngine
  - runtime.compliance.log_retention.engine (integrity)
    — LogRetentionEngine
  - runtime.compliance.secure_disposal.engine (key lifecycle)
    — DisposalEngine

New sub-engines (Art 32-specific gate logic):
  - ConfidentialityIntegrityEngine  (gdpr/art32/confidentiality_integrity_engine.py)
  - DataEncryptionEngine            (gdpr/art32/data_encryption_engine.py)
  - SecurityTestingEngine           (gdpr/art32/security_testing_engine.py)
  - ProcessorAssessmentEngine       (gdpr/art32/processor_assessment_engine.py)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs — no inference.
  2. All outputs deterministic and reproducible under identical conditions.
  3. The orchestrator fails on the first failing sub-result — short-circuit.
  4. Each sub-result reason is preserved verbatim in the aggregate reason.
  5. Control ID for all violations: GDPR-ART32-SECURITY.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _WRITER_AVAILABLE = True
except ImportError:  # pragma: no cover
    _WRITER_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.gdpr.art32.confidentiality_integrity_engine import (
    ConfidentialityIntegrityEngine,
)
from src.protocols.runtime.compliance.gdpr.art32.data_encryption_engine import DataEncryptionEngine
from src.protocols.runtime.compliance.gdpr.art32.security_testing_engine import SecurityTestingEngine
from src.protocols.runtime.compliance.gdpr.art32.processor_assessment_engine import ProcessorAssessmentEngine


@dataclass
class ComplianceResult:
    """Result of a compliance evaluation."""

    compliant: bool
    reason: str = ""


@dataclass
class Art32AssessmentInput:
    """
    Consolidated input record for an Art 32 security of processing assessment.

    Fields map 1-to-1 to the arguments of the four sub-engines this
    orchestrator drives directly. Existing delegated modules (crypto,
    availability, incident_response, security_training, log_retention,
    secure_disposal) are evaluated externally and their results are passed
    in via partial_module_results.

    Args:
        system_id:                          Unique identifier for the processing
                                            system being assessed.
        processor_id:                       Unique identifier for the processor
                                            (controller's view). Use same value
                                            as system_id when controller == processor.
        confidentiality_controls_documented: Documented confidentiality controls
                                             (access control, need-to-know).
        integrity_controls_documented:       Documented integrity controls
                                             (checksums, change management).
        encryption_at_rest:                  Personal data encrypted at rest.
        encryption_in_transit:               Personal data encrypted in transit.
        testing_cadence_documented:          Documented security testing schedule.
        days_since_last_test:                Days since last completed security test;
                                             None if never run.
        security_guarantees_documented:      Processor has documented sufficient
                                             security guarantees (Art 28(1)).
        instruction_bound_access:            Processor access is instruction-bound
                                             (Art 32(4)).
        partial_module_results:              Optional mapping of module name to
                                             (compliant: bool, reason: str) from
                                             external delegated module evaluations.
                                             Keys: "crypto", "availability",
                                             "incident_response",
                                             "security_training",
                                             "log_retention", "secure_disposal".
    """

    system_id: str
    processor_id: str
    confidentiality_controls_documented: bool
    integrity_controls_documented: bool
    encryption_at_rest: bool
    encryption_in_transit: bool
    testing_cadence_documented: bool
    days_since_last_test: Optional[int]
    security_guarantees_documented: bool
    instruction_bound_access: bool
    partial_module_results: Optional[dict] = None


class Art32SecurityOfProcessingEngine:
    """
    Unified Art 32 Security of Processing orchestrator.

    Aggregates all partial-coverage modules and Art 32-specific sub-engines
    into a single compliance gate. Evaluation is short-circuit: the first
    failing module or sub-engine determines the overall result.

    Args:
        control_writer:     Optional ControlViolationWriter shared across all
                            sub-engines. Violations from each sub-engine are
                            emitted independently.
        max_interval_days:  Maximum allowed days between security tests passed
                            to SecurityTestingEngine. Default: 365.
    """

    CONTROL_ID = "GDPR-ART32-SECURITY"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        max_interval_days: int = 365,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._ci_engine = ConfidentialityIntegrityEngine(
            control_writer=control_writer,
            incident_engine=self._incident_engine,
        )
        self._enc_engine = DataEncryptionEngine(
            control_writer=control_writer,
            incident_engine=self._incident_engine,
        )
        self._st_engine = SecurityTestingEngine(
            control_writer=control_writer,
            max_interval_days=max_interval_days,
            incident_engine=self._incident_engine,
        )
        self._proc_engine = ProcessorAssessmentEngine(
            control_writer=control_writer,
            incident_engine=self._incident_engine,
        )

    def _emit_violation(self, system_id: str, rule_id: str, reason: str) -> None:
        if not self._control_writer or not _WRITER_AVAILABLE:
            return
        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id=rule_id,
            actor_id=system_id,
            violation_type="art32_partial_module_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "GDPR Art 32: security of processing requires appropriate "
                "technical and organisational measures across all delegated modules."
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=f"gdpr-art32-orch-{uuid.uuid4().hex[:8]}",
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def evaluate(self, assessment: Art32AssessmentInput) -> ComplianceResult:
        """
        Run full Art 32 compliance assessment.

        Evaluation order:
          1. Partial module results (crypto, availability, incident_response,
             security_training, log_retention, secure_disposal) — if provided.
          2. ConfidentialityIntegrityEngine
          3. DataEncryptionEngine
          4. SecurityTestingEngine
          5. ProcessorAssessmentEngine

        Short-circuits on first failure.

        Args:
            assessment: Art32AssessmentInput containing all required fields.

        Returns:
            ComplianceResult. compliant=True only if all sub-evaluations pass.
        """
        # 1. Evaluate partial module results from delegated external modules
        module_order = [
            "crypto",
            "availability",
            "incident_response",
            "security_training",
            "log_retention",
            "secure_disposal",
        ]
        if assessment.partial_module_results:
            for module_name in module_order:
                result_tuple = assessment.partial_module_results.get(module_name)
                if result_tuple is None:
                    continue
                compliant, reason = result_tuple
                if not compliant:
                    rule_id = f"gdpr-art32-delegated-{module_name.replace('_', '-')}"
                    self._emit_violation(assessment.system_id, rule_id, reason)
                    return ComplianceResult(
                        compliant=False,
                        reason=f"{module_name}: {reason}",
                    )

        # 2. Confidentiality and integrity controls
        ci_result = self._ci_engine.evaluate(
            system_id=assessment.system_id,
            confidentiality_controls_documented=assessment.confidentiality_controls_documented,
            integrity_controls_documented=assessment.integrity_controls_documented,
        )
        if not ci_result.compliant:
            return ComplianceResult(
                compliant=False,
                reason=f"confidentiality_integrity: {ci_result.reason}",
            )

        # 3. Encryption at rest and in transit
        enc_result = self._enc_engine.evaluate(
            system_id=assessment.system_id,
            encryption_at_rest=assessment.encryption_at_rest,
            encryption_in_transit=assessment.encryption_in_transit,
        )
        if not enc_result.compliant:
            return ComplianceResult(
                compliant=False,
                reason=f"data_encryption: {enc_result.reason}",
            )

        # 4. Security testing
        st_result = self._st_engine.evaluate(
            system_id=assessment.system_id,
            testing_cadence_documented=assessment.testing_cadence_documented,
            days_since_last_test=assessment.days_since_last_test,
        )
        if not st_result.compliant:
            return ComplianceResult(
                compliant=False,
                reason=f"security_testing: {st_result.reason}",
            )

        # 5. Processor assessment
        proc_result = self._proc_engine.evaluate(
            processor_id=assessment.processor_id,
            security_guarantees_documented=assessment.security_guarantees_documented,
            instruction_bound_access=assessment.instruction_bound_access,
        )
        if not proc_result.compliant:
            return ComplianceResult(
                compliant=False,
                reason=f"processor_assessment: {proc_result.reason}",
            )

        return ComplianceResult(compliant=True, reason="")
