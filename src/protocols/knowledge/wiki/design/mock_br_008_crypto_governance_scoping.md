# MOCK-BR-008 — Cryptographic Governance Scoping

**Ticket:** MOCK-BR-008
**Stage:** architect → engineering (or qa per §4.5b Kind B)
**Date:** 2026-05-08
**Author:** architect
**Kind:** §4.5b Kind B (doc-deliverable, no runtime code)
**Source:** Brian Couzens Version 8.1 review, recommendation #8

---

## 0. Executive Summary

OBEXGATE today produces **integrity-protected** attestations via SHA-256 canonical
hashing in the Witness tetrad (`runtime/witness/evf_emitter.py`). It does **not**
produce **non-repudiable** signed attestations under a managed PKI. This is acceptable
for the current single-tenant trusted-appliance MVP (IDA), but blocks three customer
classes:

1. **eIDAS-qualified-signature** customers (EU public sector / regulated industry)
2. **EU AI Act Art 50** transparency surfaces that must bind disclosure to identity
3. **Post-quantum-mandated** customers (anticipated NIST PQC migration window 2027–2030)

This doc scopes the gap, classifies surfaces as **in-scope / adjacent / out-of-scope**,
and proposes a phased roadmap. **No scope expansion is committed** — Kojie sign-off
required before any phase moves to engineering tickets.

---

## 1. Mandate Boundary — What OBEXGATE Owns vs. Adjacent

| Surface | Classification | Rationale |
|---|---|---|
| Witness attestation signing (Testimony provenance) | **In-scope** | Already a Witness primitive; PKI is the natural substrate for non-repudiation of the Deed→Testimony path. |
| Attestation key custody / rotation | **In-scope** | Direct dependency of above; cannot externalise without breaking the tetrad's authority chain. |
| Algorithm registry (hash + signature suites) | **In-scope** | Required for PQC agility; lives next to existing canonical-hash pinning (§4 of emitter). |
| eIDAS qualified-trust-service-provider (QTSP) integration | **Adjacent** | OBEXGATE consumes a QTSP; does not become one. Plug-in seam, not core. |
| EU AI Act Art 50 disclosure rendering (UI / output watermark) | **Adjacent** | PRISM (Niti Logic) territory; OBEXGATE supplies the signed claim, PRISM presents it. |
| Customer-side PKI (their CA, their HSM) | **Adjacent** | Bring-your-own; OBEXGATE accepts trust anchors but does not manage. |
| Code-signing for Orin runtime binaries | **Out-of-scope** | Distribution Packager concern, not governance runtime. |
| TLS / transport crypto | **Out-of-scope** | Platform / Fly.io / reverse-proxy concern. |
| End-user document signing (eIDAS for non-AI artefacts) | **Out-of-scope** | Not an AI-governance surface. |
| CBOM (Cryptographic Bill of Materials) generation | **Adjacent** | Useful artefact; produced once per release by Distribution Packager, consumed by OBEXGATE for posture reporting. |
| Harvest-Now-Decrypt-Later (HNDL) threat mitigation for attestation archives | **In-scope** | Long-lived attestations must outlive their signing algorithm; PQC migration plan must address re-signing. |

---

## 2. Regulatory Overlap Matrix

### 2.1 eIDAS (Regulation 910/2014, eIDAS 2.0 amendments)

| eIDAS Construct | OBEXGATE Mapping | Gap |
|---|---|---|
| Qualified Electronic Signature (QES) | Witness Testimony signature on attestation envelope | No signing today — only SHA-256 hash chain |
| Qualified Trust Service Provider (QTSP) | External plug-in (e.g., GlobalSign, D-Trust, Buypass) | No QTSP adapter interface defined |
| Qualified Certificate | Per-tenant signing certificate bound to OBEXGATE deployment | No cert lifecycle |
| Long-term validation (LTV) — eIDAS Art 34 | Attestation archive must retain validity beyond cert expiry | No LTV / timestamp authority integration |
| EU Trust List consumption | Verify counterparty signatures against EUTL | Out-of-scope (verifier-side, not signer-side) |

### 2.2 EU AI Act Article 50 — Transparency / Disclosure

| Art 50 Obligation | OBEXGATE Surface | Crypto Requirement |
|---|---|---|
| §50(1) — disclosure that user is interacting with AI | Testimony note kind=`art50_disclosure` | Signed claim binding disclosure event to deployment identity |
| §50(2) — synthetic content marking (machine-readable) | Witness attestation embedded as C2PA-style manifest | Signature over manifest; algorithm must be C2PA-approved (currently Ed25519 / ES256) |
| §50(3) — emotion recognition / biometric categorisation notice | Same as §50(1) plus DPIA reference | Same signed-claim shape |
| §50(4) — deepfake disclosure | Manifest binding to provenance chain | Same as §50(2); strongest non-repudiation requirement |

**Cross-link:** `project_obexgate_eu_ai_act_positioning.md` — Art 25 substantial-modification doctrine drives drift attestations; those attestations must be signed, not just hashed.

### 2.3 NIST PQC (FIPS 203/204/205, finalised 2024)

| Migration Stage | OBEXGATE Action | Trigger |
|---|---|---|
| Inventory (CBOM) | Enumerate every cryptographic primitive in Witness/Testimony | Now (this doc + a follow-up ticket) |
| Hybrid signing (classical + PQC) | Add ML-DSA (FIPS 204) alongside Ed25519/ES256 in algorithm registry | When first EU/US customer sets PQC RFI |
| PQC-only signing | Retire classical signature | NIST mandate or CNSA 2.0 deadline (2030–2035) |
| Re-signing of long-lived attestations | Bulk re-sign archive under PQC algorithm | Before classical algorithm deprecation |

---

## 3. Current PKI Inventory (As-Is)

Based on read of `runtime/witness/evf_emitter.py` (lines 12, 23, 41, 124, 179):

| Surface | Today | Custody | Rotation | Algorithm |
|---|---|---|---|---|
| Canonical hash of Testimony | SHA-256 over canonical bytes | n/a (hash, not key) | n/a | SHA-256 (pinned per emitter §4) |
| Draft hash | SHA-256 over draft canonical bytes | n/a | n/a | SHA-256 |
| Attestation envelope signature | **None** | — | — | — |
| Inter-component auth (OBEXGATE ↔ Witness) | API key (`OBEXGATE_INTERNAL_API_KEY` Fly secret) | Fly secrets | Manual | HMAC-style bearer token |
| Supabase persistence integrity | DB row + Supabase TLS | Supabase-managed | Supabase-managed | TLS 1.3 |
| Outbound PDF / report signing | **None** | — | — | — |

**Net:** Strong **integrity** (tamper-evident), zero **non-repudiation** (no party-binding signature). Suitable for trusted-appliance deployment; insufficient for multi-tenant or regulated-disclosure use.

---

## 4. Gap Analysis

### 4.1 Missing primitives

1. **Algorithm registry** — pinned suite per attestation kind, with negotiation/version field in canonical bytes.
2. **Key management interface (KMI)** — abstract `Signer` / `Verifier` protocol with adapters for: software keystore, cloud KMS (AWS/GCP/Azure), HSM (PKCS#11), eIDAS QTSP REST.
3. **Trust anchor store** — per-tenant CA bundle + EUTL slice consumption (verifier path; out-of-scope to *issue*, in-scope to *consume*).
4. **Timestamp authority (TSA) client** — RFC 3161 for LTV; required for eIDAS Art 34.
5. **Re-sign / re-seal pipeline** — operational tool to bulk re-sign archives under a new algorithm (PQC migration).
6. **CBOM generator hook** — emit cryptographic inventory at release time; consumed by OBEXGATE posture report.

### 4.2 Missing process / governance

1. **Key rotation policy** — schedule, rollover, revocation, compromise response.
2. **Cert lifecycle** — issuance, renewal, revocation (CRL/OCSP), suspension.
3. **Algorithm deprecation policy** — sunset window, customer notification, re-sign SLA.
4. **HNDL posture statement** — public claim about which attestations are PQC-protected as of when.

### 4.3 Missing customer-facing surfaces

1. **Verifier SDK / CLI** — third party can verify a signed attestation without running OBEXGATE.
2. **Public verification endpoint** — `/verify` HTTPS endpoint for spot-checks.
3. **Posture page** — current algorithm suite, last rotation, PQC readiness.

---

## 5. Phased Integration Roadmap

Each phase ends at a decision point. **No phase auto-advances**; Kojie approves entry to the next.

### Phase 0 — Inventory & Posture (this ticket)

- **Deliverable:** this scoping doc.
- **Exit:** Kojie signs off on classification table (§1) and gap list (§4).
- **Code touched:** zero.

### Phase 1 — Algorithm Registry + Signer Protocol (2–3 tickets)

- **Goal:** make crypto pluggable without committing to any specific algorithm or HSM.
- **Deliverables:**
  - `runtime/witness/crypto/registry.py` — suite pinning per attestation kind.
  - `runtime/witness/crypto/signer.py` — abstract `Signer` / `Verifier` protocol.
  - Default adapter: software keystore with Ed25519 (matches C2PA + EU AI Act Art 50 §2 manifest).
  - Algorithm version field added to canonical bytes (backwards compatible — old attestations remain valid under SHA-256-only path).
- **Exit:** new attestations carry an `alg` field; old attestations still verify.
- **Risk:** canonical-bytes change must be additive, not breaking. Architect review required at design time.

### Phase 2 — KMS / HSM Adapter (1–2 tickets)

- **Goal:** support customer-managed keys.
- **Deliverables:**
  - PKCS#11 adapter (covers most HSMs).
  - Cloud KMS adapter (AWS KMS or GCP KMS — pick one based on first asking customer).
- **Exit:** at least one customer signs attestations with a key OBEXGATE never sees.
- **Decision point:** which cloud KMS first? Defer until customer asks.

### Phase 3 — eIDAS QTSP Adapter + TSA (2 tickets)

- **Goal:** qualified-signature path for EU public-sector deals.
- **Deliverables:**
  - QTSP REST adapter (Cloud Signature Consortium API or vendor-specific).
  - RFC 3161 TSA client for LTV.
  - eIDAS verifier path consuming EUTL.
- **Exit:** end-to-end QES on a test attestation, validated by an external eIDAS verifier.
- **Trigger:** first EU customer with QES requirement. Do not pre-build.

### Phase 4 — Hybrid PQC (1 ticket)

- **Goal:** dual-sign with Ed25519 + ML-DSA.
- **Deliverables:**
  - ML-DSA adapter (FIPS 204).
  - Hybrid signature envelope.
  - Verifier accepts either, prefers PQC.
- **Exit:** first signed attestation carries both signatures, both verify.
- **Trigger:** customer RFI references CNSA 2.0 or NIST PQC mandate. Do not pre-build.

### Phase 5 — Re-sign Pipeline + HNDL Posture (1–2 tickets)

- **Goal:** bulk-resign archive when a classical algorithm is deprecated.
- **Deliverables:**
  - Re-sign tool (operates on Supabase-persisted attestations).
  - Posture page showing PQC coverage %.
- **Exit:** an existing SHA-256-only attestation can be re-sealed under PQC without losing original-chain integrity.
- **Trigger:** classical-algorithm sunset announced.

### Phase 6 — CBOM + Verifier SDK (1–2 tickets)

- **Goal:** customer can independently audit and verify.
- **Deliverables:**
  - CBOM at release time (Distribution Packager).
  - Standalone `obexgate-verify` CLI.
  - Public `/verify` endpoint.
- **Trigger:** procurement asks for CBOM (likely soon — common SOC 2 / FedRAMP request).

---

## 6. Dependencies & Decision Points

| Decision | Owner | Trigger | Reversible? |
|---|---|---|---|
| Adopt Ed25519 as default signing alg | Architect + Kojie | Phase 1 entry | Yes (registry) |
| Adopt ML-DSA as PQC default | Architect + Kojie | Phase 4 entry | Yes (registry) |
| Pick first cloud KMS (AWS vs GCP) | Kojie + customer | Phase 2 entry | Yes (adapter) |
| Pick QTSP vendor | Kojie + EU customer | Phase 3 entry | Yes (adapter) |
| Become a QTSP ourselves | Kojie | Out-of-scope — explicit reject for at least 24 months | n/a |
| Manage customer keys vs BYOK | Kojie | Phase 2 entry | Influences adapter set |

---

## 7. Cross-References

- Memory: `project_witness_pattern.md` — tetrad architecture (Deed/Witness/Testimony/Arbiter)
- Memory: `project_obexgate_eu_ai_act_positioning.md` — Art 25 drift attestations need signing
- Memory: `project_six_dimensions_governance.md` — Witness dimension is where this lives
- Memory: `project_obexgate_three_layer.md` — Assess/Enforce/Explain; this doc affects Enforce (signed attestations) and Explain (verifiable provenance)
- Memory: `project_obexgate_multi_tenancy.md` — single-tenant MVP justifies deferring most phases
- Code: `runtime/witness/evf_emitter.py` — current canonical-hash path
- Governance: `context/governance/section_4_5b_variant.md` — doc-deliverable contract

---

## 8. Explicit Non-Commitments

This document **proposes** scope. It does **not** commit to:

- Building any phase before its trigger fires.
- Becoming an eIDAS QTSP.
- Selecting a specific KMS, HSM, QTSP, or TSA vendor.
- Any specific algorithm beyond noting Ed25519 (default) and ML-DSA (PQC default) as reasonable starting points.

Each phase requires an opened ticket, architect design, and Kojie sign-off before engineering work begins.

---

## 9. Stop Condition (per PS handoff)

- [x] Scope boundary defined (§1)
- [x] Overlap matrix produced (§2)
- [x] Integration roadmap (§5)
- [x] Explicit in-scope / adjacent / out-of-scope classification per crypto surface (§1)
- [x] Witness attestation signing path overlap addressed (§1, §3, §4, §5 Phase 1)

Architect work complete. Routes per §4.5b Kind B to engineering for attestation packaging (no code), then QA / RTK as standard.
