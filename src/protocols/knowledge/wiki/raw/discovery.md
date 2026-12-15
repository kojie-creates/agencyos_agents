# Discovery — Shadow AI Agents

## What this is

A scan surface that discovers ungoverned AI agents across your cloud providers and configuration repositories. The Discovery layer probes environments (AWS, Azure, GCP) and parses infrastructure-as-code (Terraform, Helm, Ansible, CloudFormation) to find AI agents that are operating outside governance. Each discovered agent is classified by risk level, and HIGH/CRITICAL findings are fed into the Witness registration pipeline.

## How to get here

Click **Discovery** in the left navigation menu.

## Key terms explained

- **Shadow AI agent** — An AI agent operating in your environment that has not been registered with the governance system and has no policy guardrails applied.
- **Scan** — A point-in-time probe that searches configured cloud providers and config repositories for ungoverned agents.
- **Risk level** — A classification (CRITICAL, HIGH, MEDIUM, LOW) assigned by the risk classifier based on the agent's capabilities, data access, and permissions.
- **Witness bridge** — The pipeline that promotes discovered agents into the Witness registration system so they can be governed.
- **PRISM report** — An actionable report in PRISM format summarising scan findings.
- **Recommended controls** — Suggested policy guardrails for each discovered agent (e.g. rate limiting, data access scoping, human-in-the-loop).

## Steps

### Run a scan

1. Open the **Discovery** page. The main section shows a **Run scan** button and the **Live Discovery Feed**.

2. Click **Run scan** to start a scan of the default environment. The button shows "Scanning…" while the scan is in progress.

3. Scan results arrive in real time via the SSE stream. Each discovered agent appears as a card in the **Live Discovery Feed**:
   - **Agent name** — the discovered agent's identifier (left side)
   - **Risk level** — CRITICAL, HIGH, MEDIUM, or LOW (right side)
   - **Agent ID** — the unique agent identifier
   - **Environment** — which environment the agent was found in
   - **Recommended controls** — suggested guardrails

4. New findings appear at the top. The feed keeps the most recent 100 events.

### Handle scan errors

If the scan fails, an error message appears below the button: "scan failed: HTTP {status}" or "scan failed: {message}". Try again or contact your administrator if it persists.

### Understand the modules

The **Modules** section lists the six subsystems:

- **cloud_providers** — AWS, Azure, GCP scanners
- **config_parsers** — Terraform, Helm, Ansible, CloudFormation parsers
- **risk_classifier** — Scores discovered agents by risk
- **witness_bridge** — Emits `shadow_agent.discovered` events to the Witness pipeline
- **report_generator** — Generates PRISM-format actionable reports
- **activation/intake** — Practitioner-confirmed activation workflow

## If something goes wrong

**Scan button does nothing**
Check your browser console for network errors. The scan endpoint requires authentication — make sure you are logged in.

**No results after scanning**
No ungoverned agents were found in the scanned environment. If you expect results, verify that the Discovery scanners are configured for your cloud providers.

**Error: HTTP 500**
The scan backend may be unavailable. Try again. If it persists, contact your administrator.

**Expected agent not discovered**
The agent may be in an environment that is not yet scanned, or its configuration pattern is not matched by the current config parsers.
