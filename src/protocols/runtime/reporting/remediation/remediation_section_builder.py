"""RemediationSectionBuilder — converts RemediationRow list into ReportSection list.

Each report builder (FRIA, ACR, Section3, Executive Summary) imports this
shared builder instead of duplicating the rendering logic.

SoD enforcement: verify performed_by != corrective action_owner at build time.
"""

from __future__ import annotations

from src.protocols.runtime.reporting.remediation.remediation_row import RemediationRow


# ---------------------------------------------------------------------------
# SoD enforcement
# ---------------------------------------------------------------------------


def validate_sod(row: RemediationRow) -> None:
    """Raise ValueError if verification performed_by == corrective action_owner."""
    if (
        row.verification is not None
        and row.corrective_action is not None
        and row.verification.performed_by == row.corrective_action.action_owner
    ):
        raise ValueError(
            f"SoD violation: verification.performed_by ({row.verification.performed_by}) "
            f"is the same as corrective_action.action_owner "
            f"({row.corrective_action.action_owner}) for violation "
            f"{row.violation_id}. The person who performed the corrective "
            f"action cannot also verify it (schema section 6)."
        )


# ---------------------------------------------------------------------------
# Status mapping helper
# ---------------------------------------------------------------------------


def map_remediation_status_to_escalation(status: str) -> str:
    """Map compute_status() output to escalation-like labels."""
    mapping = {
        "open": "ELEVATED",
        "contained": "ELEVATED",
        "corrected": "NOMINAL",
        "verified": "NOMINAL",
        "closed": "CLOSED",
    }
    return mapping.get(status, "ELEVATED")


# ---------------------------------------------------------------------------
# Section builder
# ---------------------------------------------------------------------------


def _format_sub_objects(row: RemediationRow) -> str:
    """Build content string from sub-objects present on the row."""
    parts: list[str] = []
    parts.append(f"Violation ID: {row.violation_id}")
    parts.append(f"Article: {row.article_ref}")
    parts.append(f"Obligation: {row.obligation_summary}")
    parts.append(f"Severity: {row.severity}")

    ca = row.containment_action
    if ca is not None:
        parts.append(f"Containment: {ca.action_taken} (by {ca.action_owner})")
        if ca.completed_at:
            parts.append(f"  Contained at: {ca.completed_at}")

    co = row.corrective_action
    if co is not None:
        parts.append(f"Corrective: {co.description} ({co.action_type}, by {co.action_owner})")
        if co.completed_at:
            parts.append(f"  Corrected at: {co.completed_at}")

    v = row.verification
    if v is not None:
        parts.append(f"Verification: {v.method} by {v.performed_at} — {v.result}")

    rp = row.recurrence_prevention
    if rp is not None:
        parts.append(f"Recurrence prevention: {len(rp.preventive_actions)} action(s) by {rp.owner}")

    rd = row.regulator_disclosure
    if rd is not None:
        parts.append(f"Regulator disclosure: {rd.regulator_body} ({rd.jurisdiction}) — {rd.status}")

    cs = row.closure_signoff
    if cs is not None:
        parts.append(f"Closure signoff: {cs.signed_by} at {cs.signed_at} ({cs.signature_ref})")

    if row.evidence_bundle_ref:
        parts.append(f"Evidence bundle: {row.evidence_bundle_ref}")

    return "\n".join(parts)


def build_remediation_sections(
    remediation_rows: list[RemediationRow],
    framework_id: str = "",
) -> list:
    """Convert remediation rows to ReportSection-compatible dicts.

    Each dict has heading, content, list_items keys matching ReportSection
    fields (avoiding direct import to prevent circular deps at module level).
    """
    from src.protocols.runtime.reporting.shared_chrome import ReportSection  # noqa: PLC0415

    if not remediation_rows:
        return [
            ReportSection(
                heading="Remediation",
                content="No remediation records for this reporting period.",
            )
        ]

    sections: list[ReportSection] = []

    # Summary section
    status_counts: dict[str, int] = {}
    for row in remediation_rows:
        s = row.compute_status()
        status_counts[s] = status_counts.get(s, 0) + 1

    summary_parts = [f"Total remediation tracks: {len(remediation_rows)}"]
    for status in ("open", "contained", "corrected", "verified", "closed"):
        count = status_counts.get(status, 0)
        if count > 0:
            summary_parts.append(f"  {status}: {count}")
    sections.append(
        ReportSection(
            heading="Remediation Status",
            content="\n".join(summary_parts),
        )
    )

    # Per-row sections
    for row in remediation_rows:
        validate_sod(row)
        status = row.compute_status()
        sections.append(
            ReportSection(
                heading=f"Remediation: {row.violation_id} ({status})",
                content=_format_sub_objects(row),
            )
        )

    return sections
