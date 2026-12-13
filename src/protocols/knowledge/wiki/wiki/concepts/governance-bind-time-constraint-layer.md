---
authority: derived
source: raw/governance--bind_time_constraint_layer.md, raw/canonical--governance--bind_time_constraint_layer.md
last_updated: 2026-04-07
---

# Bind-Time Constraint Layer (WQ-145)

## Overview

Defines the bind-time constraint layer that enforces admissibility at the execution boundary. No admissibility proof means no execution. Applies across heterogeneous components — all host implementations (Claude, GPT, Grok, Gemini, Llama) pass through this layer. No host-specific code path bypasses these bind points.

**Canonical source:** `canonical/governance/bind_time_constraint_layer.md`

## Three Named Bind Points

### pre_routing
Start of every `route()` call — before signal resolution, before any dispatch path is entered. Governed by `AdmissibilityGate.evaluate_pre_routing(app_state)`.

### commit_boundary
The moment a resolved signal commits to a specific execution path. Governed by `AdmissibilityGate.evaluate_commit(app_state, resolved_signal, candidate_state)`.

### execution_boundary
The final gate before dispatch — after candidate formation, before execution token is issued. Governed by `AdmissibilityGate.evaluate_execution(app_state, candidate_state, execution_context)`.

## Execution Token

Issued only after `evaluate_execution()` returns `admissible`. No token = no dispatch. Token carries: `token_id`, `issued_at`, `bind_point`, `candidate_state_hash`, `expires_at`.

## Failure Behavior

All failures at all bind points: emit `DenialRecord` (WQ-147), block execution, record bind point and reason. No fallback execution. No degraded mode.

## Upstream/Downstream

- Downstream dependents: WQ-146 (Admissibility Schema), WQ-147 (Denial as Artifact)
