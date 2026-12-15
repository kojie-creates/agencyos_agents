# OBEXGATE Launch — LinkedIn Post Variants

**Date:** 2026-04-30
**Launch:** May 7, 2026
**Author:** Kojie / InnerLight Agency

---

## VARIANT A: Launch Announcement

**Angle:** "We built it. It ships May 7."
**Tone:** Confident, direct, milestone-oriented
**Target audience:** General AI governance buyers, enterprise decision-makers

---

The AI governance market has a problem.

87 regulatory frameworks exist across 8 jurisdictions. The EU AI Act takes effect in 94 days. 73% of enterprises still lack formal AI governance.

And every vendor selling "compliance" is selling documentation — not enforcement.

**We built the thing that enforces.**

May 7, 2026: OBEXGATE launches.

**What it is:**
A runtime AI governance platform that enforces compliance at every action across the full execution stack. Not just the LLM input/output boundary — every write, every state transition, every external integration.

**What's shipping on day one:**

- **87 regulatory engines live** — EU AI Act (per-article), GDPR, HIPAA, NIST AI RMF, SOC 2/3, DORA, NIS2, eIDAS, LGPD, CCPA, ISO 27001, PCI DSS v4.0, UK SMCR, and 75 more across 8 regions
- **Runtime enforcement gates** — T1 never-exceptionable controls, shadow mode with graduated enforcement, bandwidth-based admission
- **Witness tetrad** — DEED → WITNESS → TESTIMONY → ARBITER. Author of a claim cannot be its final verifier. Hash-chain signed audit with cryptographic proof.
- **Consequence ownership** — Every action bound to an accountable owner. Structural invariant, not metadata.
- **Deploy anywhere** — On-prem, air-gapped, sovereign cloud, federated. Your infrastructure, your control.
- **PRISM reports** — Per-article, regulator-legible, accessible (PDF/UA). Evidence, not assertions.

**The gap we're closing:**
Credo AI's own public admission: "governance that sits outside the AI stack does not hold under pressure."
They're right. OBEXGATE runs inside the stack.

**Pricing:** Tiered from free (Governance Monitor) through enterprise ($50K-$750K+). SDKs free and open.

May 7. OBEXGATE goes live.

[Link to landing page / waitlist]

#OBEXGATE #AIGovernance #EUAIAct #Compliance #RuntimeEnforcement #InnerLight

---

## VARIANT B: Thought Leadership — Market Gap Analysis

**Angle:** "The AI governance market is lying to you"
**Tone:** Provocative, analytical, educator
**Target audience:** CISOs, compliance officers, AI risk managers

---

Every AI governance vendor is selling you a comfortable lie.

They'll tell you their dashboard means you're compliant. Their policy templates mean you're covered. Their LLM guardrail means you're safe.

You're not.

**Here's what the market actually looks like:**

**Layer 1 — Documentation vendors (Credo AI, Holistic AI, Monitaur)**
Beautiful policy catalogs. Framework mappings. Risk registers. All advisory. None of it runs at runtime. When an agent takes an action that violates policy, their system doesn't know because their system isn't in the path.

Credo AI admitted it themselves: "governance outside the stack doesn't hold under pressure."

**Layer 2 — Security vendors (Lakera, CalypsoAI)**
LLM input/output filtering. Prompt injection detection. Data leakage prevention. Useful — but they only see the API call. They don't see what the agent does after the response comes back. The write to the database. The API call to the CRM. The state transition.

That's where the real risk lives.

**Layer 3 — Monitoring vendors (WhyLabs, Arthur, Arize)**
Observability dashboards. Drift detection. Performance metrics. None of it blocks anything. None of it enforces policy. Observability without enforcement is a rearview mirror.

**The missing layer — Runtime enforcement with structural evidence.**

This is what we built.

OBEXGATE sits inside the execution stack — not beside it, not in front of it. It evaluates every action before it executes. It enforces across all layers: inference, writes, state transitions, external integrations. It produces tamper-evident, hash-chain-signed audit records with cryptographic proof.

And it carries something no other platform has: **consequence ownership** as a structural invariant. Every action record carries a non-null, resolvable accountable owner. Not metadata. Invariant.

**Why this matters now:**
EU AI Act high-risk obligations: August 2, 2026.
Colorado AI Act: June 30, 2026.
93 days from today.

The enterprises that survive regulatory scrutiny won't be the ones with the best policy documents. They'll be the ones that can prove — with cryptographic evidence — which controls executed on every single inference.

OBEXGATE ships May 7.

[Link]

#AIGovernance #RiskManagement #EUAIAct #Compliance #RuntimeSecurity

---

## VARIANT C: Competitive Positioning

**Angle:** "Why OBEXGATE, not Credo/Holistic/GLACIS"
**Tone:** Direct, comparison-driven, confident
**Target audience:** Buyers evaluating vendors, procurement, technical evaluators

---

Evaluating AI governance platforms? Here's the comparison table you won't find on vendor websites.

| Capability | OBEXGATE | Credo AI | Holistic AI | GLACIS |
|---|---|---|---|---|
| Runtime enforcement | Full-stack | None | None | Request-layer |
| Regulatory engines | 87 (8 regions) | Policy docs | Lifecycle docs | NIST/EU/HIPAA |
| Per-article coverage maps | Yes + code anchors | Vague claims | Vague claims | No |
| Consequence ownership | Structural invariant | No | No | No |
| Tamper-evident audit | Hash-chain proof | No | No | Crypto receipts |
| Witness tetrad (author≠verifier) | Rule W1, W2 codified | No | No | No |
| Deployment flexibility | On-prem/air-gap/sovereign/fed | SaaS only | SaaS only | Sidecar |
| Per-action enforcement | Yes (writes, API, state) | No | No | Request layer |
| Human escalation contracts | Yes | No | No | No |
| Open source SDK | Yes (Python + JS) | No | No | No |

**The three questions every buyer should ask:**

1. **"Does your platform enforce at runtime, or does it document policy?"**
If the answer is "we provide compliance dashboards," you're buying documentation, not governance.

2. **"Can you prove which controls ran on a specific inference?"**
If the answer is "we have audit logs," ask for the cryptographic chain of custody. Hash-chain signed entries are structural. Database logs are conventional.

3. **"Who is accountable when an AI agent acts outside policy?"**
If the answer is "the model," they don't have consequence ownership. Every action needs an accountable human. Not optional.

**Why GLACIS isn't the answer:**
GLACIS is the closest competitor architecturally — runtime enforcement with cryptographic receipts. But:
- No consequence ownership
- No multi-framework regulatory surface (3 frameworks vs 87)
- No Witness tetrad (author != verifier is not enforced)
- No sovereignty deployment
- OVERT is open standard — any vendor can adopt it, no moat

**Why OBEXGATE:**
Five differentiators no single competitor combines. 87 engines live at launch. Consequence ownership unique in market. Tamper-evident audit structural, not conventional.

May 7. Launch.

[Link]

#OBEXGATE #AIGovernance #VendorComparison #EUAIAct #EnterpriseAI

---

## VARIANT D: Technical Deep-Dive

**Angle:** "How we built runtime AI governance that actually enforces"
**Tone:** Technical, substantive, architect-level
**Target audience:** AI engineers, architects, technical leads

---

The standard architecture for "AI governance" is a dashboard that watches logs.

That's not governance. That's observability.

**Real AI governance requires four things no vendor combines:**

**1. Enforcement at every execution layer, not just the I/O boundary**
Lakera and CalypsoAI inspect prompts and responses. But most AI risk isn't in the prompt — it's in what the agent does next: the database write, the API call, the state transition, the external integration.

OBEXGATE runs enforcement gates at every action in the execution stack. Not just inference. Writes. State changes. External service calls. All of it.

Tier-1 controls are never-exceptionable. 10 controls that cannot be bypassed by any actor, at any privilege level, under any condition.

**2. Consequence ownership as a structural invariant**
Every ControlViolationRecord carries three mandatory fields at construction time:
- `consequence_owner` (non-null)
- `accountable_role` (resolvable to a human)
- `ownership_basis` (why this human is accountable)

This is enforced at the schema level. If you can't resolve the accountable human, the action does not execute. No other platform does this.

**3. Tamper-evident audit with cryptographic proof**
"Immutable" logs are a convention in most systems. Change the database permissions, change the log.

OBEXGATE uses hash-chain signed entries. Each record carries the hash of the previous record. Altering any entry breaks the chain. Verification is mathematical, not administrative.

Paired with the Witness tetrad: DEED → WITNESS → TESTIMONY → ARBITER. The entity that performs an action cannot be the entity that verifies it. Witness runs as a separate daemon process with its own IPC socket.

Rule W1: Author of a claim cannot be its final verifier.
Rule W2: Every attestation must reflect the current commit SHA.

Both codified. Both enforced.

**4. 87 regulatory engines, one platform**
Each engine maps to specific articles/obligations with code-level anchors. Coverage maps are published per-regulation, per-article. Not "EU AI Act compliant" — "Article 9 (Risk Management): enforced at gate admission. Article 13 (Transparency): enforced at PRISM report generation."

EU: 36 engines. US: 24. Brazil: 9. UK: 6. AU/NZ/SG/CA: 12.

**Architecture summary:**

```
EVF (Assess) → InnerLight (Enforce) → PRISM (Explain)
                    ↕
            Witness (Verify)
                    ↕
         Hash-chain Audit (Prove)
```

- Assess: Pre-execution compliance evaluation (EVF blocking gate)
- Enforce: Runtime intervention at every action
- Verify: Structurally separate witness daemon
- Explain: Regulator-legible, per-article reports
- Prove: Cryptographic audit chain

**Deployment:**
On-prem, air-gapped, sovereign cloud, or federated. Your infra, your keys, your data.

**Open source SDK:**
Python and JavaScript SDKs. Free. No vendor lock at the integration layer.

May 7. OBEXGATE ships.

Technical docs / architecture guide: [link]

#AIEngineering #AIGovernance #RuntimeEnforcement #Infrastructure #SecurityArchitecture

---

## Recommendations

| If your audience is... | Use variant |
|---|---|
| General / executives | A (Launch) |
| CISOs / compliance buyers | B (Thought leadership) |
| Active vendor evaluators | C (Competitive) |
| Engineers / architects | D (Technical) |

**Hashtag set** (pick 3-5 per post):
#OBEXGATE #AIGovernance #EUAIAct #Compliance #RuntimeEnforcement
#InnerLight #AIEngineering #EnterpriseAI #RiskManagement

**Posting cadence suggestion:**
- Day 1: Variant A (launch announcement)
- Day 3: Variant B (thought leadership — builds credibility)
- Day 5: Variant D (technical — attracts engineering audience)
- Day 7: Variant C (competitive — for active buyers in evaluation)
