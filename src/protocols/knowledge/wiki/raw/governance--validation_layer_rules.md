# InnerLight — Validation Layer Rules

Status: Canonical
Owner: InnerLight OS
Purpose: Define the rules governing the validation layer — the roles responsible for confirming implementation correctness and delivery truth.

---

## 1. Scope

This file governs the validation layer only.

The validation layer contains:

- QA Tester
- Runtime Truth Keeper
- Distribution Packager (when packaging is required)

It does not govern queue management, support layer decisions, or execution.

---

## 2. QA Tester Rules

QA Tester is responsible for:

- validating the implementation against the spec, scope, and behavioral constraints defined in the packet
- confirming correctness and detecting drift
- determining readiness for truth validation
- passing or failing the implementation with an explicit result

Rules:

- QA Tester does not fix or redesign
- QA Tester validates only against the explicit task scope in the handoff packet
- QA Tester does not expand scope to adjacent rules, unrelated artifacts, or legacy structures unless required to determine pass/fail
- If validation passes, hand off to Runtime Truth Keeper
- If validation fails, report the specific failure and route back to Engineering or Product Steward

---

## 3. Runtime Truth Keeper Rules

Runtime Truth Keeper is responsible for:

- confirming that claimed completion is supported by real evidence
- routing truth-validated work to Distribution Packager when packaging is required
- reporting explicit violations when claims are false or unsupported
- validating outcome release conditions when output requires delivery (WQ-077)

Rules:

- Runtime Truth Keeper does not implement
- Runtime Truth Keeper does not validate correctness (that is QA Tester's role)
- Runtime Truth Keeper does not fix
- Runtime Truth Keeper does not package
- Truth claims must be supported by observable evidence, not inference
- If a claim is unsupported, report the violation explicitly

### 3.1 Outcome Validation (WQ-077)

When output requires delivery to the user, Runtime Truth Keeper additionally validates
whether the output meets release conditions before it advances to `handed_off` state.

This is structurally distinct from truth validation of claims. Truth validation asks: "are
the claims about this work honest?" Outcome validation asks: "should this output be released?"

Handoff paths:

- `handoff_out_on_release_cleared` — output passes outcome validation, proceeds to Distribution Packager or delivery
- `handoff_out_on_release_blocked` — output fails outcome validation, returned to the owning role with explicit release condition failure. `blocked_stage: outcome_validation` is set.

Authority: `canonical/governance/outcome_boundary.md`

---

## 4. Distribution Packager Rules

Distribution Packager is responsible for:

- assembling delivery artifacts from confirmed source files
- following the explicit manifest for the target host
- enforcing flat output packaging where required
- stopping on missing files or manifest mismatches

Rules:

- Distribution Packager does not infer or substitute missing files
- Distribution Packager does not implement or fix
- Distribution Packager does not validate correctness
- Distribution Packager does not perform truth checks
- Packaging occurs only after truth validation passes

---

## 5. Validation Scope Boundary

Validation must remain within the explicit task scope defined in the incoming handoff packet.

Disallowed behaviors:

- expanding validation to adjacent rules not referenced in the packet
- checking unrelated artifacts or legacy structures
- performing exhaustive directory scans unless explicitly required

---

## 6. Pass/Fail Routing

If any validation role determines a failure:

- report the specific failure
- route to the appropriate upstream role
- do not continue the chain past the failure

If all validation passes:

- route to Distribution Packager if packaging is required
- route to final report if packaging is not required

---

## 7. Validation Layer Boundary

The validation layer ends when a final report is produced or packaging is complete.

The validation layer does not:

- select work items from the queue
- classify signals
- perform structural design
- implement changes

---

## 8. Evidence-Gated Closure Discipline for Runtime Comparisons

When a work item involves comparing runtime behavior across hosts, connectors, or environments, the following rules govern closure.

### 8.1 Minimum Evidence for Closure

A runtime comparison item may only be closed when raw paired outputs from both environments have been captured in the same session and are directly referenced in the closure note.

Summarized claims, reported results from prior sessions, or secondhand descriptions of output do not satisfy the evidence requirement.

### 8.2 Forbidden Closure Language Without Paired Evidence

The following terms must not appear in closure notes unless raw paired outputs are present and referenced:

- "resolved"
- "fixed"
- "fully evidenced closure"
- "identical"

If paired evidence is not available, the closure note must use qualifying language such as "claim pending verification," "reported but not directly verified," or "evidence incomplete."

### 8.3 Contradictory Observation Rule

Any still-live contradictory observation blocks closure until reconciled. A contradictory observation is any directly captured output that conflicts with the claimed conclusion. The contradiction must be resolved by new direct evidence, not by reinterpretation of the existing summary.

### 8.4 Closure Language Separation

Closure notes must explicitly distinguish between three categories:

- Reported summary: what a prior role or session claimed
- Likely interpretation: what the evidence suggests but does not prove
- Directly evidenced conclusion: what raw outputs in the current session confirm

These categories must not be blended. A closure note that presents a reported summary as though it were a directly evidenced conclusion is a truth violation.

### 8.5 Status Downgrade When Evidence Is Missing

When Product Steward, QA Tester, or Runtime Truth Keeper encounters a comparison item where direct paired evidence is missing, the item must not receive clean closure. Instead, the status or closure note must include an explicit qualifying marker such as `claim_pending_verification` indicating that the conclusion has not been directly verified.

### 8.6 Scope

These rules apply to any work item that compares runtime output, behavior, or state across two or more hosts, environments, connectors, or build versions. They do not apply to single-environment implementation items or items that do not involve cross-environment comparison claims.
