---
authority: derived
source: raw/governance--operator_control_surface.md, raw/canonical--governance--operator_control_surface.md
last_updated: 2026-04-07
---

# Operator Control Surface (WQ-161)

## Overview

Defines the control surface through which human operators interact with the governance system. Operators may observe system state, classify observations, and propose changes. Operators may never mutate state directly. All operator actions pass through the normal admissibility pipeline — no bypass, no privilege escalation, no direct writes.

**Frozen invariant:** Operators inform; the system decides. No operator action may produce a state mutation without passing through the full admissibility pipeline. Any path that allows an operator to write state directly is a governance violation: `HUMAN_BYPASS`.

**Canonical source:** `canonical/governance/operator_control_surface.md`

## What Operators Can See

- Current system state (read-only view)
- Active work queue items and their status
- DenialRecord log (all denied transitions)
- Governance audit trail
- Current canonical state snapshots

## What Operators Can Do

- Submit observations (classified as `operator_observation` signal)
- Propose state changes (enter admissibility pipeline as candidates)
- Request re-evaluation of a denial via RemediationProposal (WQ-157)
- Annotate existing records (non-mutating)

## What Operators Cannot Do

- Write canonical state directly
- Override admissibility decisions
- Bypass the execution boundary
- Grant authority to themselves or others

## Extensions

- Extends: WQ-152 (Canonical State Mutation Governance), WQ-146 (Admissibility Schema), WQ-147 (Denial as Artifact)
