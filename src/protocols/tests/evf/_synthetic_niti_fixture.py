"""
Synthetic Niti EVF Intake Instrument PDF fixture generator.

Used by tests/evf/test_upload_parser.py. Generates an in-memory PDF with:
  - AcroForm text fields named per DOMAIN_META[domain].questions / notesField /
    riskSignalField + SessionMetadata fields.
  - /Info doc-info dict carrying instrument_id="evf-intake-v2-niti" +
    instrument_version="1.0" (or different markers, for variant fixtures).

Per WQ-UNI-3025 architect handoff §2.2:
  - No checked-in binary fixture; generated at test setup.
  - Faithful proxy until a real Niti PDF is supplied (separate follow-up).

Uses reportlab (already a top-level dep) to lay out the page + form fields,
then pypdf to set /Info metadata.
"""

from __future__ import annotations

import io
from typing import Optional

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas as _canvas

from src.protocols.runtime.evf._evf_domain_meta import (
    DOMAINS,
    DOMAIN_META,
    NITI_INSTRUMENT_ID,
    NITI_INSTRUMENT_VERSION,
    QUESTION_LABEL_MAP,
    RISK_SIGNAL_LABEL_MAP,
    SESSION_FIELDS,
    SESSION_LABEL_MAP,
)


def _all_form_field_names() -> list[str]:
    """Every form field a Niti template export would carry."""
    out: list[str] = [sf for sf in SESSION_FIELDS if sf != "prequal_gate_passed"]
    out.extend(f"sys_{t}_{i}" for t in ("vendor", "high_risk_classified", "intended_purpose") for i in range(1, 7))
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        out.extend(meta["questions"])
        if meta.get("is_per_system"):
            for i in range(1, meta["max_systems"] + 1):
                out.append(meta["notesField"].format(n=i))
        else:
            out.append(meta["notesField"])
        out.append(meta["riskSignalField"])
    return out


def build_synthetic_niti_pdf(
    field_values: Optional[dict[str, str]] = None,
    instrument_id: str = NITI_INSTRUMENT_ID,
    instrument_version: str = NITI_INSTRUMENT_VERSION,
    include_form_fields: bool = True,
) -> bytes:
    """
    Generate a synthetic Niti template PDF.

    Args:
        field_values: explicit map of form-field-name → value. Missing keys
            render an empty form field.
        instrument_id: value embedded into /Info as `instrument_id`.
            Pass a different string to test "wrong instrument_id" path.
        instrument_version: value embedded into /Info as `instrument_version`.
        include_form_fields: when False, no AcroForm fields are added (used
            for the wrong-instrument-id-fallthrough variant).

    Returns:
        PDF bytes (sanitizer-clean — no JS, no /OpenAction).
    """
    field_values = field_values or {}

    # ---- 1. reportlab pass: page + AcroForm fields ----
    buf = io.BytesIO()
    c = _canvas.Canvas(buf, pagesize=LETTER)
    width, height = LETTER
    c.setTitle("EVF Intake (synthetic)")
    c.setFont("Helvetica", 10)

    y = height - 50
    c.drawString(50, y, "Synthetic Niti EVF Intake Instrument")
    y -= 30

    if include_form_fields:
        form = c.acroForm
        for name in _all_form_field_names():
            value = field_values.get(name, "")
            label_y = y
            # label
            c.drawString(50, label_y, f"{name}:")
            # form field on the same line
            form.textfield(
                name=name,
                tooltip=name,
                value=value,
                x=220,
                y=label_y - 2,
                width=300,
                height=14,
                borderWidth=0,
                fontSize=9,
            )
            y -= 18
            if y < 60:
                c.showPage()
                c.setFont("Helvetica", 10)
                y = height - 50
    else:
        # Pure-text fallthrough variant: render labels but no AcroForm widgets.
        c.drawString(50, y, "(text-only PDF; no AcroForm fields)")

    c.save()
    pdf_bytes = buf.getvalue()

    # ---- 2. pypdf pass: rewrite /Info dict ----
    import pypdf

    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    writer = pypdf.PdfWriter(clone_from=reader)
    writer.add_metadata(
        {
            "/instrument_id": instrument_id,
            "/instrument_version": instrument_version,
        }
    )
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def build_heuristic_text_pdf(text: str) -> bytes:
    """
    Generate a plain-text PDF (no AcroForm) carrying `text`. Used to exercise
    the heuristic path. /Info has NO instrument_id marker.
    """
    buf = io.BytesIO()
    c = _canvas.Canvas(buf, pagesize=LETTER)
    width, height = LETTER
    c.setFont("Helvetica", 10)
    y = height - 50
    for line in text.splitlines():
        c.drawString(50, y, line)
        y -= 14
        if y < 40:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = height - 50
    c.save()
    return buf.getvalue()


def build_image_only_pdf() -> bytes:
    """
    Generate a PDF with no text content and no AcroForm — simulates a
    scanned-image / no-text-layer PDF.
    """
    buf = io.BytesIO()
    c = _canvas.Canvas(buf, pagesize=LETTER)
    # Don't draw any string or form; just an empty page.
    c.showPage()
    c.save()
    return buf.getvalue()


def build_full_niti_field_values() -> dict[str, str]:
    """Compose a field_values map with every field populated with a deterministic value."""
    out: dict[str, str] = {}
    out["session_organisation"] = "Niti Logic LLC"
    out["session_primary_contact"] = "A. Kingsbury"
    out["session_role_title"] = "Lead"
    out["session_date_of_intake"] = "2026-04-25"
    out["session_completed_by"] = "Practitioner"
    out["practitioner_name"] = "Test Practitioner"
    out["practitioner_email"] = "practitioner@example.com"
    out["session_reference"] = "EVF-2026-0001"
    out["instrument_id"] = NITI_INSTRUMENT_ID
    out["instrument_version"] = NITI_INSTRUMENT_VERSION
    out["assessment_type"] = "initial"
    out["prequal_gate_passed"] = "yes"
    out["prequal_id"] = "PREQUAL-EVF-2026-04-25T00:00:00Z"
    out["sys_count"] = "6"
    for i in range(1, 7):
        out[f"sys_vendor_{i}"] = f"Vendor {chr(64 + i)}"
        out[f"sys_high_risk_classified_{i}"] = "yes" if i % 2 == 1 else "no"
        out[f"sys_intended_purpose_{i}"] = f"Purpose {i}"
    _EUAIA_DOMAINS = {"tdg", "tdo", "lca", "pdt", "trc", "ail", "fria"}
    _EUAIA_PER_SYSTEM = {"tdg", "tdo", "lca", "pdt", "trc"}
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        for q in meta["questions"]:
            out[q] = f"answer for {q}"
        if meta.get("is_per_system"):
            for i in range(1, meta["max_systems"] + 1):
                out[meta["notesField"].format(n=i)] = f"notes for {d} sys {i}"
        elif meta["notesField"]:
            out[meta["notesField"]] = f"notes for {d}"
        if meta["riskSignalField"]:
            out[meta["riskSignalField"]] = "indicator_present"
    # Diagnostic summary
    for d in DOMAINS:
        notes = DOMAIN_META[d]["notesField"]
        if not notes:
            continue
        prefix = notes.split("_")[0]
        if d in _EUAIA_PER_SYSTEM:
            for i in range(1, DOMAIN_META[d]["max_systems"] + 1):
                out[f"diagnostic_euaia_priority_action_{prefix}_{i}"] = f"priority action {prefix} sys {i}"
        elif d in _EUAIA_DOMAINS:
            out[f"diagnostic_euaia_priority_action_{prefix}"] = f"priority action {prefix}"
        else:
            out[f"diagnostic_priority_action_{prefix}"] = f"priority action {prefix}"
    out["diagnostic_euaia_practitioner_notes"] = "euaia practitioner notes"
    out["diagnostic_practitioner_notes"] = "practitioner notes"
    out["diagnostic_recommended_next_steps"] = "recommended next steps"
    return out


def build_half_filled_niti_field_values() -> dict[str, str]:
    """Compose a field_values map filling only ~half of the form fields."""
    full = build_full_niti_field_values()
    keys = sorted(full.keys())
    # Drop every other key to leave roughly half empty.
    half: dict[str, str] = {}
    for i, k in enumerate(keys):
        if i % 2 == 0:
            half[k] = full[k]
    return half


def build_full_label_field_values() -> dict[str, str]:
    """Same values as build_full_niti_field_values, keyed by field_id.

    Convenience companion to build_label_based_pdf_text — the label-based
    fixture text is generated from these values, which the label-based
    extractor maps back via SESSION_LABEL_MAP / QUESTION_LABEL_MAP.
    """
    return build_full_niti_field_values()


def build_label_based_pdf_text(field_values: dict[str, str]) -> str:
    """Generate plain text that uses human-readable labels (Amelia DOCX style)
    instead of internal field_id:value lines.

    The produced text format:
        Organisation: Niti Logic LLC
        Primary Contact: A. Kingsbury
        ...

        Execution Boundary Ownership
        System and Decision Type: answer for ebo_system_and_decision_type
        ...
        Session Notes: notes for execution_boundary_ownership
        ■ Indicator present

        Incentive Alignment
        ...
    """
    lines: list[str] = []

    # Session fields (reverse SESSION_LABEL_MAP to get label by field_id).
    field_to_session_label = {v: k for k, v in SESSION_LABEL_MAP.items()}
    for sf in SESSION_FIELDS:
        if sf == "prequal_gate_passed":
            continue
        label = field_to_session_label.get(sf, sf)
        val = field_values.get(sf, "")
        lines.append(f"{label}: {val}" if val else f"{label}: ")
    lines.append("")

    # Per-domain blocks
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        lines.append(meta["label"])
        lines.append("")
        for q in meta["questions"]:
            q_label = QUESTION_LABEL_MAP.get(q, q)
            val = field_values.get(q, "")
            lines.append(f"{q_label}: {val}" if val else f"{q_label}: ")
        # Notes — derive label from notesField (strip shortcode prefix)
        raw = meta["notesField"]
        notes_label = raw.split("_", 1)[1].replace("_", " ").title() if "_" in raw else raw.replace("_", " ").title()
        lines.append(f"{notes_label}: {field_values.get(meta['notesField'], '')}")
        # Risk signal
        rs_val = field_values.get(meta["riskSignalField"], "not_present")
        for text, internal in RISK_SIGNAL_LABEL_MAP.items():
            if internal == rs_val:
                lines.append(text)
                break
        else:
            lines.append(f"RISK: {rs_val}")
        lines.append("")

    return "\n".join(lines)
