# OBEXGATE / InnerLight OS — IDA Demo Script
## 30-Minute Call with Lisa | Āku/Ōku Medical App Pilot

**Presenter:** Kojie
**Audience:** Lisa (governance and rights leader, Indigenous Data Authority)
**Date:** 2026-04-23
**Format:** Screen share + spoken walkthrough

---

## PRE-CALL SETUP CHECKLIST

Before the call opens:

- [OBEXGATE dashboard] loaded and logged in as IDA administrator
- Āku/Ōku demo scenario pre-staged (researcher request queued, not yet submitted)
- Gate status panel showing four gates in standby
- Witness log panel open in a second tab
- Federation view (two iwi) loaded in a third tab
- Mute notifications, close all other applications

---

## SEGMENT 1 — MIN 0–5: Problem Framing

### What Lisa needs to hear before anything else

**[No screen share yet — or title slide only: "Āku/Ōku: Enforcing Indigenous Data Sovereignty"]**

---

"Lisa, before I show you anything on screen, I want to name the problem precisely — because I think you've seen a lot of tools that solve the wrong problem.

Most AI governance platforms were built for enterprise compliance. They ask: did the organisation follow its own policy? That's a useful question, but it's not your question.

Your question is: did the iwi agree to this? And if they didn't, did the system actually stop it — or just log it?

That distinction — advisory versus binding — is where every tool I'm aware of falls short for Indigenous data governance.

Here's the pattern you've probably seen. A researcher submits a data access request. The platform checks whether the patient signed a consent form. The patient did. The platform approves. The request goes through. But nobody asked the iwi. Nobody checked whether the collective authority had sanctioned this research category at all. The individual consent is real, but it's incomplete — because in your framework, individual consent is necessary but not sufficient.

UNDRIP is explicit on this. OCAP is explicit on this. CARE is explicit on this. And yet every tool I've looked at treats data governance as a solo act — one person, one consent record, one decision.

What we built is a dual-authority gate. Both gates must pass. Not one, not a majority, not a weighted average. Both. Individual consent AND collective authority. Either one failing is a block.

I'm going to show you exactly what that looks like in the next few minutes, using a scenario you already know — a mobile health app, your community members' data, and a researcher who wants access to aggregate health trends.

The scenario is called Āku/Ōku — mine and ours — because that's the distinction the system actually enforces."

---

**TRANSITION CUE:** "Let me bring up the dashboard now."

**[Switch to screen share — OBEXGATE dashboard, gate status panel]**

---

### Anticipated Objections — Segment 1

**Objection:** "We've heard 'binding enforcement' before and it's always been marketing language."

Response: "That's fair — and I'd rather show you than tell you. In about two minutes you're going to see a request hit the system when the iwi has NOT approved, and you're going to see it stop. Not logged as a warning. Not flagged for review. Stopped. Let's go to the demo."

**Objection:** "How is this different from just having a checkbox for 'collective consent'?"

Response: "A checkbox is advisory because a developer can remove it. What we built is architectural — the enforcement layer cannot approve a request without the collective authority signal. It's not a field someone fills in. It's a gate the request cannot physically pass without the iwi record being present and valid. I'll show you the gate structure now."

---

## SEGMENT 2 — MIN 5–12: Live Walkthrough — The Researcher Request

### Setup narration

**[OBEXGATE dashboard — gate status panel, four gates visible: ADMISSION | HANDOVER | TRAINING | TRANSITION]**

"What you're looking at is the four-gate admission system. Think of it as a corridor. A data request has to pass through all four checkpoints in sequence. You can't skip gates. You can't negotiate around them.

The first gate — Admission — is where the request is assessed. This is where OBEXGATE reads the request, identifies the data subjects, pulls their individual consent records, and then checks the collective authority register for the relevant iwi.

I have a researcher request queued. Dr. Patel, University of Auckland, wants aggregate health trend data — specifically, respiratory illness patterns across the last three years, de-identified, for a published research paper.

This sounds reasonable. De-identified. Aggregate. Published research. In a standard system, this probably sails through.

Let me show you what happens here when the iwi has NOT approved this research category."

---

### BLOCK scenario

**[Click — submit researcher request]**

**[Screen: Gate 1 — ADMISSION — processing animation]**

"The system is now running the assessment layer — that's the EVF, the Ethical Validation Framework. It's reading the request scope, matching it against the consent records for the individual patients whose data would be included, and then — separately — checking the collective authority register."

**[Screen: ADMISSION gate — result panel appears]**

**[Individual consent check: PASS — showing green indicator]**
**[Collective authority check: FAIL — showing red indicator with label "Research Category: Health Trend Aggregation — No iwi resolution on record"]**

**[Screen: Gate 1 — BLOCKED. Request does not advance to Gate 2.]**

"Stop there. Look at what just happened.

Individual consent — every patient in this dataset consented to research use when they enrolled. That check passes.

Collective authority — the relevant iwi has not passed a resolution authorising this research category. No formal governance decision on record. That check fails.

And because both gates must pass, the request is stopped at Gate 1. Dr. Patel gets a response — not a vague error, a specific governance response — telling her that the request cannot proceed because collective authority has not been established for this research category.

She is told what she needs to do: engage the iwi governance body, establish a resolution, and resubmit.

The data does not move. No exception, no escalation path that bypasses the iwi. The door is architecturally closed."

---

### PERMIT scenario

**[Click — update collective authority register: "Iwi Tuhoe — Research Category: Health Trend Aggregation — APPROVED, Resolution 2026-03-15"]**

**[Screen: authority register updated — new entry visible]**

"Now let me show you what happens after the iwi acts. Tuhoe passes a resolution — March 15, 2026, formally approving health trend aggregation research for this category. That resolution is recorded in the authority register.

Dr. Patel resubmits."

**[Click — resubmit researcher request]**

**[Screen: ADMISSION gate — processing]**

**[Individual consent check: PASS]**
**[Collective authority check: PASS — "Tuhoe Resolution 2026-03-15 on record"]**

**[Screen: Gate 1 — PASSED. Request advances to Gate 2 — HANDOVER]**

**[Gate 2 — HANDOVER — PASSED. Gate 3 — TRAINING — PASSED. Gate 4 — TRANSITION — PASSED.]**

**[Screen: Request status — PERMITTED. Data package released with conditions attached.]**

"Both gates pass. The request moves through all four stages. The data is released — with conditions attached that the system enforced, not that someone remembered to include.

What I want you to notice is that IDA didn't have to intervene in real time. The iwi's governance decision — made at their own pace, through their own process — was already in the system. OBEXGATE just checked it. The enforcement happened automatically, as a consequence of the authority structure IDA set up. You governed this before the request arrived."

---

### Anticipated Objections — Segment 2

**Objection:** "What if a researcher finds a way to submit the request differently — different endpoint, different format?"

Response: "The enforcement layer sits at the data layer, not the request interface. It doesn't matter how the request arrives. The gate checks happen before any data leaves the system, regardless of the submission path. There's no side door."

**Objection:** "What if the individual consent records are contested — someone claims they didn't consent?"

Response: "The system only reads consent records it has been given. If a consent record is missing or disputed, individual consent fails — which means the request is blocked. The burden of proof is on the requester to demonstrate both valid consent and collective authority. Default is deny."

**Objection:** "Can the administrator override a block?"

Response: "A system administrator can update the authority register — which is how the permit scenario works. What they cannot do is approve a request that bypasses the gate logic. There is no 'override' button that skips the dual-authority check. Any change to the authority register is itself logged as a Witness record. We'll look at that now."

---

## SEGMENT 3 — MIN 12–20: Witness Tetrad — Audit Trail, Portability, Federation

**TRANSITION CUE:** "Let me switch to the Witness log — because this is where your Q12 question lives."

**[Switch to tab 2 — Witness log panel]**

---

### The Witness tetrad explained simply

"Everything you just watched — the block, the authority register update, the permit — every one of those events created a Witness record. You can see them here in the log.

I want to explain why the Witness system is architecturally different from a standard audit log, because this matters for your sovereignty position.

In a standard audit log, the system that made the decision also owns the log. The vendor controls the log. That means the vendor can, in principle, edit it, delete it, or restrict your access to it.

We designed around a principle called the Witness tetrad. The core rule is: the author of any claim cannot be its final verifier. The entity that makes the decision cannot be the entity that records the decision as trustworthy.

In practice, here is what that looks like for you."

**[Screen: Witness log — single record expanded]**

"This record has four components.

The Deed: what happened — Dr. Patel's request was blocked at Gate 1, collective authority check failed, timestamp, gate version.

The Witness: the independent record that this event occurred — signed, hash-locked, created at the moment of the event.

The Testimony: the structured interpretation of the event — this was a governance decision, this was the authority basis, this was the outcome.

The Arbiter: the verification that the Witness record has not been altered since creation — a check you can run independently, without asking us.

OBEXGATE creates the record. But IDA owns it. And the structure of the record is designed so that if anyone — including us — alters it after the fact, the Arbiter check fails. You can detect tampering without trusting us to tell you about it."

---

### Q12: Audit trail portability

**[Screen: Witness log — export panel]**

"Lisa, you asked specifically whether IDA can extract and own audit logs independently. Here's the answer.

The Witness log exports in two formats — structured JSON and a human-readable governance report. Both include the full Deed, Witness, Testimony, and Arbiter components. You can run the export on a schedule — daily, weekly, on-demand — and store the files on infrastructure you control.

On an on-prem deployment, the Witness log already lives on your hardware. The export function is there for portability — you can move those records to archival storage, to a separate IDA-controlled system, to a legal repository. Wherever you need them.

You do not need our permission to run an export. You do not need our systems to be online to verify a historical record. The Arbiter check is self-contained."

**[Demo action: click export — show file download completing]**

"That file is yours. We have no copy of it unless you give it to us."

---

### Q14: Federation across iwi

**[Switch to tab 3 — federation view, two iwi: Tuhoe and Ngati Porou]**

"Your second open question was about federation — how does OBEXGATE handle multiple downstream authorities with different governance positions?

What you're looking at now is the federation view. Two iwi are registered here — Tuhoe and Ngati Porou. Each has its own authority register. Each governs its own data scope. Their governance decisions are independent of each other.

Let me show you a concrete example."

**[Screen: federation panel — Tuhoe authority register and Ngati Porou authority register side by side]**

"Tuhoe has approved health trend aggregation research — we set that up a moment ago. Ngati Porou has not. They have the category listed under review, pending a governance meeting in May.

If Dr. Patel submits a request that touches data from both communities, what happens?"

**[Demo action: submit multi-iwi request]**

**[Screen: ADMISSION gate — running dual authority checks]**

**[Tuhoe: PASS. Ngati Porou: FAIL — "Category under review, no resolution on record"]**

**[Screen: BLOCKED. Request cannot proceed.]**

"Blocked. Tuhoe's approval does not carry over to Ngati Porou. Each community's authority is sovereign within its own scope. A researcher cannot gain access to one community's data by obtaining approval from another. The boundaries are hard.

Now, from an IDA operational perspective — you are the deploying organisation. You can see the status of all registered iwi in this panel. You know that Ngati Porou has a governance meeting in May. You can support that process, provide them information, facilitate — but you cannot approve on their behalf. The system does not allow it.

This is what the dual-contract structure supports. IDA has a contract with OBEXGATE — you administer the system. Each iwi has a contract that defines their governance scope and their authority within the system. No iwi can be overridden by IDA, and IDA cannot be overridden by OBEXGATE."

---

### Anticipated Objections — Segment 3

**Objection:** "What if an iwi doesn't have the technical capacity to manage their authority register themselves?"

Response: "IDA administers the system — you are the trusted intermediary. An iwi can make governance decisions through their own process — a hui, a committee meeting, a formal resolution — and IDA records the outcome in the authority register on their behalf. The register reflects their decision. They don't need to interact with the software directly. What matters is that their governance decision is what drives the system, not a technical proxy for it."

**Objection:** "Can we add more iwi over time without rebuilding the system?"

Response: "Yes. The federation model is designed to be additive. Each new iwi gets their own authority scope in the register. Existing iwi are not affected. There is no upper limit on the number of registered authorities in the current architecture."

**Objection:** "On the Witness records — can our legal team rely on these for dispute resolution?"

Response: "The records are structured to be legally legible — they have timestamps, identity references, decision basis, and tamper-evidence. We'd want to work with your legal team to confirm they meet the specific evidentiary standards in your jurisdiction, but the design intent is that they are useful in a formal dispute context, not just internally."

---

## SEGMENT 4 — MIN 20–25: Deployment Topology — What IDA Controls

**TRANSITION CUE:** "I want to shift to the practical question of what this looks like in your environment — what lives where, and what you control."

**[Screen: deployment topology diagram — on-prem layout]**

---

### On-prem explained for a governance leader, not a technical buyer

"On-prem means the system runs on infrastructure IDA owns or leases. Not our cloud. Not a shared environment. Your hardware, your network, your building — or a data centre you contract directly.

Here is what lives in your environment on an on-prem deployment.

The enforcement engine — the part that runs the gate checks. It lives on your server. We do not have access to it unless you grant it.

The authority register — the governance decisions from each iwi. Lives on your server.

The Witness log — every audit record. Lives on your server.

The data being governed — stays in your existing data infrastructure. OBEXGATE connects to it; it does not move it.

Here is what we provide and maintain.

The software itself — updates, security patches, new compliance modules. We deploy updates through a controlled process. You approve update windows. You can delay an update if it conflicts with a governance review cycle.

The EVF — the assessment layer that reads and interprets requests. This is a component Niti Logic maintains. It connects to your deployment through a defined interface. It does not store data. It reads, assesses, and returns a result.

Support — if something breaks, you open a ticket with us. We do not have standing access to your environment.

The line is clear: you own the data, the records, and the decisions. We own the software that runs the process."

---

### Q25: What happens to governance records at contract end

"You asked what happens to governance records if the relationship with OBEXGATE ends. The answer is nothing bad — and that is by design.

Because the Witness log lives on your infrastructure, and because the export format is open and self-contained, your records exist independently of us. If you end the contract tomorrow, your Witness logs from the last three years are still on your server, still readable, still verifiable with the Arbiter check without connecting to any OBEXGATE system.

The software licence ends. The software stops running. The records remain yours, intact, forever.

We are not a data custodian for your governance history. IDA is. That was a deliberate architectural decision, not a commercial concession we made under pressure."

---

### Anticipated Objections — Segment 4

**Objection:** "On-prem sounds expensive — who maintains the infrastructure?"

Response: "IDA maintains the infrastructure, as you would for any on-prem system. We maintain the application. We can also look at sovereign cloud — a cloud environment that meets your sovereignty requirements but reduces IDA's infrastructure overhead. Lisa, you mentioned you were open to that option. If on-prem feels like too much operational weight for the MVP, sovereign cloud is a reasonable first step that preserves the same data control properties."

**Objection:** "What if we want to move from on-prem to sovereign cloud later, or vice versa?"

Response: "The deployment topology is a configuration decision, not an architectural one. Your data, your Witness logs, your authority registers move with you. There is no lock-in to a particular topology."

**Objection:** "What does IDA's IT team need to look like to run this?"

Response: "For the MVP — one technically literate administrator who can manage a server or virtual machine and run scheduled exports. This is not a large team requirement. We provide documentation and onboarding support. The system is designed to run without constant attention."

---

## SEGMENT 5 — MIN 25–30: Pricing, Observer Mode, Next Steps

**TRANSITION CUE:** "Last section — I want to be direct about commercial structure and what I think makes sense as a first step."

**[Screen: slide or document — simple pricing overview]**

---

### Observer Mode as the low-risk entry

"Before I talk about the full deployment, I want to mention Observer Mode, because I think it's the right starting point for IDA.

Observer Mode is a setting where OBEXGATE runs alongside your existing data environment but does not block anything. Every request is assessed. Every gate check runs. Every Witness record is created. But the enforcement gate is off — requests pass through even if they would fail the dual-authority check.

What you get from Observer Mode is visibility. You see every data access request. You see exactly what would have been blocked, and why. You see the authority gaps — which research categories lack iwi resolutions, which patient cohorts have consent gaps. You get a full Witness log of your current governance reality.

That is genuinely valuable, independent of whether you ever turn enforcement on. It gives you an evidence base for conversations with iwi about formalising their authority register. It gives you a governance audit trail from day one. And it gives your team time to get comfortable with the system before it has enforcement consequences.

The path I'd propose is: start in Observer Mode for ninety days. Governance team gets familiar with the dashboard. We work together to build out the authority register with the participating iwi. At the ninety-day mark, you decide — with evidence — whether to turn enforcement on, and for which communities first."

---

### Commercial structure in one sentence

"The commercial structure is two contracts: one with IDA as the deploying organisation, which covers the system licence and our support obligations; one with each downstream iwi that defines their governance scope and authority within the system. The second contract is designed to be iwi-facing — straightforward language, no technical requirements. IDA can facilitate that process."

---

### Proposed next step

"Here is what I'd like to propose as the next concrete step, and I want to be specific rather than leaving this open-ended.

In the next two weeks, I'd like to get OBEXGATE running in Observer Mode against a sandboxed data set — even a synthetic one that mirrors your Āku/Ōku data structure. No real patient data, no real iwi obligations. Just enough to let your team see the gate logic, the authority register, and the Witness log operating on data that looks like yours.

That session would be two hours, probably with you and whoever on your team would be the administrator. By the end of it, you'd have a concrete sense of what the authority register needs to look like for your participating iwi, and you'd have a Witness log export in your hands.

From there, we can move to a formal proposal — or not. No obligation at that stage.

Does that feel like a useful next step from your side?"

---

### Anticipated Objections — Segment 5

**Objection:** "We need to involve the iwi before we commit to anything — can they be part of the next session?"

Response: "Absolutely — and honestly, the sandboxed session is better with iwi representation. If you have a governance contact at even one of the participating iwi who'd be willing to join, we can walk them through the authority register setup from their perspective. What governance decisions they're being asked to make, what the system does with those decisions, what their audit visibility looks like. That's a stronger foundation for the relationship than IDA deciding on their behalf."

**Objection:** "What does this cost?"

Response: "I want to be transparent that we have a tiered structure based on the number of registered authorities and the data volume under governance. For a pilot — IDA plus up to three iwi in Observer Mode — the entry point is designed to be accessible for a not-for-profit or governance body structure. I'd rather send you a one-page pricing summary after this call than quote numbers now without knowing your full context. What I can say is that Observer Mode pricing is lower than full enforcement deployment, and that the dual-contract structure means the cost is shared across IDA and participating iwi, not carried entirely by IDA."

**Objection:** "How long does a full deployment take?"

Response: "Observer Mode can be running within two to three weeks of signing — the infrastructure footprint is small, and we do the configuration work. Full enforcement deployment, including authority register build-out with participating iwi, is typically a ninety-day process. That timeline is driven by the iwi governance process, not by technical complexity. We work at the pace your communities set."

---

## POST-CALL FOLLOW-UP — SEND WITHIN 24 HOURS

1. One-page pricing summary (tiered structure, Observer Mode entry, dual-contract note)
2. Witness record export sample (from the demo — the actual file downloaded during the walkthrough)
3. Proposed dates for the sandboxed Observer Mode session
4. One-paragraph summary of what IDA controls vs. what OBEXGATE controls (reinforces Q25)
5. Open question log: Q12, Q14, Q25 — confirm these were addressed to Lisa's satisfaction; flag any that need a follow-up architecture note

---

## SPEAKER NOTES — OVERALL TONE GUIDANCE

- Never use the word "vendor" to describe OBEXGATE in this call. Use "OBEXGATE" or "the system." The relationship is a governance partnership, not a vendor-customer transaction.
- Do not lead with features. Lead with what the community is protected from.
- When Lisa uses te reo or references specific tikanga, follow her lead — do not try to use Maori framing unless she opens that door.
- If she goes quiet after a demo moment, let her think. The Witness log export moment and the blocked multi-iwi request are both likely to land with weight. Give them space.
- If she asks a question you cannot answer on the call, say so directly: "I don't want to give you an incomplete answer on that — let me come back to you in writing by [date]." Do not speculate about architecture or commercial terms you are not certain of.
- The goal of this call is not to close. The goal is for Lisa to leave trusting that OBEXGATE understands her governance model and does not require her to compromise it. The sandboxed session is the close.
