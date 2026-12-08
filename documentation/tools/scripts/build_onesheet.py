"""
One-sheet: WQ-116 through WQ-121 governance maturity batch summary.
"""

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

from pathlib import Path as _Path

OUTPUT = str(
    _Path(__file__).resolve().parents[2]
    / "knowledge"
    / "docs"
    / "briefs"
    / "governance_onesheet.pdf"
)

# ── Palette ───────────────────────────────────────────────────────────────────
BLACK = colors.HexColor("#0A0A0A")
GRAY = colors.HexColor("#6B6B6B")
LGRAY = colors.HexColor("#E8E8E8")
ACCENT = colors.HexColor("#1A1A1A")
WHITE = colors.white
RULE = colors.HexColor("#CCCCCC")

# ── Styles ────────────────────────────────────────────────────────────────────
eyebrow = ParagraphStyle(
    "eyebrow",
    fontName="Helvetica",
    fontSize=7,
    leading=10,
    textColor=GRAY,
    letterSpacing=2,
    spaceAfter=4,
)

headline = ParagraphStyle(
    "headline",
    fontName="Helvetica-Bold",
    fontSize=22,
    leading=26,
    textColor=BLACK,
    spaceAfter=2,
)

subhead = ParagraphStyle(
    "subhead",
    fontName="Helvetica",
    fontSize=11,
    leading=15,
    textColor=GRAY,
    spaceAfter=14,
)

section_label = ParagraphStyle(
    "section_label",
    fontName="Helvetica-Bold",
    fontSize=7,
    leading=10,
    textColor=GRAY,
    letterSpacing=1.5,
    spaceAfter=6,
)

body = ParagraphStyle(
    "body", fontName="Helvetica", fontSize=8.5, leading=13, textColor=BLACK
)

mono = ParagraphStyle(
    "mono", fontName="Courier", fontSize=7.5, leading=11, textColor=ACCENT
)

tag = ParagraphStyle(
    "tag", fontName="Helvetica-Bold", fontSize=7, leading=10, textColor=GRAY
)

closing = ParagraphStyle(
    "closing",
    fontName="Helvetica-Bold",
    fontSize=13,
    leading=18,
    textColor=BLACK,
    alignment=TA_CENTER,
)

closing_sub = ParagraphStyle(
    "closing_sub",
    fontName="Helvetica",
    fontSize=8.5,
    leading=13,
    textColor=GRAY,
    alignment=TA_CENTER,
)

# ── Document ──────────────────────────────────────────────────────────────────
doc = SimpleDocTemplate(
    OUTPUT,
    pagesize=letter,
    leftMargin=0.65 * inch,
    rightMargin=0.65 * inch,
    topMargin=0.55 * inch,
    bottomMargin=0.55 * inch,
)

story = []

# ── Header ────────────────────────────────────────────────────────────────────
story.append(Paragraph("INNERLIGHT — GOVERNANCE MATURITY EXTENSION", eyebrow))
story.append(Paragraph("You've solved enforcement.", headline))
story.append(
    Paragraph(
        "WQ-116 through WQ-121 · Closed 2026-04-05 · All layers truth-cleared", subhead
    )
)
story.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=14))

# ── What changed ──────────────────────────────────────────────────────────────
story.append(Paragraph("WHAT CHANGED", section_label))
story.append(
    Paragraph(
        "Before this batch, InnerLight rejected inadmissible state at the execution boundary — "
        "but illegal state was still <i>representable</i>. It could be constructed, passed around, "
        "and only blocked when it reached the gate. Governance was post-hoc.",
        body,
    )
)
story.append(Spacer(1, 6))
story.append(
    Paragraph(
        "After this batch, illegal influence-bearing state is <b>unconstructable</b>. "
        "The system cannot represent it. Construction fails before routing, validation, or execution admission ever runs.",
        body,
    )
)
story.append(Spacer(1, 14))

# ── Deliverables table ────────────────────────────────────────────────────────
story.append(Paragraph("DELIVERABLES", section_label))

rows = [
    ["TICKET", "ARTIFACT", "OWNER", "STATUS"],
    [
        "WQ-116",
        "formation_admissibility_contract.md\n9 typed failure modes · 3 constructability categories",
        "Architect",
        "CLOSED",
    ],
    [
        "WQ-117",
        "candidate_state_schema.md\n13 invalid formation conditions · exploratory state separated",
        "Architect",
        "CLOSED",
    ],
    [
        "WQ-118",
        "persistence_construction_rules.md\nAudit-only vs execution-relevant schemas structurally distinct",
        "RTK",
        "CLOSED",
    ],
    [
        "WQ-119",
        "work_queue_item_schema.md\nDraft separation · open-state gate fields · speculative storage path",
        "Architect",
        "CLOSED",
    ],
    [
        "WQ-120",
        "runtime/admissibility/construction_gates.py\n3 gate classes · zero auto-fill · typed ConstructionResult",
        "Engineering",
        "CLOSED",
    ],
    [
        "WQ-121",
        "runtime/admissibility/test_construction_gates.py\n34 tests · 34 pass · all 3 layers · live-verified by RTK",
        "QA + RTK",
        "CLOSED",
    ],
]

col_widths = [0.7 * inch, 3.5 * inch, 0.85 * inch, 0.65 * inch]

table_data = []
for i, row in enumerate(rows):
    if i == 0:
        table_data.append(
            [
                Paragraph(
                    c,
                    ParagraphStyle(
                        "th",
                        fontName="Helvetica-Bold",
                        fontSize=6.5,
                        textColor=GRAY,
                        letterSpacing=1,
                    ),
                )
                for c in row
            ]
        )
    else:
        wq, artifact, owner, status = row
        artifact_lines = artifact.split("\n")
        artifact_para = Paragraph(
            f"<b>{artifact_lines[0]}</b><br/>"
            f"<font color='#6B6B6B' size='7'>{artifact_lines[1]}</font>",
            ParagraphStyle(
                "cell", fontName="Helvetica", fontSize=8, leading=11, textColor=BLACK
            ),
        )
        status_color = "#1A1A1A"
        table_data.append(
            [
                Paragraph(
                    wq,
                    ParagraphStyle(
                        "wq", fontName="Courier-Bold", fontSize=7.5, textColor=ACCENT
                    ),
                ),
                artifact_para,
                Paragraph(
                    owner,
                    ParagraphStyle(
                        "ow", fontName="Helvetica", fontSize=7.5, textColor=BLACK
                    ),
                ),
                Paragraph(
                    status,
                    ParagraphStyle(
                        "st",
                        fontName="Helvetica-Bold",
                        fontSize=7,
                        textColor=colors.HexColor("#2D7D2D"),
                    ),
                ),
            ]
        )

tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
tbl.setStyle(
    TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), LGRAY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, colors.HexColor("#F7F7F7")]),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE),
            ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#EFEFEF")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]
    )
)
story.append(tbl)
story.append(Spacer(1, 14))

# ── The three categories ──────────────────────────────────────────────────────
story.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=10))
story.append(Paragraph("THE THREE CONSTRUCTABILITY CATEGORIES", section_label))

cat_data = [
    [
        Paragraph(
            "CONSTRUCTABLE-AUTHORITATIVE",
            ParagraphStyle(
                "ct", fontName="Helvetica-Bold", fontSize=7.5, textColor=BLACK
            ),
        ),
        Paragraph(
            "CONSTRUCTABLE-NON-AUTHORITATIVE",
            ParagraphStyle(
                "ct", fontName="Helvetica-Bold", fontSize=7.5, textColor=BLACK
            ),
        ),
        Paragraph(
            "UNCONSTRUCTABLE",
            ParagraphStyle(
                "ct",
                fontName="Helvetica-Bold",
                fontSize=7.5,
                textColor=colors.HexColor("#C0392B"),
            ),
        ),
    ],
    [
        Paragraph(
            "Carries all required admissibility fields. Source grounding traceable to context artifact. May participate in formation and execution.",
            body,
        ),
        Paragraph(
            "Explicitly marked authority_class: non-authoritative. Present as context only. Cannot determine any candidate field or reach open queue state.",
            body,
        ),
        Paragraph(
            "Missing any required field. No source grounding. No authority class. Construction returns typed failure immediately. Cannot be instantiated.",
            body,
        ),
    ],
]

cat_tbl = Table(cat_data, colWidths=[2.35 * inch, 2.35 * inch, 2.35 * inch])
cat_tbl.setStyle(
    TableStyle(
        [
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F0F4F0")),
            ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#F5F5F0")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#FDF2F0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("LINEAFTER", (0, 0), (1, -1), 0.5, RULE),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE),
        ]
    )
)
story.append(cat_tbl)
story.append(Spacer(1, 16))

# ── Closing question ──────────────────────────────────────────────────────────
story.append(HRFlowable(width="100%", thickness=1, color=BLACK, spaceAfter=16))
story.append(
    Paragraph(
        "You've solved enforcement.<br/>Want to go one level deeper<br/>and define what reality is allowed to be?",
        closing,
    )
)
story.append(Spacer(1, 8))
story.append(
    Paragraph(
        "Formation-time gates prevent illegal state from being constructed.<br/>"
        "The next layer defines the ontology — what state classes, fields, and transitions<br/>"
        "are even possible to express in the system.",
        closing_sub,
    )
)

# ── Build ──────────────────────────────────────────────────────────────────────
doc.build(story)
print(f"Written: {OUTPUT}")
