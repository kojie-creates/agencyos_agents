# Skill Definition — Regression Tracker

Status: Canonical
Owner: InnerLight OS

---

## 1. Name

Regression Tracker

---

## 2. Scope

Record of behavioral regressions across execution runs.

---

## 3. Purpose

Define the surface for recording and surfacing behavioral regressions observed across InnerLight execution runs.

---

## 4. Input

An observed behavioral output from an execution run, paired with the prior known-good state against which it is compared.

---

## 5. Output

A structured regression record identifying: the behavior observed, the run in which it occurred, and the prior state it deviates from.

---

## 6. Invocation

Invoked by the system when validation detects a behavioral change from a prior known-good state.

Not user-invokable directly. The user does not call this skill. The system invokes it when a regression is identified during the validation stage.

---

## 7. Boundary

This skill does not:

- fix regressions
- validate implementation correctness
- execute runtime logic
- determine whether a behavior is correct or incorrect
- route work items
- package or deliver artifacts

---

## 8. Authority

- `canonical/governance/validation_layer_rules.md` — defines the validation layer this skill operates within
- `canonical/governance/command_skill_boundary.md` — defines what this skill is and is not
