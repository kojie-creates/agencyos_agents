# Compliance Catalog

## What this is
A browsable library of all the compliance frameworks and regulations that OBEXGATE monitors, showing which ones are actively enforced, which are being observed, and which are on the roadmap.

## How to get here
Click **Compliance Catalog** in the left navigation menu.

## Key terms explained

- **Framework** — A compliance standard or law (e.g. EU AI Act, GDPR, FTC Act, LGPD). Each framework has one or more engines — individual rules or articles.
- **Engine** — A single rule or article within a framework (e.g. "Article 9 — Risk Management" within the EU AI Act).
- **Enforcement mode** — Whether OBEXGATE is currently enforcing a rule (blocking violations), observing it (logging only), or planning to support it in a future release.
- **Region** — The geographic jurisdiction a framework applies to (e.g. EU, US, Brazil, Canada, Australia, New Zealand, Singapore).
- **Category** — The type of regulation (e.g. AI Governance, Data Protection, Consumer Protection).

## Steps

### Browsing the catalog

1. **Region stat cards** — At the top of the page, a grid of clickable tiles shows each region (EU, US, Brazil, Canada, Australia, New Zealand, Singapore) with the number of enforcement engines active for that region. Click a tile to filter the catalog to that region. Clicking a selected tile again returns to "All".

2. **Summary bar** — Below the stat cards, a bar shows the total number of enforcement engines and the number of frameworks loaded.

3. **Search field** — A text input labelled with a search placeholder. It appears above the region filter buttons. Type a framework name to filter the list — only frameworks whose name matches the text you enter will be shown. The search works together with the region filter: both filters apply at the same time.

4. **Region filter buttons** — A row of smaller buttons ("All", "EU", "US", "Brazil", "Canada", "Australia", "New Zealand", "Singapore") shown alongside the search field. These provide the same region filtering as the stat cards above. A "Clear" link appears when a region other than "All" is active.

5. **Framework cards** — Each card represents one compliance framework. Each card shows the framework name, region badge, category, and a list of engines within it.

6. **Engine row** — Within each framework card, each engine (individual rule or article) is listed as a row. It shows the engine label or article number, and a badge indicating its enforcement mode.

### Viewing engine detail

7. **Clicking an engine row** — Opens a detail panel on the right side of the screen. The panel slides in from the right.

8. **Detail panel contents**:
   - **Region badge** and category at the top
   - **Framework name** and the specific engine/article label
   - **Enforcement mode badge** — whether this engine is Enforcing, Observer, or Roadmap
   - **Coverage section** — a description of what this engine covers
   - **Obligations Enforced section** — a bullet-point list of the specific obligations this engine checks for

9. **Close button (×)** — Closes the detail panel. You can also click anywhere outside the panel to close it.

## What the statuses mean

| Mode badge | Colour | Meaning |
|---|---|---|
| Enforce | Green | This rule is actively enforced. Violations will be blocked (in Enforce mode) or logged (in Observer mode). |
| Observer | Yellow/amber | This rule is being monitored and logged but not blocking actions yet. |
| Roadmap | Grey | This rule is planned for a future release. It is not yet active. |

| Region badge | Meaning |
|---|---|
| EU | Applies to organisations operating in the European Union. |
| US | Applies to organisations operating in the United States. |
| Brazil | Applies under Brazilian law (e.g. LGPD). |
| Canada | Applies under Canadian law (e.g. PIPEDA, Bill C-27). |
| Australia | Applies under Australian law. |
| New Zealand | Applies under New Zealand law. |
| Singapore | Applies under Singaporean law. |

## If something goes wrong

**Catalog does not load / shows an error**
Click the refresh button in your browser. If the error persists, contact your administrator — the compliance engine may need to be restarted.

**Detail panel does not appear when clicking an engine**
Try clicking directly on the engine row text. If the panel still does not appear, try refreshing the page.

**A framework you expected to see is not listed**
The framework may be on the Roadmap and not yet visible in your version of OBEXGATE, or it may be filtered out by the current region selection. Set the region filter to "All" and scroll through the full list.
