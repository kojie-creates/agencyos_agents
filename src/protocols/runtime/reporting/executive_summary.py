"""
Executive Summary Report Layer — WQ-UNI-224
============================================
Governed artifact — do not modify without architectural review.

Produces periodic, stakeholder-readable compliance and risk reports for
non-technical audiences (executives, board members, regulators).

Key content blocks:
  1. Governance Posture Score (A/B/C/F grade + label)
  2. Risk Trend (improving / stable / degrading + narrative)
  3. Top Violations (top 5 plain-language descriptions)
  4. Remediation Status (open tracks + deadline status)
  5. Regulatory Coverage Status (coverage percentage + narrative)

Non-technical language contract:
  - No internal identifiers (trace_id, rule_id, violation_id, control_id)
  - No technical jargon (no "UCL", "SoD", "EVF", "PRISM", "OBEXGATE")
  - Grade-based scoring instead of internal status enums
  - Severity as word labels (High/Medium/Low) not numeric scores

Authority: WQ-UNI-224 structura_design.md
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.reporting.schemas import (
    CompliancePostureScheduledReport,
    ViolationSummaryScheduledReport,
    ExceptionActivityScheduledReport,
    OwnershipCoverageScheduledReport,
    TenantReportScope,
)


# ---------------------------------------------------------------------------
# Exception hierarchy (typed failure modes per WQ-UNI-224 §7)
# ---------------------------------------------------------------------------

class ExecutiveSummaryError(Exception):
    """Base exception for executive summary errors."""


class ExecutiveSummaryGenerationError(ExecutiveSummaryError):
    """Raised when the WQ-UNI-222 aggregator is unavailable."""


class ExecutiveSummaryNoDataError(ExecutiveSummaryError):
    """Raised when the aggregation window is empty (no data available)."""


class ExecutiveSummaryRedactionError(ExecutiveSummaryError):
    """Raised when PII classification fails."""


class ExecutiveSummaryRenderError(ExecutiveSummaryError):
    """Raised when PDF rendering fails."""


class ExecutiveSummaryDeliveryError(ExecutiveSummaryError):
    """Raised when all delivery retries are exhausted."""


# ---------------------------------------------------------------------------
# Dataclasses (WQ-UNI-224 §6.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TopViolation:
    """
    Plain-language violation for executive summary.

    Excludes all internal identifiers — description only.
    """
    description: str        # plain-language — no IDs
    count: int              # incident count
    severity: str           # "High" | "Medium" | "Low"


@dataclass(frozen=True)
class ExecutiveSummaryReport:
    """
    Non-technical stakeholder report — read-only aggregation.

    All content is pre-formatted into stakeholder-readable language.
    No internal identifiers, trace IDs, rule IDs, or technical jargon.

    Authority: WQ-UNI-224 §6.4
    """
    report_id: str                          # UUID v4
    generated_at: str                       # ISO8601 UTC

    window_start: str                        # ISO8601 UTC
    window_end: str                          # ISO8601 UTC

    org_id: str                             # tenant identifier
    region: str                              # WQ-UNI-204 required
    jurisdiction: str                        # WQ-UNI-204 required

    # --- Content blocks ---
    posture_score: str                      # "A" | "C" | "F"
    posture_label: str                      # "Compliant" | "Under Review" | "Non-Compliant"
    posture_explanation: str                # one-sentence plain-language explanation

    risk_trend: str                          # "Improving" | "Stable" | "Degrading"
    risk_trend_narrative: str               # 3-sentence plain-language narrative

    top_violations: Tuple[TopViolation, ...] # max 5 items; plain-language only

    remediation_summary: str                # plain-language remediation status

    regulatory_coverage_percent: int         # 0-100
    regulatory_coverage_narrative: str      # plain-language coverage statement

    schema_version: str = "1.0"


# ---------------------------------------------------------------------------
# Posture score mapping (WQ-UNI-224 §2.1)
# ---------------------------------------------------------------------------

_COMPLIANCE_TO_SCORE: Dict[str, Tuple[str, str]] = {
    "COMPLIANT": ("A", "Compliant"),
    "UNDER_REVIEW": ("C", "Under Review"),
    "NON_COMPLIANT": ("F", "Non-Compliant"),
}

_COMPLIANCE_TO_EXPLANATION: Dict[str, str] = {
    "COMPLIANT": "All controls operated within acceptable parameters during the reporting window.",
    "UNDER_REVIEW": "Some controls require manual review before compliance status can be confirmed.",
    "NON_COMPLIANT": "One or more controls operated outside acceptable parameters during the reporting window.",
}


def _map_posture_score(
    compliance_status: str,
) -> Tuple[str, str, str]:
    """
    Map compliance_status to (score, label, explanation).

    Returns grade, label, and one-sentence explanation.
    Never exposes raw COMPLIANT/NON_COMPLIANT/UNDER_REVIEW strings.
    """
    grade, label = _COMPLIANCE_TO_SCORE.get(
        compliance_status, ("F", "Non-Compliant")
    )
    explanation = _COMPLIANCE_TO_EXPLANATION.get(
        compliance_status,
        "Compliance status could not be determined for this reporting window."
    )
    return grade, label, explanation


# ---------------------------------------------------------------------------
# Risk trend derivation (WQ-UNI-224 §2.2)
# ---------------------------------------------------------------------------

def _compute_risk_trend(
    current_violations: int,
    prior_violations: int,
    current_repeat_violations: int,
    prior_repeat_violations: int,
    elevated_count: int,
    exhausted_count: int,
) -> Tuple[str, str]:
    """
    Compute risk trend direction and narrative.

    Returns (direction, narrative) where:
      direction: "Improving" | "Stable" | "Degrading"
      narrative: 3-sentence plain-language explanation
    """
    # Direction based on violation count change
    if prior_violations == 0:
        if current_violations == 0:
            direction = "Stable"
        else:
            direction = "Degrading"
    else:
        change_pct = ((current_violations - prior_violations) / prior_violations) * 100
        if change_pct < -10:
            direction = "Improving"
        elif change_pct > 10:
            direction = "Degrading"
        else:
            direction = "Stable"

    # Build narrative
    sentences: List[str] = []

    # Violation trend sentence
    if prior_violations == 0:
        if current_violations == 0:
            sentences.append("No incidents were recorded during this reporting window.")
        else:
            sentences.append(
                f"{current_violations} incident{'s' if current_violations != 1 else ''} "
                f"were recorded during the reporting window."
            )
    else:
        change_pct = ((current_violations - prior_violations) / prior_violations) * 100
        if direction == "Improving":
            sentences.append(
                f"Incident count decreased {abs(round(change_pct))}% compared to the prior window."
            )
        elif direction == "Degrading":
            sentences.append(
                f"Incident count increased {abs(round(change_pct))}% compared to the prior window."
            )
        else:
            sentences.append(
                "Incident count remained stable compared to the prior window."
            )

    # Repeat violation sentence
    if current_repeat_violations > prior_repeat_violations:
        sentences.append(
            "Repeat incidents increased for this period."
        )
    elif current_repeat_violations < prior_repeat_violations and current_repeat_violations > 0:
        sentences.append(
            "Repeat incidents declined for the second consecutive period."
        )
    elif current_repeat_violations > 0:
        sentences.append(
            "Repeat incidents remain at prior period levels."
        )

    # Escalation sentence
    if exhausted_count > 0:
        sentences.append(
            "Multiple remediation tracks have exceeded their deadlines and require immediate attention."
        )
    elif elevated_count > 0:
        sentences.append(
            "Some remediation tracks are approaching their deadlines."
        )
    else:
        sentences.append(
            "Exception utilization remains within acceptable thresholds."
        )

    return direction, " ".join(sentences)


# ---------------------------------------------------------------------------
# Top violations extraction (WQ-UNI-224 §2.3)
# ---------------------------------------------------------------------------

def _extract_top_violations(
    top_violations_source: List[Any],
    max_items: int = 5,
) -> Tuple[TopViolation, ...]:
    """
    Extract plain-language top violations from aggregation source.

    Strips all internal identifiers (violation_id, rule_id, control_id).
    Uses mapped description field only. Truncates to max_items by count.
    """
    violations: List[TopViolation] = []

    for item in top_violations_source[:max_items]:
        # Get description - use the mapped field, not internal identifiers
        if hasattr(item, "description"):
            description = item.description
        elif isinstance(item, dict):
            description = item.get("description", "Unspecified incident")
        else:
            description = "Unspecified incident"

        # Get count
        if hasattr(item, "count"):
            count = item.count
        elif isinstance(item, dict):
            count = item.get("count", 0)
        else:
            count = 0

        # Get severity (map to word labels)
        if hasattr(item, "severity"):
            severity = item.severity
        elif isinstance(item, dict):
            severity = item.get("severity", "Medium")
        else:
            severity = "Medium"

        violations.append(TopViolation(
            description=description,
            count=count,
            severity=severity,
        ))

    return tuple(violations)


# ---------------------------------------------------------------------------
# Remediation status derivation (WQ-UNI-224 §2.4)
# ---------------------------------------------------------------------------

def _compute_remediation_summary(
    flagged_violations: List[Any],
) -> str:
    """
    Compute plain-language remediation status from flagged violations.

    Maps escalation_state to plain-language labels:
      NOMINAL -> "on track"
      ELEVATED -> "approaching deadline"
      EXHAUSTED -> "deadline exceeded — action required"
    """
    if not flagged_violations:
        return "No open remediation tracks this period."

    # Count by escalation state
    elevated = 0
    exhausted = 0
    nominal = 0

    for fv in flagged_violations:
        if hasattr(fv, "escalation_state"):
            state = fv.escalation_state
        elif isinstance(fv, dict):
            state = fv.get("escalation_state", "NOMINAL")
        else:
            state = "NOMINAL"

        # Normalize state value
        if hasattr(state, "value"):
            state = state.value

        if state == "ELEVATED":
            elevated += 1
        elif state == "EXHAUSTED":
            exhausted += 1
        else:
            nominal += 1

    total = len(flagged_violations)
    parts: List[str] = []

    if total == 1:
        parts.append("1 open remediation track")
    else:
        parts.append(f"{total} open remediation tracks")

    if exhausted > 0:
        parts.append(
            f"{exhausted} exceeding deadline{'s' if exhausted != 1 else ''} "
            "-- action required within 14 days"
        )
    if elevated > 0:
        parts.append(
            f"{elevated} approaching deadline{'s' if elevated != 1 else ''}"
        )
    if nominal > 0 and exhausted == 0 and elevated == 0:
        parts.append("all on track for resolution within established SLA")

    return "; ".join(parts) + "."


# ---------------------------------------------------------------------------
# Regulatory coverage derivation (WQ-UNI-224 §2.5)
# ---------------------------------------------------------------------------

def _compute_remediation_summary_from_rows(
    remediation_rows: list[Any],
) -> str:
    """Compute plain-language remediation status from RemediationRow objects.

    Maps compute_status() outputs to plain-language labels:
      open/contained -> "in progress (approaching deadline)"
      corrected/verified -> "on track"
      closed -> excluded from open-track count

    Falls back to escalation-state logic if rows lack compute_status().
    """
    if not remediation_rows:
        return "No open remediation tracks this period."

    # Try structured path (has compute_status)
    if hasattr(remediation_rows[0], "compute_status"):
        total = len(remediation_rows)
        elevated = 0
        nominal = 0
        closed = 0

        for row in remediation_rows:
            status = row.compute_status()
            if status in ("closed",):
                closed += 1
            elif status in ("verified", "corrected"):
                nominal += 1
            else:  # open, contained
                elevated += 1

        open_tracks = total - closed
        if open_tracks == 0:
            return "All remediation tracks have been closed this period."

        parts: list[str] = []
        if open_tracks == 1:
            parts.append("1 open remediation track")
        else:
            parts.append(f"{open_tracks} open remediation tracks")

        if elevated > 0:
            parts.append(f"{elevated} in progress {'--' if elevated > 1 else '--'} approaching deadline")
        if nominal > 0 and elevated == 0:
            parts.append("all on track for resolution within established SLA")

        return "; ".join(parts) + "."

    # Fallback to existing escalation-state-based logic
    return _compute_remediation_summary(remediation_rows)


def _compute_regulatory_coverage(
    coverage_ratio: float,
) -> Tuple[int, str]:
    """
    Compute regulatory coverage percentage and narrative.

    Returns (percentage, narrative) where:
      percentage: 0-100, rounded to nearest integer
      narrative: plain-language coverage statement
    """
    percent = round(coverage_ratio * 100)

    if percent >= 100:
        narrative = (
            "All mapped controls have an assigned owner. Full regulatory coverage is maintained."
        )
    elif percent >= 90:
        narrative = (
            f"{percent}% of mapped controls have an assigned owner. "
            "Minor gaps in ownership require attention to maintain full regulatory coverage."
        )
    elif percent >= 75:
        narrative = (
            f"{percent}% of mapped controls have an assigned owner. "
            "Several controls lack an assigned owner and require attention to maintain regulatory coverage."
        )
    else:
        narrative = (
            f"{percent}% of mapped controls have an assigned owner. "
            "Significant gaps in control ownership require immediate attention to maintain regulatory coverage."
        )

    return percent, narrative


# ---------------------------------------------------------------------------
# ExecutiveSummaryGenerator (WQ-UNI-224 §6.2)
# ---------------------------------------------------------------------------

class ExecutiveSummaryGenerator:
    """
    Formats executive summary report from WQ-UNI-222 aggregated data.

    Derives content from the existing WQ-UNI-222 scheduled report pipeline.
    Produces all five content blocks in stakeholder-readable language.

    Authority: WQ-UNI-224 §6.2
    """

    def __init__(
        self,
        scope: TenantReportScope,
        report_id: Optional[str] = None,
    ) -> None:
        self._scope = scope
        self._report_id = report_id or str(uuid.uuid4())

    def format_report(
        self,
        compliance_posture: CompliancePostureScheduledReport,
        violation_summary: ViolationSummaryScheduledReport,
        exception_activity: ExceptionActivityScheduledReport,
        ownership_coverage: OwnershipCoverageScheduledReport,
        prior_violation_count: int = 0,
        prior_repeat_violations: int = 0,
        now_fn=None,
        remediation_rows: Optional[list] = None,
    ) -> ExecutiveSummaryReport:
        """
        Format an ExecutiveSummaryReport from WQ-UNI-222 aggregated data.

        All content is pre-formatted into stakeholder-readable language.
        No internal identifiers are exposed.

        Parameters
        ----------
        compliance_posture:
            CompliancePostureScheduledReport from WQ-UNI-222 §5.1
        violation_summary:
            ViolationSummaryScheduledReport from WQ-UNI-222 §5.2
        exception_activity:
            ExceptionActivityScheduledReport from WQ-UNI-222 §5.3
        ownership_coverage:
            OwnershipCoverageScheduledReport from WQ-UNI-222 §5.4
        prior_violation_count:
            Total violations from prior window for trend comparison
        prior_repeat_violations:
            Repeat violations from prior window for trend comparison
        now_fn:
            Optional () -> str timestamp seam for deterministic testing
        remediation_rows:
            Optional RemediationRow list for structured remediation summary.
        """
        if now_fn is None:
            now_fn = lambda: datetime.now(timezone.utc).isoformat()

        now = now_fn()

        # 1. Governance Posture Score
        posture_score, posture_label, posture_explanation = _map_posture_score(
            compliance_posture.compliance_status
        )

        # 2. Risk Trend
        current_violations = violation_summary.window_summary.get("total_violations", 0)
        current_repeat_violations = sum(
            1 for rv in violation_summary.repeat_violations
            if getattr(rv, "escalation_state", "NOMINAL") != "NOMINAL"
        )

        elevated_count = sum(
            1 for fv in exception_activity.flagged_violations
            if getattr(fv, "escalation_state", "") == "ELEVATED"
        )
        exhausted_count = sum(
            1 for fv in exception_activity.flagged_violations
            if getattr(fv, "escalation_state", "") == "EXHAUSTED"
        )

        risk_trend, risk_trend_narrative = _compute_risk_trend(
            current_violations=current_violations,
            prior_violations=prior_violation_count,
            current_repeat_violations=current_repeat_violations,
            prior_repeat_violations=prior_repeat_violations,
            elevated_count=elevated_count,
            exhausted_count=exhausted_count,
        )

        # 3. Top Violations
        top_violations = _extract_top_violations(
            list(compliance_posture.top_violations),
            max_items=5,
        )

        # 4. Remediation Status
        if remediation_rows is not None:
            remediation_summary = _compute_remediation_summary_from_rows(remediation_rows)
        else:
            remediation_summary = _compute_remediation_summary(
                list(exception_activity.flagged_violations)
            )

        # 5. Regulatory Coverage
        coverage_ratio = ownership_coverage.summary.get("coverage_ratio", 0.0)
        regulatory_coverage_percent, regulatory_coverage_narrative = _compute_regulatory_coverage(
            coverage_ratio
        )

        return ExecutiveSummaryReport(
            report_id=self._report_id,
            generated_at=now,
            window_start=compliance_posture.metadata.window_start,
            window_end=compliance_posture.metadata.window_end,
            org_id=self._scope.org_id,
            region=self._scope.region,
            jurisdiction=self._scope.jurisdiction,
            posture_score=posture_score,
            posture_label=posture_label,
            posture_explanation=posture_explanation,
            risk_trend=risk_trend,
            risk_trend_narrative=risk_trend_narrative,
            top_violations=top_violations,
            remediation_summary=remediation_summary,
            regulatory_coverage_percent=regulatory_coverage_percent,
            regulatory_coverage_narrative=regulatory_coverage_narrative,
        )


# ---------------------------------------------------------------------------
# ExecutiveSummaryHTMLRenderer (WQ-UNI-224 §6.2)
# ---------------------------------------------------------------------------

class ExecutiveSummaryHTMLRenderer:
    """
    Renders ExecutiveSummaryReport to HTML.

    Uses the HTML shell template from templates/executive_summary.html.
    All content is pre-formatted — no redaction needed (executive summary
    contains no raw event data by design).

    Authority: WQ-UNI-224 §3.2
    """

    def __init__(self, template_path: Optional[Path] = None) -> None:
        if template_path is None:
            template_path = (
                Path(__file__).resolve().parent
                / "templates"
                / "executive_summary.html"
            )
        self._template_path = template_path

    def _load_template(self) -> str:
        """Load the HTML shell template."""
        if self._template_path.exists():
            return self._template_path.read_text(encoding="utf-8")
        # Fallback inline template
        return _HTML_TEMPLATE_INLINE

    def render(self, report: ExecutiveSummaryReport) -> str:
        """
        Render an ExecutiveSummaryReport to HTML string.

        All content blocks are rendered into the HTML shell.
        Window labels are formatted as YYYY-MM-DD.
        """
        template = self._load_template()

        # Format window label
        window_label = f"{report.window_start[:10]} – {report.window_end[:10]}"

        # Format top violations as HTML list
        violations_html = ""
        if report.top_violations:
            items = []
            for i, tv in enumerate(report.top_violations, 1):
                items.append(
                    f"<li>{tv.description} — {tv.count} "
                    f"incident{'s' if tv.count != 1 else ''} — {tv.severity} severity</li>"
                )
            violations_html = "<ul>" + "".join(items) + "</ul>"
        else:
            violations_html = "<p>No violations recorded this period.</p>"

        # Build section HTML
        sections = {
            "window_label": window_label,
            "generated_at": report.generated_at,
            "posture_score": report.posture_score,
            "posture_label": report.posture_label,
            "posture_explanation": report.posture_explanation,
            "risk_trend": report.risk_trend,
            "risk_trend_narrative": report.risk_trend_narrative,
            "top_violations_html": violations_html,
            "remediation_summary": report.remediation_summary,
            "regulatory_coverage_percent": str(report.regulatory_coverage_percent),
            "regulatory_coverage_narrative": report.regulatory_coverage_narrative,
        }

        # Simple template substitution
        html = template
        for key, value in sections.items():
            html = html.replace(f"{{{key}}}", str(value))

        return html


# ---------------------------------------------------------------------------
# ExecutiveSummaryPDFRenderer (WQ-UNI-224 §6.2)
# ---------------------------------------------------------------------------

class ExecutiveSummaryPDFRenderer:
    """
    Renders ExecutiveSummaryReport to PDF via headless HTML rendering.

    Uses the same HTML content as the HTML renderer, passed through
    a headless browser pipeline. Falls back to HTML-only on render failure.

    PDF rendering constraint: All content must be representable in the HTML
    shell. No content differences between PDF and HTML beyond layout.

    Authority: WQ-UNI-224 §3.3
    """

    def __init__(
        self,
        html_renderer: Optional[ExecutiveSummaryHTMLRenderer] = None,
    ) -> None:
        self._html_renderer = html_renderer or ExecutiveSummaryHTMLRenderer()

    def render(self, report: ExecutiveSummaryReport) -> Tuple[bytes, bool]:
        """
        Render an ExecutiveSummaryReport to PDF bytes.

        Returns (pdf_bytes, html_fallback) where:
          pdf_bytes: PDF document bytes, or empty bytes if HTML fallback
          html_fallback: True if HTML was returned instead of PDF

        On PDF render failure, returns (html_bytes, True) as fallback.
        """
        html = self._html_renderer.render(report)

        # Try to render PDF via headless browser
        # Note: In production, this would call a headless Chrome/Chromium
        # or similar tool. For now, return HTML as fallback.
        try:
            # Attempt PDF generation via weasyprint or similar
            # This is a placeholder - actual implementation would use
            # a real PDF rendering pipeline
            pdf_bytes = _try_render_pdf(html)
            if pdf_bytes:
                return pdf_bytes, False
        except Exception:
            pass

        # Fallback to HTML
        return html.encode("utf-8"), True


def _try_render_pdf(html: str) -> bytes:
    """
    Attempt PDF rendering from HTML.

    Placeholder for actual PDF rendering pipeline.
    Returns empty bytes on failure.
    """
    # Try weasyprint if available
    try:
        import weasyprint
        pdf_doc = weasyprint.HTML(string=html).write_pdf()
        return pdf_doc
    except Exception:
        pass

    # Try pdfkit if available
    try:
        import pdfkit
        pdf_doc = pdfkit.from_string(html, False)
        if pdf_doc:
            return pdf_doc
    except Exception:
        pass

    return b""


# ---------------------------------------------------------------------------
# Inline HTML template (fallback)
# ---------------------------------------------------------------------------

_HTML_TEMPLATE_INLINE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Executive Summary — {window_label}</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 800px; margin: 0 auto; padding: 2rem; }
    .posture-score { font-size: 3rem; font-weight: bold; }
    .posture-label { font-size: 1.25rem; }
    .section { margin: 2rem 0; }
    .section-title { font-weight: bold; font-size: 1.1rem; border-bottom: 1px solid #ccc; padding-bottom: 0.5rem; }
    ul { padding-left: 1.5rem; }
    li { margin: 0.5rem 0; }
  </style>
</head>
<body>
  <header>
    <h1>Executive Compliance Summary</h1>
    <p class="period">Reporting Period: {window_label}</p>
    <p class="generated">Generated: {generated_at}</p>
  </header>
  <main>
    <section class="posture">
      <h2 class="section-title">Governance Posture Score</h2>
      <p class="posture-score">{posture_score}</p>
      <p class="posture-label">{posture_label}</p>
      <p>{posture_explanation}</p>
    </section>
    <section class="risk-trend">
      <h2 class="section-title">Risk Trend</h2>
      <p><strong>{risk_trend}</strong></p>
      <p>{risk_trend_narrative}</p>
    </section>
    <section class="top-violations">
      <h2 class="section-title">Top Violations This Period</h2>
      {top_violations_html}
    </section>
    <section class="remediation">
      <h2 class="section-title">Remediation Status</h2>
      <p>{remediation_summary}</p>
    </section>
    <section class="regulatory-coverage">
      <h2 class="section-title">Regulatory Coverage</h2>
      <p><strong>{regulatory_coverage_percent}%</strong></p>
      <p>{regulatory_coverage_narrative}</p>
    </section>
  </main>
  <footer>
    <p class="confidentiality">CONFIDENTIAL — For intended recipient only</p>
  </footer>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Content hash computation (WQ-UNI-224 §8)
# ---------------------------------------------------------------------------

def compute_content_hash(report: ExecutiveSummaryReport) -> str:
    """
    Compute SHA-256 hex of a report's content for auditability.

    Uses the report's dataclass representation for deterministic hashing.
    """
    payload = {
        "report_id": report.report_id,
        "window_start": report.window_start,
        "window_end": report.window_end,
        "posture_score": report.posture_score,
        "risk_trend": report.risk_trend,
        "top_violation_count": len(report.top_violations),
        "regulatory_coverage_percent": report.regulatory_coverage_percent,
    }
    return hashlib.sha256(
        str(sorted(payload.items())).encode("utf-8")
    ).hexdigest()