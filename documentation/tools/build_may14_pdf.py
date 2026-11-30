from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor, black, white, grey
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
import json, datetime

OUTPUT = "C:/Users/felix/Downloads/may14_versionCheck.pdf"

doc = SimpleDocTemplate(
    OUTPUT,
    pagesize=letter,
    rightMargin=0.75 * inch,
    leftMargin=0.75 * inch,
    topMargin=0.75 * inch,
    bottomMargin=0.75 * inch,
)

styles = getSampleStyleSheet()

H1 = ParagraphStyle(
    "H1",
    parent=styles["Normal"],
    fontSize=18,
    fontName="Helvetica-Bold",
    spaceAfter=4,
    textColor=HexColor("#1a1a2e"),
)
H3 = ParagraphStyle(
    "H3",
    parent=styles["Normal"],
    fontSize=10,
    fontName="Helvetica-Bold",
    spaceAfter=2,
    spaceBefore=8,
    textColor=HexColor("#0f3460"),
)
BODY = ParagraphStyle(
    "BODY",
    parent=styles["Normal"],
    fontSize=9,
    fontName="Helvetica",
    spaceAfter=2,
    leading=13,
)
Q = ParagraphStyle(
    "Q",
    parent=styles["Normal"],
    fontSize=9,
    fontName="Helvetica-Bold",
    spaceAfter=1,
    leading=13,
    textColor=HexColor("#1a1a2e"),
)
ANSWER_LINE = ParagraphStyle(
    "ANSWER",
    parent=styles["Normal"],
    fontSize=9,
    fontName="Helvetica",
    spaceAfter=6,
    textColor=HexColor("#888888"),
)
META = ParagraphStyle(
    "META",
    parent=styles["Normal"],
    fontSize=8,
    fontName="Helvetica-Oblique",
    textColor=HexColor("#888888"),
)
DOMAIN_INTRO = ParagraphStyle(
    "DOMAIN_INTRO",
    parent=styles["Normal"],
    fontSize=8.5,
    fontName="Helvetica-Oblique",
    textColor=HexColor("#555555"),
    spaceAfter=6,
    leading=12,
)

SEC_BG = HexColor("#e94560")
DOM_BG = HexColor("#0f3460")
WHITE = white


def section_header(text, num=None):
    label = f"SECTION {num} -- " if num else ""
    t = Table(
        [
            [
                Paragraph(
                    f"<b>{label}{text}</b>",
                    ParagraphStyle(
                        "SH",
                        parent=styles["Normal"],
                        fontSize=12,
                        fontName="Helvetica-Bold",
                        textColor=WHITE,
                    ),
                )
            ]
        ],
        colWidths=[7 * inch],
    )
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SEC_BG),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    return t


def domain_header(text, num, shortcode):
    t = Table(
        [
            [
                Paragraph(
                    f"<b>DOMAIN {num}: {text} ({shortcode.upper()})</b>",
                    ParagraphStyle(
                        "DH",
                        parent=styles["Normal"],
                        fontSize=11,
                        fontName="Helvetica-Bold",
                        textColor=WHITE,
                    ),
                )
            ]
        ],
        colWidths=[7 * inch],
    )
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), DOM_BG),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    return t


def emit_field(f):
    tag = f["tag"]
    question = f.get("question") or f.get("label", "")
    if not question:
        return
    required = f.get("required", True)
    q_text = f"<b>{tag}</b>{' *' if required else ''} -- {question}"
    story.append(Paragraph(q_text, Q))
    if f.get("options"):
        opts = " | ".join(
            o.get("label", "") if isinstance(o, dict) else o for o in f["options"]
        )
        story.append(Paragraph(f"<i>Options: {opts}</i>", BODY))
    story.append(Paragraph("Answer: " + "_" * 80, ANSWER_LINE))


with open("C:/Users/felix/Desktop/Orin/runtime/data/event_final.json") as f:
    data = json.load(f)

story = []

# Cover
story.append(Spacer(1, 0.5 * inch))
story.append(Paragraph("event Intake Instrument", H1))
story.append(
    Paragraph(
        "with EU AI Act Addendum",
        ParagraphStyle("SUB", parent=H1, fontSize=14, textColor=HexColor("#0f3460")),
    )
)
story.append(Spacer(1, 0.1 * inch))
story.append(
    Paragraph(
        f"Schema version: {data['schema_version']}  |  Instrument: {data['instrument_id']} v{data['instrument_version']}",
        META,
    )
)
story.append(Paragraph(f"Generated: {datetime.date.today().isoformat()}", META))
story.append(HRFlowable(width="100%", thickness=2, color=SEC_BG))
story.append(Spacer(1, 0.1 * inch))
story.append(
    Paragraph(
        "This document contains all instrument questions in full. "
        "Field IDs are in the canonical spec (event DOCX form -- canonical field IDs v2). "
        "Answer each question in the space provided.",
        BODY,
    )
)
story.append(Spacer(1, 0.15 * inch))

# -- Section 1: Session Metadata --
story.append(section_header("Session Metadata", 1))
story.append(
    Paragraph(
        "Complete before the intake session. Pre-fill where possible.", DOMAIN_INTRO
    )
)
session_fields = next(
    s for s in data["sections"] if s["section_id"] == "session_metadata"
)["fields"]
for f in session_fields:
    emit_field(f)

# -- Section 2: Practitioner Identification --
story.append(section_header("Practitioner Identification", 2))
pract_fields = next(
    s for s in data["sections"] if s["section_id"] == "practitioner_identification"
)["fields"]
for f in pract_fields:
    emit_field(f)

# -- Section 3: System Inventory --
story.append(section_header("AI System Inventory", 3))
story.append(
    Paragraph(
        "Complete before per-system domains. List each AI system in scope.",
        DOMAIN_INTRO,
    )
)
sys_sec = next(s for s in data["sections"] if s["section_id"] == "system_inventory")
for f in sys_sec["fixed_fields"]:
    emit_field(f)
story.append(
    Paragraph(
        "<b>Per-system fields (repeat for each system in scope, n = 1..6):</b>", H3
    )
)
for f in sys_sec["per_system_fields_template"]:
    tag_base = f["tag"].replace("_{n}", "_<i>n</i>")
    question = f.get("question") or f.get("label", "")
    q_text = f"<b>{tag_base}</b>{' *' if f.get('required') else ''} -- {question}"
    story.append(Paragraph(q_text, Q))
    if f.get("options"):
        opts = " | ".join(
            str(o) if isinstance(o, str) else o.get("label", "") for o in f["options"]
        )
        story.append(Paragraph(f"<i>Options: {opts}</i>", BODY))
    story.append(Paragraph("Answer: " + "_" * 80, ANSWER_LINE))

# -- Section 4: event v2 Base Domains 1-10 --
story.append(section_header("event Domains -- v2 Base (Domains 1-10)", 4))
story.append(
    Paragraph(
        "10 governance domains. Each completed once per intake session.", DOMAIN_INTRO
    )
)
v2_sec = next(s for s in data["sections"] if s["section_id"] == "v2_base_domains")
for d in v2_sec["domains"]:
    if d["domain_number"] > 10:
        break
    story.append(domain_header(d["title"], d["domain_number"], d["shortcode"]))
    if d.get("intro"):
        story.append(Paragraph(d["intro"], DOMAIN_INTRO))
    for f in d["fields"]:
        emit_field(f)
    story.append(Spacer(1, 0.08 * inch))

# -- Section 5: EU AI Act Addendum Domains 11-17 --
story.append(section_header("EU AI Act Addendum -- Domains 11-17", 5))
story.append(
    Paragraph(
        "Domains 11-15 completed per system. Domains 16-17 completed once organisation-wide.",
        DOMAIN_INTRO,
    )
)
for d in v2_sec["domains"]:
    if d["domain_number"] <= 10:
        continue
    story.append(domain_header(d["title"], d["domain_number"], d["shortcode"]))
    if d.get("intro"):
        story.append(Paragraph(d["intro"], DOMAIN_INTRO))
    if d.get("fields"):
        for f in d["fields"]:
            emit_field(f)
    else:
        story.append(
            Paragraph(
                "<i>(No standalone questions -- see system-specific per-system fields below)</i>",
                BODY,
            )
        )
    story.append(Spacer(1, 0.08 * inch))

# -- Section 6: Diagnostic Summary --
story.append(section_header("Diagnostic Summary", 6))
story.append(
    Paragraph("Completed by practitioner after the intake session.", DOMAIN_INTRO)
)
diag_sec = next(
    s for s in data["sections"] if s["section_id"] == "v2_diagnostic_summary"
)
for f in diag_sec.get("fields", []):
    emit_field(f)

# -- Section 7: FRIA / DPIA Addendum --
story.append(section_header("FRIA / DPIA Addendum", 7))
fria_sec = next(s for s in data["sections"] if s["section_id"] == "fria_dpia_addendum")
by_group = {}
for fd in fria_sec.get("field_definitions", []):
    g = fd["group"]
    if g not in by_group:
        by_group[g] = []
    by_group[g].append(fd)
for g in sorted(by_group.keys()):
    story.append(Paragraph(f"<b>Group {g}:</b>", H3))
    for fd in by_group[g]:
        tag = fd["field_key"]
        label = fd.get("label", "")
        help_text = fd.get("help_text", "")
        required = fd.get("required", False)
        q_text = f"<b>{tag}</b>{' *' if required else ''} -- {label}"
        story.append(Paragraph(q_text, Q))
        if help_text:
            story.append(Paragraph(f"<i>{help_text}</i>", BODY))
        story.append(Paragraph("Answer: " + "_" * 80, ANSWER_LINE))
    story.append(Spacer(1, 0.05 * inch))

# -- Section 8: EUAAIA Diagnostic Summary --
story.append(section_header("EUAAIA Diagnostic Summary", 8))
euaia_sec = next(
    s for s in data["sections"] if s["section_id"] == "euaia_diagnostic_summary"
)
for f in euaia_sec.get("fields", []):
    emit_field(f)

story.append(Spacer(1, 0.3 * inch))
story.append(HRFlowable(width="100%", thickness=1, color=grey))
story.append(
    Paragraph(
        f"event Intake Instrument v{data['instrument_version']}  |  {data['schema_version']}  |  Generated {datetime.date.today().isoformat()}",
        META,
    )
)

doc.build(story)
print(f"Written: {OUTPUT}")
