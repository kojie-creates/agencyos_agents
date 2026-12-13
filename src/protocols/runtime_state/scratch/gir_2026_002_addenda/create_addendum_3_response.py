from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle


OUT = r"C:\Users\felix\Downloads\Obexgate gir 2026 002 addendum 3 response.pdf"

styles = getSampleStyleSheet()
styles.add(
    ParagraphStyle(
        name="TitleSerif",
        parent=styles["Title"],
        fontName="Times-Bold",
        fontSize=21,
        leading=25,
        alignment=TA_LEFT,
        spaceAfter=10,
    )
)
styles.add(
    ParagraphStyle(
        name="BodySerif",
        parent=styles["BodyText"],
        fontName="Times-Roman",
        fontSize=12.8,
        leading=17,
        spaceAfter=10,
    )
)
styles.add(
    ParagraphStyle(
        name="BodySerifSmall",
        parent=styles["BodyText"],
        fontName="Times-Roman",
        fontSize=10.8,
        leading=14,
        spaceAfter=6,
    )
)
styles.add(
    ParagraphStyle(
        name="Section",
        parent=styles["Heading2"],
        fontName="Times-Bold",
        fontSize=16,
        leading=19,
        spaceBefore=18,
        spaceAfter=10,
    )
)
styles.add(
    ParagraphStyle(
        name="Subsection",
        parent=styles["Heading3"],
        fontName="Times-Bold",
        fontSize=13.2,
        leading=16,
        spaceBefore=10,
        spaceAfter=6,
    )
)


def p(text, style="BodySerif"):
    return Paragraph(text, styles[style])


def hr():
    return Table([[""]], colWidths=[7.0 * inch], style=TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.75, colors.black),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))


def numbered(items):
    story = []
    for i, item in enumerate(items, 1):
        story.append(p(f"{i}.&nbsp;&nbsp;{item}"))
    return story


def page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Times-Roman", 9)
    canvas.drawRightString(7.5 * inch, 0.45 * inch, f"GIR-2026-002 Addendum 3 | Page {doc.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(
    OUT,
    pagesize=LETTER,
    rightMargin=0.72 * inch,
    leftMargin=0.72 * inch,
    topMargin=0.68 * inch,
    bottomMargin=0.68 * inch,
)

story = []

story.append(p("Governance Incident Record GIR-2026-002, Addendum 3", "TitleSerif"))
story.append(p(
    "<b>Title:</b> Response to Addenda 1 and 2; correction of partner-channel facts; classification held pending evidence "
    "<b>Date:</b> 4 July 2026 "
    "<b>Prepared for:</b> joint co-founder review and register reconciliation "
    "<b>Status:</b> Proposed. This addendum is not a unilateral closure instrument. It preserves the useful controls in Addenda 1 and 2 while correcting the factual premise that no controlled channel or primary route existed."
))
story.append(Spacer(1, 0.18 * inch))
story.append(hr())

story.append(p("1. Purpose", "Section"))
story.append(p(
    "This addendum responds to GIR-2026-002 Addendum 1 and Addendum 2. It accepts the need for a channel-control record, a forward-looking communications policy, a controlled transfer mechanism for pilot artefacts, and containment of register-borne exposure. It does not accept, on the current facts, the proposition that no work-controlled channel or contact route existed before 3 July 2026."
))
story.append(p(
    "The purpose of this addendum is therefore narrow: correct the factual baseline, preserve the evidence questions, and prevent premature classification of GIR-2026-002 as a pure Level 1 organisational gap where the available facts may support a Level 2 control nonconformity, or a mixed Level 1/Level 2 finding."
))

story.append(p("2. Corrected factual baseline", "Section"))
story.append(p("For purposes of register reconciliation, the following facts are asserted for verification:"))
story.extend(numbered([
    "Work email accounts were established before the TechnovaShield engagement.",
    "A. Kingsbury Barry (Amelie) was the primary contact person for the partner relationship.",
    "F. Montanez (Kojie) had one direct email correspondence with R. Patel.",
    "Amelie held an alignment discussion that partner correspondence should route through her.",
    "The open evidence questions are when the work emails were communicated to the partner, whether the primary-contact route was documented or only discussed, which address transmitted or received each pilot artefact, and whether any artefact moved as an ordinary unencrypted email attachment."
]))
story.append(p(
    "These facts materially affect Addendum 1 Section 3.1 and Addendum 2 Section 1. If work emails existed and a primary-contact route was established or communicated, the phrase \"no controlled channel provisioned\" is not yet an established fact. It must be replaced by a more precise formulation: channel controls and routing discipline existed in some form, but their scope, communication, enforcement, and artefact-transfer adequacy remain unresolved."
))

story.append(p("3. Effect on Addendum 1", "Section"))
story.append(p(
    "Addendum 1 is useful in three respects: it introduces a class treatment for uncontrolled channels, states a non-retroactivity principle, and proposes a severity taxonomy. Those controls should remain available for ratification. However, the classification of GIR-2026-002 as Level 1 rests on a factual premise that is now disputed."
))
story.append(p("<b>Amendment proposed:</b> Replace the Addendum 1 GIR-2026-002 classification row with the following interim row:"))

table_data = [
    [p("<b>Entry</b>", "BodySerifSmall"), p("<b>Interim classification</b>", "BodySerifSmall"), p("<b>Basis</b>", "BodySerifSmall")],
    [
        p("GIR-2026-002 (partner channels)", "BodySerifSmall"),
        p("<b>Pending: Level 1, Level 2, or mixed.</b>", "BodySerifSmall"),
        p("Work emails reportedly existed before engagement and Amelie reportedly served as primary contact. If those controls were communicated and in force, use of personal email or direct routing outside that path may be Level 2. If no artefact-transfer mechanism satisfying Methodology §15.1 existed, that remains Level 1 organisational gap. Classification requires the Part 4 evidence inventory.", "BodySerifSmall"),
    ],
]
table = Table(table_data, colWidths=[1.55 * inch, 1.85 * inch, 3.8 * inch], repeatRows=1)
table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F1F1")),
    ("LINEBELOW", (0, 0), (-1, 0), 0.75, colors.black),
    ("LINEBELOW", (0, 1), (-1, -1), 0.5, colors.black),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ("TOPPADDING", (0, 0), (-1, -1), 6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
]))
story.append(table)

story.append(p("4. Effect on Addendum 2", "Section"))
story.append(p(
    "Addendum 2 correctly identifies a duplicate-record problem and a register-borne exposure problem. It also correctly distinguishes artefact-transfer controls from ordinary correspondence. However, its proposed merger and Level 1 treatment should not be used to erase the narrower question raised by Supplementary Raising A: whether the 18:49 email or any related transmission departed from an already established work-controlled/contact route."
))
story.append(p("Accordingly:"))
story.extend(numbered([
    "Duplicate identifier reconciliation is accepted in principle: the register should not hold two independent records with the same identifier.",
    "The factual content of Supplementary Raising A should be preserved verbatim in the archive, but future register copies should reference confidential material by identifier, hash, and storage location rather than reproducing full confidential text.",
    "The assertion that the 18:49 email was sent before any channel policy existed is not dispositive if a work email route and primary-contact route already existed.",
    "Partner-facing remediation should remain proportionate, but proportionality does not eliminate the need to determine whether pilot artefacts were transmitted through a channel that failed Methodology §15.1."
]))

story.append(p("5. Substantive control questions preserved", "Section"))
story.append(p(
    "The material questions are not personal-email-versus-work-email in isolation. The material questions are channel authority, artefact transfer, and evidence control."
))
story.extend(numbered([
    "Was the partner given a work-controlled email or other approved channel before the disputed correspondence?",
    "Was Amelie designated to the partner as primary route, or was that designation internal only?",
    "Was Kojie's direct correspondence consistent with or contrary to that route?",
    "Which pilot artefacts moved by email attachment, ordinary file sharing, Discord attachment, or content-delivery URL?",
    "Which transmissions were ordinary correspondence about the pilot, and which were transmission of pilot artefacts under Methodology §15.1?",
    "Was any transfer encrypted, access-controlled, hash-verified, or retained in the designated company repository?"
]))

story.append(p("6. Disposition proposed", "Section"))
story.append(p("<b>Keep:</b> Addendum 1's proposed class treatment, non-retroactivity principle, and severity taxonomy, subject to joint ratification."))
story.append(p("<b>Keep:</b> Addendum 2's register content rule and containment principle: incident records should identify confidential material without republishing it."))
story.append(p("<b>Review:</b> Addendum 1's classification of GIR-2026-002 as Level 1 and Addendum 2's statement that the 18:49 email occurred before any channel policy or route existed."))
story.append(p("<b>Freeze:</b> Any closure, merger, or severity assignment that depends on the premise that no work-controlled channel existed."))
story.append(p("<b>Do not revert:</b> The channel incident record itself. The record remains valid because §15.1 artefact-transfer compliance and channel discipline remain unresolved."))

story.append(p("7. Required evidence before closure", "Section"))
story.extend(numbered([
    "Creation date and account details for the work-controlled email accounts.",
    "Evidence showing whether those work emails were communicated to TechnovaShield and when.",
    "Evidence of Amelie being designated as primary partner contact, including whether the designation was communicated externally.",
    "Inventory of all TechnovaShield correspondence by both co-founders, including date, sender, recipient, channel, and whether attachments were included.",
    "Inventory of all pilot artefacts transmitted or received, including methodology versions, generator specifications, addenda, dataset files, seeds, hash manifests, validation reports, nonconformity reports, and delivery mechanisms.",
    "Identification of which transmissions, if any, failed Methodology §15.1 because artefacts were sent through unencrypted email, unencrypted file sharing, Discord attachment, or public-link delivery.",
    "Confirmation that authoritative copies and hashes are stored in the designated controlled repository."
]))

story.append(p("8. Ratification", "Section"))
rat_table = Table([
    [p("<b>Item</b>", "BodySerifSmall"), p("<b>Ratified by (both co-founders)</b>", "BodySerifSmall"), p("<b>Date</b>", "BodySerifSmall")],
    [p("Corrected factual baseline", "BodySerifSmall"), p("", "BodySerifSmall"), p("", "BodySerifSmall")],
    [p("Interim classification pending evidence", "BodySerifSmall"), p("", "BodySerifSmall"), p("", "BodySerifSmall")],
    [p("Register content rule retained", "BodySerifSmall"), p("", "BodySerifSmall"), p("", "BodySerifSmall")],
    [p("Closure evidence list", "BodySerifSmall"), p("", "BodySerifSmall"), p("", "BodySerifSmall")],
], colWidths=[3.8 * inch, 2.2 * inch, 1.0 * inch])
rat_table.setStyle(TableStyle([
    ("LINEBELOW", (0, 0), (-1, -1), 0.65, colors.black),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ("TOPPADDING", (0, 0), (-1, -1), 8),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
]))
story.append(rat_table)

doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
print(OUT)
