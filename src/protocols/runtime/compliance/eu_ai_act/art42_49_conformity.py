"""
WQ-UNI-3070 — EU AI Act Articles 42-49 Conformity Engine.

Implements the conformity assessment lifecycle under Articles 42-49 of
Regulation (EU) 2024/1689, covering:
  - Conformity assessment against harmonised standards (Art 42-43)
  - Notified body designation (Art 44)
  - Certificate issuance and revocation (Art 46)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs.
  2. Schema types validated via frozen dataclass __post_init__.
  3. ControlViolationWriter is optional — None is a valid no-op.
  4. No speculative language in reason fields.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter, canonical_incident_emit
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.eu_ai_act.art42_49_conformity_schema import (
    CertificateOfCompliance,
    ConformityAssessment,
    NotifiedBodyDesignation,
)


class ART4249ConformityEngine:
    """
    Engine for EU AI Act Articles 42-49 conformity assessment lifecycle.

    Manages conformity assessments, notified body designations, and
    certificate issuance/revocation for high-risk AI systems.

    Constructor args:
        event_log      — ImmutableEventLog instance for recording decisions.
        provider_name  — Name of the provider operating this engine.
        system_id      — Identifier of the AI system under assessment.
        region         — Geographic region (default "EU").
        jurisdiction   — Applicable jurisdiction (default "EU").
        control_writer — Optional ControlViolationWriter; when provided,
                         violations are written to the event log.
                         Passing None is valid (no-op on violation).
    """

    def __init__(
        self,
        event_log: "ImmutableEventLog",
        provider_name: str,
        system_id: str,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._event_log = event_log
        self._provider_name = provider_name
        self._system_id = system_id
        self._region = region
        self._jurisdiction = jurisdiction
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._assessments: dict[str, ConformityAssessment] = {}
        self._bodies: dict[str, NotifiedBodyDesignation] = {}
        self._certificates: dict[str, CertificateOfCompliance] = {}

    # ------------------------------------------------------------------
    # Conformity Assessment
    # ------------------------------------------------------------------

    def assess_conformity(
        self,
        standards_applied: list[str],
        assessor_body: str,
        trace_id: str,
    ) -> ConformityAssessment:
        """
        Perform a conformity assessment against harmonised standards.

        Args:
            standards_applied — List of harmonised standard references.
            assessor_body     — Name of the body performing the assessment.
            trace_id          — Causal trace identifier.

        Returns:
            A new ConformityAssessment record.
        """
        assessment_id = f"ca-{uuid.uuid4().hex[:8]}"
        assessment_date = datetime.now(timezone.utc).isoformat()

        # Determine result based on standards coverage (simulated logic)
        if not standards_applied:
            result = "non_conform"
        elif len(standards_applied) >= 3:
            result = "conform"
        else:
            result = "partial"

        assessment = ConformityAssessment(
            assessment_id=assessment_id,
            system_id=self._system_id,
            standards_applied=standards_applied,
            assessment_date=assessment_date,
            result=result,
            assessor_body=assessor_body,
        )

        self._assessments[assessment_id] = assessment

        if result == "non_conform":
            self._emit_control_violation(
                control_id="EU-AI-ACT-ART43",
                rule_id="art43-conformity-assessment",
                violation_type="conformity_assessment_non_conform",
                trace_id=trace_id,
            )

        return assessment

    # ------------------------------------------------------------------
    # Notified Body Designation
    # ------------------------------------------------------------------

    def designate_body(
        self,
        name: str,
        scope: str,
        designated_by: str,
        trace_id: str,
    ) -> NotifiedBodyDesignation:
        """
        Designate a notified body under Art 44.

        Args:
            name           — Legal name of the body.
            scope          — Designation scope description.
            designated_by  — Designating authority.
            trace_id       — Causal trace identifier.

        Returns:
            A new NotifiedBodyDesignation record.
        """
        body_id = f"nb-{uuid.uuid4().hex[:8]}"
        designated_date = datetime.now(timezone.utc).isoformat()

        body = NotifiedBodyDesignation(
            body_id=body_id,
            name=name,
            designation_scope=scope,
            designated_by=designated_by,
            designated_date=designated_date,
            status="active",
        )

        self._bodies[body_id] = body
        return body

    # ------------------------------------------------------------------
    # Certificate Management
    # ------------------------------------------------------------------

    def issue_certificate(
        self,
        body_id: str,
        standards_refs: list[str],
        trace_id: str,
    ) -> CertificateOfCompliance:
        """
        Issue a certificate of compliance under Art 46.

        Args:
            body_id         — Identifier of the issuing notified body.
            standards_refs  — List of harmonised standard references covered.
            trace_id        — Causal trace identifier.

        Returns:
            A new CertificateOfCompliance record.
        """
        cert_id = f"cert-{uuid.uuid4().hex[:8]}"

        now = datetime.now(timezone.utc)
        issued_at = now.isoformat()
        expires_at = datetime(
            now.year + 5, now.month, now.day, tzinfo=timezone.utc
        ).isoformat()

        if body_id not in self._bodies:
            raise ValueError(f"Unknown notified body: {body_id}")

        cert = CertificateOfCompliance(
            cert_id=cert_id,
            system_id=self._system_id,
            body_id=body_id,
            issued_at=issued_at,
            expires_at=expires_at,
            standards_refs=standards_refs,
            status="active",
        )

        self._certificates[cert_id] = cert
        return cert

    def revoke_certificate(
        self,
        cert_id: str,
        trace_id: str,
    ) -> CertificateOfCompliance:
        """
        Revoke a certificate of compliance.

        Args:
            cert_id  — Identifier of the certificate to revoke.
            trace_id — Causal trace identifier.

        Returns:
            The updated CertificateOfCompliance with status="revoked".
        """
        if cert_id not in self._certificates:
            raise ValueError(f"Unknown certificate: {cert_id}")

        existing = self._certificates[cert_id]

        revoked = CertificateOfCompliance(
            cert_id=existing.cert_id,
            system_id=existing.system_id,
            body_id=existing.body_id,
            issued_at=existing.issued_at,
            expires_at=existing.expires_at,
            standards_refs=existing.standards_refs,
            status="revoked",
        )

        self._certificates[cert_id] = revoked

        self._emit_control_violation(
            control_id="EU-AI-ACT-ART46",
            rule_id="art46-certificate-revocation",
            violation_type="certificate_revoked",
            trace_id=trace_id,
        )

        return revoked

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_active_certificates(self) -> list[CertificateOfCompliance]:
        """Return all certificates with status "active"."""
        return [
            cert
            for cert in self._certificates.values()
            if cert.status == "active"
        ]

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def generate_conformity_report(self, trace_id: str) -> dict:
        """
        Generate a conformity summary report.

        Args:
            trace_id — Causal trace identifier.

        Returns:
            Dict with counts of assessments, bodies, and certificates.
        """
        return {
            "provider_name": self._provider_name,
            "system_id": self._system_id,
            "region": self._region,
            "jurisdiction": self._jurisdiction,
            "total_assessments": len(self._assessments),
            "conform_assessments": sum(
                1 for a in self._assessments.values() if a.result == "conform"
            ),
            "non_conform_assessments": sum(
                1 for a in self._assessments.values() if a.result == "non_conform"
            ),
            "partial_assessments": sum(
                1 for a in self._assessments.values() if a.result == "partial"
            ),
            "total_bodies": len(self._bodies),
            "active_bodies": sum(
                1 for b in self._bodies.values() if b.status == "active"
            ),
            "total_certificates": len(self._certificates),
            "active_certificates": len(self.get_active_certificates()),
            "trace_id": trace_id,
        }

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------

    def _emit_control_violation(
        self,
        control_id: str,
        rule_id: str,
        violation_type: str,
        trace_id: str,
    ) -> None:
        """Write a ControlViolationRecord when writer is configured."""
        if self._control_writer is None:
            return

        try:
            from src.protocols.runtime.compliance.control_violation_writer import (
                ControlViolationRecord,
                canonical_incident_emit,
            )
        except ImportError:
            return

        record = ControlViolationRecord(
            control_id=control_id,
            rule_id=rule_id,
            actor_id=self._system_id,
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns EU AI Act Art 42-49 "
                "conformity assessment implementation; violation fires when "
                "conformity is not attained or a certificate is revoked."
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
