# Per-Customer Admission Policy Template -- Operational Reachability

**Document type:** Governance contract artifact
**Status:** Template
**Parent ticket:** WQ-UNI-3012-E
**Canonical reference:** `context/governance/operational_reachability_policy.md`
**Design authority:** `knowledge/wiki/design/operational_reachability.md`

---

## About This Document

This template is for **non-technical decision-makers**. You do not need to know how
the system works internally. Each question explains *why* it matters, in plain language.

If you get stuck, leave the field blank and ask your OBEXGATE contact.

---

## What We Are Figuring Out Together

Your AI system makes decisions. Some happen instantly, some take time.
Some decisions can be undone, some cannot. And sometimes your team can review
every decision, sometimes they get swamped.

This form figures out what the system should do when your team is swamped.
It protects you: no decision happens without the right safety net.

---

## 1. About Your Organisation

| Question | Your answer |
|----------|-------------|
| What is your organisation called? | |
| Who is the person in charge of oversight (name and email)? | |
| Who is the technical contact (name and email)? | |
| Where does the system run? (Tick one) | [ ] On your own computers  [ ] In a cloud provider you control  [ ] In a shared cloud  [ ] Combination |
| Roughly how many decisions per day will the system make? | |
| How often should this form be reviewed again? | [ ] Every 3 months  [ ] Every 6 months  [ ] Every year  [ ] Other: |

---

## 2. What Kinds of Decisions Will the System Make?

List each type of decision your AI will make. For each one, answer three
simple questions.

**Question A: Can you undo it if it goes wrong?**

- **Easily undone** — like showing a wrong product recommendation. Fix it and move on.
- **Partly undoable** — like approving a loan application. You can cancel it, but
  the customer already got notified and might be upset.
- **Cannot be undone** — like deleting a medical record or launching a product.
  Once done, it is done forever.

**Question B: How fast does it need to happen?**

- **Instant (under 1 second)** — like deciding what to show on a screen.
- **Fast (a few seconds to a minute)** — like flagging a customer inquiry for review.
- **Slow (more than a minute)** — like generating a weekly report.

**Question C: What should happen if your oversight team is too busy to check?**

- Let it happen but log it (you review later)
- Put it in a queue and wait
- Block it until someone has time

### Decision Register

| Decision type | Describe it in plain words | Can you undo it? | How fast? | If team is swamped? |
|---|---|---|---|---|
| *Example: Recommend product* | *Show customer items they might like* | *Easily undone* | *Instant* | *Let it happen, log it* |
| | | [ ] Easily undone [ ] Partly [ ] Cannot | [ ] Instant [ ] Fast [ ] Slow | [ ] Let happen [ ] Queue [ ] Block |
| | | [ ] Easily undone [ ] Partly [ ] Cannot | [ ] Instant [ ] Fast [ ] Slow | [ ] Let happen [ ] Queue [ ] Block |
| | | [ ] Easily undone [ ] Partly [ ] Cannot | [ ] Instant [ ] Fast [ ] Slow | [ ] Let happen [ ] Queue [ ] Block |
| | | [ ] Easily undone [ ] Partly [ ] Cannot | [ ] Instant [ ] Fast [ ] Slow | [ ] Let happen [ ] Queue [ ] Block |
| | | [ ] Easily undone [ ] Partly [ ] Cannot | [ ] Instant [ ] Fast [ ] Slow | [ ] Let happen [ ] Queue [ ] Block |
| | | [ ] Easily undone [ ] Partly [ ] Cannot | [ ] Instant [ ] Fast [ ] Slow | [ ] Let happen [ ] Queue [ ] Block |

Add more rows as needed. If you have more than 10 decision types, group similar
ones together.

---

## 3. How Many People Can Review Decisions?

For each speed category, tell us how many people are available to review.

### Instant decisions (under 1 second)

These happen too fast for a person to check each one. The system handles them
automatically with rules you set.

| Question | Your answer |
|----------|-------------|
| How many instant decisions per minute do you expect? | |
| Who reviews these after the fact? | |
| How often do they check the logs? | [ ] Daily [ ] Weekly [ ] Monthly |

### Fast decisions (a few seconds to a minute)

A person could check one, but not a flood of them.

| Question | Your answer |
|----------|-------------|
| How many people are available to review these? | |
| How long should a review take on average? | |
| What happens if the queue gets too long? | |

### Slow decisions (more than a minute)

These are the ones your team can review properly before they happen.

| Question | Your answer |
|----------|-------------|
| How many slow decisions per day? | |
| Is your team able to review every one? | [ ] Yes [ ] No [ ] Depends on volume |

---

## 4. Who Can Override a Blocked Decision?

Sometimes a decision gets blocked because the system is busy. Who should be
able to say "let it through anyway"?

Tick all that apply, and set limits.

| Role at your organisation | Can they override? | Limit per day |
|---|---|---|
| *Example: Shift supervisor* | *Yes* | *5 overrides* |
| | [ ] Yes [ ] No | |
| | [ ] Yes [ ] No | |
| | [ ] Yes [ ] No | |
| | [ ] Yes [ ] No | |
| | [ ] Yes [ ] No | |

**Important:** Some decisions cannot be overridden at all — specifically, the
kind that is both instant AND cannot be undone. These require pre-approval
before the system is turned on. Your OBEXGATE contact will walk through
these with you.

---

## 5. Service Commitments

What level of service does the oversight team commit to?

| Speed category | How fast will your team review? | Measurement window |
|---|---|---|
| **Instant** (under 1s) | *Example: 95 out of 100 within 950ms* | *Rolling 5 minutes* |
| | | |
| **Fast** (seconds to a minute) | | |
| **Slow** (more than a minute) | | |

---

## 6. Sign-Off

| Role | Name | Signature | Date |
|------|------|-----------|------|
| **Oversight lead (your side)** | | | |
| **Technical lead (your side)** | | | |
| **OBEXGATE Product Steward** | | | |
| **OBEXGATE Engineering review** | | | |

---

## Appendix: Quick Reference

*Filled in from your answers above after the form is complete.*

**Decision types registered:** [count]
**Highest override role:** [role]
**Review cadence:** [interval]

---

*Template version 1.1 -- WQ-UNI-3012-E. Rewritten 2026-04-27 for non-technical audiences.*
