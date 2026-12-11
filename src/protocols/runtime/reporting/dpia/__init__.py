"""DPIARenderer — GDPR Art 35(7) DPIA artefact PDF (WQ-UNI-504).

Consumes EVFResult dpia domain data, produces structured DPIA PDF
with GDPR Art 35(7) sections. Standalone chrome consumer (no matrix base).

DPIA->FRIA Reuse Contract
--------------------------
DPIARenderer.build_body() returns structured HTML <div> sections that
WQ-UNI-503 FRIA renderer embeds verbatim per EU AI Act Art 27(4).
FRIA calls::

    from src.protocols.runtime.reporting.dpia import DPIARenderer
    dpia_html = DPIARenderer().build_body(evf_result)
    # embed dpia_html into FRIA body

The returned HTML uses stable CSS class names:
  - div.dpia-section      — each GDPR Art 35(7) section
  - div.dpia-overview     — risk signal + confidence header
  - div.dpia-questions    — question-answer pairs
  - div.dpia-notes        — practitioner session notes
"""
from __future__ import annotations

from html import escape

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType, build_pdf

_DPIA_DOMAIN_KEY = "dpia"

# GDPR Art 35(7) section labels
_SECTION_LABELS: dict[str, str] = {
    "overview": "DPIA Overview",
    "processing_description": "Systematic Description of Processing Operations and Purposes",
    "necessity_proportionality": "Assessment of Necessity and Proportionality",
    "risk_assessment": "Assessment of Risks to Rights and Freedoms",
    "mitigation": "Measures Envisaged to Address Risks",
}


def _build_dpia_body(result: EVFResult) -> str:
    """Build structured DPIA HTML body from EVFResult dpia domain data.

    Parameters
    ----------
    result:
        EVF computation result.

    Returns
    -------
    HTML string with GDPR Art 35(7) sections.
    """
    sections: list[str] = []

    # Filter dpia domain results
    dpia_results = [dr for dr in result.domain_results if dr.domain_key == _DPIA_DOMAIN_KEY]

    # -- Section 1: Overview --
    sections.append(f'<div class="dpia-section dpia-overview">')
    sections.append(f"<h2>{_SECTION_LABELS['overview']}</h2>")

    if not dpia_results:
        sections.append("<p>No DPIA domain data available.</p>")
        sections.append("</div>")
        sections.append(
            f'<div class="dpia-section"><h2>{_SECTION_LABELS["processing_description"]}</h2>'
            f"<p>No DPIA data to display.</p></div>"
        )
        sections.append(
            f'<div class="dpia-section"><h2>{_SECTION_LABELS["necessity_proportionality"]}</h2>'
            f"<p>No DPIA data to display.</p></div>"
        )
        sections.append(
            f'<div class="dpia-section"><h2>{_SECTION_LABELS["risk_assessment"]}</h2>'
            f"<p>No DPIA data to display.</p></div>"
        )
        sections.append(
            f'<div class="dpia-section"><h2>{_SECTION_LABELS["mitigation"]}</h2>'
            f"<p>No DPIA data to display.</p></div>"
        )
        return "\n".join(sections)

    for dr in dpia_results:
        risk_class = dr.risk_signal.value.lower().replace("-", "_")
        sections.append(
            f'<p><strong>Risk Signal:</strong> '
            f'<span class="risk-badge risk-{risk_class}">{escape(dr.risk_signal.value)}</span>'
            f' | <strong>Confidence:</strong> {escape(dr.confidence)}'
            f"</p>"
        )

        if dr.domain_label:
            sections.append(
                f"<p><strong>Domain:</strong> {escape(dr.domain_label)}</p>"
            )
    sections.append("</div>")

    # -- Section 2: Processing Description --
    sections.append(
        f'<div class="dpia-section dpia-questions">'
        f"<h2>{_SECTION_LABELS['processing_description']}</h2>"
    )
    if dpia_results and dpia_results[0].question_answers:
        sections.append("<ul>")
        for q_id, answer in dpia_results[0].question_answers.items():
            sections.append(
                f"<li><strong>{escape(q_id)}:</strong> {escape(answer)}</li>"
            )
        sections.append("</ul>")
    else:
        sections.append("<p>No processing description data available.</p>")
    sections.append("</div>")

    # -- Section 3: Necessity and Proportionality --
    sections.append(
        f'<div class="dpia-section dpia-questions">'
        f"<h2>{_SECTION_LABELS['necessity_proportionality']}</h2>"
    )
    if len(dpia_results) > 1 and dpia_results[1].question_answers:
        sections.append("<ul>")
        for q_id, answer in dpia_results[1].question_answers.items():
            sections.append(
                f"<li><strong>{escape(q_id)}:</strong> {escape(answer)}</li>"
            )
        sections.append("</ul>")
    elif dpia_results:
        # Reuse first result's data but under this section header
        notes = dpia_results[0].session_notes or "No specific necessity and proportionality data available."
        sections.append(f"<p>{escape(notes)}</p>")
    sections.append("</div>")

    # -- Section 4: Risk Assessment --
    sections.append(
        f'<div class="dpia-section">'
        f"<h2>{_SECTION_LABELS['risk_assessment']}</h2>"
    )
    if dpia_results:
        dr = dpia_results[0]
        sections.append(
            f"<p><strong>Risk Signal:</strong> {escape(dr.risk_signal.value)}</p>"
        )
        if dr.derived_indicators:
            sections.append("<ul>")
            for key, val in dr.derived_indicators.items():
                label = key.replace("_", " ").title()
                sections.append(
                    f"<li><strong>{escape(label)}:</strong> {'Yes' if val else 'No'}</li>"
                )
            sections.append("</ul>")
    sections.append("</div>")

    # -- Section 5: Mitigation Measures --
    sections.append(
        f'<div class="dpia-section dpia-notes">'
        f"<h2>{_SECTION_LABELS['mitigation']}</h2>"
    )
    if dpia_results and dpia_results[0].session_notes:
        sections.append(
            f"<p>{escape(dpia_results[0].session_notes)}</p>"
        )
    else:
        sections.append("<p>No mitigation measures documented.</p>")
    sections.append("</div>")

    return "\n".join(sections)


class DPIARenderer:
    """GDPR Art 35(7) DPIA artefact PDF renderer.

    Produces structured DPIA PDF from EVFResult dpia domain data.
    Defines the DPIA->FRIA reuse contract consumed by WQ-UNI-503.

    Reuse Contract
    --------------
    ``build_body(result)`` returns the DPIA body HTML. FRIA renderer calls
    this method and embeds the returned HTML into its own document body.
    """

    DOC_TYPE = DocType.DPIA

    def render(self, result: EVFResult, context: ChromeContext) -> bytes:
        """Build DPIA PDF from EVFResult.

        Parameters
        ----------
        result:
            EVF computation result containing dpia domain data.
        context:
            ChromeContext with DPIA doc type and document metadata.

        Returns
        -------
        Raw PDF bytes.
        """
        body_html = self.build_body(result)
        return build_pdf(context, body_html=body_html)

    def build_body(self, result: EVFResult) -> str:
        """Build DPIA body HTML (FRIA reuse contract).

        Returns structured HTML with GDPR Art 35(7) sections.
        FRIA renderer (WQ-UNI-503) calls this directly to embed
        the DPIA section verbatim per EU AI Act Art 27(4).

        Parameters
        ----------
        result:
            EVF computation result.

        Returns
        -------
        HTML string with ``div.dpia-section`` containers.
        """
        return _build_dpia_body(result)
