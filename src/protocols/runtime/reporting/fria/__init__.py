"""FRIARenderer — EU AI Act Art 27 FRIA artefact PDF (WQ-UNI-503).

Consumes EVFResult fria domain data (schema v2.1 domain 17), produces a
structured FRIA PDF with EU AI Act Art 27(1)(a-f) + Art 27(2) sections, and
embeds the DPIA section verbatim per Art 27(4) via the
``DPIARenderer.build_body`` reuse contract (WQ-UNI-504).

Standalone chrome consumer mirroring DPIARenderer (per architect design).
No matrix base; no registry edits.
"""
from __future__ import annotations

from html import escape

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType, build_pdf
from src.protocols.runtime.reporting.dpia import DPIARenderer

_FRIA_DOMAIN_KEY = "fria"

# EU AI Act Art 27 section labels (REQ-503-001..010 in design doc).
_SECTION_LABELS: dict[str, str] = {
    "overview": "FRIA Overview",
    "purpose_process": "Intended Purpose and Process",
    "period_frequency": "Period and Frequency of Use",
    "affected_persons": "Affected Natural Persons",
    "specific_risks": "Specific Risks of Harm",
    "human_oversight": "Human Oversight Measures",
    "mitigation_escalation": "Mitigation and Escalation",
    "applicability_status": "Applicability and Status",
    "dpia_embed": "Embedded DPIA (Art 27(4))",
    "practitioner_notes": "Practitioner Notes",
}

# The 9 schema v2.1 FRIA field IDs (domain 17). Used for field-coverage
# attestation in test_all_fria_fields_referenced.
_FRIA_FIELD_IDS: tuple[str, ...] = (
    "fria_applicability_confirmed",
    "fria_assessment_status",
    "fria_decision_role",
    "fria_assessment_conducted",
    "fria_affected_parties_informed",
    "fria_concern_escalation_path",
    "fria_residual_risk_accepted",
    "fria_session_notes",
    "fria_risk_signal",
)


def _qa(answers: dict[str, str], key: str) -> str:
    """Return escaped answer text for ``key`` or empty string if missing."""
    val = answers.get(key, "") if answers else ""
    return escape(val) if val else ""


def _build_fria_body(result: EVFResult) -> str:
    """Build structured FRIA HTML body from EVFResult fria domain data.

    Embeds DPIA body verbatim per EU AI Act Art 27(4).

    Note: if multiple ``fria`` DomainResult rows exist (unlikely; FRIA is
    org-wide), only the first is rendered — we do not aggregate.
    """
    sections: list[str] = []
    fria_results = [dr for dr in result.domain_results if dr.domain_key == _FRIA_DOMAIN_KEY]
    fr = fria_results[0] if fria_results else None
    answers = fr.question_answers if fr else {}

    # -- Overview --
    sections.append('<div class="fria-section fria-overview">')
    sections.append(f"<h2>{_SECTION_LABELS['overview']}</h2>")
    if fr is not None:
        risk_class = fr.risk_signal.value.lower().replace("-", "_")
        applicability = _qa(answers, "fria_applicability_confirmed") or "n/a"
        status = _qa(answers, "fria_assessment_status") or "n/a"
        sections.append(
            f'<p><strong>Risk Signal:</strong> '
            f'<span class="risk-badge risk-{risk_class}">{escape(fr.risk_signal.value)}</span>'
            f' | <strong>Confidence:</strong> {escape(fr.confidence)}</p>'
        )
        sections.append(
            f'<p><strong>Applicability:</strong> {applicability}'
            f' | <strong>Status:</strong> {status}</p>'
        )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Intended Purpose and Process (Art 27(1)(a)) --
    sections.append('<div class="fria-section">')
    sections.append(f"<h2>{_SECTION_LABELS['purpose_process']}</h2>")
    purpose = _qa(answers, "fria_assessment_conducted")
    if purpose:
        sections.append(
            f"<p><strong>fria_assessment_conducted:</strong> {purpose}</p>"
        )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Period and Frequency of Use (Art 27(1)(b)) --
    sections.append('<div class="fria-section">')
    sections.append(f"<h2>{_SECTION_LABELS['period_frequency']}</h2>")
    if purpose:
        sections.append(
            f"<p>Scope and frequency derived from fria_assessment_conducted: {purpose}</p>"
        )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Affected Natural Persons (Art 27(1)(c)) --
    sections.append('<div class="fria-section">')
    sections.append(f"<h2>{_SECTION_LABELS['affected_persons']}</h2>")
    affected = _qa(answers, "fria_affected_parties_informed")
    if affected:
        sections.append(
            f"<p><strong>fria_affected_parties_informed:</strong> {affected}</p>"
        )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Specific Risks of Harm (Art 27(1)(d)) --
    sections.append('<div class="fria-section">')
    sections.append(f"<h2>{_SECTION_LABELS['specific_risks']}</h2>")
    if fr is not None:
        sections.append(
            f"<p><strong>fria_risk_signal:</strong> {escape(fr.risk_signal.value)}</p>"
        )
        if fr.derived_indicators:
            sections.append("<ul>")
            for key, val in fr.derived_indicators.items():
                label = key.replace("_", " ").title()
                sections.append(
                    f"<li><strong>{escape(label)}:</strong> {'Yes' if val else 'No'}</li>"
                )
            sections.append("</ul>")
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Human Oversight Measures (Art 27(1)(e)) --
    sections.append('<div class="fria-section">')
    sections.append(f"<h2>{_SECTION_LABELS['human_oversight']}</h2>")
    decision_role = _qa(answers, "fria_decision_role")
    if decision_role:
        sections.append(
            f"<p><strong>fria_decision_role:</strong> {decision_role}</p>"
        )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Mitigation and Escalation (Art 27(1)(f)) --
    sections.append('<div class="fria-section">')
    sections.append(f"<h2>{_SECTION_LABELS['mitigation_escalation']}</h2>")
    escalation = _qa(answers, "fria_concern_escalation_path")
    residual = _qa(answers, "fria_residual_risk_accepted")
    if escalation or residual:
        if escalation:
            sections.append(
                f"<p><strong>fria_concern_escalation_path:</strong> {escalation}</p>"
            )
        if residual:
            sections.append(
                f"<p><strong>fria_residual_risk_accepted:</strong> {residual}</p>"
            )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Applicability and Status (Art 27(2)) --
    sections.append('<div class="fria-section">')
    sections.append(f"<h2>{_SECTION_LABELS['applicability_status']}</h2>")
    applicability_text = _qa(answers, "fria_applicability_confirmed")
    status_text = _qa(answers, "fria_assessment_status")
    if applicability_text or status_text:
        if applicability_text:
            sections.append(
                f"<p><strong>fria_applicability_confirmed:</strong> {applicability_text}</p>"
            )
        if status_text:
            sections.append(
                f"<p><strong>fria_assessment_status:</strong> {status_text}</p>"
            )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    # -- Section: Embedded DPIA (Art 27(4)) — verbatim, unescaped --
    dpia_html = DPIARenderer().build_body(result)
    sections.append('<div class="fria-section fria-dpia-embed">')
    sections.append(f"<h2>{_SECTION_LABELS['dpia_embed']}</h2>")
    sections.append(dpia_html)
    sections.append("</div>")

    # -- Section: Practitioner Notes --
    sections.append('<div class="fria-section fria-notes">')
    sections.append(f"<h2>{_SECTION_LABELS['practitioner_notes']}</h2>")
    if fr is not None and fr.session_notes:
        sections.append(
            f'<p><strong>fria_session_notes:</strong> {escape(fr.session_notes)}</p>'
        )
    else:
        sections.append("<p>No FRIA data available.</p>")
    sections.append("</div>")

    return "\n".join(sections)


class FRIARenderer:
    """EU AI Act Art 27 FRIA artefact PDF renderer (standalone)."""

    DOC_TYPE = DocType.FRIA

    def render(self, result: EVFResult, context: ChromeContext) -> bytes:
        """Build FRIA PDF bytes from ``result`` via the chrome pipeline."""
        body_html = self.build_body(result)
        return build_pdf(context, body_html=body_html)

    def build_body(self, result: EVFResult) -> str:
        """Build the FRIA body HTML (with DPIA embedded per Art 27(4))."""
        return _build_fria_body(result)
