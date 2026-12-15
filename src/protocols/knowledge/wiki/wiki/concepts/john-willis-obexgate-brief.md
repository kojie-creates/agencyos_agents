---
authority: derived
source: john-willis-research-2026-05-05
last_updated: 2026-05-05
---

# John Willis — OBEXGATE Meeting Brief for Amelie

**Meeting**: Amelie (Niti Logic) + John Willis
**Date**: Morning, 2026-05-06
**Purpose**: Position OBEXGATE (and EVF/PRISM) through John's lens — DevOps, Deming, automated governance

---

## Who John Is

John Willis is a **DevOps co-founder** — one of the founders who shaped the movement. Not a figurehead; an author-practitioner.

- Co-author, *The DevOps Handbook* (with Gene Kim, Jez Humble, Patrick Debois) — 40+ case studies, the "Three Ways" framework
- Co-author, *Beyond the Phoenix Project* — intellectual roots of DevOps (Deming, Goldratt, Lean)
- Author, *Deming's Journey to Profound Knowledge* — SoPK applied to IT
- Author, *Investments Unlimited* — novel about IT governance, risk, and compliance in financial services
- Senior Director, Global Transformation Office at Red Hat
- Former: Docker (Director of Ecosystem), Chef, Canonical, Dell, SocketPlane (sold to Docker)
- 35+ years IT management, 7 IBM Redbooks

**Key lens**: Deming's System of Profound Knowledge (SoPK) — appreciation for a system, theory of knowledge, psychology, understanding variation — applied to IT delivery and governance.

---

## Why He Matters to OBEXGATE

Three reasons:

1. **Investments Unlimited** — He literally wrote a novel about automated IT governance. OBEXGATE is that concept *shipping as software*. He'll recognize it immediately as the next evolution of his own ideas.

2. **Enterprise transformation** — He works enterprise adoption at Red Hat. Observer→Enforcement progression, maturity models, regulated-industry deployment. He's the exact persona OBEXGATE needs to convince.

3. **Deming + DevOps + Governance** — He connects the three domains OBEXGATE spans. Few people can. He'll evaluate the system holistically, not feature-by-feature.

---

## CRITICAL: His Own Article Validates OBEXGATE

Published on LinkedIn: "How to Know if You Have the Correct AI Governance Architecture"

**His thesis:** Most orgs have "documentation, not governance." No layer re-validates an action at execution time against current system state. He calls this the "illusion of governance."

**His five criteria — OBEXGATE maps to every one:**

| Willis Criterion | His Definition | OBEXGATE | Match |
|---|---|---|---|
| 1. Deterministic validation | Same action + same state → same decision | EnforcementGate 6-gate tree, deterministic per input | **Exact** |
| 2. Bound to live system state | Current state, not cached or stale | Admissibility function (authority, state, consequence_bounds) evaluated at bind time | **Exact** |
| 3. Non-bypassable enforcement | No path around the gate | EnforcementGate inline before AI action propagates; Shadow Mode for safe rollout | **Exact** |
| 4. Authorization bound to execution context | Approval tied to exact action, target, state — no replay | Governance plane SoD rules + Operator Control Surface (observe/classify/propose) | **Exact** |
| 5. System invariants enforced at commit | Post-execution constraints still hold — no silent drift | ImmutableEventLog + ComplianceMonitor + Witness Tetrad (author ≠ verifier) | **Exact** |

**Key quote:** *"Most organizations fail not because they lack policies, but because their systems are not architected to enforce them under real conditions."*

**Why this is your strongest opener:**
He wrote the article diagnosing the gap. OBEXGATE is the solution. When you show EnforcementGate, he'll recognize his own criteria in your architecture. Lead with this.

**Suggested opening:**
"We read your article on AI governance architecture. Your five criteria describe exactly what we built. Let me show you."

Then walk through the table above with live demonstrations.

---

## What He'll Gravitate Toward

### 1. Automated Governance as Code
This is his *Investments Unlimited* territory. He'll want to see:
- How enforcement rules deploy without restart
- Whether governance logic is code or config
- How rules are tested before production
- Versioning strategy for enforcement policies

**Play**: Show EnforcementGate's deterministic 6-gate tree. Show that governance is compiled, not configured. This is the next step after IaC.

### 2. Witness Tetrad (Deed→Witness→Testimony→Arbiter)
Deming's system thinking embedded as architectural invariant. He'll probe:
- Enforced at compile time or runtime?
- Can a refactor collapse the separation?
- Who witnesses the witness? (meta-governance loop)
- How the tetrad maps to Deming's SoPK dimensions

**Play**: Frame it as "separation of duties as structural invariant, not policy." He'll respect the architectural conviction.

### 3. Operator Control Surface (observe/classify/propose)
Deming's **psychology** dimension. Humans constrained to three verbs, no state mutation. He'll ask:
- Does this hold under incident response?
- What pressure breaks the constraint?
- How do operators escalate when the system is wrong?
- Is there a "break glass" audit trail?

**Play**: Position as Deming's "respect for people" translated into architecture. Operators operate; the system governs.

### 4. Meta-Governance (OBEXGATE applied to itself)
Recursive enforcement. He'll find this fascinating:
- What dimension of OBEXGATE governs OBEXGATE's own deployment?
- Can OBEXGATE block an update that weakens OBEXGATE itself?
- Where does recursion bottom out?

**Play**: This is Deming's system thinking turned recursive. He'll engage deeply here.

### 5. Enforcement Gate Decision Tree
Sequential 6-gate tree with deterministic outcomes. He's ex-Docker/Chef/Red Hat — operations DNA:
- What's the distribution of ALLOWED vs BLOCKED_HARD vs BLOCKED_WITH_PATH?
- How long to resolve a BLOCKED_WITH_PATH?
- Are there "never taken" paths?
- Telemetry on governance outcomes?

**Play**: Show him the tree. He'll want to see the operational data. If you have it, great. If not, "we're building that now" is honest.

### 6. Shadow Mode → Enforcement Mode Graduation
Per-control shadow mode with would-block telemetry before enforcement. He'll see this as **canary deployment for governance rules** — exactly the kind of operational safety pattern he advocates.

**Play**: Frame shadow mode as "continuous delivery applied to governance." Graduation criteria (FP threshold + time-in-shadow minimum) is a deployment safety pattern.

---

## Questions He Will Ask

### On Value Stream (First Way)
- "From commit to customer — where does work sit idle longest?"
- "CI runs tests and stops. How does code become production?"
- "Custom runpack system — what problem does it solve that OCI + Helm doesn't?"
- "309KB server.py does auth, submit, monitor. How do you scale them independently?"
- "20+ env vars across 4 services. How do you prove staging matches production?"

### On Feedback Loops (Second Way)
- "Dashboard UI has tests. Why doesn't CI run them?"
- "~20 tests explicitly ignored — what's the process for fixing vs ignoring?"
- "No static analysis. What would mypy catch that tests miss?"
- "When enforcement blocks something, how fast does that reach the governance team?"

### On Learning & Culture (Third Way)
- "When was your last production incident? What changed afterward?"
- "How do you experiment on enforcement rules without blocking real traffic?"
- "What's your blameless post-mortem practice?"

### On Deming & System Thinking
- "The tetrad prevents self-verification. Does the same apply to your build system?"
- "Admissibility function: authority, state, consequence_bounds. How do you validate the function itself?"
- "Surface registry enforcement — how do you prevent undeclared surfaces in production?"

### On Enterprise & Risk
- "What's the onboarding path from Observer Mode to paid enforcement?"
- "Enterprise buyer asks for SOC 2. Do you have it?"
- "What happens when enforcement blocks in production? How fast can they resolve?"
- "Multi-jurisdiction tenant: EU AI Act blocks, UK SMCR allows — what happens?"

---

## Conversation Strategy

### Open With
"The DevOps Handbook and Investments Unlimited are the founding texts for what we're building. OBEXGATE is runtime enforcement of governance — not a dashboard, not a report, but a gate that blocks non-compliant AI actions before they propagate."

### Demonstrate
- EnforcementGate decision tree (deterministic, 6 gates)
- Witness Tetrad (separation of duties as architecture)
- ImmutableEventLog (Ed25519 + hash chain — audit built in)
- Shadow Mode (canary for governance rules)
- Meta-governance loop

### Acknowledge Gaps (he will find them)
The gaps he'll spot are real:
1. No deployment pipeline
2. No frontend CI
3. No static analysis
4. Ignored test debt
5. No lock file / reproducibility gap
6. Monolithic dashboard
7. No chaos/resilience testing
8. Custom runpack vs ecosystem

**Better to acknowledge and have a plan than to deflect.**

### Ask Him
- "What would convince Red Hat to recommend OBEXGATE to regulated enterprise customers?"
- "What's missing for a financial services CAIO to adopt this?"
- "You wrote about automated governance in Investments Unlimited. How does this compare to what you imagined?"

---

## Key Framing Points

| His concept | Our analogue |
|---|---|
| Three Ways (Flow/Feedback/Learning) | Four Gates (Assess/Enforce/Witness/Explain) |
| Continuous Delivery pipeline | Governance-as-code with deterministic gates |
| Deming's psychology | Operator Control Surface (observe/classify/propose) |
| Deming's system thinking | Witness Tetrad (author ≠ verifier as architecture) |
| Canary deployment | Shadow Mode (would-block telemetry before enforcement) |
| Value stream mapping | Ticket lifecycle with deterministic stage gates |
| Lean waste elimination | Pre-checks before AI context spend |
| Drift detection | Continuous governance monitoring runtime |

---

## Post-Meeting Actions

1. Note which gaps he cares about most — prioritize ticket creation
2. Follow up with invite to review EnforcementGate tree formally
3. Offer Observer Mode demo instance for him to explore
4. Share whitepaper + Zenodo DOIs if he asks for academic foundation
5. Ask if he'd write a foreword/blurb for the OBEXGATE launch materials
