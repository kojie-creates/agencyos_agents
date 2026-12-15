---
name: Framework library as commodity wedge product
description: Proposed peer package framework_library/ — versioned corpora of AI/data/security governance frameworks (EU AI Act, NIST AI RMF, SOC 2, GDPR, LGPD, UK FCA/PRA, ISO 42001, etc.) cross-mapped to a normalized internal control vocabulary; sellable standalone as a GRC data product and serves as a commercial wedge before selling Witness-bearing OBEXGATE
type: project
originSessionId: 9725c759-37fd-4863-a364-2e2e281733d0
---
Identified 2026-04-19 while decomposing OBEXGATE into (moat core) + (domain wrapper). The residue on OBEXGATE's side — the part that is NOT Witness/EVF/PRISM and NOT the enterprise operational surface — is a reusable compliance-framework library.

## What it is

A canonical, versioned, machine-readable library of AI & data governance frameworks with bidirectional mappings. Has zero dependency on the Witness tetrad — which is exactly why it is commodity and exactly why it is independently saleable.

## Contents

- **Framework corpora** (one module per framework, versioned): EU AI Act, NIST AI RMF, UK AISI, ISO/IEC 42001, GDPR, UK GDPR, LGPD, CCPA/CPRA, SOC 2 (TSC), ISO 27001, NIST 800-53, HIPAA, PCI-DSS, UK FCA FG21/1, UK PRA SS1/23, EU DORA, NYDFS Part 500, EU Data Act, Colorado AI Act
- **Control inventory** — normalized internal control vocabulary (`GOV-R001`, …); prototyped in `context/governance/control_inventory/inventory_v1.yaml`
- **Cross-mappings** — one internal control → many framework clauses, versioned; pattern already in `context/governance/rule_framework_mappings.json` and `..._tsc.json`
- **Sector overlays** — industry-to-framework mapping; seed at `context/governance/sector_coverage/sector_mapping.yaml`
- **Query/diff API** — coverage lookup, framework-bump impact analysis, cross-framework gap analysis
- **Clause-level version history** — regulators change text; library tracks version deltas

## What it is NOT

Not enforcement (Witness + Arbiter), not evidence storage (EVF/Testimony), not decision tracing (PRISM). Pure reference data + mapping layer.

## Why: commercial rationale

- **Wedge product** — lower trust barrier and faster sales cycle than selling Witness; earns right to sell OBEXGATE upstream
- **Standalone subscription** — "Bloomberg terminal for AI regulation" positioning to GRC vendors, law firms, consultancies, auditors
- **Integration cost reducer** — add a framework once, every OBEXGATE deployment inherits it
- **IP clean** — entirely Kojie's (no Niti Logic dependency), no tetrad coupling

## How to apply

- When considering commercial sequencing: framework_library ships before OBEXGATE to open markets that aren't yet ready to buy Witness
- When architecting Phase 2 decomposition: framework_library is a sixth peer package alongside witness/testimony/prism/obexgate/innerlight
- When a ticket adds/updates regulatory mapping content: it belongs in framework_library/, not inside obexgate/
- When pitching to investors or partners: distinguish moat (Witness tetrad) from wedge (framework_library) — they sell at different price points and trust levels

## Seeds already in repo

- `context/governance/rule_framework_mappings.json`
- `context/governance/rule_framework_mappings_tsc.json`
- `context/governance/control_inventory/inventory_v1.yaml`
- `context/governance/sector_coverage/sector_mapping.yaml`
- `context/governance/legal_control_framework.md`
- `runtime/regulatory_interpretation/`, `runtime/regulatory_engagement/` — would become thin clients
