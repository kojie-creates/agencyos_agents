---
name: Multi-surface pricing observation 2026-04-28
description: Analysis of four-surface monetization model for OBEXGATE — Governance Monitor wedge, Framework Library standalone, OBEXGATE Platform core, SDK free. Awaiting Amelia's input, sitting for 1-2 days before decision.
type: project
originSessionId: 24363a92-5518-47ca-8dd4-77b6844fb5d2
---
# Multi-Surface Pricing Model — Observation + Possible Plan

**Date:** 2026-04-28
**Status:** Sitting for 1-2 days. Amelia (Niti Logic) also unsure. No decision yet.

## Core Shift

Linear tiers (Starter/Pro/Enterprise) → multi-surface monetization. Four separate products instead of one product with feature gates.

## Four Surfaces

| Surface | Pricing | Role | Effort needed |
|---|---|---|---|
| Governance Monitor | Free → $299/mo → $499/mo | Entry wedge, pipeline gen | Build dashboard UI + alert config (weeks) |
| Framework Library | $15K–$50K/yr | Compliance wedge, standalone | Report generator wrapping existing JSON (days) |
| OBEXGATE Platform | $50K–$750K+ | Core system | No code change, re-label only |
| SDK (Python + JS) | Free | Distribution channel | No change |

## Key Observations

- Turnover-based banding (not employees/agents) ties pricing to regulatory risk. CFO-native metric. No competitor does this.
- GRC platform anchor (Vanta/OneTrust) better frame than "AI governance tool." Compete for same budget line.
- OBEXGATE is setting anchor, not benchmarking. No direct competitor publishes pricing.
- $150K–$750K Tier D requires deployment evidence (SOC 2, penetration testing, SLAs) not yet proven.
- Governance Monitor at $499/mo → OBEXGATE at $50K is 100x leap. Missing mid-tier. Add ~$10K–$20K "Pro" tier.
- Framework Library standalone value is thin without delivery artifact (report, dashboard). Must bundle export.
- Missing: professional services line (15-30% of enterprise deals for implementation).
- No engineering changes needed in runtime/compliance/ for any pricing model. Gating is contractual (API key scope), not technical.

## Recommendation (deferred)

Ship Framework Library first (days, no new data). Then build Monitor UI (biggest wedge ROI). Don't touch OBEXGATE core. Add services line before first enterprise deal.

## Current Project State

- OBEXGATE Dashboard (`dashboard/`) exists with Stripe billing, 3 plan tiers coded
- SDKs exist on PyPI + npm, already free
- Framework cross-mappings exist as raw JSON (`context/governance/`), not productized
- Monitor backend library exists (`monitor/`), no customer-facing UI
- Plan tiers in code: Starter (1 workflow, observer), Pro (10 workflows), Enterprise (50 workflows)

## Open Questions

- Amelia's position on Niti Logic IP (PRISM + EVF) under multi-surface model
- Whether Governance Monitor violates feature-lock policy (P0/demo exemption needed)
- On-prem/sovereign deployment readiness for Tier D $750K
