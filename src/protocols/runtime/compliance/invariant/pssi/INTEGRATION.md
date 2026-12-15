# PSSI → Assess Gateway Integration Pattern
# OBEXGATE WQ-UNI-403 Phase 1 — Deliverable 3
# Version: 1.0

## Overview

PSSI (Pre-Symbolic Signal Interface) is a pre-action middleware that captures
behavioural signals and derives a Decision Stability Index (DSI) used as an
advisory governance input in the Assess layer.

PSSI is **orthogonal** to EVF — it has no import dependency on EVF, and EVF
has no dependency on PSSI. Their only coupling is a shared schema type at the
Assess gateway boundary.

---

## Data Flow Diagram

```
[User Action Surface]
        |
        |  ← UI event hooks capture raw signals
        |     (hesitation_latency_ms, revision_count,
        |      revision_density, confidence_score)
        v
[PSSI — pre-action middleware]
  Module: runtime.compliance.invariant.pssi
  Function: derive_dsi(signal_vector) → DSIOutput
        |
        |  dsi_signal = { score, factors, latency_ms }
        |  (DSISignalForAssess schema — the ONLY shared coupling type)
        v
[Assess Layer Gateway]
  │
  │  Step 1: EVF runs regulatory compliance check
  │          (orthogonal — runs regardless of DSI)
  │          Module: runtime.compliance.invariant
  │          Output: EnforcementDecision (allow/block/etc.)
  │
  │  Step 2: DSI consulted post-EVF (advisory only)
  │          Option B adopted per architect guidance
  │          Module: runtime.compliance.invariant.pssi
  │          Input:  DSISignalForAssess
  │          Output: Monitoring/clarification action or no-op
  │
        |
        |  (EVF decision + DSI advisory action)
        v
[Enforce / InnerLight]
        |
[Explain / PRISM]
```

---

## Option Resolution

| Option | Description | Status |
|--------|-------------|--------|
| A: pre-EVF advisory | DSI gates before regulatory check | REJECTED — would give DSI blocking authority over regulatory compliance |
| B: post-EVF advisory | DSI informs consequence model after EVF decision | ADOPTED — EVF runs to completion; DSI enriches monitoring/clarification |

**Rationale**: EVF is the regulatory compliance gate and must run to completion
independent of decision stability signals. Regulatory compliance (EVF) is
orthogonal to decision stability (DSI). DSI advisory actions (clarification
prompt, elevated monitoring) do not override or block EVF decisions.

---

## Signal Schemas

### Raw Signal Vector (PSSI Capture → Derivation)

```python
{
    "hesitation_latency_ms": int,     # ms before submission
    "revision_count": int,            # number of edit operations
    "revision_density": float,        # edits per character typed
    "confidence_score": float,         # 0.0 – 1.0
}
```

### DSI Signal at Assess Gateway (Shared Coupling Type)

```python
DSISignalForAssess = {
    "score": float,        # DSI output 0.0 – 1.0
    "factors": list[str],  # which signals contributed
    "latency_ms": int,     # raw hesitation for audit
}
```

---

## Failure Modes

| Failure Mode | Condition | Response |
|---|---|---|
| DSI unavailable | PSSI capture hooks not yet deployed (WQ-UNI-402) or signal not provided | Assess gateway proceeds without DSI; log event; no blocking |
| DSI malformed | score out of [0.0, 1.0], missing fields | `validate_dsi_signal()` raises `ValueError`; Assess gateway applies `failure_mode` policy |
| DSI derivation error | Exception in `derive_dsi()` | Catch at call site; emit warning; treat as DSI unavailable |
| Assess gateway unreachable | Network/infra failure | Assess gateway fails closed on its own obligations; PSSI has no hard dependency |

### Failure Mode Policy

The `failure_mode` field in `PSSIAssessGatewayContract` controls the response
to DSI unavailability:

- `"clarification_prompt"` — request clarification from user before proceeding
- `"elevated_monitoring"` — proceed but flag for elevated monitoring
- `"log_and_continue"` — proceed, log the absence of DSI
- `"block"` — hard block (NOT recommended; defeats advisory nature)

Default: `"clarification_prompt"`

---

## Noise Handling

PSSI signals can be noisy. The following thresholds define acceptable ranges:

| Signal | Acceptable Range | Notes |
|---|---|---|
| `hesitation_latency_ms` | 0 – 300,000 ms (5 min) | Values above 300 s are capped at 300 s to prevent abuse |
| `revision_count` | 0 – 1,000 | Values above 1,000 are capped at 1,000 |
| `revision_density` | 0.0 – 10.0 edits/char | Values above 10.0 are treated as 10.0 |
| `confidence_score` | 0.0 – 1.0 | Values outside range are clamped at construction |

### DSI Score Ranges and Actions

| DSI Score | Interpretation | Advisory Action |
|---|---|---|
| 0.8 – 1.0 | High stability | No action |
| 0.4 – 0.8 | Normal | No action |
| 0.2 – 0.4 | Low stability | Elevated monitoring triggered |
| 0.0 – 0.2 | Critical instability | Clarification prompt triggered |
| unavailable | — | Configurable (default: clarification prompt) |

---

## Shared Schema Coupling Point

PSSI and the Assess gateway share exactly **one** schema type:

```
DSISignalForAssess  (runtime.compliance.invariant.pssi.assess_gateway_schema)
```

This is the ONLY import dependency between PSSI and the Assess gateway.
PSSI does not import from EVF or any compliance module. EVF does not import
from PSSI. The Assess gateway imports `DSISignalForAssess` for type validation.

---

## Module Structure

```
runtime/compliance/invariant/pssi/
    __init__.py              — public exports
    dsi_derivation.py       — pure DSI transform (Phase 1)
    assess_gateway_schema.py — Assess gateway contract (Phase 1)
    capture.py             — PSSI capture hooks (Phase 2)  [NEW]
    INTEGRATION.md          — integration documentation (Phase 1)
```

---

## Phase Roadmap

| Phase | Status | Description |
|---|---|---|
| Phase 1 | **DONE** | DSI derivation, Assess gateway schema, integration doc |
| Phase 2 | **DONE** (WQ-UNI-405) | PSSI capture hooks / UI event instrumentation |
| Phase 3 | BLOCKED (WQ-UNI-406) | Persistent storage of DSI signals |

Phase 1 is self-contained and unblocked. Phase 2 adds the capture layer on top
of Phase 1's derivation function. Phase 3 adds persistent storage.

**Pre-condition for Phase 2 activation**: A written Legitimate Interests
Assessment (LIA) covering Art. 6(1)(f) three-part test must exist before
capture hooks go live.
