# 2026-05-05 — InnerLight / OBEXGATE Work Summary

**46 commits, all by felix montanez.**

---

## Performance Optimisation Batch

- Code splitting, N+1 query fixes, lazy initialisation, CI caching, pagination
- In-memory API cache on dashboard nav to eliminate loading flash
- Cross-session handoff doc committed

## CI & Infrastructure Fixes

- Resolved 14 CI failure root causes across 18 files
- Separated `requirements.lock` from `requirements-win.lock` (pywin32 isolation)
- Added `.env.example` config validation schema + CI gate (JW-009)
- Set real Supabase URL in test conftest to reduce flaky CI failures
- Resolved 3 Tier-1 gaps from John Willis review (lock file, static analysis, frontend CI)

## Risk Pipeline (WQ-UNI-498)

Full 8-task risk pipeline delivered:

| Task | Component |
|------|-----------|
| 1 | RiskSnapshotStore persistence layer with UPSERT |
| 2 | RiskLevel, RiskScore enums, singleton calculator factory |
| 3 | ResidualRiskCalculator with 4-factor weighting |
| 4 | DriftDetector with threshold comparison + staleness detection |
| 5 | RegulatoryLandscapeMonitor with registry diff |
| 6 | DashboardPipeline risk methods + HTTP router endpoints |
| 7 | EvidenceBundleExporter risk report injection |
| 8 | Integration test for full pipeline |

Includes re-enabled 19 ignored test files, stale assertion fixes.

## Mock Compliance Demonstrators (MOCK-BR series)

- MOCK-BR-001/002/003: CBOM, evidence packager, board dashboard
- MOCK-BR-004: Continuous assurance gap — residual risk measurement
- MOCK-JW-004: 19 re-enabled test files, UCL registry dedup
- Implementation reports, handoff docs, review artifacts committed

## PDFShift & Audit PDF Pipeline

- Built `obexgate-chrome-v1` shared PDF module (REQ-498-001 through 498-012)
- Added AUDIT DocType to chrome enum
- Audit HTML body builder for PDFShift pipeline
- Wired workflow_name/assessed_at/org_name into audit metadata
- Wired PDFShift export end-to-end, coverage mapper field fixes
- Added PDFSHIFT_API_KEY placeholder

## Governance Board Dashboard

- 4 new board pages: regulatory coverage, risk overview, drift alerts, regulatory changes
- Specific gap + control lists per framework detail page
- BoardLayout shell with nav routing
- OBEXGATE light-theme SVG logo update
- Navigation link and PDF export buttons
- 25 pages updated with PageHeader component and prose subtitles
- Compliance control inventory seeded with 88 real controls from catalog

## OBEXGATE Enforcement Primitives

- WQ-UNI-513 (WAL pattern) + WQ-UNI-514 (Arbiter inline validation)
- WQ-UNI-515: Cross-domain consistent snapshot for enforcement gate inputs
- Fallback to framework registry when manifest engine unavailable

## General Fixes

- Coverage data passed via navigation state, hook path fix
- X-API-Key added to audit bundle export
- Compliance stat cards centred, Supabase 3s timeout on collector
- Agent templates, skill configs, EVF engine updates, handoff docs
