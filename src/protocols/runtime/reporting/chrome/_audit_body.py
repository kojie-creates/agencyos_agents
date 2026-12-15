"""Build audit report HTML body for PDFShift pipeline."""

from __future__ import annotations

from html import escape


def build_audit_body(
    *,
    workflow_name: str,
    assessed_at: str,
    org_name: str,
    total_steps: int,
    gaps_found: int,
    gap_summary: list[dict],
    recommendations: list[str],
    step_reports: list[dict],
    authority_flow_diagram: str = "",
) -> str:
    """Build HTML body for audit report PDF.

    Parameters
    ----------
    workflow_name:
        Name of the assessed workflow.
    assessed_at:
        ISO 8601 assessment timestamp.
    org_name:
        Organization name.
    total_steps:
        Total steps assessed.
    gaps_found:
        Number of gaps found.
    gap_summary:
        Gap category summary list, each with keys:
        category, occurrences, weight_pct, description.
    recommendations:
        List of recommendation strings.
    step_reports:
        Per-step detail list, each with keys:
        step_name, is_gap, gap_details (list of dicts with
        category, weight_pct, description), recommendations (list[str]).
    authority_flow_diagram:
        Optional monospace authority diagram text.

    Returns
    -------
    HTML string for injection into ``body_content`` slot.
    """
    sections = []

    # Metadata header
    sections.append(f"""\
<div class="audit-metadata">
  <table class="metadata-table">
    <tr><td class="metadata-label">Organization</td><td>{escape(org_name)}</td></tr>
    <tr><td class="metadata-label">Workflow</td><td>{escape(workflow_name)}</td></tr>
    <tr><td class="metadata-label">Assessment Date</td><td>{assessed_at}</td></tr>
  </table>
</div>""")

    # Summary bar
    status_class = "clean" if gaps_found == 0 else "has-gaps"
    status_label = "No Gaps Found" if gaps_found == 0 else f"{gaps_found} Gap(s) Found"
    sections.append(f"""\
<div class="audit-summary {status_class}">
  <table class="summary-table">
    <tr>
      <td class="summary-stat"><strong>{total_steps}</strong> Steps Assessed</td>
      <td class="summary-stat"><strong>{gaps_found}</strong> {status_label}</td>
    </tr>
  </table>
</div>""")

    # Gap summary table
    if gap_summary:
        rows = "".join(
            f"""\
    <tr>
      <td>{escape(g["category"])}</td>
      <td>{g["occurrences"]}</td>
      <td>{g["weight_pct"]}%</td>
      <td>{escape(g["description"])}</td>
    </tr>"""
            for g in gap_summary
        )
        sections.append(f"""\
<h2>Gap Categories</h2>
<table class="audit-table">
  <thead>
    <tr>
      <th>Gap Category</th>
      <th>Occurrences</th>
      <th>Weight</th>
      <th>Description</th>
    </tr>
  </thead>
  <tbody>
{rows}
  </tbody>
</table>""")

    # Recommendations
    if recommendations:
        items = "".join(f"    <li>{escape(r)}</li>\n" for r in recommendations)
        sections.append(f"""\
<h2>Recommendations</h2>
<ol class="recommendations">
{items}</ol>""")
    else:
        sections.append("""\
<h2>Recommendations</h2>
<p>No gaps found — no recommendations at this time.</p>""")

    # Step-by-step detail
    if step_reports:
        sections.append("<h2>Step Details</h2>")
        for step in step_reports:
            gap_indicator = (
                '<span class="gap-badge gap-yes">Gap</span>'
                if step.get("is_gap")
                else '<span class="gap-badge gap-no">Pass</span>'
            )
            sections.append(f"""\
<div class="step-block">
  <h3>{gap_indicator} {escape(step.get("step_name", ""))}</h3>""")
            if step.get("gap_details"):
                rows = "".join(
                    f"""\
    <tr>
      <td>{escape(d["category"])}</td>
      <td>{d["weight_pct"]}%</td>
      <td>{escape(d["description"])}</td>
    </tr>"""
                    for d in step["gap_details"]
                )
                sections.append(f"""\
  <table class="audit-table">
    <thead>
      <tr><th>Gap Category</th><th>Weight</th><th>Description</th></tr>
    </thead>
    <tbody>
{rows}
    </tbody>
  </table>""")
            if step.get("recommendations"):
                items = "".join(
                    f"      <li>{escape(r)}</li>\n" for r in step["recommendations"]
                )
                sections.append(f"""\
  <ol class="recommendations">
{items}  </ol>""")
            sections.append("</div>")

    # Authority flow diagram
    if authority_flow_diagram and authority_flow_diagram.strip():
        sections.append(f"""\
<h2>Authority Flow Diagram</h2>
<pre class="authority-flow">{escape(authority_flow_diagram)}</pre>""")

    return "\n".join(sections)
