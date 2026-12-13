# Skill Definition — Truth Boundary

Status: Canonical
Owner: InnerLight OS

---

## 1. Name

Truth Boundary

---

## 2. Scope

Constraint surface for validating claims against evidence.

---

## 3. Purpose

Define the constraint surface that separates honest, evidence-supported claims from inferred or unsupported assertions.

---

## 4. Input

A claim and the evidence set against which it is evaluated.

---

## 5. Output

A pass/fail determination with explicit findings identifying whether the claim is supported by real evidence or is inferred, unsupported, or false.

---

## 6. Invocation

Invoked by the system during validation and truth-checking stages, after QA has confirmed correctness.

Not user-invokable directly. The user does not call this skill. The system invokes it when claims require evidence-based confirmation.

---

## 7. Boundary

This skill does not:

- implement changes
- fix issues
- validate implementation correctness (that belongs to QA Tester)
- produce the evidence it evaluates against
- make implementation or architectural decisions
- package or deliver artifacts

---

## 8. Authority

- `canonical/governance/validation_layer_rules.md` — defines the validation layer this skill operates within
- `canonical/governance/command_skill_boundary.md` — defines what this skill is and is not
