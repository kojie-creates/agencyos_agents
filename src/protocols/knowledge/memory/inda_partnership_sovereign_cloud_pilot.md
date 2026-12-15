# InDA Partnership — Sovereign Cloud Pilot Model (2026-05-18)

## Status
Amelie has reached out to Lisa Pizzoni (InDA founder) for next meeting.
Previous engagement: strategic alignment confirmed — OBEXGATE is the
execution layer InDA needs. Next meeting moves from alignment to
structure.

## Lisa's key points (email 2026-05-18)
- OBEXGATE confirmed as execution layer for Aotearoa war room plan
- InDA is early-stage, no current funding
- Election year in NZ — timing matters (need iwi leader engagement
  within 1-2 months)
- Must test with synthetic data before any real Maori/iwi/hapu data
- Concern about US CLOUD Act implications if OBEXGATE used remotely
- Looking for staged partnership: synthetic-data pilot, deferred
  commercial, licensing, revenue-share, or certification-first
- Wants to discuss: financial needs, pilot structure, certification
  pathway, jurisdictional safeguards, partnership structure

## Structural answer: sovereign cloud pilot

The strongest model is OBEXGATE Local deployed on an NZ sovereign
cloud region (AWS NZ, Azure NZ North, Catalyst Cloud, etc.).
This avoids travel, hardware procurement, and on-site implementation
while preserving all structural guarantees:

- Data stays in NZ jurisdiction (cloud region physically in NZ)
- US CLOUD Act protection (data never leaves NZ)
- Tool proxy enforces permission gates locally
- Privacy boundary prevents surveillance leakage
- Same structural enforcement as on-premises deployment

Pilot costs: cloud infrastructure only (single VM/container,
3-4 weeks) — hundreds, not tens of thousands.

## Existing tickets

- WQ-AGENCY-023 (blocked, product_steward): IDA/Lisa Demo Script
  — on-prem MVP. Should be the vehicle for the pilot.
- WQ-UNI-3109 (stale 17d, product_steward): Roopa Patel medical
  app integration + InDA certification. Externally blocked —
  Roopa is bootstrapping and has not re-engaged.

## Recommended partnership model

Staged partnership adapted from project_inda_staged_commercial:

  1. Free — strategic alignment (complete)
  2. Paid design brief — scope the pilot
  3. Synthetic-data pilot on NZ sovereign cloud (3-4 weeks)
  4. Certification — iwi leader demonstration
  5. Full deployment — when InDA funding materializes

## Sources
- knowledge/memory/sovereignty_stack_framework.md (nodes 2+5+7)
- Local deployment: WQ-UNI-3298, 3302, 3306, 3307 (all closed)
- project_inda_staged_commercial_2026_05_14.md (MEMORY.md)
- This conversation: 2026-05-18 Codex + Kojie analysis
