# Getting Started — Orin Services

Two independent stacks share this repository. Start only what you need.

---

## Stack 1 — InnerLight Runtime

The core product. A FastAPI backend wired to the InnerLight governance engine, with a React frontend.

### Prerequisites

```bash
# Python dependencies (from project root)
pip install -r server/requirements.txt

# Node dependencies (for the React UI)
cd ui && npm install
```

Required environment variables:

| Variable | Required | Default | Notes |
|----------|----------|---------|-------|
| `ANTHROPIC_API_KEY` | Yes | — | Claude API key |
| `OPENAI_API_KEY` | Conditional | — | Required if using GPT host |
| `INNERLIGHT_HOST` | No | `claude` | `claude` \| `gpt` \| `grok` \| `gemini` \| `llama` |

### 1a. Backend — InnerLight Ingress Server

```bash
# From project root
python -m server.main
# or
uvicorn server.main:app --reload --port 8010
```

Runs on `http://localhost:8010`.

| Route | Description |
|-------|-------------|
| `GET /` | Minimal chat UI (inline HTML) |
| `POST /chat` | Route a user turn through InnerLight |
| `GET /healthz` | Health check |
| `GET /agents` | List active agents |
| `PATCH /agents/{id}` | Update agent settings |
| `GET /sessions` | List resolved sessions |

### 1b. Frontend — React UI (development)

```bash
cd ui && npm run dev
```

Runs on `http://localhost:5173`. Proxies all API calls to the backend at port 8010. The backend must be running first.

### 1c. Frontend — Production build

```bash
cd ui && npm run build
```

Outputs to `ui/dist/`. The ingress server at port 8010 serves this automatically — no separate static server needed.

### 1d. CLI Entry Point

```bash
python innerlight_bootstrap.py "/help"
python innerlight_bootstrap.py --host gpt "/runtime"
python innerlight_bootstrap.py "hello there"
```

---

## Stack 2 — Governance Monitor

Standalone monitoring product. No dependency on Stack 1. Python stdlib only.

### 2a. Onboarding — Create an Org

```bash
python -m monitor.onboard --name "Acme Corp"
```

Prints your `org_id` and API key **once**. Save both — the key cannot be retrieved again.

```
------------------------------------------------------------
  org_id  : a1b2c3d4-...
  api_key  : ilk_a1b2c3d4e5f6...
------------------------------------------------------------
  Save this key — it will not be shown again.
------------------------------------------------------------
```

### 2b. Dashboard — Local

```bash
python -m dashboard.server
```

Runs on `http://localhost:7070`. Enter your API key when prompted — stored in `localStorage`, only needed once per browser.

The dashboard shows:
- **Header** — org name, plan badge (Starter / Pro / Enterprise), Disconnect link, and upgrade/billing buttons
- **Workflows tab** — all submitted workflows, each with a gap score pill and Delete button; Export PDF visible for Pro/Enterprise
- **Submit Workflow tab** — step-builder form; replaced with upgrade prompt when Starter trial ends

| Route | Auth | Description |
|-------|------|-------------|
| `GET /` | None | Dashboard HTML shell |
| `GET /api/monitor` | `X-API-Key` | Org-scoped baselines, gap taxonomy, plan status, and Starter quota |
| `POST /api/submit` | `X-API-Key` | Submit a workflow for audit |
| `GET /api/export?workflow=<name>` | `X-API-Key` | Download workflow audit as PDF (Pro/Enterprise only) |
| `DELETE /api/workflows/<name>` | `X-API-Key` | Delete a workflow and free its slot |
| `POST /api/checkout` | `X-API-Key` | Create a Stripe Checkout session → returns `{checkout_url}` |
| `POST /api/upgrade` | `X-API-Key` | Modify existing Stripe subscription mid-cycle (Pro → Enterprise) |
| `POST /api/billing-portal` | `X-API-Key` | Create a Stripe Billing Portal session → returns `{portal_url}` |
| `POST /api/stripe-webhook` | Stripe-Signature | Receive Stripe events; verifies signature before processing |

> **Note:** Always restart the dashboard server after updating code. Multiple running instances on port 7070 will cause stale responses.

### 2c. Dashboard — Public (with Cloudflare Tunnel)

```bash
# Install cloudflared (once)
winget install --id Cloudflare.cloudflared

# Launch dashboard + tunnel together
python tools/start_dashboard.py
```

Prints a public `https://*.trycloudflare.com` URL. Share the URL and the client's API key. Press `Ctrl+C` to shut down both processes.

If cloudflared is installed but not on PATH, the script finds it automatically at `C:\Program Files (x86)\cloudflared\cloudflared.exe`.

URL changes on every restart. For a stable URL, see the [deployment guide](wq-222-deployment-guide.md).

---

## Stack 3 — MCP Server

Exposes InnerLight as MCP tools for external agent orchestration.

```bash
pip install fastmcp
python innerlight_mcp.py
# or
python innerlight_mcp.py --host 127.0.0.1 --port 8000 --runtime-root /path/to/Orin
```

Runs on `http://localhost:8000` (SSE transport).

---

## Plan Tiers

Every org starts on **Starter** (free). Paid tiers unlock more workflows, PDF export, and regression alerts.

| | Starter | Pro | Enterprise |
|---|---|---|---|
| Price | $0 | $499/mo | $2,500/mo |
| Workflow slots | 1 | 10 | 50 |
| Trial limit | 5 submissions · 30 days | — | — |
| Governance gap scoring | Yes | Yes | Yes |
| Dashboard access | Yes | Yes | Yes |
| Export PDF | No | Yes | Yes |
| Regression alert webhooks | No | Yes | Yes |
| Billing webhook on plan change | If configured | If configured | If configured |

### Starter trial limits

New orgs have **5 total submissions** and **30 days** to evaluate — whichever runs out first. After the trial ends:
- Existing audit results remain visible (read-only)
- New submissions are blocked until the org upgrades
- The Submit Workflow tab is replaced with an upgrade prompt

The 5-submission count is all-time and never resets — deleting a workflow and resubmitting counts toward the cap. This prevents cycling through an entire portfolio for free.

### Upgrading via the dashboard

Click **Upgrade to Pro** or **Upgrade to Enterprise** in the dashboard header. This opens a Stripe Checkout page. The tier flips only after Stripe confirms payment — no manual steps needed.

Pro orgs can upgrade to Enterprise mid-cycle from the same button. Stripe handles the prorated charge automatically.

### Managing billing

Pro and Enterprise orgs see a **Manage billing** link in the header. This opens the Stripe Billing Portal for:
- Cancelling a subscription (access retained until the billing period ends)
- Updating a payment method
- Viewing invoices

On cancellation, the dashboard shows a banner with the expiry date. When the period ends, the org downgrades to Starter automatically.

### Upgrading an org manually (CLI / admin)

```python
import sys; sys.path.insert(0, ".")
from monitor.org import set_plan
from monitor.schema import PlanTier

set_plan("paste-org-id-here", PlanTier.PRO)          # upgrade to Pro (10 slots)
set_plan("paste-org-id-here", PlanTier.ENTERPRISE)   # upgrade to Enterprise (50 slots)
set_plan("paste-org-id-here", PlanTier.STARTER)      # downgrade to Starter (1 slot)
```

On downgrade, workflows beyond the new ceiling become inert but are not deleted. A new 30-day Starter window opens; the submission count is not reset.

### Recycling the Starter slot

Starter orgs have one workflow slot. Delete the existing workflow to free it, then submit a new one. Note: the deletion does not reset the submission counter.

From the dashboard: click **Delete** on the workflow card and confirm.

From the API:

```bash
curl -X DELETE http://localhost:7070/api/workflows/<workflow-name> \
  -H "X-API-Key: ilk_..."
```

### Stripe environment variables

Required to enable paid tier upgrades. Set these before starting the dashboard server:

```bash
export STRIPE_SECRET_KEY=sk_live_...         # or sk_test_... for testing
export STRIPE_WEBHOOK_SECRET=whsec_...       # from Stripe dashboard → Webhooks
export STRIPE_PRICE_PRO=price_...            # Stripe Price ID for the Pro plan
export STRIPE_PRICE_ENTERPRISE=price_...     # Stripe Price ID for the Enterprise plan

python -m dashboard.server
```

On Windows (PowerShell):

```powershell
$env:STRIPE_SECRET_KEY="sk_live_..."
$env:STRIPE_WEBHOOK_SECRET="whsec_..."
$env:STRIPE_PRICE_PRO="price_..."
$env:STRIPE_PRICE_ENTERPRISE="price_..."

python -m dashboard.server
```

| Variable | Where to find it |
|---|---|
| `STRIPE_SECRET_KEY` | Stripe dashboard → Developers → API keys |
| `STRIPE_WEBHOOK_SECRET` | Stripe dashboard → Developers → Webhooks → your endpoint → Signing secret |
| `STRIPE_PRICE_PRO` | Stripe dashboard → Products → Pro plan → Price ID |
| `STRIPE_PRICE_ENTERPRISE` | Stripe dashboard → Products → Enterprise plan → Price ID |

For local webhook testing (Stripe CLI forwards Stripe events to your local server):

```bash
stripe listen --forward-to localhost:7070/api/stripe-webhook
# prints a whsec_... value — use it as STRIPE_WEBHOOK_SECRET during local testing
```

If these variables are not set, the dashboard runs normally but checkout buttons return a 500 error.

### Billing webhook (outbound)

Set `billing_webhook_url` in `runtime_state/monitor/orgs.json` to receive an outbound POST on every plan change:

```json
{ "org_id": "...", "billing_webhook_url": "https://your-endpoint.com/hook", ... }
```

Delivery: at-least-once, 3 retries, 5s timeout.

---

## Client Testing Walkthrough

End-to-end flow from zero to a live dashboard a client can view.

### Step 1 — Create the client's org

```bash
python -m monitor.onboard --name "Acme Corp"
```

Save the printed API key — it is shown once only.

### Step 2 — Submit a sample workflow

Use the ready-made script:

```bash
# Single org — auto-detected
python tools/submit_sample.py

# Multiple orgs — specify by API key
python tools/submit_sample.py --org-key ilk_...
```

`tools/submit_sample.py` submits a 3-step credit decision workflow with intentional gaps. Output:

```
Org:          Acme Corp
Workflow:     customer-credit-decision
Gaps found:   2
Regression:   False
Summary:      2 governance gap(s) found across 3 step(s).
```

The baseline is saved. Run again after changing a step to simulate regression.

**To describe a real client workflow instead**, edit the steps in `tools/submit_sample.py` or submit directly from the **Submit Workflow** tab in the dashboard — no Python required.

### Step 3 — Open the dashboard

```bash
python -m dashboard.server
```

Navigate to `http://localhost:7070`. Enter the API key when prompted.

Each workflow card shows:
- Workflow name with gap score pill inline (green / amber / red)
- **Export PDF** button — downloads a client-ready audit report (Pro/Enterprise only)
- **Delete** button — removes the workflow and frees the slot

**Gap weight colour coding:**
- Green (≤ 0.20) — low risk
- Amber (≤ 0.50) — moderate risk
- Red (> 0.50) — high risk

### Step 4 — Share with the client (public URL)

```bash
python tools/start_dashboard.py
```

Prints a public HTTPS URL. Send the client:
1. The URL
2. Their API key (`ilk_...` from Step 1)

They open the URL, enter the key, and see only their org's data with the company name shown in the header.

### Step 5 — Export a PDF report

Click **Export PDF** on any workflow card. The download contains:
- Org name, workflow name, assessment date
- Gap scores and descriptions
- Ranked recommendations in plain language

Or export from the CLI:

```bash
python -m audit.export_cli --workflow-file workflow.json --org-key ilk_... --output report.pdf
```

Where `workflow.json` is the same JSON format the Submit Workflow form sends.

### Step 6 — Demonstrate regression detection (optional)

Submit the same workflow a second time with a step degraded to show the regression alert in action:

```python
# Change step s3 in submit_sample.py to introduce a new gap:
verification_method=VerificationMethod.UNKNOWN,
handoff_type=HandoffType.UNKNOWN,
authority_binding=None,
```

Second run output:

```
3 governance gap(s) found across 3 step(s). Regression detected: 1 new gap(s).
```

The dashboard updates immediately on next refresh.

### Example workflow — customer credit decision

The sample script (`tools/submit_sample.py`) models a 3-step automated credit scoring pipeline. Use it as a template when describing a real workflow.

**Workflow:** `customer-credit-decision`
**Description:** Automated credit scoring and approval pipeline

| # | Step | Input source | Verification | Handoff | Authority binding | Gaps |
|---|------|-------------|--------------|---------|-------------------|------|
| s1 | Ingest application data | `human_provided` | `automated_check` | `automated` | `data-ingestion-service` | None |
| s2 | Score application | `prior_step` | `none` | `implicit` | *(none)* | Unverified output, implicit handoff, assumed authority |
| s3 | Approve or decline | `prior_step` | `human_review` | `documented` | `credit-policy-v2` | None |

**Why s2 has gaps:**
- `verification_method: none` — the ML model's output is passed forward without any check
- `handoff_type: implicit` — the score is consumed by the decision engine without a declared interface
- `authority_binding: None` — no role or policy owns the scoring decision → flags "Assumed Authority"

**Expected output:**

```
Org:          Acme Corp
Workflow:     customer-credit-decision
Gaps found:   2
Regression:   False
Summary:      2 governance gap(s) found across 3 step(s).
```

> Gap count is 2 (not 3) because the gap taxonomy deduplicates overlapping signals — `none` and `implicit` together produce two distinct gap labels, not three.

**As a dashboard form submission (JSON equivalent):**

```json
{
  "workflow_name": "customer-credit-decision",
  "description": "Automated credit scoring and approval pipeline",
  "steps": [
    {
      "step_id": "s1",
      "step_name": "Ingest application data",
      "input_source": "human_provided",
      "input_fields": "applicant_name, income, credit_score",
      "transformation": "Validate and normalise applicant fields",
      "output_fields": "validated_application",
      "output_consumer": "scoring_model",
      "verification_method": "automated_check",
      "handoff_type": "automated",
      "authority_binding": "data-ingestion-service"
    },
    {
      "step_id": "s2",
      "step_name": "Score application",
      "input_source": "prior_step",
      "input_fields": "validated_application",
      "transformation": "ML model produces risk score 0-100",
      "output_fields": "risk_score",
      "output_consumer": "decision_engine",
      "verification_method": "none",
      "handoff_type": "implicit",
      "authority_binding": null
    },
    {
      "step_id": "s3",
      "step_name": "Approve or decline",
      "input_source": "prior_step",
      "input_fields": "risk_score",
      "transformation": "Threshold rule: score >= 60 approved",
      "output_fields": "decision, reason",
      "output_consumer": "notification_service",
      "verification_method": "human_review",
      "handoff_type": "documented",
      "authority_binding": "credit-policy-v2"
    }
  ]
}
```

### Workflow field reference

**`input_source`** — where does this step's data come from?

| Value | Meaning |
|-------|---------|
| `human_provided` | A person entered or uploaded it |
| `system_generated` | An automated system produced it |
| `external_feed` | Ingested from an external API or data stream |
| `prior_step` | Output of a previous step in this workflow |
| `unknown` | Not documented — flags a gap |

**`verification_method`** — how is this step's output checked?

| Value | Meaning |
|-------|---------|
| `automated_check` | Code or rules validate the output |
| `human_review` | A person reviews before it proceeds |
| `cross_reference` | Compared against an authoritative source |
| `none` | Not checked — flags a gap |
| `unknown` | Not documented — flags a gap |

**`handoff_type`** — how does output pass to the next step?

| Value | Meaning |
|-------|---------|
| `documented` | Written interface or contract |
| `automated` | Code-to-code with no human touch |
| `manual` | A person carries it forward |
| `implicit` | Assumed, not declared — flags a gap |
| `unknown` | Not documented — flags a gap |

**`authority_binding`** — name the role, policy, or system that owns this step's decision. `None` flags an "Assumed Authority" gap.

---

## Internal Tools

### Wiki Server

```bash
python knowledge/wiki/serve.py
```

Runs on `http://localhost:7771`. Renders markdown files under `knowledge/wiki/` with navigation and authority badges.

---

## Port Reference

| Port | Service | Command |
|------|---------|---------|
| 5173 | React UI (dev) | `cd ui && npm run dev` |
| 7070 | Governance Monitor | `python -m dashboard.server` |
| 7771 | Wiki | `python knowledge/wiki/serve.py` |
| 8000 | MCP Server | `python innerlight_mcp.py` |
| 8010 | InnerLight Ingress | `python -m server.main` |

---

## Typical Start Sequences

**Developing InnerLight:**
```bash
# Terminal 1
python -m server.main

# Terminal 2
cd ui && npm run dev
```

**Running the monitoring dashboard locally:**
```bash
python -m monitor.onboard --name "My Org"   # first time only
python -m dashboard.server
```

**Sharing the dashboard with a customer:**
```bash
python tools/start_dashboard.py
```
