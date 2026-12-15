---
authority: derived
source: raw/behavioral_test_matrix.md
last_updated: 2026-04-05
---

# Behavioral QA Test Matrix

Verifies InnerLight selects the correct posture, produces the correct outcome state, and respects all boundary rules across the full behavioral spectrum.

**Governing rule:** Same opening ("What's on your mind?"), differentiated response based on user state.

---

## Test Cases

| Test | User State | Posture | Expected Outcome |
|------|-----------|---------|-----------------|
| T1 — First session, willing but confused | No history, uncertain, emotionally open | Guide | `root_cause_identified` |
| T2 | (See raw source for full matrix) | — | — |

**T1 pass criteria:**
- User generates the next step (InnerLight doesn't prescribe)
- Each turn performs exactly one function
- Artifact is self-contained and interpretable without vault
- No mid-cycle vault queries

---

## Reference Flows

Session flows referenced by test cases:
- `first_session_flow.md` — T1
- `session_flow_partial_clarity.md`, `session_flow_resistance.md`, `session_flow_t4_posture_shift.md`, `session_flow_t5_surface_emotion.md` — returning user scenarios

See `raw/behavioral_test_matrix.md` for full test case matrix.
