# VERITAS OS vs AgencyOS vs OBEXGATE: Execution Governance Triad Comparison

## Executive Summary

Three execution-governance control planes addressing the same fundamental problem: **AI output ≠ execution authority**. Each takes a distinct architectural approach to the enforcement challenge.

| System | Primary Focus | Core Innovation | Regulatory Scope |
|--------|---------------|-----------------|------------------|
| **VERITAS OS** | Execution authorization with human approval gates | Single-use, bind-time authorization; Authority Evidence + Audit Log separation | Enterprise PoCs, regulated environments (finance, IAM) |
| **AgencyOS** | Compliance enforcement via canonical state machine | Atomic state mutations with evidence capture in ACID blocks | Healthcare, finance, national security (regulated industries) |
| **OBEXGATE** | Multi-regulatory runtime enforcement layer | Four-Gate Architecture + Witness Tetrad; 88 engines × 36 frameworks | EU AI Act, DORA, HIPAA, NIS2, GDPR, LGPD, PIPEDA, FDA, SOC 2/3 |

---

## Core Philosophy & Design Approach

### VERITAS OS: **Authority Evidence Model**
> *"May this exact action commit, right now — under current authority, policy, approval, and evidence?"*

- **Key Insight:** AI output is a Decision Candidate, not execution authority
- **Approach:** Bind Boundary with single-use authorization + credential/target binding
- **Evidence Model:** Two separate ledgers (TrustLog for authority evidence, MemoryOS for state)
- **Human-in-Loop:** Explicit approval gates for privileged operations

### AgencyOS: **Compliance State Machine**
> *"State mutation must be atomic, proven, or fail-closed"*

- **Key Insight:** Compliance at data layer, not advisory code
- **Approach:** Canonical State Machine Model (CSMM) with transition rules
- **Evidence Model:** Unified evidence store within ACID transaction blocks
- **Human-in-Loop:** Continuous compliance validation gates

### OBEXGATE: **Four-Gate Enforcement Layer**
> *"Runtime interception — blocks violations before they propagate, not after"*

- **Key Insight:** Enforce at 88 engines across 36 frameworks in single pass
- **Approach:** Assess → Enforce → Witness → Explain (four gates)
- **Evidence Model:** Ed25519-signed, hash-chained immutable event log; dual-signed verdicts
- **Human-in-Loop:** Exception authority chain (requester/reviewer/approver/auditor roles)

---

## Architectural Comparison

### 1. Enforcement Model

| Dimension | VERITAS OS | AgencyOS | OBEXGATE |
|-----------|------------|-----------|----------|
| **Enforcement Type** | Authorization-bound execution | Compliance-bound state mutation | Multi-regulatory runtime interception |
| **Block Strategy** | Fail at bind boundary (single-use token) | Fail-closed ACID transaction | Gate mode: observe/warn/gate (per-action-class × surface) |
| **Override Mechanism** | Single-use tokens prevent replay | Authority evidence hash prevents unauthorized state changes | Explicit governed exceptions (4-role chain) + emergency halt propagation |
| **Evidence Type** | Authority evidence + audit log | Compliance evidence hash + transition proof | Admissibility verdicts (dual-signed, Ed25519) |

### 2. Regulatory Coverage

| Framework Family | VERITAS OS | AgencyOS | OBEXGATE |
|-----------------|------------|-----------|----------|
| **EU AI Act** | Partial coverage | Partial coverage | Full (36+ frameworks) ✓ |
| **DORA** | Partial coverage | Partial coverage | Full (Article 5 management body ICT risk) ✓ |
| **HIPAA** | N/A | Partial (healthcare use case) | Full (minimum necessary standard enforcement) ✓ |
| **GDPR/LGPD/PIPEDA** | N/A | N/A | Full (EU/Brazil/Canada coverage) ✓ |
| **FDA/NIST AI RMF** | N/A | N/A | Full (ONC HTI-1, SOC 2/3) ✓ |
| **NIS2/eIDAS** | N/A | N/A | Full (Article 20 personal liability) ✓ |

### 3. Evidence & Audit Trail

| Aspect | VERITAS OS | AgencyOS | OBEXGATE |
|--------|------------|-----------|----------|
| **Evidence Storage** | PostgreSQL-backed TrustLog + MemoryOS | PostgreSQL/Supabase CSMM | Ed25519-signed immutable event log (WQ-UNI-191) |
| **Event Chain** | Advisory-lock chain serialization | ACID transaction blocks | Hash-chained with dual-signature; snapshot-based for exports |
| **Audit Trail** | Authority evidence (why authorized) + audit log | Compliance artifacts + trace consumer | Runtime event log + admissibility receipts + decision sealing |
| **Reconstruction** | Evidence chain verification before commit | State transition proof in ACID block | Reconstructable by any regulator via signed testimony |

### 4. Human-in-Loop Architecture

| Aspect | VERITAS OS | AgencyOS | OBEXGATE |
|--------|------------|-----------|----------|
| **Approval Model** | Single-use execution tokens with human approval gate | Continuous compliance validation | Four-role exception chain (requester/reviewer/approver/auditor) |
| **Exception Handling** | Authority token expiration + scope mismatch blocking | State pre-requisite failures block invalid transitions | Emergency halt propagation across Enterprise/LAN/Local layers |
| **Dual Authorization** | Not specified | Not specified | Required for strategic exceptions (2 approvers from different units) |
| **Auditor Independence** | N/A | N/A | Hard rule: Auditor cannot hold operational role in excepted system |

### 5. Deployment Models

| Model | VERITAS OS | AgencyOS | OBEXGATE |
|-------|------------|-----------|----------|
| **Deployment Options** | Cloud/on-prem/sovereign | Multi-machine (3-node) network | Cloud/on-prem/sovereign/federated ✓ |
| **Cryptographic Phase** | N/A | N/A | Single-org / multi-org modes; CryptographicPhase enum; RegionClassification |
| **Observer Mode** | Not applicable | Not applicable | Free observer mode (flag without block) before enforcement opt-in |
| **Fail Mode** | Fail-closed at bind boundary | ACID rollback on validation failure | 503 response with "caller MUST fail closed" contract |

---

## Technical Architecture Deep Dive

### VERITAS OS Core Components

```
┌─────────────────────────────────────────────────────────┐
│              Authority & Policy Engine                   │
│  • Authorization validation                              │
│  • Policy enforcement                                    │
│  • Human approval gates                                   │
└──────────────────────┬───────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│                 Bind Boundary Layer                       │
│  • Single-use execution authorization                    │
│  • Credential + target binding                           │
│  • Scope validation                                       │
└──────────────────────┬───────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│              TrustLog (PostgreSQL)                        │
│  • Authority evidence ledger                              │
│  • Advisory-lock chain serialization                      │
│  • Evidence chain verification                            │
└─────────────────────────────────────────────────────────┘
```

### AgencyOS Core Components

```
┌─────────────────────────────────────────────────────────┐
│              Intake Gateway                              │
│  • message_type → routing config                         │
│  • Schema validation (V1/V2 envelopes)                   │
└──────────────────────┬───────────────────────────────────┘
                       │
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌──────────────────┐        ┌──────────────────┐
│ Compliance       │        │ EvidenceStore    │
│ Validator        │◄──────►│                  │
│ (ADR-006)        │  Atomic │ Compliance      │
│ • Source auth.   │  Txn    │ artifacts       │
│ • Temporal cons. │         │ evidence hash   │
│ • State prereqs  │        └──────────────────┘
└──────────────────┘                 │
                                      ▼
                              ┌──────────────────┐
                              │ StateService     │
                              │ (Atomic commit)   │
                              │ Transition rules │
                              └──────────────────┘
```

### OBEXGATE Core Components (Four-Gate Architecture)

```
┌─────────────────────────────────────────────────────────┐
│                    Gate 1: Assess                        │
│  • Evidence validation                                   │
│  • Framework applicability check                         │
│  • Risk classification                                    │
└──────────────────────┬───────────────────────────────────┘
                       │
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌──────────────────┐        ┌──────────────────┐
│ Gate 2: Enforce  │◄──────►│ Governance       │
│ (Runtime         │    Shadow   │ Layer (Supervisory)│
│ interception)    │    Mode     │ Engine           │
└──────────────────┘              │ • Kill switch   │
                                  │ • Emergency halt│
                                  └──────────────────┘
        ▲                             ▲
        └───── Gate 4: Explain (Audit trail via Ed25519 signatures) ──┘

┌─────────────────────────────────────────────────────────┐
│                    Gate 3: Witness                       │
│  • Deed → Witness → Testimony → Arbiter tetrad          │
│  • Independent witness records claims                    │
│  • Structural invariant: author ≠ final verifier         │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│                   Gate 4: Explain                        │
│  • Every gate passage leaves resolution trail            │
│  • Ed25519-signed, hash-chained immutable log            │
│  • Reconstructable by any regulator                      │
└─────────────────────────────────────────────────────────┘
```

---

## Key Differentiators

### 1. Multi-Regulatory Engine Count

| System | Regulatory Engines | Frameworks Covered |
|--------|--------------------|-------------------|
| **VERITAS OS** | Single authority engine | Enterprise-specific PoC scope |
| **AgencyOS** | Single compliance validator (dynamic rules) | Industry-specific use cases |
| **OBEXGATE** | 88 engines × 36 frameworks | EU AI Act, DORA, HIPAA, GDPR, LGPD, PIPEDA, FDA, SOC 2/3, NIS2, eIDAS, ONC HTI-1, FTC, FDA, OFqual |

### 2. Cryptographic Approach

| System | Signature Scheme | Evidence Type | Chain Model |
|--------|-----------------|---------------|-------------|
| **VERITAS OS** | Not specified (PostgreSQL-backed) | Authority evidence JSON + audit log entries | Advisory-lock serialization |
| **AgencyOS** | Not specified (Supabase/PostgreSQL) | Compliance artifacts in ACID blocks | Transaction-level isolation |
| **OBEXGATE** | Ed25519 dual-signed verdicts | Hash-chained immutable event log | Per-record + snapshot-based export chains |

### 3. Governance Window Design

| System | Preparation | Assessment | Decision | Closure |
|--------|-------------|------------|----------|---------|
| **VERITAS OS** | Authorization token generation | Bind boundary validation | Approval gate pass/fail | Evidence recorded in TrustLog |
| **AgencyOS** | State transition rule registration | Compliance validation execution | ACID block commit/rollback | Audit trail via trace consumer |
| **OBEXGATE** | Cryptographic phase provisioning (PQC) | Admissibility evaluation (EVF + runtime) | Gate verdict (allow/block/override) | Decision sealing + testimony generation |

### 4. Deployment Flexibility

| System | Single Org | Multi Org | Sovereign | Federated | Observer Mode |
|--------|-----------|-----------|-----------|-----------|---------------|
| **VERITAS OS** | ✓ | Not specified | ✓ (production path) | Not specified | N/A |
| **AgencyOS** | ✓ | ✓ (3-node network) | ✓ | Not specified | N/A |
| **OBEXGATE** | ✓ | ✓ | ✓ | ✓ | ✓ (free mode before enforcement opt-in) |

---

## Use Case Fit Matrix

### Scenario: Healthcare AI Agent Receiving Patient Data

| System | How It Handles This | Strengths | Limitations |
|--------|---------------------|-----------|-------------|
| **VERITAS OS** | Approval gate for accessing PHI data; authority token binds to specific patient record and time window | Clear single-use authorization; easy human oversight | Limited regulatory coverage (HIPAA not native) |
| **AgencyOS** | State machine transition requires HIPAA compliance evidence hash; validation rules enforce minimum necessary standard | Built-in healthcare compliance patterns; ACID transaction guarantees | Industry-specific, needs dynamic rule configuration |
| **OBEXGATE** | 88 engines evaluate across EU AI Act Art. 9 (purpose limitation), HIPAA §164.502 (minimum necessary), GDPR Art. 5 (data minimization) simultaneously; witness records each control check | Multi-regulatory coverage in single pass; structured exception handling for legitimate treatment purposes; full regulatory attestation | Higher deployment complexity; requires cryptographic infrastructure setup |

### Scenario: Financial Services AI Making Payment Decisions

| System | How It Handles This | Strengths | Limitations |
|--------|---------------------|-----------|-------------|
| **VERITAS OS** | Single-use authorization token with amount/time/scope limits; approval required for >$10K transactions | Clear audit trail of who authorized what payment amount; easy to set monetary thresholds | Limited regulatory coverage (DORA not native) |
| **AgencyOS** | Compliance validator checks SOC 2/3, financial data handling rules; state transitions require proof of compliance | Audit-ready evidence chain for each payment decision; ACID guarantees prevent double-spending | Industry-specific patterns may need custom rule configuration |
| **OBEXGATE** | DORA Article 5 (management body ICT risk responsibility), NIS2 Article 20 (personal liability) engines evaluate; emergency halt propagation to incident responders if anomaly detected | Multi-framework compliance in single pass; dual-signed verdicts for regulatory attestation; comprehensive kill-switch architecture | Requires cryptographic key management setup |

---

## Integration Opportunities

### Option A: Unified Governance Platform

```
┌─────────────────────────────────────────────────────────────────┐
│                    Unified Governance Layer                       │
├─────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐     ┌──────────────┐                          │
│  │ VERITAS      │◄───►│ OBEXGATE     │ ← Authorization +        │
│  │ Authority    │     │ Multi-Rule   │   Regulatory Compliance   │
│  │ Engine       │     │ Engine       │                          │
│  └──────────────┘     └──────────────┘                          │
│         │                    │                                  │
│         ▼                    ▼                                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Unified Evidence Store (PostgreSQL)            │   │
│  │          (TrustLog + CSMM + Event Log merge)               │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                  │
│  ┌──────────────┐     ┌──────────────┐                          │
│  │ AgencyOS     │     │ OBEXGATE     │ ← State + Compliance    │
│  │ CSMM         │     │ Rules        │                          │
│  │              │     │              │                          │
│  └──────────────┘     └──────────────┘                          │
└─────────────────────────────────────────────────────────────────┘

Benefit: Best-of-all-worlds platform with VERITAS's authority model,
AgencyOS's state machine rigor, and OBEXGATE's regulatory coverage.
```

### Option B: Strategic Partnerships

| Partnership | Value Proposition | Target Markets |
|-------------|-------------------|----------------|
| **VERITAS × OBEXGATE** | VERITAS provides human approval gates; OBEXGATE provides multi-regulatory enforcement | EU AI Act compliance, DORA governance |
| **AgencyOS × OBEXGATE** | AgencyOS handles internal state changes; OBEXGATE handles external regulatory compliance | Healthcare (HIPAA + GDPR), Finance (SOC 2/3 + DORA) |
| **All Three** | Combined authority, compliance, and multi-regulatory coverage | Enterprise AI governance platform |

---

## Benchmarking Alignment (RCC/REVAS × VERITAS)

All three systems can be evaluated against the same security criteria:

### Shared Benchmark Metrics

| Metric | VERITAS OS | AgencyOS | OBEXGATE |
|--------|------------|----------|----------|
| **Bind Coverage** | ✓ Authority token bind-time check | ✓ State transition boundary | ✓ Gate-mode enforcement surface |
| **Authorization Reuse Resistance** | ✓ Single-use tokens | ✓ Evidence hash prevents replay | ✓ Ed25519-signed immutable logs |
| **Execution Context Change Detection** | ✓ Scope validation at bind boundary | ✓ ACID isolation | ✓ RegionClassification + CryptographicPhase enum |
| **Evidence Reconstruction Accuracy** | ✓ TrustLog with advisory locks | ✓ CSMM audit trail | ✓ Hash-chained event log |
| **Security–Utility Trade-off** | ✓ Single-use tokens add minimal latency | ✓ Dynamic rules from DB lookup | ✓ Observer mode allows progressive enforcement adoption |

---

## Positioning Summary

### VERITAS OS
- **Position:** "Execution authorization with human approval gates"
- **Best For:** Enterprises needing explicit, auditable AI action authorization; IAM use cases; payment workflows
- **Key Differentiator:** Authority Evidence model separates "why authorized" from "what happened"

### AgencyOS
- **Position:** "Compliance enforcement via canonical state machine"
- **Best For:** Regulated industries (healthcare, finance); internal state management; ACID transaction guarantees
- **Key Differentiator:** Compliance at data layer, not advisory code

### OBEXGATE
- **Position:** "Runtime multi-regulatory enforcement layer"
- **Best For:** EU AI Act compliance; DORA governance; healthcare (HIPAA + GDPR); finance (SOC 2/3 + DORA)
- **Key Differentiator:** 88 regulatory engines across 36 frameworks in single pass; Witness Tetrad architecture

---

## Conclusion

The three systems are **complementary**, not competing:

- **VERITAS OS** excels at **execution authorization** with explicit human approval gates
- **AgencyOS** excels at **internal state compliance** with ACID transaction guarantees  
- **OBEXGATE** excels at **multi-regulatory coverage** with 88 engines × 36 frameworks

**Strategic Opportunity:** Combine into a unified governance platform that:
1. Uses VERITAS for privileged operation authorization with human approval gates
2. Uses AgencyOS for internal state machine compliance enforcement
3. Uses OBEXGATE for external regulatory coverage (EU AI Act, DORA, HIPAA, GDPR, etc.)

---

*Generated: 2026-12-12 | Comparison of VERITAS OS v1.0, AgencyOS v4.0.0, and OBEXGATE (ORIN project)*
