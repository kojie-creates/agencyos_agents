---
title: "Probe Supabase table endpoints, not the /rest/v1/ root"
author: Felix
date: 2026-12-18
branch: main
id: l-b52b8374
scope: repo
status: active
src: agent
touches:
  - scripts/deploy-scoped-users.sh
---

## Decided
- Verify the Supabase data path with table endpoints (e.g. GET rest/v1/users?select=id&limit=1), not the bare /rest/v1/ root. Since the 2025 API-key migration the root answers 401 "Secret API key required" even with a fully valid sb_publishable_ key - that 401 is a red herring that cost a full debugging round pointing at a "truncated key".
## Tried and ruled out
- "Truncated paste" theory: the .env value was byte-identical to the dashboard Connect-dialog value (same length, string-equal), so the copy was never the problem.
- Legacy JWT anon key: genuinely invalid on this project (table endpoint returns 401 "Invalid API key"), consistent with JWT-based API keys being disabled; the repo correctly uses sb_publishable_ keys via runtime env.js.
## Watch out
- A probe script can silently substitute a placeholder and still report under a real label (one probe sent a literal 'x' and was logged as a legacy-key test); redact with a visible marker and print what was actually sent.
- Under the publishable (anon) role, users and pending_requests currently return [] (empty tables or RLS filtering) while evidence_items returns a row; UI writes (insert/update/delete) need RLS policies allowing the anon role or an authenticated flow.
