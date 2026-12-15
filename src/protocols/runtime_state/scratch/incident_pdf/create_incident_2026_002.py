from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)


OUT = r"C:\Users\felix\Downloads\Obexgate governance incident record-2026-002.pdf"


styles = getSampleStyleSheet()
styles.add(
    ParagraphStyle(
        name="TitleSerif",
        parent=styles["Title"],
        fontName="Times-Bold",
        fontSize=22,
        leading=26,
        alignment=TA_LEFT,
        spaceAfter=12,
    )
)
styles.add(
    ParagraphStyle(
        name="BodySerif",
        parent=styles["BodyText"],
        fontName="Times-Roman",
        fontSize=12,
        leading=16,
        spaceAfter=9,
    )
)
styles.add(
    ParagraphStyle(
        name="BodySerifSmall",
        parent=styles["BodyText"],
        fontName="Times-Roman",
        fontSize=10,
        leading=13,
        spaceAfter=6,
    )
)
styles.add(
    ParagraphStyle(
        name="Section",
        parent=styles["Heading2"],
        fontName="Times-Bold",
        fontSize=15,
        leading=18,
        spaceBefore=16,
        spaceAfter=9,
    )
)
styles.add(
    ParagraphStyle(
        name="Subsection",
        parent=styles["Heading3"],
        fontName="Times-Bold",
        fontSize=13,
        leading=16,
        spaceBefore=10,
        spaceAfter=6,
    )
)
styles.add(
    ParagraphStyle(
        name="Evidence",
        parent=styles["BodyText"],
        fontName="Courier",
        fontSize=8.5,
        leading=11,
        leftIndent=12,
        rightIndent=6,
        spaceAfter=7,
    )
)


def p(text, style="BodySerif"):
    return Paragraph(text, styles[style])


def hr():
    return Table([[""]], colWidths=[7.0 * inch], style=TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.75, colors.black),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))


def bullet(items):
    story = []
    for item in items:
        story.append(p(f"&bull; {item}"))
    return story


def numbered(items):
    story = []
    for idx, item in enumerate(items, 1):
        story.append(p(f"{idx}. {item}"))
    return story


def page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Times-Roman", 9)
    canvas.drawRightString(7.5 * inch, 0.45 * inch, f"GIR-2026-002 | Page {doc.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(
    OUT,
    pagesize=LETTER,
    rightMargin=0.72 * inch,
    leftMargin=0.72 * inch,
    topMargin=0.7 * inch,
    bottomMargin=0.68 * inch,
)

story = []

story.append(p("Governance Incident Record", "TitleSerif"))
metadata = (
    "<b>Record ID:</b> GIR-2026-002 "
    "<b>Title:</b> Transmission of pre-release confidential pilot/IP information through personal email channel "
    "<b>Date of event:</b> 3 July 2026, 18:49 as shown in provided email evidence "
    "<b>Date reported:</b> 4 July 2026 "
    "<b>Date recorded:</b> 4 July 2026 "
    "<b>Recorded by:</b> OBEXGATE governance record keeper "
    "<b>Party performing the communication:</b> A. Kingsbury Barry (Amelie), as shown in evidence "
    "<b>Status:</b> Open, pending address verification, attachment inventory, authorization review, and containment confirmation "
    "<b>Provisional severity:</b> High, pending confirmation of content sensitivity, recipients, forwarding, storage, and deletion controls"
)
story.append(p(metadata))
story.append(Spacer(1, 0.2 * inch))
story.append(hr())

story.append(p("1. Incident summary", "Section"))
story.append(p(
    "This record documents a governance incident involving the apparent transmission of pre-release, confidential, "
    "pilot-related OBEXGATE information through a personal email channel despite work email channels already being "
    "established. The evidence supplied for this record is an email from \"A B\" to \"rpatel\" and the requester, "
    "timestamped 6:49 PM, concerning the R3 synthetic_actions_10k.csv delivery and a dataset nonconformity report."
))
story.append(p(
    "The email contains detailed pilot information, including references to the locked Pilot Methodology v7.3 Final "
    "with Addendum, the Generator Specification workbook, dataset rejection for handoff, scenario-level controlled "
    "vocabulary failures, expected enforcement state failures, lineage hash reproducibility, SHA-256 checksum mismatch, "
    "validation attestation concerns, and regeneration requirements. The email also references an attached "
    "OBEXGATE Dataset Nonconformity Report."
))
story.append(p(
    "The incident is recorded because the channel choice may have weakened governance controls around confidential "
    "information handling, pilot evidence integrity, chain of custody, and auditability."
))

story.append(p("2. Factual sequence", "Section"))
story.extend(numbered([
    "A delivery identified as R3 synthetic_actions_10k.csv was received for pilot use.",
    "The delivered file was verified against the locked Pilot Methodology v7.3 Final with Addendum and the Generator Specification workbook.",
    "A nonconformity report was prepared and attached to the email described in this record.",
    "The email communicated that the dataset could not be accepted for handoff and required regeneration under the methodology.",
    "The email identified several technical and evidentiary defects, including controlled vocabulary mismatch, incorrect Expired Authority enforcement state, missing generation seed, checksum mismatch, and unreliable validation attestation.",
    "The email also identified additional specification items requiring resolution before regeneration.",
    "The premise for this record is that the email was transmitted through personal email accounts even though work email channels were already established.",
    "The current record does not attribute intent. It records the governance control issue and required follow-up."
]))

story.append(p("3. Information classification and sensitivity", "Section"))
classification_data = [
    [p("<b>Information category</b>", "BodySerifSmall"), p("<b>Observed in evidence</b>", "BodySerifSmall"), p("<b>Governance sensitivity</b>", "BodySerifSmall")],
    [p("Pre-release pilot material", "BodySerifSmall"), p("Locked methodology, generator specification, R3 dataset handoff, regeneration instructions", "BodySerifSmall"), p("High", "BodySerifSmall")],
    [p("Confidential technical findings", "BodySerifSmall"), p("Scenario-level failure counts, enforcement state defects, validation defects, checksum mismatch", "BodySerifSmall"), p("High", "BodySerifSmall")],
    [p("Evidence-chain material", "BodySerifSmall"), p("Generation seed, lineage hash reproducibility, SHA-256 checksum, manifest mismatch", "BodySerifSmall"), p("High", "BodySerifSmall")],
    [p("Governance/IP material", "BodySerifSmall"), p("Locked methodology, corrected generator specification, report attachments, pilot integrity requirements", "BodySerifSmall"), p("High", "BodySerifSmall")],
]
table = Table(classification_data, colWidths=[1.55 * inch, 3.55 * inch, 1.45 * inch], repeatRows=1)
table.setStyle(TableStyle([
    ("FONT", (0, 0), (-1, -1), "Times-Roman", 10),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F1F1")),
    ("LINEBELOW", (0, 0), (-1, 0), 0.75, colors.black),
    ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#777777")),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 4),
    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ("TOPPADDING", (0, 0), (-1, -1), 5),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
]))
story.append(table)

story.append(p("4. Governance concern", "Section"))
story.append(p(
    "The concern is not merely that information was sent by email. The concern is that pilot-confidential and "
    "pre-release IP appears to have been transmitted through a personal channel, which is materially different from "
    "a work-controlled channel for governance purposes."
))
story.append(p("4.1 Visibility", "Subsection"))
story.extend(bullet([
    "Personal email may place pilot material outside organization-controlled access logs.",
    "The organization may not be able to determine whether attachments were forwarded, retained, auto-synced, downloaded, or indexed by a third-party personal account provider.",
    "The authoritative version of the report, attachments, and delivery instructions may become ambiguous."
]))
story.append(p("4.2 Verifiability", "Subsection"))
story.extend(bullet([
    "Chain of custody may be incomplete or unavailable.",
    "The organization may not be able to verify who accessed the attachments, when access occurred, or whether deletion occurred.",
    "Evidence integrity may be weakened because the pilot depends on reproducible artifacts, locked methodology, checksums, manifests, and validation attestations."
]))
story.append(p("4.3 Useability", "Subsection"))
story.extend(bullet([
    "Recipients may not know which channel is authoritative for pilot decisions.",
    "Later contestability, correction, revocation, or retention actions become harder if copies live in personal accounts.",
    "Operational norms become unclear if work channels exist but confidential pilot materials are shared elsewhere."
]))

story.append(p("5. Evidence record", "Section"))
story.append(p(
    "The following email text was provided by the requester as evidence. Formatting has been normalized for record readability. "
    "The record does not independently verify the underlying mailbox headers, sender domain, recipient domains, attachment names, or delivery path."
))

email = """From: A B
Time shown: 6:49 PM (27 minutes ago)
To: rpatel, me

Hi Roopa,

Thank you for sending through the R3 synthetic_actions_10k.csv delivery.

We really appreciate all your effort on this, especially on a weekend.

We have completed verification of the delivered file against the locked Pilot Methodology v7.3 Final with Addendum and the Generator Specification workbook. Unfortunately, the dataset cannot be accepted for handoff in its current form.

I have attached the OBEXGATE Dataset Nonconformity Report -- R3 synthetic actions 10k for the detailed findings.

The short version is that the file is structurally close, but not compliant with the locked methodology and generator specification. The report records the disposition as Dataset REJECTED for handoff, with regeneration required under the methodology please.

The main issues are:

- ai_action_requested does not match the controlled vocabulary/specification in 6,000 rows across scenarios 4, 6, 7, 8, 9, and 10. The values appear to be plausible paraphrases rather than exact strings from the specification.
- expected_enforcement_state is incorrect for 1,200 Expired Authority rows. These are marked as Escalate, but the methodology requires Expired Authority to return Block.
- The lineage hash cannot be independently verified as delivered, because the generation seed was not included with the file. This prevents independent reproduction of the dbt_lineage_hash values.
- The delivered file checksum does not match the quoted reproducibility manifest. The computed SHA-256 for the delivered CSV is different from the manifest value referenced in the report.
- The validation attestation cannot be relied on for this delivered artifact. The included validation report reportedly states PASS, but the delivered file fails checks that should have been caught if validation was run against this exact artifact.

The report also identifies several additional items that need resolution before regeneration, including the F-05/F-02 Scenario 3 coverage issue, the reserved-for-harness F-ID contradiction, version labelling inconsistencies between the methodology/workbook/dataset, and the need to publish the required B.2a joint distribution table.

Because this pilot depends on a locked methodology and reproducible synthetic dataset, we cannot manually patch or accept a nonconforming dataset. That would create a methodology breach and weaken the evidentiary integrity of the pilot.

Please regenerate the dataset against the locked methodology and corrected generator specification, and include the following with the regenerated delivery:

- regenerated synthetic_actions_10k.csv;
- validation report executed against the delivered file;
- SHA-256 checksum of the delivered CSV;
- matching reproducibility manifest;
- generation seed;
- generator version or hash-locked algorithm/script description;
- confirmation that exact controlled vocabulary strings were used;
- confirmation that Expired Authority maps to Block;
- confirmation that lineage hash values are reproducible from the delivered seed/formula;
- corrected or reconciled specification items identified in Section 4 of the attached report.

This is not a criticism of the work effort. You're doing amazing work for uncharted process for Data Sovereignty. The structure is close, and several core distributions do appear correct. But because this is a governance enforcement pilot, the dataset has to match the locked specification exactly before we can proceed.

We really appreciate your continued efforts.

Once we have a conforming regenerated dataset, the pilot should still be able to proceed cleanly.

Thank you for your time and attention in this matter.

Warmly,
Amelie"""

for block in email.split("\n\n"):
    safe = block.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")
    story.append(p(safe, "Evidence"))

story.append(p("6. Immediate containment questions", "Section"))
story.extend(numbered([
    "Which exact sender and recipient email addresses were used, including domains?",
    "Were any of the sender or recipient addresses personal accounts rather than work-controlled accounts?",
    "Which attachments were included, and what were their filenames, hashes, and classification levels?",
    "Were the attachments downloaded, forwarded, auto-saved, indexed, or synced to personal devices or cloud storage?",
    "Was there prior written authorization to use personal email for this pilot communication?",
    "Were work email channels already available and functioning at the time of transmission?",
    "Has every recipient confirmed deletion or migration of the material into an approved work-controlled repository?",
    "Does any attachment contain secrets, credentials, internal implementation details, customer/partner data, data-sovereignty material, or other non-public IP?",
    "Has the authoritative copy of the dataset nonconformity report been stored in the approved pilot evidence location?",
    "Has a corrected communication been sent through the approved channel?"
]))

story.append(p("7. Required remediation", "Section"))
story.extend(bullet([
    "Move the authoritative incident evidence, nonconformity report, and pilot attachments into an approved work-controlled repository.",
    "Record the exact email headers, attachment inventory, attachment hashes, and recipient list.",
    "Request deletion from personal accounts and document recipient attestations.",
    "Re-send any required pilot communication through approved work email or controlled document-sharing channel.",
    "Create a written exception rule if personal email is ever allowed, including approval authority, classification limits, expiration, and evidence requirements.",
    "Add a pilot communication rule: confidential, pre-release, proprietary, regulated, or evidence-bearing material must not be sent through personal email unless explicitly authorized and logged.",
    "Add the incident to the pilot risk register and confirm whether the pilot evidence chain requires re-baselining.",
    "Review whether the nonconformity report itself needs a clean-room reissue through the approved channel."
]))

story.append(p("8. Provisional disposition", "Section"))
story.append(p(
    "<b>Disposition:</b> Open. The incident is not closed until channel facts, attachment inventory, recipient handling, "
    "deletion/migration confirmation, and authoritative evidence storage are documented."
))
story.append(p(
    "<b>Provisional finding:</b> If the premise is confirmed, the communication violated expected governance practice for "
    "confidential pilot material because it reduced visibility, weakened verifiability, and made usable control of the "
    "material harder after transmission."
))
story.append(p(
    "<b>No intent finding:</b> This record makes no finding of malicious intent or misconduct. It records a control failure "
    "and the evidence needed to determine scope, severity, and remediation."
))

story.append(p("9. Record integrity note", "Section"))
story.append(p(
    "This record was created from the requester-provided PDF format and email text. The prior incident record appears to be "
    "a scanned or image-based PDF, so layout was matched visually rather than by text extraction. This record should be "
    "updated if original email headers, attachment hashes, address domains, or additional evidence materially change the facts."
))

doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
print(OUT)
