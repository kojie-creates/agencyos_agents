"""AssessmentRenderer — board-facing EVF assessment PDF (WQ-UNI-501).

Consumes EVFResult, produces narrative PDF with domain narrative,
archetype findings, and next-step sections. DocType: ASSESSMENT.

Independent of WQ-UNI-500 matrix renderer (separate doc family).
"""
from __future__ import annotations

from html import escape
from typing import Any

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType, build_pdf


def _build_assessment_body(result: EVFResult) -> str:
    """Build narrative HTML body from EVFResult.

    Sections:
      1. Domain narrative — per-domain risk signal + notes
      2. Archetype findings — detected archetypes with evidence
      3. Composite indicators — five boolean flags
      4. Next steps — practitioner recommendations
    """
    sections: list[str] = []

    # -- Section 1: Domain Narrative --
    sections.append('<h2>Domain Assessment Narrative</h2>')
    for dr in result.domain_results:
        risk_class = dr.risk_signal.value.lower().replace("-", "_")
        sections.append(f'''\
<div class="domain-block domain-{risk_class}">
  <h3>{escape(dr.domain_label)} <span class="risk-badge risk-{risk_class}">{escape(dr.risk_signal.value)}</span></h3>
  <p><strong>Confidence:</strong> {escape(dr.confidence)} | <strong>Domain ID:</strong> {dr.domain_id}</p>''')

        if dr.question_answers:
            sections.append('<ul class="qa-list">')
            for q_id, answer in dr.question_answers.items():
                sections.append(
                    f'<li><strong>{escape(q_id)}:</strong> {escape(answer[:200])}</li>'
                )
            sections.append('</ul>')

        if dr.session_notes:
            sections.append(
                f'<p class="session-notes"><em>Notes:</em> {escape(dr.session_notes)}</p>'
            )
        sections.append('</div>')

    # -- Section 2: Archetype Findings --
    if result.archetype_hits:
        sections.append('<h2>Archetype Findings</h2>')
        sections.append('<table class="archetype-table"><thead><tr>'
                        '<th>Archetype</th><th>Detected</th><th>Confidence</th><th>Evidence</th>'
                        '</tr></thead><tbody>')
        for ah in result.archetype_hits:
            status = "Yes" if ah.detected else "No"
            evidence = "; ".join(ah.evidence) if ah.evidence else "—"
            sections.append(f'<tr><td>{escape(ah.archetype)}</td>'
                            f'<td>{status}</td><td>{escape(ah.confidence)}</td>'
                            f'<td>{escape(evidence)}</td></tr>')
        sections.append('</tbody></table>')
    else:
        sections.append('<h2>Archetype Findings</h2><p>No archetype detection data available.</p>')

    # -- Section 3: Composite Indicators --
    ci = result.composite_indicators
    sections.append('<h2>Composite Indicators</h2>')
    sections.append('<table class="indicator-table"><thead><tr>'
                    '<th>Indicator</th><th>Status</th></tr></thead><tbody>')
    for field_name in (
        "execution_boundary_owned_by_operator",
        "incentive_inversion_present",
        "mandate_applies",
        "adversarial_robustness_demonstrated",
        "drift_detection_active",
    ):
        val = getattr(ci, field_name, False)
        label = field_name.replace("_", " ").title()
        icon = "⚠️" if val else "✅"
        sections.append(
            f'<tr><td>{escape(label)}</td>'
            f'<td>{icon} {"Yes" if val else "No"}</td></tr>'
        )
    sections.append('</tbody></table>')

    # -- Section 4: Next Steps --
    sections.append('<h2>Recommended Next Steps</h2>')
    if result.practitioner_recommendations:
        sections.append('<ol class="recommendations">')
        for rec in result.practitioner_recommendations:
            sections.append(f'<li>{escape(rec)}</li>')
        sections.append('</ol>')
    else:
        sections.append('<p>No recommendations at this time.</p>')

    return "\n".join(sections)


class AssessmentRenderer:
    """Board-facing EVF assessment PDF renderer.

    Produces narrative PDF with domain risk assessment, archetype
    findings, and next-step recommendations.
    """

    DOC_TYPE = DocType.ASSESSMENT

    def render(self, result: EVFResult, context: ChromeContext) -> bytes:
        """Build assessment PDF from EVFResult.

        Parameters
        ----------
        result:
            EVF computation result.
        context:
            ChromeContext with ASSESSMENT doc type.

        Returns
        -------
        Raw PDF bytes.
        """
        body_html = _build_assessment_body(result)
        return build_pdf(context, body_html=body_html)
