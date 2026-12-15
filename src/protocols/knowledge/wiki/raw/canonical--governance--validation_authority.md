# Validation Authority

Status: Canonical
Owner: InnerLight OS
Purpose: Declare the validation layer as the terminal authority on implementation outcome and define the boundary between the support layer and the validation layer.

---

## 1. Name

Validation Authority

---

## 2. Scope

Authority and boundary rules governing the validation layer as the final decision point on whether an implementation is complete, correct, and truth-cleared.

This document does not define new validation processes. It declares where authority sits and what the support layer may not do once validation has produced a result.

---

## 3. Validation as Terminal Authority

The validation layer — QA Tester, Runtime Truth Keeper, and Distribution Packager when packaging is required — is the final authority on implementation outcome.

Rules:

- No upstream role may override, reverse, or reframe a validation result once it has been produced
- Engineering does not self-validate; it implements, reports blockers, and transfers to QA Tester
- If validation produces a failure, the item routes back through the declared path defined in `validation_layer_rules.md`
- The role that receives a routed failure is permitted to re-queue or re-route it — it is not permitted to reclassify the failure as a pass
- A validation result may only be changed by running a new validation cycle against a corrected implementation

---

## 4. Support Layer Validation Boundary

Support layer roles (Product Steward and Architect) operate before implementation begins. Their authority is bounded to framing, classification, and structural design.

Once an item has entered the validation layer:

- Support layer roles may not inject framing that reinterprets a validation result
- Support layer roles may not produce a new handoff packet that routes around QA Tester or Runtime Truth Keeper
- Support layer roles may not reclassify a blocked outcome as executed without triggering a new validation cycle

Permitted support layer behavior after a validation failure:

- Receiving the routed failure (Product Steward's normal receive-failure path)
- Re-queueing the item with corrected constraints or scope
- Producing a new handoff packet that routes the corrected item back to Engineering for a new implementation cycle, followed by a new validation cycle

The distinction: re-routing is permitted; overriding the verdict is prohibited.

---

## 5. Outcome Vocabulary Alignment

Validation outcomes in this system use the status vocabulary defined in `bridge_packet_schema.md` Section 4.

| Validation result | Status term | Meaning |
|---|---|---|
| Pass | `executed` | Implementation complete, truth-cleared, and ready for next stage |
| Fail | `blocked` | Implementation cannot proceed; specific failure must be resolved |

Rules:

- Validation roles must express outcomes using `executed` and `blocked`
- No new status terms outside this vocabulary may be introduced by any validation role
- Intermediate or partial status values are not permitted — each validation cycle produces exactly one of these two outcomes

---

## 6. What Validation Authority Is Not

- **Not a new validation layer** — this document declares boundary rules; it does not introduce new roles, new checks, or new processes
- **Not a duplicate truth engine** — Runtime Truth Keeper remains the single truth validation authority; this document does not establish a second one
- **Not an additional validation step** — the role chain sequence defined in `governance_router.md` Section 7 is unchanged
- **Not a runtime constraint** — this is a governance rule; it does not modify any runtime execution behavior or Python file
- **Not a prohibition on re-submission** — if Engineering resolves a failure, a new implementation cycle followed by a new validation cycle is the correct path; validation authority applies to verdicts already produced, not to future cycles

---

## 7. Authority

- `validation_layer_rules.md` — defines validation roles and their bounded scope
- `governance_router.md` — defines role chain sequence and pass/fail routing rules
- `bridge_packet_schema.md` — defines `blocked` and `executed` status vocabulary
