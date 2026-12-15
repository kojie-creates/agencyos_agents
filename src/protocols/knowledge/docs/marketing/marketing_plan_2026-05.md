# Marketing Plan — May 2026

**Author:** Kojie / InnerLight Agency
**Date:** 2026-05-04
**Status:** Draft
**Channel:** LinkedIn (Felix Montanez personal) + InnerLight Agency blog

---

## Overview

Six-phase marketing plan covering OBEXGATE launch and post-launch content. Each phase targets a distinct audience segment and highlights a different area of the project. Phases sequenced for narrative flow: establish the frame, then drill into differentiators.

| Phase | Angle | Target Audience | Best Day |
|---|---|---|---|
| 1 | Six Dimensions of Governance | General / executives | Launch day (May 7) |
| 2 | Consequence Ownership | CISOs, compliance officers | May 9 |
| 3 | Witness Tetrad | Architects, technical leads | May 12 |
| 4 | Shadow AI Discovery | Security engineers, cloud ops | May 14 |
| 5 | Reflect / Drift Detection | AI risk managers, ML engineers | May 16 |
| 6 | 87 Engines + Regulatory Surface | Procurement, regulated buyers | May 19 |

---

## Phase 1 — Six Dimensions of Governance

**Project area:** `knowledge/docs/obexgate/product_features.md` §1, `knowledge/wiki/raw/memory_snapshot_2026-04-20/project_six_dimensions_governance.md`

**Hook:** AI governance needs six dimensions. The market sells one or two.

**Tone:** Confident, architectural, framing

---

### LinkedIn Post

**Short variant:**

3 days. May 7. OBEXGATE ships.

AI governance today: policy documents, dashboards, guardrails at the LLM boundary.

AI governance shipped May 7: six dimensions, one runtime.

Assess — pre-execution compliance evaluation. Blocking gate, not advisory.
Enforce — runtime intervention at every action, not just I/O.
Witness — author of a claim cannot be its final verifier.
Own — every action bound to an accountable human. Structural invariant.
Explain — per-article, regulator-legible reports. Evidence, not assertions.
Sovereign — on-prem, air-gapped, sovereign cloud, federated. Your choice.

87 regulatory engines. 8 jurisdictions. One stack.

3 days.

#OBEXGATE #AIGovernance #EUAIAct #SixDimensions #InnerLightOS

**Long variant:**

3 days until AI governance has teeth.

The market sells documentation, calls it compliance. Policy catalogs, risk registers, LLM guardrails — all advisory, none in the execution path.

May 7, we ship the alternative.

OBEXGATE: six dimensions of governance, one runtime.

1. Assess — EVF pre-deployment evaluation. Every agent assessed against 10 domains before it touches production. Not a questionnaire — a blocking gate.

2. Enforce — Runtime intervention at every layer. Inference, writes, state transitions, external integrations. Tier-1 controls are never-exceptionable: 10 controls no actor can bypass at any privilege level.

3. Witness — Structural separation between author of a claim and its verifier. Hash-chain signed audit. Altering any entry breaks the chain. Verification is mathematical, not administrative.

4. Consequence Ownership — Every action record carries a non-null, resolvable accountable human. Not metadata. Not a convention. A construction-time invariant. If you can't name who answers for an action, the action does not execute. No other platform has this.

5. Explain — PRISM reports: per-article, regulator-legible, accessible (PDF/UA). Not "EU AI Act compliant" — "Article 9: enforced at gate admission. Article 13: enforced at report generation."

6. Sovereign — On-prem, air-gapped, sovereign cloud, or federated. Your infrastructure, your keys, your data.

87 engines live at launch across 8 regions. 36 EU, 24 US, 9 Brazil, 6 UK, 12 across AU/NZ/SG/CA.

May 7. OBEXGATE goes live.

#OBEXGATE #AIGovernance #EUAIAct #SixDimensions #RuntimeEnforcement

---

### In-Depth Article

**Title:** Six Dimensions of AI Governance — Why Documentation Is Not Enough

**Format:** LinkedIn Article / Medium / InnerLight Agency blog

**Word count target:** 1500-2000 words

**Structure:**

1. **The problem with current AI governance** — Market sells three things: policy frameworks, guardrails, dashboards. None enforce at runtime. None bind actions to humans. None structurally separate verification from execution. Credo AI's own admission: "governance outside the stack doesn't hold under pressure."

2. **The six dimensions defined** — Walk through each dimension with a concrete example of what it catches that single-dimension approaches miss:
   - Assess: EVF 10-domain pre-deployment evaluation. Catches: unclassified risk domains.
   - Enforce: Runtime gates at inference, write, state transition, external call. Catches: agent writing to a restricted database despite having a "safe" prompt.
   - Witness: Hash-chain signed audit, separate daemon process. Catches: post-hoc log tampering.
   - Own: Consequence owner as construction invariant. Catches: no human answers when something goes wrong.
   - Explain: Per-article PRISM reports with code anchors. Catches: compliance theatre — claims without evidence.
   - Sovereign: Deployment topology under operator control. Catches: jurisdictional data exposure.

3. **Why six and not one or two** — An action lifecycle traces through all six: assess before execution, enforce during, witness after, own always, explain on demand, sovereign everywhere. A system that covers one or two dimensions has blind spots that regulators will find.

4. **The competitive gap** — Map competitors to dimensions: Lakera (Enforce partial — I/O only), Credo (Explain partial — policy docs), Holistic (Assess partial — questionnaires). None cover all six. Table format.

5. **What this means for buyers** — Three evaluation criteria:
   - Does your vendor enforce at runtime, or document policy?
   - Can they prove which controls ran on a specific inference?
   - Who is accountable when an agent acts outside policy?

6. **Open source SDK + deployment flexibility** — Python and JavaScript SDKs free. On-prem through federated. No lock-in at the integration layer.

**CTA:** Link to OBEXGATE landing page. Invite discussion.

---

### Image Prompt

Hexagonal arrangement of six monolithic stone pillars around a central glowing cube labeled "AI Action." Each pillar has a distinct material and accent color — obsidian (Assess), forged steel (Enforce), crystal (Witness), bronze (Own), amber (Explain), granite (Sovereign). Each pillar inscribed with its one-line function. Dark background, volumetric lighting from the central cube. Architectural, monumental style. No text other than the six dimension names. Cinematic atmosphere reminiscent of a constitutional hall.

---

## Phase 2 — Consequence Ownership

**Project area:** `runtime/compliance/invariant/`, `knowledge/wiki/canonical/wq-uni-176_sitg_triplet.md`, `knowledge/docs/obexgate/product_features.md` §2

**Hook:** Every AI action needs a named human. Metadata is not accountability.

**Tone:** Provocative, direct, differentiation-focused

---

### LinkedIn Post

**Short variant:**

"Who answers when the AI acts outside policy?"

Every vendor dodges this question.

"The model." No, models don't own consequences.
"The deployer." Too vague to enforce.
"Our dashboard shows metrics." That's not an answer.

OBEXGATE makes it structurally impossible to dodge.

Every action record carries three fields at construction time: consequence_owner, accountable_role, ownership_basis. All non-null. All resolvable to a human. If you can't name who answers, the action does not execute.

Tier-1 control. Never-exceptionable. 10 controls total — no actor bypasses them at any privilege level.

Metadata is not accountability. Consequence ownership is the difference between a dashboard and a governance floor.

May 7. OBEXGATE ships.

#ConsequenceOwnership #AIGovernance #Accountability #OBEXGATE #EUAIAct

**Long variant:**

The question no AI governance vendor answers:

Who is accountable when an AI agent acts outside policy?

Watch what happens when you ask:

"The model" — models are not legal persons. They cannot own consequences.

"The deployer" — which human? At what level? With what authority?

"Audit logs show who ran it" — showing who ran it is not naming who answers for it.

These aren't answers. They're the absence of a mechanism.

OBEXGATE closes this structurally, not procedurally.

Every ControlViolationRecord carries three mandatory fields at construction:

- consequence_owner — the named role that must act (remediate, contain, disclose, roll back)
- accountable_role — resolvable to a specific human
- ownership_basis — why this human is accountable

If any field is null, empty, or unresolvable, the record does not construct. The action does not execute. This is enforced at the schema level, not by convention.

This is a Tier-1 never-exceptionable control. Ten controls total. No actor — operator, admin, root — can bypass them.

Why this matters:

The Credo AI admission: "governance that sits outside the stack doesn't hold under pressure."

They're right. But the problem isn't just location — it's architecture. A dashboard that logs what happened is observability. A system that structurally binds every action to an accountable human before execution is governance.

| Layer | What it provides |
|---|---|
| Documentation vendors | Policy frameworks, risk registers |
| Security vendors | Prompt filtering, injection detection |
| Monitoring vendors | Dashboards, drift metrics |
| OBEXGATE | Consequence ownership as construction-time invariant |

The EU AI Act requires deployer accountability (Articles 16-17). UK SMCR requires named senior manager responsibility. These regulations don't ask for metadata. They ask for a resolvable human who answers.

May 7. OBEXGATE ships the mechanism the market has been avoiding.

#ConsequenceOwnership #AIGovernance #Accountability #OBEXGATE #EUAIAct #RuntimeEnforcement

---

### In-Depth Article

**Title:** Consequence Ownership — The AI Governance Invariant No One Ships

**Format:** LinkedIn Article / Medium / InnerLight Agency blog

**Word count target:** 1800-2500 words

**Structure:**

1. **The accountability question** — Open any AI governance vendor's website. Search for "who is accountable." The answer is never there. Explain why this question is the hardest one in AI governance — it requires structural enforcement, not policy language.

2. **What consequence ownership is and isn't** — Contrast with: audit logs (retrospective, not preventive), model cards (descriptive, not binding), RACI charts (convention, not invariant). Consequence ownership is a construction-time constraint: an action without a resolvable owner cannot execute.

3. **Technical architecture** — Walk through the SITG triplet (Subject-Instrument-Target):
   - Subject = consequence_owner: named accountable party
   - Instrument = control_instrument: what detected the violation
   - Target = violation_surface: what was affected
   - All three enforced at schema level in `ControlViolationRecord`
   - T1 never-exceptionable: no bypass mechanism exists in code

4. **Why competitors don't do this** — Consequence ownership is hard because it requires:
   - Runtime presence (you can't bind what you can't see)
   - Organizational context (owner must resolve to a real human)
   - Structural discipline (invariant, not convention)
   - Vendors selling dashboards avoid this because their architecture can't support it

5. **Regulatory alignment** — EU AI Act Art 16-17 (deployer obligations), UK SMCR (senior manager regime), Colorado AI Act. Consequence ownership maps to regulatory requirements that existing tools meet with policy language, not mechanism.

6. **Implementation example** — Walk through a violation scenario: agent attempts write to restricted database. ControlViolationRecord constructs with consequence_owner. Action blocked. Witness event emitted. Owner notified. Remediation path triggered.

7. **Call to action** — If you're evaluating AI governance platforms, ask: "Can you show me the schema that binds an action to a human before execution?" If they can't, you're buying documentation.

---

### Image Prompt

A single massive bronze door in a dark stone hallway. Three vertical slots on the door, each with a glowing inscription: "CONSEQUENCE OWNER," "ACCOUNTABLE ROLE," "OWNERSHIP BASIS." All three slots show green lit status. The door is slightly ajar with warm light pouring through the crack. Perspective looking down the hallway toward the door. Minimal, architectural, allegorical. No text other than the three field names. Atmosphere: secure, deterministic, consequential.

---

## Phase 3 — Witness Tetrad + Tamper-Evident Audit

**Project area:** `runtime/witness/`, `knowledge/wiki/witness.md`, `knowledge/docs/obexgate/product_features.md` §3

**Hook:** Author of a claim cannot be its final verifier. This rule is in code, not in a policy document.

**Tone:** Technical, architectural, principle-driven

---

### LinkedIn Post

**Short variant:**

Most AI audit trails have a single point of failure: trust.

"Immutable" logs are a database permission. Change the permissions, change the log.

OBEXGATE's Witness tetrad closes this structurally.

Deed — the action being attempted. Cannot be reclassified after the fact.
Witness — records the deed to an immutable event log. Every attempt recorded, including refused actions.
Testimony — produces interpretable artifacts. Cannot be the same actor as the Deed.
Arbiter — validates Testimony against policy. Cannot be the same actor as Deed or Witness.

Rule W1: Author of a claim cannot be its final verifier.
Rule W2: Every attestation must reflect the current commit SHA.

Both codified. Both enforced.

Hash-chain signed entries. Altering any entry breaks the chain. Verification is mathematical, not administrative.

Witness ships as a separate daemon process with its own IPC socket. Not a feature — an architectural primitive.

#WitnessTetrad #AIGovernance #AuditTrail #OBEXGATE #CryptographicProof

**Long variant:**

The weakest link in every AI audit system is the same one:

Trust in the auditor.

Most "immutable" audit logs are immutable until someone with database permissions says they aren't. Conventional logs are administrative structures — change the permissions, change the record.

OBEXGATE's Witness tetrad replaces trust with mathematics.

The tetrad has four primitives:

Deed — the action being attempted. Once classified, it cannot be reclassified after the fact. A write is a write. A state transition is a state transition. No retroactive relabeling.

Witness — records the deed to a hash-chain signed event log. Every attempt is recorded — including actions that were refused. Silence is not an option. Each entry carries the hash of the previous entry. Altering any entry breaks the chain.

Testimony — produces interpretable artifacts from the record (PRISM reports, audit extracts). Cannot be the same actor as the Deed. The entity that performed the action cannot be the entity that explains it.

Arbiter — validates Testimony against policy. Cannot be the same actor as Deed or Witness. Planned shipping primitive.

Two rules codified at the architecture level:

Rule W1: Author of a claim cannot be its final verifier.
Rule W2: Every attestation must reflect the current commit SHA.

These are not conventions. They are enforced in code. Witness runs as a separate daemon process with its own IPC socket. It does not share memory, threads, or authority with the main runtime.

Why this matters for regulators:

A regulator reviewing an OBEXGATE audit trail does not need to trust OBEXGATE's word. They need to verify the hash chain. That verification is mathematical — it works the same way regardless of who runs it.

Under the EU AI Act, Article 16(c) requires record-keeping. Article 19 requires logging. Most vendors meet this with database tables. OBEXGATE meets it with a cryptographic chain where the author of each record is structurally separated from its verifier.

If you're evaluating AI governance, ask: "Can the entity that performed an action also verify that it happened?" If the answer is yes, you don't have an audit trail. You have a database.

#WitnessTetrad #AIGovernance #AuditTrail #OBEXGATE #CryptographicProof #EUAIAct

---

### In-Depth Article

**Title:** The Witness Tetrad — Structural Audit for AI Governance

**Format:** LinkedIn Article / Medium / InnerLight Agency blog / Architecture doc

**Word count target:** 2000-3000 words

**Structure:**

1. **The trust problem in AI audit** — Every audit system has an implicit trust boundary: the auditor. If the auditor can alter records or collude with the actor, the audit is compromised. This is not a theoretical risk — it is the standard architecture of database-backed logs.

2. **The tetrad as an architectural solution** — Deed, Witness, Testimony, Arbiter. Each primitive is a separate concern. Each has a strict boundary. The tetrad ensures that no single entity controls both the execution and verification of an action.

3. **Hash-chain mechanics** — How entries are linked. What happens when an entry is altered. Why mathematical verification is stronger than administrative access control.

4. **W1 and W2 codified** — Show the actual rules. Explain why they are enforced at the process level (separate daemon, IPC socket) and not as a convention.

5. **Comparison with existing approaches** — Database audit logs, SIEM systems, blockchain-based audit (and why blockchain is overengineered for this). Witness achieves tamper evidence without a consensus mechanism.

6. **Regulatory significance** — EU AI Act Art 16(c) record-keeping, Art 19 logging, GDPR Art 5(2) accountability. Witness maps to regulatory requirements for evidentiary quality.

7. **What this means for buyers** — The evaluation question is not "do you have audit logs?" It is "can the actor who performed an action also attest to its correctness?"

---

### Image Prompt

Four monolithic stone tablets arranged in a semicircle, viewed from slightly above. Each tablet carved with a single word: DEED, WITNESS, TESTIMONY, ARBITER. A glowing chain links them in sequence. The WITNESS tablet is slightly larger and emits a cool blue light. Background is dark with subtle grid lines suggesting a law chamber or constitutional court. Ethereal, principled, timeless. No text beyond the four primitive names.

---

## Phase 4 — Shadow AI Discovery

**Project area:** `runtime/discovery/`, `knowledge/docs/obexgate/product_features.md` §10c

**Hook:** You can't govern what you can't see. Most enterprises can't answer how many AI agents are running in their environment.

**Tone:** Practical, urgent, solution-oriented

---

### LinkedIn Post

**Short variant:**

Most enterprises can't answer the simplest AI governance question:

How many AI agents are running in your environment right now?

OBEXGATE Discovery answers it. Read-only sweep across AWS, Azure, GCP plus Terraform, Helm, Ansible inventory — every agent, every model endpoint, every shadow Lambda calling an LLM API.

Each finding emits a shadow_agent.discovered Witness event. That's not a report. That's EU AI Act Article 16(c) record-keeping — the immutable inventory log regulators ask for.

Witness pairs with Discovery: find the shadow agents, then bring them under the Enforce floor.

#ShadowAI #AIGovernance #AIInventory #OBEXGATE #EUAIAct

**Long variant:**

The AI inventory question that should be embarrassing.

Boards are waking up to AI risk. Procurement is filtering for governance. Auditors are asking about agent inventory under the EU AI Act.

And the answer most enterprises have is: we'll get back to you on that.

The reason isn't carelessness. It's structural. AI agents now spawn in every layer of a modern stack — a Bedrock call buried inside a Lambda, an Azure OpenAI deployment behind a function app, a Helm chart with an LLM sidecar, a Terraform module nobody owns anymore. There's no equivalent of a CMDB for them.

OBEXGATE's Discovery layer is the read-only inventory primitive.

Discovery runs four scanner kinds against a customer environment:

- Cloud-API scanners — AWS (Bedrock, Lambda, SageMaker), Azure (OpenAI, Functions), GCP (Vertex, Cloud Run)
- Config-audit scanners — Terraform, Helm, Ansible inventory parsing
- Network-discovery scanners — endpoint fingerprinting against a curated catalogue of LLM SDK markers
- Log-audit scanners — egress evidence of LLM/agent-framework traffic

Every finding gets risk-classified (Critical, High, Medium, Low based on reversibility and blast radius), gets a Witness registration recommendation, and emits a shadow_agent.discovered event to the immutable Witness log.

That last part is the load-bearing one.

Under the EU AI Act, Article 16(b) requires deployer technical documentation that covers system inventory (Annex IV section 1(b)). Article 16(c) requires record-keeping. Article 26(5) puts a monitoring obligation on deployers specifically.

Most "AI inventory" tools produce a report. A report is not a record-keeping system. A regulator asking for your Article 16(c) log doesn't want a screenshot — they want the immutable, append-only, hash-chained event sequence that proves what was inventoried, when, by whom, with what classification.

If you're scoping AI governance under the EU AI Act, UK SMCR, or NIST AI RMF — the inventory question is the first one regulators ask and the last one most stacks can answer.

#ShadowAI #AIGovernance #AIInventory #OBEXGATE #EUAIAct #CloudSecurity

---

### In-Depth Article

**Title:** Shadow AI — Why You Can't Govern What You Can't See

**Format:** LinkedIn Article / Medium / InnerLight Agency blog

**Word count target:** 1500-2000 words

**Structure:**

1. **The shadow AI problem** — AI agents are being deployed outside procurement, outside security review, outside any governance process. A Lambda function calls Bedrock. A data scientist deploys a model endpoint. A Terraform module includes an LLM sidecar. No central inventory exists.

2. **Why traditional asset management doesn't work** — CMDBs and cloud asset inventories don't cover AI-specific resources. Network scanners don't detect LLM API calls. Configuration management databases don't track model endpoints.

3. **Discovery architecture** — Four scanner kinds:
   - Cloud API: enumerates AI/ML service surfaces (Bedrock, SageMaker, Azure OpenAI, Vertex, Cloud Run, Lambda, Functions)
   - Config audit: parses infrastructure-as-code for AI resource declarations (Terraform, Helm, Ansible)
   - Network: fingerprints against LLM SDK marker catalogue
   - Log audit: detects LLM/agent framework traffic in egress logs

4. **Risk classification** — Per-finding Critical/High/Medium/Low based on reversibility and blast radius. Shadow agent discovered running unrestricted = Critical. Shadow agent discovered in dev environment with no data access = Medium.

5. **Witness registration** — Each finding bridges into the Witness system. The discovery event is itself a Witness event. Shadow agents get a registration recommendation that brings them under the Enforce floor.

6. **Regulatory context** — EU AI Act Art 16(b-c), Art 26(5). NIST AI RMF Govern 1.1. UK SMCR. The inventory requirement is not optional.

7. **Practical starting point** — Discovery runs read-only. No agent modification, no network changes, no production risk. Run it against one environment and see what surfaces.

---

### Image Prompt

A dark server room rendered as a top-down schematic map. Multiple glowing red dots scattered across the floor plan — unmarked, ungoverned AI agent endpoints. A blue scanning wave sweeping from left to right, illuminating each red dot and turning it green as it passes. Holographic grid overlay. Clean, technical, diagnostic aesthetic. No text. Atmosphere: discovery, illumination, hidden surfaces revealed.

---

## Phase 5 — Reflect / Drift Detection

**Project area:** `runtime/reflect/`, `runtime/witness/jester.py`, `knowledge/docs/obexgate/product_features.md` §10b

**Hook:** Pre-deployment assessment answers "is it safe to ship?" It doesn't answer "is it still safe a week later?"

**Tone:** Architectural, forward-looking, governance-complete

---

### LinkedIn Post

**Short variant:**

Pre-deployment AI assessments answer: is this system safe to ship?

They don't answer: is it still safe a week later?

OBEXGATE's Reflect layer runs continuously — observing every agent action and surfacing five kinds of drift (action, target, temporal, outcome, semantic) the moment a cohort crosses its baseline.

Under the EU AI Act, drift past your training envelope is substantial modification (Article 25). Reflect doesn't just detect it. It re-triggers conformity assessment automatically.

Verification at admission. Witness after.

#AIGovernance #EUAIAct #DriftDetection #OBEXGATE #AgenticAI

**Long variant:**

The half of AI governance nobody ships.

Most AI assurance products stop at the pre-deployment line. Risk assessment, model card, conformity assessment — then the system goes live and the governance layer goes quiet.

That's the half nobody sells: what happens after the model is live and the agent starts behaving differently from how it was certified?

OBEXGATE's Reflect layer is a continuous observation daemon — a second thread alongside the main verification runtime. It registers every agent at boot, partitions them by velocity cohort, and computes drift along five axes:

- Action drift — which actions does this agent take?
- Target drift — against which resources?
- Temporal drift — how often, with what cadence?
- Outcome drift — what verdicts result?
- Semantic drift — does the meaning of the work shift?

When a cohort crosses its threshold, Reflect emits a witness_drift.v1 event. The event surfaces in the dashboard, feeds the policy authoring loop, recalibrates that agent's trust posture, and — if the agent is in EU AI Act scope — bridges into Article 25 substantial-modification handling.

This matters because pre-commit verification, by construction, cannot detect that a stream of individually valid actions has drifted distributionally. That's the canonical signature of a model that has shifted out of the envelope it was certified in. Without a continuous Witness layer, verification-only runtimes accumulate undetected drift and look safe right up until they aren't.

OBEXGATE ships both halves. Verification at admission. Witness after.

If you're scoping agentic AI under the EU AI Act, UK SMCR, or FDA SaMD guidance — the post-deployment half is the half regulators are sharpest on.

#AIGovernance #EUAIAct #DriftDetection #OBEXGATE #AgenticAI #Reflect

---

### In-Depth Article

**Title:** The Post-Deployment Half of AI Governance — Why Drift Detection Is Not Optional

**Format:** LinkedIn Article / Medium / InnerLight Agency blog

**Word count target:** 2000-2500 words

**Structure:**

1. **The pre-deployment fallacy** — Most AI governance is a gate at admission. Once the system passes, the governance layer goes quiet. This assumes the system's behavior is static. It isn't. Models drift. Agent behavior shifts. The environment changes.

2. **What drift looks like in practice** — An agent certified for read-only access gradually starts making write attempts. A model trained for technical queries starts receiving executive summary requests. Each individual action is valid. The aggregate distribution has shifted. Pre-commit gates don't catch this.

3. **Five drift axes** — Action, target, temporal, outcome, semantic. Each captures a different failure mode. Only one needs to trigger for the system to be outside its certified envelope.

4. **Article 25 substantial modification** — EU AI Act Article 25: if a system undergoes substantial modification, it must be re-assessed. Drift past threshold = substantial modification. Reflect bridges into the re-assessment workflow automatically.

5. **Architecture** — Jester daemon thread, AgentRegistry at boot, velocity cohort partitioning, threshold computation, witness_drift.v1 event emission. How it maps to the broader OBEXGATE stack.

6. **Comparison with monitoring tools** — Why observability dashboards are necessary but not sufficient. Detection without enforcement is a rearview mirror.

7. **Regulatory trajectory** — EU AI Act post-market monitoring (Article 72 expectations). FDA SaMD total product lifecycle. UK SMCR conduct rules for ongoing oversight.

---

### Image Prompt

Split-screen visualization. Left side: a calm, ordered dashboard showing green checkmarks — "admission verification passed." Right side: an identical-looking dashboard, same green checkmarks, but a faint translucent overlay shows activity streams diverging in color and direction — drift invisible to pre-commit checks. A subtle red glow at the edges of the right panel. Minimal, diagnostic, before-and-after aesthetic. No text. Atmosphere: what looks safe isn't.

---

## Phase 6 — 87 Engines / Regulatory Surface

**Project area:** `runtime/compliance/`, `knowledge/docs/obexgate/product_features.md` §7

**Hook:** 87 regulatory engines. 8 jurisdictions. One platform.

**Tone:** Scale proof-point, credible, procurement-friendly

---

### LinkedIn Post

**Short variant:**

Not "EU AI Act compliant" — "Article 9 enforced at gate admission. Article 13 enforced at PRISM report generation. Article 16 enforced at deployer record-keeping."

Per-article coverage maps with code anchors. Evidence, not assertions.

87 regulatory engines across 8 jurisdictions. Shipping May 7.

#AIGovernance #EUAIAct #Compliance #OBEXGATE #RegulatoryTech

**Long variant:**

"One platform for all AI compliance" — every vendor says this.

Here's what we actually ship in 3 days.

87 regulatory engines. 8 jurisdictions. Per-article coverage maps with code-level anchors.

Not "EU AI Act compliant" — we publish which articles are enforced, where, and at what gate.

Not "we cover global regulations" — here is the breakdown:

Europe: EU AI Act (per-article), eIDAS, DORA, NIS2, GDPR, 36 engines total.

United States: FTC, FDA, CCPA, Colorado AI Act, HIPAA, NIST AI RMF, 24 engines total.

Brazil: LGPD, 9 engines total.

United Kingdom: SMCR, DUAA Section 80 (ADM), UK GDPR, 6 engines total.

Australia, New Zealand, Singapore, Canada: 12 engines total.

Each engine maps to specific articles and obligations with code-level anchors. The coverage map is published — article by article, control by control.

Each engine produces compliance results through the same runtime path: Assess (EVF) → Enforce (InnerLight) → Explain (PRISM).

Each engine feeds the same Witness audit trail.

Most compliance vendors map frameworks at the policy level. OBEXGATE maps them at the enforcement level. That difference — enforcement depth — is what makes 87 engines a meaningful number rather than a marketing number.

Coverage maps are public. Per-article, per-regulation. No black boxes.

#AIGovernance #EUAIAct #Compliance #OBEXGATE #RegulatoryTech #GlobalCompliance

---

### In-Depth Article

**Title:** 87 Engines, 8 Jurisdictions — What Global AI Governance Actually Requires

**Format:** LinkedIn Article / Medium / InnerLight Agency blog / Landing page content

**Word count target:** 1500-2000 words

**Structure:**

1. **The compliance surface** — AI regulation is not one law. It is 87 obligations across 8 jurisdictions that interact, conflict, and compound. Enterprises operating in even 2-3 jurisdictions face a mapping problem that policy catalogs can't solve.

2. **Engine architecture** — Each regulatory engine is a module at runtime/compliance/<jurisdiction>/<act>/. Each implements ComplianceResult plus optional ControlViolationWriter. Standard shapes but jurisdiction-specific logic.

3. **Per-article coverage — what it means** — Example: EU AI Act Article 9 (Risk Management) → enforced at gate admission. Article 13 (Transparency) → enforced at PRISM report generation. Article 16 (Deployer Obligations) → enforced at deployer record-keeping. Each mapping has a code anchor — a file, line, or control that demonstrates coverage.

4. **Jurisdiction interaction** — Why 87 is not just additive. GDPR Art 17 (right to erasure) interacts with EU AI Act Art 12 (record-keeping). eIDAS interacts with EU AI Act Art 43 (conformity assessment). Multi-jurisdiction coverage requires cross-framework awareness.

5. **What this means for procurement** — Three questions:
   - Which frameworks are mapped at policy level vs. enforcement level?
   - Can I see the per-article coverage map?
   - What happens when two regulations conflict?

6. **Framework Library as wedge** — Sellable standalone as a GRC tool before OBEXGATE-the-platform. Cross-maps regulatory frameworks to internal control vocabulary.

---

### Image Prompt

A world map rendered in dark blue with glowing connection lines radiating from three hubs: Europe, North America, and Asia-Pacific. Small labeled nodes over each region: EU, UK, US, BR, AU, SG, CA, NZ. Light pulses flowing along the connection lines suggesting active regulatory enforcement. Minimal, data-visualization aesthetic. Dark background with subtle grid. No text other than region labels. Atmosphere: global, connected, operational.

---

## Appendix — Content Repurposing

Each in-depth article can be repurposed as:

| Format | Use case |
|---|---|
| Blog post | InnerLight Agency blog |
| LinkedIn Article | Native LinkedIn long-form |
| Medium | Cross-post to Medium publication |
| Landing page section | OBEXGATE product pages |
| Slide deck | Sales presentations (one slide per dimension) |
| One-pager | PDF download from landing page |
| Newsletter issue | Email to subscriber list |

## Appendix — Hashtag Bank

Pick 3-5 per post:

#OBEXGATE #AIGovernance #EUAIAct #Compliance #RuntimeEnforcement
#InnerLight #AIEngineering #EnterpriseAI #RiskManagement #Accountability
#ConsequenceOwnership #WitnessTetrad #ShadowAI #AIInventory #DriftDetection
#CryptographicProof #AuditTrail #RegulatoryTech #GlobalCompliance #AgenticAI
#SixDimensions #ResponsibleAI #AIRegulation #AIRisk #AIRegulation

## Appendix — Posting Cadence

| Day | Phase | Format |
|---|---|---|
| May 7 (launch) | 1 — Six Dimensions | Short LinkedIn + article |
| May 8 | 1 — Six Dimensions | Long LinkedIn variant |
| May 9 | 2 — Consequence Ownership | Short LinkedIn |
| May 12 | 2 — Consequence Ownership | In-depth article |
| May 13 | 3 — Witness Tetrad | Long LinkedIn |
| May 14 | 3 — Witness Tetrad | In-depth article |
| May 15 | 4 — Shadow AI | Short + long LinkedIn |
| May 16 | 4 — Shadow AI | In-depth article |
| May 19 | 5 — Drift Detection | Short LinkedIn |
| May 20 | 5 — Drift Detection | In-depth article |
| May 21 | 6 — 87 Engines | Short + long LinkedIn |
| May 22 | 6 — 87 Engines | In-depth article |

Alternate short LinkedIn posts (2-3 days between) with in-depth articles on opposite days. Avoid saturating feed.
