# IP Boundary Declaration — OBEXGATE

**Status:** Authoritative
**Last updated:** 2026-04-30
**Purpose:** Audit-ready record of intellectual property ownership within OBEXGATE. Hand-deliverable to Niti Logic (Amelie) and Kojie Montanez for IP protection and attribution verification.

---

## 1. Ownership Summary

| Component | Owner | Role in OBEXGATE |
|---|---|---|
| EVF (Execution Viability Framework) | Niti Logic | Pre-execution admission gate — 10-domain evidence intake |
| PRISM | Niti Logic | Audit surface — 4-mode compliance report generation |
| Witness Core Engine | Kojie Montanez | Runtime enforcement — Deed/Witness/Testimony/Arbiter tetrad |
| **OBEXGATE (product)** | **Combined IP** | Witness Core Engine (Kojie) + EVF and PRISM (Niti Logic) |
| InnerLight | Kojie Montanez | Single-user application prototype; not part of OBEXGATE |

### 1.1 What This Means

- **OBEXGATE** is neither party's sole product. It is the combined IP of Niti Logic (EVF + PRISM) and Kojie Montanez (Witness Core Engine).
- **InnerLight** was the single-user prototype that preceded OBEXGATE. It is not part of the OBEXGATE product and should not appear in OBEXGATE attribution.
- **EVF and PRISM** are Niti Logic's IP, licensed into OBEXGATE. Their source code headers, guide pages, and UI attribution footers correctly identify Niti Logic as the owner.
- **Witness Core Engine** is Kojie Montanez's IP. It is the enforcement layer of OBEXGATE.

---

## 2. Attribution Inventory — User-Visible Locations

Every location where IP ownership is stated to the user, with current correctness.

### 2.1 Correct (no change needed)

| Location | Text | Why correct |
|---|---|---|
| `dashboard/src/pages/Docs.tsx:276` | "OBEXGATE is built on the combined IP of Niti Logic (EVF + PRISM) and Kojie Montanez (Witness Core Engine — Kojie Montanez)." | Combined IP stated correctly; InnerLight removed 2026-04-30 |
| `dashboard/src/pages/Docs.tsx:358` | Assess/EVF → Niti Logic, Enforce/Witness Core Engine → Kojie Montanez, Explain/PRISM → Niti Logic | Per-layer ownership accurate |
| `knowledge/wiki/wiki/guides/evf-intake.md` | "Developed by Niti Logic" for EVF | EVF is Niti Logic's IP |
| `runtime/evf/__init__.py` and all `runtime/evf/*.py` headers | "Source: Niti Logic Execution Viability Framework (EVF)" | Correct for EVF source files |
| `runtime/prism/engines/domain_evaluator.py` and related PRISM headers | "Source: Niti Logic Execution Viability Framework (EVF)" | Correct for PRISM source files |
| `context/governance/evf_prism_pipeline_contract.md` | Niti Logic as EVF/PRISM owner | Technical contract reflecting IP reality |
| `dashboard/src/pages/EvfIntake.tsx:533-538` | `t('evfIntake.footer')` — Niti Logic attribution for EVF form | EVF intake form correctly credits Niti Logic |

### 2.2 Corrected 2026-04-30 (previously wrong)

| Location | Previous Text | Corrected Text |
|---|---|---|
| `docs/onboarding/enterprise-track.md:266` | "OBEXGATE is a product of Niti Logic." | "OBEXGATE combines Witness Core Engine (Kojie Montanez) with EVF and PRISM (Niti Logic)." |
| `docs/onboarding/smb-track.md:104` | "OBEXGATE is a product of Niti Logic." | Same as above |
| `docs/onboarding/enterprise-track.md:261-262` | Contact emails `@nitilogic.com` | Changed to `@obexgate.com` |
| `docs/onboarding/smb-track.md:84` | `support@nitilogic.com` | Changed to `support@obexgate.com` |
| `dashboard/src/pages/Docs.tsx:359` | owner: `InnerLight` | owner: `Kojie Montanez` |
| `dashboard/src/pages/Docs.tsx:276` | "InnerLight (Witness Core Engine)" | "Kojie Montanez (Witness Core Engine)" |
| `docs/obexgate_product_analysis.md:39` | "OBEXGATE core (Witness, InnerLight engine, enforcement layers) is Kojie Montanez / InnerLight IP" | "Witness Core Engine is Kojie Montanez IP" |
| `knowledge/wiki/ip_lineage_evf_to_obexgate.md:28` | "OBEXGATE / InnerLight OS / Witness Core — Kojie's independent IP" | Split into four separate entries; InnerLight separated from OBEXGATE |

### 2.3 Not user-visible (internal code, no change needed)

All `runtime/evf/` and `runtime/prism/` source files contain Niti Logic attribution headers. These are appropriate since EVF and PRISM are Niti Logic's IP. Witness Core Engine source files in `runtime/compliance/invariant/` and related paths do not carry Niti Logic attribution.

---

## 3. Source Code Headers — EVF and PRISM (Niti Logic IP)

Every file under `runtime/evf/` and `runtime/prism/engines/` carries:

```
Source: Niti Logic Execution Viability Framework (EVF)
Intake methodology: Niti Logic EVF Intake Instrument. (c) 2026 Niti Logic LLC.
```

These are correct and must not be removed or altered. They identify Niti Logic's IP at the source level.

---

## 4. Witness Core Engine (Kojie Montanez IP)

Witness Core Engine comprises the runtime enforcement layer of OBEXGATE. Key source paths:

- `runtime/compliance/invariant/` — enforcement gate, UCL criticality registry, violation control map, tier enforcement
- `runtime/state/immutable_event_log.py` — tamper-evident audit log
- `runtime/admissibility/` — construction gates, admission pipeline

These files carry Kojie Montanez's IP. No Niti Logic attribution appears in these paths.

---

## 5. Verification Protocol

To verify correctness of IP attribution at any point:

1. Check all locations in Section 2.1 and 2.2 for current text
2. Confirm `runtime/evf/` and `runtime/prism/engines/` headers remain intact
3. Confirm no user-visible text attributes the full OBEXGATE product to a single party
4. Confirm "InnerLight" does not appear in OBEXGATE product attribution

---

## 6. Change History

| Date | Change | By |
|---|---|---|
| 2026-04-30 | Initial declaration — corrected onboarding docs, Docs.tsx, product analysis, lineage doc | Site audit |
