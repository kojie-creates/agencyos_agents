"""Build AGENCYOS investor pitch deck as PowerPoint from canonical brief."""

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import nsmap
from pptx.oxml import parse_xml
import os, datetime

# Brand palette
PAPER = RGBColor(0xF5, 0xF2, 0xE9)
NAVY = RGBColor(0x1E, 0x2A, 0x4A)
GOLD = RGBColor(0xDB, 0xA2, 0x37)
DEEP_GOLD = RGBColor(0x6B, 0x51, 0x17)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def set_slide_bg(slide, color):
    """Set solid background color for a slide."""
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_textbox(
    slide,
    left,
    top,
    width,
    height,
    text,
    font_size,
    bold=False,
    color=NAVY,
    align=PP_ALIGN.LEFT,
    font_name="Calibri",
    italic=False,
):
    """Add a text box with specified styling."""
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    run = p.runs[0]
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    run.font.name = font_name
    return txBox


def add_shape_text(
    slide,
    shape_type,
    left,
    top,
    width,
    height,
    text,
    font_size,
    bold=False,
    color=WHITE,
    align=PP_ALIGN.CENTER,
    fill_color=GOLD,
    font_name="Calibri",
):
    """Add a shape with text."""
    shape = slide.shapes.add_shape(shape_type, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.color.rgb = fill_color
    tf = shape.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    run = p.runs[0]
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = font_name
    return shape


def make_title_slide(prs, title, hero, supporting, bg=NAVY, subfooter=None):
    """Slide 1 style: title + hero + supporting + footer."""
    blank = prs.slide_layouts[6]  # blank
    slide = prs.slides.add_slide(blank)
    set_slide_bg(slide, bg)
    # Top-left title
    add_textbox(
        slide,
        Inches(0.5),
        Inches(0.4),
        Inches(4),
        Inches(0.6),
        title,
        28,
        bold=True,
        color=GOLD,
        font_name="Calibri",
    )
    # Hero line centered-left
    add_textbox(
        slide,
        Inches(0.5),
        Inches(2.2),
        Inches(6),
        Inches(1.2),
        hero,
        36,
        bold=True,
        color=WHITE,
        font_name="Calibri",
    )
    # Supporting
    add_textbox(
        slide,
        Inches(0.5),
        Inches(3.6),
        Inches(6),
        Inches(1.0),
        supporting,
        16,
        color=WHITE,
        font_name="Calibri",
    )
    # Footer
    footer = subfooter or "Investor Pitch | Confidential Draft"
    add_textbox(
        slide,
        Inches(0.5),
        Inches(6.8),
        Inches(8),
        Inches(0.3),
        footer,
        10,
        color=WHITE,
        italic=True,
        font_name="Calibri",
    )
    return slide


def make_section_slide(prs, headline, subhead, body, bg=PAPER, bottom_bar=None):
    """Standard content slide: headline top, body center, optional bottom bar."""
    blank = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank)
    set_slide_bg(slide, bg)
    # Headline
    headline_color = WHITE if bg == NAVY else NAVY
    add_textbox(
        slide,
        Inches(0.5),
        Inches(0.4),
        Inches(9),
        Inches(0.8),
        headline,
        32,
        bold=True,
        color=headline_color,
        font_name="Calibri",
    )
    # Subhead
    add_textbox(
        slide,
        Inches(0.5),
        Inches(1.2),
        Inches(9),
        Inches(0.5),
        subhead,
        20,
        bold=True,
        color=headline_color,
        font_name="Calibri",
    )
    # Body (can be multiline)
    body_color = WHITE if bg == NAVY else NAVY
    add_textbox(
        slide,
        Inches(0.5),
        Inches(1.9),
        Inches(9),
        Inches(4.2),
        body,
        16,
        color=body_color,
        font_name="Calibri",
    )
    if bottom_bar:
        # Navy bar at bottom
        bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(6.5), Inches(10), Inches(0.5)
        )
        bar.fill.solid()
        bar.fill.fore_color.rgb = NAVY
        bar.line.color.rgb = NAVY
        tf = bar.text_frame
        p = tf.paragraphs[0]
        p.text = bottom_bar
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(14)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.name = "Calibri"
    return slide


def add_bullet_box(
    slide,
    left,
    top,
    width,
    height,
    bullets,
    font_size=14,
    color=NAVY,
    bold=False,
    font_name="Calibri",
):
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    for i, b in enumerate(bullets):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = b
        p.level = 0
        p.alignment = PP_ALIGN.LEFT
        run = p.runs[0]
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = color
        run.font.name = font_name
    return txBox


def build_deck(output_path):
    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)

    # === Slide 1: Title ===
    make_title_slide(
        prs,
        title="AGENCYOS",
        hero="The execution-control layer for human-AI enterprise action.",
        supporting="AI is no longer just generating content. It is acting inside enterprise systems. AGENCYOS governs the moment before action becomes consequence.",
        bg=NAVY,
    )

    # === Slide 2: The Category Error ===
    s2 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s2, PAPER)
    add_textbox(
        s2,
        Inches(0.5),
        Inches(0.4),
        Inches(9),
        Inches(0.7),
        "Everyone is governing the model.",
        32,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s2,
        Inches(0.5),
        Inches(1.2),
        Inches(9),
        Inches(0.5),
        "The failure is happening in the operating layer.",
        20,
        bold=True,
        color=NAVY,
    )
    # Three stacked layer boxes
    layers = [
        ("Model layer", "Prompts, outputs, model behaviour"),
        (
            "Operating layer",
            "Humans, approvals, incentives, permissions, tools, overrides",
        ),
        (
            "Consequence layer",
            "Decisions, records, payments, denials, disclosures, customer impact",
        ),
    ]
    y = 2.2
    for i, (title, desc) in enumerate(layers):
        fill = GOLD if i == 1 else PAPER
        stroke = GOLD if i == 1 else NAVY
        shape = s2.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.5), Inches(y), Inches(7), Inches(0.9)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
        shape.line.color.rgb = stroke
        shape.line.width = Pt(2)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = f"{title}: {desc}"
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = WHITE if i == 1 else NAVY
        run.font.name = "Calibri"
        y += 1.1
    # Bottom bar
    bar = s2.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(6.5), Inches(10), Inches(0.5)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.color.rgb = NAVY
    tf = bar.text_frame
    p = tf.paragraphs[0]
    p.text = "The market is watching the model. AGENCYOS governs the layer where the model becomes consequence."
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(12)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"

    # === Slide 3: The Problem ===
    s3 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s3, NAVY)
    add_textbox(
        s3,
        Inches(0.5),
        Inches(0.4),
        Inches(9),
        Inches(0.7),
        "AI does not fail in isolation.",
        32,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s3,
        Inches(0.5),
        Inches(1.2),
        Inches(9),
        Inches(0.5),
        "It inherits the failure modes of its operators.",
        20,
        bold=True,
        color=WHITE,
    )
    # Left bullets
    risks = [
        "Operator pressure",
        "Permission gaps",
        "Workflow shortcuts",
        "Evidence gaps",
        "Override behaviour",
    ]
    add_bullet_box(
        s3,
        Inches(0.5),
        Inches(2.0),
        Inches(4),
        Inches(3),
        risks,
        18,
        color=WHITE,
        bold=True,
    )
    # Arrow
    arrow = s3.shapes.add_shape(
        MSO_SHAPE.RIGHT_ARROW, Inches(4.8), Inches(3.0), Inches(1.2), Inches(0.5)
    )
    arrow.fill.solid()
    arrow.fill.fore_color.rgb = GOLD
    arrow.line.color.rgb = GOLD
    # Right consequence box
    box = s3.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.2), Inches(2.5), Inches(3.2), Inches(1.8)
    )
    box.fill.solid()
    box.fill.fore_color.rgb = GOLD
    box.line.color.rgb = GOLD
    tf = box.text_frame
    p = tf.paragraphs[0]
    p.text = "AI action → Enterprise consequence"
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(18)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    # Bottom line
    add_textbox(
        s3,
        Inches(0.5),
        Inches(6.0),
        Inches(9),
        Inches(0.5),
        "Your AI risk is downstream of your operator risk.",
        16,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 4: Why Existing Governance Misses It ===
    s4 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s4, PAPER)
    add_textbox(
        s4,
        Inches(0.5),
        Inches(0.4),
        Inches(9),
        Inches(0.6),
        "Governance still arrives too late.",
        32,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s4,
        Inches(0.5),
        Inches(1.1),
        Inches(9),
        Inches(0.4),
        "Policies, dashboards, and audits do not stop bad action at runtime.",
        18,
        bold=True,
        color=NAVY,
    )
    cards = [
        ("Policy", "Says what should happen"),
        ("Dashboard", "Shows what happened"),
        ("Audit", "Reviews what happened"),
        ("Consulting", "Advises what should change"),
    ]
    x = 0.5
    for title, desc in cards:
        shape = s4.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(x),
            Inches(2.0),
            Inches(2.1),
            Inches(1.6),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = PAPER
        shape.line.color.rgb = NAVY
        shape.line.width = Pt(2)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(14)
        run.font.bold = True
        run.font.color.rgb = NAVY
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = desc
        p2.alignment = PP_ALIGN.CENTER
        run2 = p2.runs[0]
        run2.font.size = Pt(11)
        run2.font.color.rgb = NAVY
        run2.font.name = "Calibri"
        x += 2.3
    # AGENCYOS gold card
    shape = s4.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(9.8), Inches(2.0), Inches(2.1), Inches(1.6)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = GOLD
    shape.line.color.rgb = GOLD
    tf = shape.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "AGENCYOS"
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    p2 = tf.add_paragraph()
    p2.text = "Controls what can happen"
    p2.alignment = PP_ALIGN.CENTER
    run2 = p2.runs[0]
    run2.font.size = Pt(11)
    run2.font.color.rgb = WHITE
    run2.font.name = "Calibri"
    # Bottom
    add_textbox(
        s4,
        Inches(0.5),
        Inches(4.2),
        Inches(9),
        Inches(0.4),
        "Before action. During action. After consequence.",
        16,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )
    bar = s4.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(6.5), Inches(10), Inches(0.5)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.color.rgb = NAVY
    tf = bar.text_frame
    p = tf.paragraphs[0]
    p.text = "AGENCYOS is control, not commentary."
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"

    # === Slide 5: The Layer Cake ===
    s5 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s5, PAPER)
    add_textbox(
        s5,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "The missing market layer",
        32,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s5,
        Inches(0.5),
        Inches(0.9),
        Inches(9),
        Inches(0.4),
        "AGENCYOS sits where human intent, AI action, and enterprise accountability meet.",
        16,
        bold=True,
        color=NAVY,
    )
    layers5 = [
        (
            "Enterprise consequence",
            "Decisions, claims, approvals, denials, records, payments, disclosures",
            PAPER,
        ),
        (
            "Human-AI operating layer",
            "Prompts, approvals, overrides, incentives, role authority, workflow pressure",
            PAPER,
        ),
        (
            "Agent / action layer",
            "Tools, APIs, cloud surfaces, apps, databases, automations",
            PAPER,
        ),
        (
            "AGENCYOS enforcement layer",
            "event, runtime boundary, PRISM trace, trust receipts, Reflect, audit exports",
            GOLD,
        ),
        (
            "Regulatory / proof layer",
            "EU AI Act, ISO 42001, NIST AI RMF, sector rules, internal audit, procurement evidence",
            PAPER,
        ),
    ]
    y = 1.6
    for title, desc, fill in layers5:
        shape = s5.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.0), Inches(y), Inches(8), Inches(0.75)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
        shape.line.color.rgb = NAVY if fill == PAPER else GOLD
        shape.line.width = Pt(2)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = f"{title}: {desc}"
        p.alignment = PP_ALIGN.LEFT
        run = p.runs[0]
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.color.rgb = WHITE if fill == GOLD else NAVY
        run.font.name = "Calibri"
        y += 0.9
    add_textbox(
        s5,
        Inches(0.5),
        Inches(6.1),
        Inches(9),
        Inches(0.4),
        "AGENCYOS does not sit beside the stack. It governs the boundary where the stack becomes accountable.",
        14,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 6: The Product ===
    s6 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s6, PAPER)
    add_textbox(
        s6,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "One enforcement layer. Multiple entry points.",
        30,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s6,
        Inches(0.5),
        Inches(0.9),
        Inches(9),
        Inches(0.4),
        "AGENCYOS governs before, during, and after AI-enabled action.",
        16,
        bold=True,
        color=NAVY,
    )
    # Horizontal flow boxes
    phases = [
        (
            "Before",
            "event Diagnostic\nShadow AI Discovery\nPolicy / workflow evidence",
            Inches(0.5),
        ),
        (
            "During",
            "Runtime boundary\nAuthority checks\nRisk checks\nBlock / witness / allow",
            Inches(3.5),
        ),
        (
            "After",
            "PRISM trace\nTrust receipts\nAudit exports\nReflect drift detection",
            Inches(6.5),
        ),
    ]
    for title, body, x in phases:
        shape = s6.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(1.6), Inches(2.8), Inches(2.4)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = NAVY
        shape.line.color.rgb = NAVY
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = GOLD
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = body
        p2.alignment = PP_ALIGN.CENTER
        run2 = p2.runs[0]
        run2.font.size = Pt(12)
        run2.font.color.rgb = WHITE
        run2.font.name = "Calibri"
    # Module chips
    chips = [
        "event Diagnostic",
        "Shadow AI Discovery",
        "Runtime Boundary",
        "PRISM Trace",
        "Trust Receipts",
        "Reflect",
        "Audit Exports",
    ]
    x = 0.5
    for chip in chips:
        shape = s6.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(x),
            Inches(4.4),
            Inches(2.2),
            Inches(0.4),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = GOLD
        shape.line.color.rgb = GOLD
        tf = shape.text_frame
        p = tf.paragraphs[0]
        p.text = chip
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(11)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.name = "Calibri"
        x += 2.4
    add_textbox(
        s6,
        Inches(0.5),
        Inches(5.0),
        Inches(9),
        Inches(0.4),
        "AGENCYOS turns AI governance into enforceable workflow infrastructure.",
        16,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 7: The Whole Failure Stack ===
    s7 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s7, NAVY)
    add_textbox(
        s7,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "AI governance fails as a system.",
        32,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s7,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "AGENCYOS is built for the whole failure stack.",
        18,
        bold=True,
        color=WHITE,
    )
    failures = [
        "AI / action failure — The model or agent takes the wrong action.",
        "Governance / proof failure — The organisation cannot prove why action was allowed.",
        "Organisational behaviour failure — Pressure, incentives, or routine exceptions defeat the control.",
        "Market / category failure — Claims, sales pressure, or category drift outrun evidence.",
        "Self-correction failure — The system cannot detect when its controls degrade.",
    ]
    y = 1.7
    for fail in failures:
        shape = s7.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.0), Inches(y), Inches(7), Inches(0.55)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(0x2A, 0x3A, 0x5A)
        shape.line.color.rgb = GOLD
        shape.line.width = Pt(1)
        tf = shape.text_frame
        p = tf.paragraphs[0]
        p.text = fail
        p.alignment = PP_ALIGN.LEFT
        run = p.runs[0]
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.name = "Calibri"
        y += 0.7
    # Enforcement line
    line = s7.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(8.3), Inches(1.7), Inches(0.15), Inches(3.5)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = GOLD
    line.line.color.rgb = GOLD
    add_textbox(
        s7,
        Inches(0.5),
        Inches(5.6),
        Inches(9),
        Inches(0.4),
        "Not a cage around intelligence. A courtroom around consequence.",
        16,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 8: Why Now ===
    s8 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s8, PAPER)
    add_textbox(
        s8,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Four forces are converging.",
        32,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s8,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "The market now needs runtime proof, not governance theatre.",
        18,
        bold=True,
        color=NAVY,
    )
    quads = [
        (
            "AI moved from content to action",
            "Agents now act through tools, APIs, workflows, and enterprise systems.",
        ),
        (
            "Regulation moved from principle to proof",
            "Accountability is becoming operational, not aspirational.",
        ),
        (
            "Audit language is standardising",
            "ISO 42001, NIST AI RMF, and procurement teams are creating shared buying language.",
        ),
        (
            "Shadow AI is spreading",
            "Employees and teams are adopting AI tools faster than enterprises can govern them.",
        ),
    ]
    positions = [(0.5, 1.8), (5.0, 1.8), (0.5, 3.8), (5.0, 3.8)]
    for (title, body), (x, y) in zip(quads, positions):
        shape = s8.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(4.3), Inches(1.7)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = PAPER
        shape.line.color.rgb = NAVY
        shape.line.width = Pt(2)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.LEFT
        run = p.runs[0]
        run.font.size = Pt(15)
        run.font.bold = True
        run.font.color.rgb = NAVY
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = body
        p2.alignment = PP_ALIGN.LEFT
        run2 = p2.runs[0]
        run2.font.size = Pt(12)
        run2.font.color.rgb = NAVY
        run2.font.name = "Calibri"
    add_textbox(
        s8,
        Inches(0.5),
        Inches(5.8),
        Inches(9),
        Inches(0.4),
        "More autonomy. More blast radius. Higher proof burden.",
        16,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 9: Market ===
    s9 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s9, NAVY)
    add_textbox(
        s9,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "AI governance is the wedge. Execution control is the market.",
        28,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s9,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.8),
        "AGENCYOS starts in AI governance budgets and expands into GRC, cyber, legal ops, audit, cloud security, and AI observability.",
        16,
        color=WHITE,
    )
    # Concentric circles text (stacked boxes as proxy)
    circles = [
        ("AI Governance Platform Spend", GOLD),
        (
            "GRC / Cyber Compliance / Internal Audit / Legal Ops",
            RGBColor(0x3A, 0x4A, 0x6A),
        ),
        (
            "Cloud Security Posture / AI Observability / Sovereign Data Governance / Enterprise Risk",
            RGBColor(0x2A, 0x3A, 0x5A),
        ),
    ]
    y = 2.2
    for text, fill in circles:
        shape = s9.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.5), Inches(y), Inches(7), Inches(0.7)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
        shape.line.color.rgb = fill
        tf = shape.text_frame
        p = tf.paragraphs[0]
        p.text = text
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(14)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.name = "Calibri"
        y += 0.9
    add_textbox(
        s9,
        Inches(0.5),
        Inches(5.0),
        Inches(9),
        Inches(1.0),
        "$492M projected 2026 AI governance platform spend\n>$1B projected by 2030\n$3.59B broader AI governance market estimate by 2033",
        16,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )
    add_textbox(
        s9,
        Inches(0.5),
        Inches(6.2),
        Inches(9),
        Inches(0.3),
        "Market forecasts are third-party projections and not AGENCYOS revenue claims.",
        9,
        color=WHITE,
        italic=True,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 10: Competition / Market Map ===
    s10 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s10, PAPER)
    add_textbox(
        s10,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Most competitors govern fragments.",
        30,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s10,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "AGENCYOS governs the action path.",
        18,
        bold=True,
        color=NAVY,
    )
    # Table
    rows = 7
    cols = 3
    table = s10.shapes.add_table(
        rows, cols, Inches(0.5), Inches(1.6), Inches(9), Inches(3.8)
    ).table
    table.columns[0].width = Inches(2.5)
    table.columns[1].width = Inches(3.2)
    table.columns[2].width = Inches(3.3)
    hdr = ["Category", "What they govern", "What they miss"]
    data = [
        [
            "GRC platforms",
            "Policies, controls, compliance evidence",
            "Runtime AI action",
        ],
        [
            "AI observability",
            "Prompts, outputs, model behaviour",
            "Human authority, incentives, overrides",
        ],
        [
            "Cyber / cloud posture",
            "Identity, access, infrastructure",
            "AI-agent consequence chains",
        ],
        [
            "Legal ops / Epiq-type",
            "Review, discovery, managed compliance",
            "Before-action control",
        ],
        [
            "AI governance consulting",
            "Frameworks, assessments, advisory",
            "Enforced execution",
        ],
        [
            "AGENCYOS",
            "Human-AI action path",
            "Controls before, witnesses during, proves after",
        ],
    ]
    for i, h in enumerate(hdr):
        cell = table.cell(0, i)
        cell.text = h
        for p in cell.text_frame.paragraphs:
            for r in p.runs:
                r.font.bold = True
                r.font.size = Pt(12)
                r.font.color.rgb = WHITE
                r.font.name = "Calibri"
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
    for r_idx, row in enumerate(data, start=1):
        is_agencyos = row[0] == "AGENCYOS"
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.text = val
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.bold = is_agencyos
                    run.font.size = Pt(11)
                    run.font.color.rgb = WHITE if is_agencyos else NAVY
                    run.font.name = "Calibri"
            cell.fill.solid()
            cell.fill.fore_color.rgb = GOLD if is_agencyos else PAPER
    add_textbox(
        s10,
        Inches(0.5),
        Inches(5.6),
        Inches(9),
        Inches(0.4),
        "We are not replacing these categories. We are the runtime proof layer they do not have.",
        14,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 11: Epiq / Legal Ops Channel Insight ===
    s11 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s11, NAVY)
    add_textbox(
        s11,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Legal ops already lives near the pain.",
        30,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s11,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "But review, discovery, and managed services happen after the action.",
        16,
        bold=True,
        color=WHITE,
    )
    # Left flow
    left_flow = "Incident / matter / dispute → Collection → Review → Discovery → Reporting → Remediation"
    add_textbox(
        s11,
        Inches(0.5),
        Inches(1.8),
        Inches(4.2),
        Inches(1.0),
        left_flow,
        14,
        color=WHITE,
    )
    # Right overlay
    right_overlay = (
        "Before action → Runtime witness → Trust receipt → Audit-ready evidence"
    )
    shape = s11.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(5.0), Inches(1.8), Inches(4.5), Inches(1.0)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = GOLD
    shape.line.color.rgb = GOLD
    tf = shape.text_frame
    p = tf.paragraphs[0]
    p.text = right_overlay
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    # Gold connector label
    conn = s11.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(3.5), Inches(3.0), Inches(3.0), Inches(0.4)
    )
    conn.fill.solid()
    conn.fill.fore_color.rgb = GOLD
    conn.line.color.rgb = GOLD
    tf = conn.text_frame
    p = tf.paragraphs[0]
    p.text = "Partner channel opportunity"
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(12)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    add_textbox(
        s11,
        Inches(0.5),
        Inches(3.8),
        Inches(9),
        Inches(0.4),
        "Services firms can sell advice. AGENCYOS gives them runtime proof.",
        16,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 12: Revenue Architecture ===
    s12 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s12, PAPER)
    add_textbox(
        s12,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Multiple revenue streams into one enforcement layer.",
        28,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s12,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "AGENCYOS is not a single SaaS wedge. It is a platform with multiple paid entry points.",
        16,
        color=NAVY,
    )
    rev_rows = [
        ["Revenue stream", "Buyer", "Why they buy"],
        [
            "event Diagnostic",
            "Board, GC, CISO, compliance, auditors",
            "Establish what can be proven before deployment",
        ],
        [
            "Shadow AI Discovery",
            "CISO, CTO, internal audit",
            "Find unmanaged AI and agentic tool use",
        ],
        [
            "Runtime AGENCYOS",
            "Enterprise AI, security, compliance, regulated ops",
            "Control AI-enabled action before consequence",
        ],
        [
            "Trust Receipts / Evidence Packs",
            "Legal, audit, procurement, regulators",
            "Produce defensible proof after action",
        ],
        [
            "Workflow Packs",
            "Regulated business units",
            "Govern specific high-risk workflows",
        ],
        [
            "Sovereign Data / InDA pilots",
            "Indigenous data, public sector, health, research",
            "Align AI governance with data sovereignty",
        ],
        [
            "Partner Channel",
            "Legal ops, compliance, advisory firms",
            "Add runtime proof to services delivery",
        ],
    ]
    table12 = s12.shapes.add_table(
        len(rev_rows), 3, Inches(0.4), Inches(1.6), Inches(9.2), Inches(4.0)
    ).table
    table12.columns[0].width = Inches(2.8)
    table12.columns[1].width = Inches(3.2)
    table12.columns[2].width = Inches(3.2)
    for r_idx, row in enumerate(rev_rows):
        is_header = r_idx == 0
        for c_idx, val in enumerate(row):
            cell = table12.cell(r_idx, c_idx)
            cell.text = val
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.bold = is_header or (c_idx == 0 and not is_header)
                    run.font.size = Pt(11 if is_header else 10)
                    run.font.color.rgb = WHITE if is_header else NAVY
                    run.font.name = "Calibri"
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if is_header else PAPER
    add_textbox(
        s12,
        Inches(0.5),
        Inches(5.8),
        Inches(9),
        Inches(0.4),
        "Land through pain. Expand through proof.",
        16,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 13: Pricing Model ===
    s13 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s13, NAVY)
    add_textbox(
        s13,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Pricing grows with governed consequence.",
        28,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s13,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "The more actions, systems, workflows, and proof obligations AGENCYOS governs, the more value it captures.",
        16,
        color=WHITE,
    )
    tiers = [
        (
            "event / Discovery Entry",
            "$10K to $50K",
            "event Diagnostic, Shadow AI Discovery, Evidence baseline, Readiness report, Governance gap map",
        ),
        (
            "Mid-Market Runtime Pilot",
            "$50K to $150K ARR",
            "Runtime controls, Trust receipts, Workflow governance, Integrations, Audit exports",
        ),
        (
            "Enterprise Runtime Governance",
            "$150K to $750K+ ARR",
            "Multi-system governance, Admin controls, Multi-org reporting, Enterprise support, Partner / SDK deployment, Sovereign or hybrid deployment options",
        ),
    ]
    x = 0.5
    for title, price, body in tiers:
        shape = s13.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(x),
            Inches(1.7),
            Inches(3.0),
            Inches(3.0),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = PAPER
        shape.line.color.rgb = GOLD
        shape.line.width = Pt(2)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(14)
        run.font.bold = True
        run.font.color.rgb = NAVY
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = price
        p2.alignment = PP_ALIGN.CENTER
        run2 = p2.runs[0]
        run2.font.size = Pt(16)
        run2.font.bold = True
        run2.font.color.rgb = GOLD
        run2.font.name = "Calibri"
        p3 = tf.add_paragraph()
        p3.text = body
        p3.alignment = PP_ALIGN.LEFT
        run3 = p3.runs[0]
        run3.font.size = Pt(10)
        run3.font.color.rgb = NAVY
        run3.font.name = "Calibri"
        x += 3.2
    add_textbox(
        s13,
        Inches(0.5),
        Inches(5.0),
        Inches(9),
        Inches(0.4),
        "Entry is affordable. Expansion follows risk, proof, and action volume.",
        16,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 14: Go-To-Market ===
    s14 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s14, PAPER)
    add_textbox(
        s14,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Land through pain. Expand through proof.",
        28,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s14,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "AGENCYOS enters where the buyer already feels risk, then expands across governed workflows.",
        16,
        color=NAVY,
    )
    gtm = [
        (
            "event Diagnostic",
            "Board, GC, CISO, compliance",
            "Can we prove this AI system is governable?",
            "Paid diagnostic and evidence package",
        ),
        (
            "Shadow AI Discovery",
            "CISO, CTO, internal audit",
            "Where is unmanaged AI already operating?",
            "Discovery scan, risk map, remediation pathway",
        ),
        (
            "Runtime Governance Pilot",
            "AI platform owner, risk, regulated ops",
            "Can we control and prove AI-enabled action?",
            "Scoped workflow pilot with trust receipts",
        ),
    ]
    x = 0.4
    for title, buyer, pain, motion in gtm:
        shape = s14.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(x),
            Inches(1.6),
            Inches(3.0),
            Inches(3.2),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = PAPER
        shape.line.color.rgb = NAVY
        shape.line.width = Pt(2)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(14)
        run.font.bold = True
        run.font.color.rgb = NAVY
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = f"Buyer: {buyer}"
        p2.alignment = PP_ALIGN.LEFT
        run2 = p2.runs[0]
        run2.font.size = Pt(10)
        run2.font.color.rgb = NAVY
        run2.font.name = "Calibri"
        p3 = tf.add_paragraph()
        p3.text = f"Pain: {pain}"
        p3.alignment = PP_ALIGN.LEFT
        run3 = p3.runs[0]
        run3.font.size = Pt(10)
        run3.font.bold = True
        run3.font.color.rgb = NAVY
        run3.font.name = "Calibri"
        p4 = tf.add_paragraph()
        p4.text = f"Motion: {motion}"
        p4.alignment = PP_ALIGN.LEFT
        run4 = p4.runs[0]
        run4.font.size = Pt(10)
        run4.font.color.rgb = NAVY
        run4.font.name = "Calibri"
        x += 3.2
    add_textbox(
        s14,
        Inches(0.5),
        Inches(5.1),
        Inches(9),
        Inches(0.5),
        "Legal ops, compliance services, and advisory firms can use AGENCYOS as the runtime proof layer behind their service delivery.",
        14,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 15: Beachhead ===
    s15 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s15, NAVY)
    add_textbox(
        s15,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Start where AI action touches regulated consequence.",
        28,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s15,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "The first wedge must be painful, narrow, and proof-heavy.",
        16,
        bold=True,
        color=WHITE,
    )
    beach = [
        (
            "Healthcare / insurance",
            "Sensitive data, approvals, denials, care access, prior authorisation, claims, appeals.",
        ),
        (
            "Legal ops / compliance services",
            "Evidence, discovery, review, risk workflows, managed compliance.",
        ),
        (
            "Financial services",
            "Approvals, monitoring, risk scoring, regulated decisions, audit trails.",
        ),
        (
            "Sovereign / Indigenous data governance",
            "Data sovereignty, consent, cultural authority, trusted governance, research and public-sector use.",
        ),
    ]
    x = 0.4
    for title, body in beach:
        shape = s15.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(x),
            Inches(1.7),
            Inches(2.3),
            Inches(2.6),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(0x2A, 0x3A, 0x5A)
        shape.line.color.rgb = GOLD
        shape.line.width = Pt(1)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = body
        p2.alignment = PP_ALIGN.LEFT
        run2 = p2.runs[0]
        run2.font.size = Pt(10)
        run2.font.color.rgb = WHITE
        run2.font.name = "Calibri"
        x += 2.5
    # Highlighted recommendation
    rec = s15.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.0), Inches(4.6), Inches(8), Inches(0.6)
    )
    rec.fill.solid()
    rec.fill.fore_color.rgb = GOLD
    rec.line.color.rgb = GOLD
    tf = rec.text_frame
    p = tf.paragraphs[0]
    p.text = "Recommended wedge: Regulated organisations deploying AI agents over sensitive data and consequential workflows."
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"

    # === Slide 16: Traction / Proof ===
    s16 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s16, PAPER)
    add_textbox(
        s16,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Built beyond slideware.",
        28,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s16,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "AGENCYOS is already productised enough to demo, test, and package into paid design-partner workflows.",
        16,
        color=NAVY,
    )
    proof_cols = [
        (
            "Product surfaces",
            "Assessment / intake flow\nWorkflow evaluation\nPRISM-style reporting\nRBAC navigation\nWorkflow continuity surfaces",
        ),
        (
            "Evidence artifacts",
            "Trust receipts\nProvenance records\nClaim / evidence registers\nAudit export concepts",
        ),
        (
            "Technical discipline",
            "Regression suites\nTicket-level delivery records\nFailure-mode coverage\nRuntime enforcement architecture",
        ),
        (
            "Market validation",
            "InDA observer-mode pilot path\nEpiq / legal ops channel insight\nDesign-partner conversations\nPublished category authority",
        ),
    ]
    x = 0.4
    for title, body in proof_cols:
        shape = s16.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(x),
            Inches(1.6),
            Inches(2.3),
            Inches(3.0),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = PAPER
        shape.line.color.rgb = NAVY
        shape.line.width = Pt(2)
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.color.rgb = NAVY
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = body
        p2.alignment = PP_ALIGN.LEFT
        run2 = p2.runs[0]
        run2.font.size = Pt(10)
        run2.font.color.rgb = NAVY
        run2.font.name = "Calibri"
        x += 2.5
    add_textbox(
        s16,
        Inches(0.5),
        Inches(4.9),
        Inches(9),
        Inches(0.4),
        "The next milestone is not invention. It is packaging, validation, and repeatable sales motion.",
        14,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 17: InDA / Sovereign Data Governance Pilot ===
    s17 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s17, NAVY)
    add_textbox(
        s17,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Sovereign data governance is a proof-heavy wedge.",
        28,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s17,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "AI governance is not only regulatory. It is also about authority, consent, sovereignty, and trust.",
        16,
        bold=True,
        color=WHITE,
    )
    left = "Data sovereignty\nConsent\nCultural authority\nAccess rules\nEvidence of use\nTrust over extraction"
    add_textbox(
        s17,
        Inches(0.5),
        Inches(1.7),
        Inches(4),
        Inches(2.5),
        left,
        14,
        bold=True,
        color=WHITE,
    )
    right = "Observer Mode → Evidence Receipts → Governance Review → Runtime Enforcement Pathway"
    shape = s17.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(5.0), Inches(1.7), Inches(4.5), Inches(1.2)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = GOLD
    shape.line.color.rgb = GOLD
    tf = shape.text_frame
    p = tf.paragraphs[0]
    p.text = right
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    add_textbox(
        s17,
        Inches(0.5),
        Inches(4.3),
        Inches(9),
        Inches(0.4),
        "This wedge shows AGENCYOS can govern more than compliance. It can govern trusted action.",
        16,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 18: Underlying Magic / Moat ===
    s18 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s18, PAPER)
    add_textbox(
        s18,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "The moat is not a checklist.",
        28,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s18,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "It is the enforcement architecture across the full action path.",
        16,
        bold=True,
        color=NAVY,
    )
    # Central engine box
    engine = s18.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(3.5), Inches(2.0), Inches(3), Inches(0.8)
    )
    engine.fill.solid()
    engine.fill.fore_color.rgb = NAVY
    engine.line.color.rgb = NAVY
    tf = engine.text_frame
    p = tf.paragraphs[0]
    p.text = "AGENCYOS Runtime Governance Engine"
    p.alignment = PP_ALIGN.CENTER
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    # Six surrounding capabilities
    capabilities = [
        (
            "event admission logic",
            "Determines whether the system is governable before runtime.",
            (0.3, 1.5),
        ),
        (
            "Runtime boundary",
            "Checks authority, consent, evidence, state, and risk before action.",
            (6.8, 1.5),
        ),
        (
            "PRISM trace",
            "Produces replayable reasoning and decision context.",
            (0.3, 3.0),
        ),
        ("Trust receipts", "Converts action into defensible evidence.", (6.8, 3.0)),
        (
            "Reflect",
            "Detects drift, degradation, and recertification triggers.",
            (0.3, 4.5),
        ),
        (
            "Cross-mapping",
            "Maps one control or violation across multiple frameworks.",
            (6.8, 4.5),
        ),
    ]
    for title, body, (x, y) in capabilities:
        shape = s18.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(3.0), Inches(1.2)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = GOLD
        shape.line.color.rgb = GOLD
        tf = shape.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.alignment = PP_ALIGN.CENTER
        run = p.runs[0]
        run.font.size = Pt(12)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.name = "Calibri"
        p2 = tf.add_paragraph()
        p2.text = body
        p2.alignment = PP_ALIGN.CENTER
        run2 = p2.runs[0]
        run2.font.size = Pt(10)
        run2.font.color.rgb = WHITE
        run2.font.name = "Calibri"
    add_textbox(
        s18,
        Inches(0.5),
        Inches(6.0),
        Inches(9),
        Inches(0.4),
        "Frameworks describe governance. AGENCYOS operationalises it.",
        16,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 19: Team ===
    s19 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s19, NAVY)
    add_textbox(
        s19,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Built by people who have lived inside the systems they govern.",
        26,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s19,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "Systems architecture, regulated operations, runtime engineering, and evidence logic in one founding team.",
        16,
        color=WHITE,
    )
    # Founder 1
    f1 = s19.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(1.7), Inches(4.2), Inches(2.2)
    )
    f1.fill.solid()
    f1.fill.fore_color.rgb = RGBColor(0x2A, 0x3A, 0x5A)
    f1.line.color.rgb = GOLD
    f1.line.width = Pt(1)
    tf = f1.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Amelie Kingsbury Barry, PhD EE, PhD CS"
    p.alignment = PP_ALIGN.LEFT
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    p2 = tf.add_paragraph()
    p2.text = "Co-Founder, Managing Director, Niti Logic\nSystems architect with deep experience across technical systems, healthcare operations, payer/provider logic, decision navigation, and governance evidence."
    p2.alignment = PP_ALIGN.LEFT
    run2 = p2.runs[0]
    run2.font.size = Pt(11)
    run2.font.color.rgb = WHITE
    run2.font.name = "Calibri"
    # Founder 2
    f2 = s19.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(5.3), Inches(1.7), Inches(4.2), Inches(2.2)
    )
    f2.fill.solid()
    f2.fill.fore_color.rgb = RGBColor(0x2A, 0x3A, 0x5A)
    f2.line.color.rgb = GOLD
    f2.line.width = Pt(1)
    tf = f2.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = 'Felix "Kojie" Montanez'
    p.alignment = PP_ALIGN.LEFT
    run = p.runs[0]
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = WHITE
    run.font.name = "Calibri"
    p2 = tf.add_paragraph()
    p2.text = "Co-Founder, Runtime Architecture\nHuman-AI systems architect and senior software engineer with production experience across web, mobile, distributed systems, and runtime enforcement architecture."
    p2.alignment = PP_ALIGN.LEFT
    run2 = p2.runs[0]
    run2.font.size = Pt(11)
    run2.font.color.rgb = WHITE
    run2.font.name = "Calibri"
    add_textbox(
        s19,
        Inches(0.5),
        Inches(4.2),
        Inches(9),
        Inches(0.4),
        "We do not build advisory models. We build systems that survive contact with deployment.",
        16,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )

    # === Slide 20: The Ask ===
    s20 = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(s20, PAPER)
    add_textbox(
        s20,
        Inches(0.5),
        Inches(0.3),
        Inches(9),
        Inches(0.6),
        "Raising $500K to prove the execution-control category.",
        28,
        bold=True,
        color=NAVY,
    )
    add_textbox(
        s20,
        Inches(0.5),
        Inches(1.0),
        Inches(9),
        Inches(0.4),
        "Six months to convert deployed product into design partners, paid wedges, and diligence-ready proof.",
        16,
        bold=True,
        color=NAVY,
    )
    uses = [
        "1. Close 3 to 5 design partners — Regulated enterprise, legal/compliance services, and sovereign data governance pathways.",
        "2. Productise paid entry points — event Diagnostic, Shadow AI Discovery, Runtime Governance Pilot, Trust Receipts.",
        "3. Complete investor demo flow — Show before, during, and after action governance in one repeatable story.",
        "4. Build diligence packet — Technical architecture, screenshots, test manifests, source register, security posture, evidence methodology.",
        "5. Validate revenue motion — Convert founder-led interest into repeatable sales, partner, and pilot packages.",
    ]
    add_bullet_box(
        s20, Inches(0.5), Inches(1.6), Inches(9), Inches(3.5), uses, 14, color=NAVY
    )
    add_textbox(
        s20,
        Inches(0.5),
        Inches(5.4),
        Inches(9),
        Inches(0.4),
        "AGENCYOS: governance that proves itself under pressure.",
        18,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
    )
    add_textbox(
        s20,
        Inches(0.5),
        Inches(5.9),
        Inches(9),
        Inches(0.3),
        "$500K buys category proof, not survival time.",
        14,
        bold=True,
        color=GOLD,
        align=PP_ALIGN.CENTER,
    )

    # Save
    prs.save(output_path)
    print(f"Saved: {output_path}")


if __name__ == "__main__":
    out = os.path.expanduser("~/Downloads/OBEXGATE_Investor_Pitch_Deck.pptx")
    build_deck(out)
