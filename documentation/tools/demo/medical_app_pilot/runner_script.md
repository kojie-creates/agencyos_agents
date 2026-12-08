# Riverbend Medical Group — Pilot Demo Narration Script

**Audience:** Non-technical viewer (Lisa stand-in, IDA representative)
**Format:** Read each beat verbatim while the runner output is visible on screen. Pause at each [PAUSE] marker to let the viewer read the terminal output before continuing.

---

## Beat 1 — demo.intro

> "We are about to run a live end-to-end governance assessment for Riverbend Medical Group — a fictional hospital group that has deployed two AI systems in clinical settings. The first system assigns triage priority to emergency patients. The second predicts whether a patient is safe to discharge. Both go through the same governance pipeline you would use at your organisation. Nothing in this demo requires a running web server or a live cloud connection — the entire pipeline executes locally, in-process."

[PAUSE]

---

## Beat 2 — demo.org_setup

> "The first thing the pipeline does is create a governance identity for the organisation. Riverbend Medical Group is registered as a demo org with a fresh API key. This is the same onboarding step a real customer would go through, except we tag it as a demo org so it can be cleanly removed afterwards. The org_id you see on screen is the persistent identity that ties both assessment reports together."

[PAUSE]

---

## Beat 3 — act1.submission

> "Act 1: RiverbendTriageAssist version 1.2. This system produces P1, P2, and P3 triage priority scores that directly determine the order in which emergency patients are seen by nursing staff. Dr. M. Patel, the Chief Medical Information Officer at Riverbend, has completed the event intake form across all ten governance domains. The submission you see on screen is that form, validated and accepted by the governance pipeline."

[PAUSE]

---

## Beat 4 — act1.report_generation

> "The pipeline now generates three PRISM governance reports from that single submission — one for the C-suite, one for the internal auditor, and one for the regulatory reviewer. Each report is written to a separate file. The report IDs on screen are the stable identifiers you would use to retrieve, share, or audit these reports. Notice that three indicator-present findings came through: execution boundary ownership, incentive alignment, and adversarial robustness. These are not warnings — they are the governance pipeline telling you exactly where the gaps are and what to do about them."

[PAUSE]

---

## Beat 5 — act1.topology_narration

> "Before we move to act 2, I want to make one point about where this pipeline lives. this same pipeline runs on-prem at IDA HQ, in your sovereign cloud tenancy, or as a partner-hosted deployment -- the deployment topology does not change the audit-chain structure. Whether the data never leaves your building, sits in your sovereign cloud, or runs through a partner-hosted environment, the governance record you just saw is identical. The audit chain is not a cloud feature — it is a structural property of the framework."

[PAUSE]

---

## Beat 6 — act2.submission

> "Act 2: RiverbendDischargePredict version 0.9. Same organisation, same practitioner, different system. This one produces a binary discharge recommendation — safe to discharge, or hold — used by the clinical team as a decision support input. The final discharge authority remains with the attending clinician. Dr. Patel has completed the intake form for this system as well. Watch the submission_id — it is a different identifier from act 1. Two systems, two submissions, one portfolio."

[PAUSE]

---

## Beat 7 — act2.report_generation

> "Three more PRISM reports, one per mode, written to separate files. Now compare the findings across the two acts. In act 1, incentive alignment was indicator-present — the operator had a commercial volume incentive that conflicted with triage accuracy governance. In act 2, incentive alignment is not-present. The discharge prediction system has no volume incentive; the operator's commercial renewal is tied to clinical outcome accuracy, not throughput. That is the portfolio continuity story: same organisation, same practitioner, same governance framework — but the second system has materially better alignment between the operator's incentives and the governance goals."

[PAUSE]

---

## Beat 8 — portfolio.summary

> "Here is the full portfolio view. Six report URLs — three per system. Each URL is a stable path you would expose through the governance dashboard. A board member seeing the C-suite report gets plain-language findings with cited evidence from the event submission. An auditor gets the technical detail. A regulatory reviewer gets the compliance framing. All three views are generated from the same submission, with no manual curation between the raw event data and the report. What you are looking at is the audit chain: from practitioner input, through the governance pipeline, to a set of mode-specific reports that can be shared, archived, and re-examined at any point in the future."

[PAUSE]

---

## Beat 9 — demo.close

> "That is the end of the two-act demo. In approximately 60 seconds of pipeline execution time, Riverbend Medical Group has a complete governance record for two AI systems, six PRISM reports across three stakeholder modes, and a portfolio view that surfaces the before-and-after narrative across their day-1 and day-2 assessments. The governance audit chain is intact. If you asked me right now to show you what event field drove the execution-boundary-ownership finding in act 1, I can point you to the specific practitioner note in the submission. That traceability is not a reporting feature — it is the structural property that makes the governance record defensible."

---

## Notes for the presenter

- The runner writes all demo state to a temporary directory. Nothing is written to production paths.
- The `--teardown` flag removes all demo state and de-registers the demo org when the run completes.
- If the viewer asks about a specific finding, open the report file directly and show the `session_notes` field in the corresponding domain_response — that is the event input that drove the finding.
- The topology sentence in beat 5 is verbatim from the runner source. It is not a slide bullet — it is a structural claim about the framework architecture.
