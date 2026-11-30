from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path("output/pdf/agencyos_ftz_content_calendar_plan.pdf")


def p(text, style):
    return Paragraph(text.replace("\n", "<br/>"), style)


def bullets(items, style):
    return ListFlowable(
        [
            ListItem(Paragraph(item, style), bulletColor=colors.HexColor("#2563eb"))
            for item in items
        ],
        bulletType="bullet",
        leftIndent=18,
        bulletFontName="Helvetica",
        bulletFontSize=7,
        spaceBefore=2,
        spaceAfter=6,
    )


def post_block(day, title, text, styles):
    return KeepTogether(
        [
            p(f"<b>{day}: {title}</b>", styles["PostTitle"]),
            p(text, styles["Body"]),
            Spacer(1, 8),
        ]
    )


def add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748b"))
    canvas.drawString(0.75 * inch, 0.45 * inch, "AGENCYOS FTZ content calendar")
    canvas.drawRightString(7.75 * inch, 0.45 * inch, f"Page {doc.page}")
    canvas.restoreState()


def make_styles():
    base = getSampleStyleSheet()
    styles = {
        "Title": ParagraphStyle(
            "Title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=26,
            textColor=colors.HexColor("#0f172a"),
            spaceAfter=8,
            alignment=TA_LEFT,
        ),
        "Subtitle": ParagraphStyle(
            "Subtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#475569"),
            spaceAfter=14,
        ),
        "H1": ParagraphStyle(
            "H1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            textColor=colors.HexColor("#0f172a"),
            spaceBefore=10,
            spaceAfter=6,
        ),
        "H2": ParagraphStyle(
            "H2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#1e293b"),
            spaceBefore=8,
            spaceAfter=4,
        ),
        "Body": ParagraphStyle(
            "Body",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9,
            leading=12.4,
            textColor=colors.HexColor("#1f2937"),
            spaceAfter=5,
        ),
        "Small": ParagraphStyle(
            "Small",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8,
            leading=10.5,
            textColor=colors.HexColor("#334155"),
        ),
        "TableHeader": ParagraphStyle(
            "TableHeader",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        ),
        "TableCell": ParagraphStyle(
            "TableCell",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=7.8,
            leading=10,
            textColor=colors.HexColor("#1f2937"),
        ),
        "PostTitle": ParagraphStyle(
            "PostTitle",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=colors.HexColor("#0f172a"),
            spaceBefore=6,
            spaceAfter=3,
        ),
        "Callout": ParagraphStyle(
            "Callout",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#0f172a"),
            backColor=colors.HexColor("#e0f2fe"),
            borderColor=colors.HexColor("#38bdf8"),
            borderWidth=0.7,
            borderPadding=7,
            spaceBefore=6,
            spaceAfter=8,
        ),
    }
    return styles


def build():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    styles = make_styles()
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.7 * inch,
    )

    story = []
    story.append(p("AGENCYOS FTZ Content Calendar Plan", styles["Title"]))
    story.append(
        p(
            "Daily, weekly, and monthly execution plan for LinkedIn, Beehiiv, journalist outreach, webinars, and Eventbrite. "
            "Primary CTA: Free AI Risk Assessment. Routing link: https://linktr.ee/agencyos.",
            styles["Subtitle"],
        )
    )
    story.append(
        p(
            "Positioning: Runtime AI Governance. Content posture: teach first, avoid brochure language, and convert qualified attention into assessment requests.",
            styles["Callout"],
        )
    )

    story.append(p("1. Operating Model", styles["H1"]))
    story.append(
        bullets(
            [
                "Felix owns LinkedIn content, webinar content, the founder authority webinar, and the Eventbrite workshop delivery.",
                "Amelie owns journalist research, journalist outreach preparation, journalist follow-up, and Beehiiv production.",
                "Shared blocks cover Eventbrite promotion, webinar follow-up, engagement follow-up, and next-week planning.",
                "Every public asset should point to the Free AI Risk Assessment through https://linktr.ee/agencyos.",
            ],
            styles["Body"],
        )
    )

    story.append(p("2. Daily Plan", styles["H1"]))
    daily_data = [
        [
            p("Cadence", styles["TableHeader"]),
            p("Owner", styles["TableHeader"]),
            p("Task", styles["TableHeader"]),
        ],
        [
            p("Every weekday", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p(
                "Publish one LinkedIn teaching post. Short posts run 150-300 words. Wednesday is the longer flagship post.",
                styles["TableCell"],
            ),
        ],
        [
            p("Every weekday", styles["TableCell"]),
            p("Felix + Amelie", styles["TableCell"]),
            p(
                "Respond to comments, replies, lead interest, webinar interest, and assessment requests.",
                styles["TableCell"],
            ),
        ],
        [
            p("Mon, Tue, Fri", styles["TableCell"]),
            p("Amelie", styles["TableCell"]),
            p(
                "Research journalist contacts, clean outreach lists, prepare pitch batches, and follow up on warm responses.",
                styles["TableCell"],
            ),
        ],
        [
            p("Thu", styles["TableCell"]),
            p("Amelie", styles["TableCell"]),
            p(
                "Draft, finalize, and schedule Beehiiv: What changed in AI governance this week.",
                styles["TableCell"],
            ),
        ],
        [
            p("Tue", styles["TableCell"]),
            p("Shared", styles["TableCell"]),
            p(
                "Promote the Thursday Eventbrite workshop and the Wednesday lead-gen webinar.",
                styles["TableCell"],
            ),
        ],
    ]
    story.append(
        Table(
            daily_data,
            colWidths=[1.15 * inch, 1.0 * inch, 4.9 * inch],
            style=table_style(),
        )
    )

    story.append(p("3. Weekly Calendar", styles["H1"]))
    weekly_data = [
        [
            p("Day", styles["TableHeader"]),
            p("Time PT", styles["TableHeader"]),
            p("Owner", styles["TableHeader"]),
            p("Block", styles["TableHeader"]),
        ],
        [
            p("Monday", styles["TableCell"]),
            p("8:00-9:00", styles["TableCell"]),
            p("Amelie", styles["TableCell"]),
            p(
                "Journalist research: names, emails, beats, recent articles, pitch angles.",
                styles["TableCell"],
            ),
        ],
        [
            p("Monday", styles["TableCell"]),
            p("9:00-10:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("LinkedIn: founder AI governance mistakes.", styles["TableCell"]),
        ],
        [
            p("Monday", styles["TableCell"]),
            p("10:00-10:30", styles["TableCell"]),
            p("Shared", styles["TableCell"]),
            p("Engagement follow-up.", styles["TableCell"]),
        ],
        [
            p("Tuesday", styles["TableCell"]),
            p("8:00-9:00", styles["TableCell"]),
            p("Amelie", styles["TableCell"]),
            p("Journalist outreach prep and pitch batching.", styles["TableCell"]),
        ],
        [
            p("Tuesday", styles["TableCell"]),
            p("9:00-10:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("LinkedIn: policy vs governance.", styles["TableCell"]),
        ],
        [
            p("Tuesday", styles["TableCell"]),
            p("1:00-1:30", styles["TableCell"]),
            p("Shared", styles["TableCell"]),
            p("Eventbrite promotion for Thursday workshop.", styles["TableCell"]),
        ],
        [
            p("Tuesday", styles["TableCell"]),
            p("2:00-3:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("Webinar and workshop agenda build.", styles["TableCell"]),
        ],
        [
            p("Wednesday", styles["TableCell"]),
            p("8:00-9:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("Lead-gen webinar, public time 11:00 AM ET.", styles["TableCell"]),
        ],
        [
            p("Wednesday", styles["TableCell"]),
            p("9:00-9:30", styles["TableCell"]),
            p("Shared", styles["TableCell"]),
            p("Webinar follow-up.", styles["TableCell"]),
        ],
        [
            p("Wednesday", styles["TableCell"]),
            p("10:00-11:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("Flagship LinkedIn post.", styles["TableCell"]),
        ],
        [
            p("Wednesday", styles["TableCell"]),
            p("1:00-2:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("Founder authority webinar.", styles["TableCell"]),
        ],
        [
            p("Thursday", styles["TableCell"]),
            p("8:00-9:00", styles["TableCell"]),
            p("Amelie", styles["TableCell"]),
            p("Beehiiv newsletter build.", styles["TableCell"]),
        ],
        [
            p("Thursday", styles["TableCell"]),
            p("9:00-10:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("LinkedIn: healthcare AI governance scenario.", styles["TableCell"]),
        ],
        [
            p("Thursday", styles["TableCell"]),
            p("11:00-12:30", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("Eventbrite workshop: AI Governance Fundamentals.", styles["TableCell"]),
        ],
        [
            p("Thursday", styles["TableCell"]),
            p("2:00-3:00", styles["TableCell"]),
            p("Amelie", styles["TableCell"]),
            p("Beehiiv publish and prep.", styles["TableCell"]),
        ],
        [
            p("Friday", styles["TableCell"]),
            p("8:00-9:00", styles["TableCell"]),
            p("Amelie", styles["TableCell"]),
            p("Journalist follow-up.", styles["TableCell"]),
        ],
        [
            p("Friday", styles["TableCell"]),
            p("9:00-10:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("LinkedIn: board question.", styles["TableCell"]),
        ],
        [
            p("Friday", styles["TableCell"]),
            p("10:00-11:00", styles["TableCell"]),
            p("Felix", styles["TableCell"]),
            p("Repurpose content.", styles["TableCell"]),
        ],
        [
            p("Friday", styles["TableCell"]),
            p("1:00-2:00", styles["TableCell"]),
            p("Shared", styles["TableCell"]),
            p("Next-week planning.", styles["TableCell"]),
        ],
    ]
    story.append(
        Table(
            weekly_data,
            colWidths=[0.8 * inch, 0.85 * inch, 0.8 * inch, 4.6 * inch],
            repeatRows=1,
            style=table_style(),
        )
    )

    story.append(PageBreak())
    story.append(p("4. Monthly Plan", styles["H1"]))
    monthly_data = [
        [
            p("Week", styles["TableHeader"]),
            p("Main Focus", styles["TableHeader"]),
            p("LinkedIn Flagship", styles["TableHeader"]),
            p("Eventbrite / Webinar", styles["TableHeader"]),
        ],
        [
            p("Week 1", styles["TableCell"]),
            p("Foundation and founder pain.", styles["TableCell"]),
            p("EU AI Act misconception.", styles["TableCell"]),
            p(
                "AI Governance Fundamentals: What AI Governance Is.",
                styles["TableCell"],
            ),
        ],
        [
            p("Week 2", styles["TableCell"]),
            p("Runtime accountability.", styles["TableCell"]),
            p("Documentation is not governance.", styles["TableCell"]),
            p("AI Risk and Controls.", styles["TableCell"]),
        ],
        [
            p("Week 3", styles["TableCell"]),
            p("Healthcare and regulated environments.", styles["TableCell"]),
            p("Why evidence beats intention.", styles["TableCell"]),
            p("Data, Models, and Applications.", styles["TableCell"]),
        ],
        [
            p("Week 4", styles["TableCell"]),
            p("Enterprise readiness and board risk.", styles["TableCell"]),
            p("The operating model for AI governance.", styles["TableCell"]),
            p("Monitoring, Incidents, and Change.", styles["TableCell"]),
        ],
    ]
    story.append(
        Table(
            monthly_data,
            colWidths=[0.75 * inch, 1.85 * inch, 2.0 * inch, 2.45 * inch],
            repeatRows=1,
            style=table_style(),
        )
    )
    story.append(Spacer(1, 8))
    story.append(
        p(
            "Monthly cornerstone piece: publish one substantial article that becomes the source for LinkedIn posts, Beehiiv, the founder authority webinar, the Eventbrite workshop, and journalist outreach.",
            styles["Body"],
        )
    )

    story.append(p("5. Weekly LinkedIn Rhythm", styles["H1"]))
    story.append(
        bullets(
            [
                "Monday: short post about founder mistakes.",
                "Tuesday: short post about why policy is not governance.",
                "Wednesday: longer flagship credibility post.",
                "Thursday: short post from a healthcare or regulated-industry scenario.",
                "Friday: short post with one board-level question.",
            ],
            styles["Body"],
        )
    )

    story.append(p("6. Four-Week LinkedIn Posting Plan", styles["H1"]))
    story.append(
        p(
            "Use this as the monthly rotation. Each item below is the post to publish that day.",
            styles["Body"],
        )
    )

    weeks = linked_in_posts()
    for idx, posts in enumerate(weeks, start=1):
        story.append(p(f"Week {idx}", styles["H2"]))
        for day, title, text in posts:
            story.append(post_block(day, title, text, styles))
        if idx in (1, 2):
            story.append(PageBreak())

    doc.build(story, onFirstPage=add_page_number, onLaterPages=add_page_number)
    return OUT


def table_style():
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            (
                "ROWBACKGROUNDS",
                (0, 1),
                (-1, -1),
                [colors.white, colors.HexColor("#f8fafc")],
            ),
        ]
    )


def linked_in_posts():
    return [
        [
            (
                "Monday",
                "Three AI governance mistakes founders make",
                "Three AI governance mistakes I see founders make:\n\n"
                "First, they treat an AI policy as the whole system. A policy is a statement of intent. Governance is what happens when real people, real models, and real decisions collide.\n\n"
                "Second, they wait until a buyer, regulator, or board asks for evidence. By then, the hard part is not writing the answer. The hard part is proving what happened.\n\n"
                "Third, they focus on model performance and ignore accountability. The key question is not only whether the model works. It is whether the organization can show who approved it, what controls applied, and what changed after deployment.\n\n"
                "That is the gap Runtime AI Governance is meant to close. If you want a starting point, use the Free AI Risk Assessment here: https://linktr.ee/agencyos",
            ),
            (
                "Tuesday",
                "Why an AI policy does not equal AI governance",
                "An AI policy is not AI governance.\n\n"
                "A policy says what should happen. Governance proves what actually happened.\n\n"
                "That difference matters when a system is deployed, used by employees, changed by vendors, connected to sensitive data, or challenged by a customer, auditor, regulator, or board.\n\n"
                "The question is not: Do we have an AI policy?\n\n"
                "The better question is: If an AI system made a harmful decision yesterday, could we show what rule applied, who approved the use case, what risk controls were active, and what evidence was captured at the time?\n\n"
                "Most organizations are still managing AI with documents, spreadsheets, and trust. That will not be enough for Runtime AI Governance.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Wednesday",
                "The biggest misconception about the EU AI Act",
                "The biggest misconception about the EU AI Act is that documentation alone will protect organizations.\n\n"
                "Documentation matters. It creates a record of intent, design, process, and responsibility. But documentation is not the same as operational proof.\n\n"
                "The real pressure will come after AI systems are in use. Who approved the system? What risk tier applied? What data was used? What changed after deployment? What incident signals were monitored? What evidence exists that controls were active when decisions were made?\n\n"
                "That is where many organizations will discover the gap between compliance paperwork and Runtime AI Governance.\n\n"
                "A binder can explain what the organization meant to do. It cannot always prove what happened at 2:17 PM on a specific Tuesday.\n\n"
                "The next phase of AI governance will reward teams that build evidence into the operating layer, not teams that wait until an audit to reconstruct the story.\n\n"
                "If you want to see where your current program has gaps, start with the Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Thursday",
                "A healthcare AI governance scenario",
                "A healthcare AI tool does not become low-risk because the team has good intentions.\n\n"
                "Imagine a model that helps prioritize patient follow-up. The model is not making a final clinical decision, but it is influencing timing, attention, and workflow.\n\n"
                "Now ask the governance questions.\n\n"
                "Who approved the use case? What patient data is involved? What bias checks were performed? What escalation path exists when the output looks wrong? What happens when the model changes? Can the organization prove which version was active when a recommendation was made?\n\n"
                "This is why healthcare AI governance has to move beyond policy language. The risk lives in the runtime environment.\n\n"
                "Runtime AI Governance means the organization can connect decisions, controls, evidence, and accountability while systems are actually being used.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Friday",
                "One board question before approving AI",
                "One question every board should ask before approving AI:\n\n"
                "If this system creates harm, what evidence will we have tomorrow morning?\n\n"
                "Not what policy did we write. Not what vendor promised. Not what the model card said during procurement.\n\n"
                "What evidence will exist?\n\n"
                "Evidence of approval. Evidence of risk review. Evidence of monitoring. Evidence of control ownership. Evidence of changes. Evidence of incident response. Evidence of who was accountable at the moment the system was used.\n\n"
                "AI governance is becoming an evidence problem, not just a principles problem.\n\n"
                "That is why Runtime AI Governance matters. It turns governance from a document into an operating discipline.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
        ],
        [
            (
                "Monday",
                "The founder trap: shipping AI before assigning ownership",
                "The fastest way to create AI risk is to ship before ownership is clear.\n\n"
                "A founder may know who built the feature. That is not the same as knowing who owns the risk after deployment.\n\n"
                "Who approves the use case? Who monitors outputs? Who reviews incidents? Who decides when the system should be paused? Who explains it to customers, regulators, or the board?\n\n"
                "If those answers are vague, the organization is not ready for serious AI adoption.\n\n"
                "This is not about slowing teams down. It is about avoiding the moment where everyone agrees AI is important, but no one owns the consequences.\n\n"
                "Runtime AI Governance starts by making accountability visible before the system is under pressure.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Tuesday",
                "AI policy is a starting line",
                "An AI policy is a starting line, not a finish line.\n\n"
                "It can define principles, acceptable use, review expectations, and approval rules. But the policy does not monitor the system. It does not capture evidence. It does not prove who made a decision. It does not notice when a workflow changes.\n\n"
                "That work has to happen in the operating layer.\n\n"
                "The organizations that handle AI well will not be the ones with the longest policy documents. They will be the ones that can connect policy to evidence during real use.\n\n"
                "That is the practical meaning of Runtime AI Governance.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Wednesday",
                "Documentation is not governance",
                "Documentation is necessary. It is not sufficient.\n\n"
                "A governance document can describe the intended process. It can name risk categories, approval steps, review standards, and escalation paths.\n\n"
                "But when AI is live, governance has to answer live questions.\n\n"
                "What version was running? What controls were active? Who approved the use case? What changed after release? Was the system monitored? Was an exception granted? Was there a human review step? What evidence exists?\n\n"
                "If the answer requires reconstructing the story from scattered notes, tickets, emails, spreadsheets, and vendor files, the governance system is fragile.\n\n"
                "Runtime AI Governance is about reducing that fragility. It connects policy, control, ownership, and evidence while the system is being used.\n\n"
                "The future will not belong to organizations that can describe governance. It will belong to organizations that can prove it.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Thursday",
                "Healthcare AI risk hides in workflow",
                "In healthcare, AI risk often hides inside workflow.\n\n"
                "A tool may not diagnose patients. It may not prescribe medication. It may not replace a clinician.\n\n"
                "But it can still shape what gets seen first, what gets ignored, who gets followed up with, and how staff allocate attention.\n\n"
                "That is governance-relevant.\n\n"
                "The question is not only whether the AI is clinically validated. The question is whether the organization can prove how the tool is used, who owns the workflow risk, what controls apply, and what happens when the system behaves unexpectedly.\n\n"
                "Runtime AI Governance matters because risk does not wait for the next committee meeting.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Friday",
                "The board-level AI question",
                "A board does not need to understand every model parameter.\n\n"
                "But it does need a clear answer to this question:\n\n"
                "Can management prove that AI systems are being governed after deployment?\n\n"
                "That means more than a policy. It means ownership, monitoring, escalation, risk review, change control, and evidence.\n\n"
                "The board should not have to wait for an incident to learn whether the governance system works.\n\n"
                "Runtime AI Governance gives leadership a way to see whether AI accountability exists in practice, not just in documents.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
        ],
        [
            (
                "Monday",
                "Founders should ask this before adding AI",
                "Before adding AI to a product or workflow, founders should ask one practical question:\n\n"
                "What would we need to prove if this went wrong?\n\n"
                "That question changes the conversation.\n\n"
                "It forces clarity around ownership, data, approvals, monitoring, customer impact, vendor dependency, incident response, and evidence.\n\n"
                "It also prevents a common mistake: treating governance as something to add after the product gets traction.\n\n"
                "AI governance is much easier when the evidence trail is designed early. It is much harder when teams try to rebuild it later under pressure.\n\n"
                "Runtime AI Governance is not anti-speed. It is how serious AI teams move faster without losing accountability.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Tuesday",
                "A policy cannot answer runtime questions",
                "A policy cannot answer runtime questions by itself.\n\n"
                "It cannot tell you which model version was active. It cannot show who approved an exception. It cannot prove what control applied to a specific workflow. It cannot show whether an incident was escalated.\n\n"
                "Those are operating questions.\n\n"
                "This is where AI governance becomes real. The organization has to connect its policy commitments to evidence generated during use.\n\n"
                "That is why Runtime AI Governance is a useful category. It focuses on the point where AI systems, people, controls, and decisions actually interact.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Wednesday",
                "Why evidence beats intention in AI governance",
                "Good intentions will not be enough for AI governance.\n\n"
                "Most teams want to use AI responsibly. Most leaders do not set out to create unmanaged risk. Most vendors say the right things during procurement.\n\n"
                "The problem is not usually intent. The problem is evidence.\n\n"
                "Can the organization prove what was approved? Can it prove what controls were active? Can it prove who owned the risk? Can it prove what happened when the system changed? Can it prove how incidents were handled?\n\n"
                "As AI regulation, enterprise procurement, and board oversight mature, evidence will become the dividing line.\n\n"
                "Organizations that can produce evidence quickly will look mature. Organizations that rely on scattered documents will look exposed.\n\n"
                "Runtime AI Governance helps close that gap by making evidence part of the operating model.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Thursday",
                "Healthcare AI needs traceability",
                "Healthcare AI needs traceability.\n\n"
                "Not as a buzzword. As a practical operating requirement.\n\n"
                "When a system influences care operations, prioritization, documentation, billing, patient communication, or resource allocation, the organization needs a clear record of how that system was approved and governed.\n\n"
                "What data was used? What risks were reviewed? What role did humans play? What monitoring existed? What changed over time? What evidence was captured?\n\n"
                "Without traceability, governance becomes a memory exercise.\n\n"
                "Runtime AI Governance turns that memory exercise into an evidence trail.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Friday",
                "The AI question boards should repeat",
                "One AI question boards should repeat every quarter:\n\n"
                "What changed since the last time we reviewed this system?\n\n"
                "AI systems are not static. Data changes. Vendors update models. Teams alter workflows. Users find new use cases. Risk conditions shift.\n\n"
                "A one-time approval does not create ongoing governance.\n\n"
                "The board does not need every technical detail. But it should expect management to show the evidence trail for material changes, controls, incidents, ownership, and monitoring.\n\n"
                "That is the governance conversation AI needs.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
        ],
        [
            (
                "Monday",
                "The quiet AI risk inside startups",
                "The quiet AI risk inside startups is not always the model.\n\n"
                "It is the lack of a governance habit.\n\n"
                "A team tries a tool. A workflow changes. A vendor is connected. A customer asks a question. A founder approves something in Slack. A spreadsheet becomes the control system.\n\n"
                "Individually, each step feels reasonable. Together, they create a weak evidence trail.\n\n"
                "That is why founders should build a simple governance rhythm early: approve use cases, assign owners, document controls, review changes, capture evidence, and know how to pause a system.\n\n"
                "Runtime AI Governance is the habit of making that visible while AI is actually being used.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Tuesday",
                "Policy without ownership fails",
                "A policy without ownership fails quietly.\n\n"
                "The document may be clear. The principles may be sound. The approval flow may look sensible.\n\n"
                "But if no one owns the live system, the policy does not have operational force.\n\n"
                "Who monitors use? Who reviews exceptions? Who handles incidents? Who knows when the vendor changes something? Who decides whether a use case should be paused?\n\n"
                "AI governance has to assign responsibility at the point of use.\n\n"
                "Runtime AI Governance is not just about having rules. It is about making those rules accountable while the system is running.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Wednesday",
                "The operating model for AI governance",
                "AI governance needs an operating model.\n\n"
                "Not just principles. Not just a policy. Not just a review committee that meets after the important decisions have already been made.\n\n"
                "A useful operating model answers practical questions.\n\n"
                "How are use cases approved? How are risks classified? How are controls assigned? How are changes reviewed? How are incidents escalated? How is evidence captured? How does leadership know what is live?\n\n"
                "That operating model has to survive real conditions: product pressure, vendor changes, staff turnover, regulatory questions, customer due diligence, and board oversight.\n\n"
                "This is why Runtime AI Governance matters. It makes governance active at the point where AI creates value and risk.\n\n"
                "Organizations that build this now will have a much stronger answer when buyers, auditors, regulators, or investors ask how AI is actually governed.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Thursday",
                "A regulated-industry AI test",
                "Here is a simple test for AI in a regulated industry:\n\n"
                "Could an outside reviewer understand how this system was approved, controlled, changed, and monitored without interviewing half the company?\n\n"
                "If the answer is no, the governance system is too dependent on informal knowledge.\n\n"
                "That is risky in healthcare, finance, government, insurance, education, and any enterprise environment where accountability matters.\n\n"
                "The goal is not paperwork for its own sake. The goal is a clear evidence trail that explains how AI risk was handled while the system was live.\n\n"
                "That is Runtime AI Governance.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
            (
                "Friday",
                "What boards should demand from AI governance",
                "Boards should demand more than AI enthusiasm.\n\n"
                "They should demand evidence.\n\n"
                "Evidence that use cases were approved. Evidence that risks were reviewed. Evidence that controls were assigned. Evidence that systems are monitored. Evidence that incidents are escalated. Evidence that ownership is clear.\n\n"
                "AI strategy without governance evidence creates avoidable exposure.\n\n"
                "The opportunity is real. So is the accountability.\n\n"
                "Runtime AI Governance gives leaders a practical way to connect AI ambition with operational proof.\n\n"
                "Free AI Risk Assessment: https://linktr.ee/agencyos",
            ),
        ],
    ]


if __name__ == "__main__":
    print(build())
