---
name: T0-secret-remediation-felix
description: T0 secret scan findings, redaction approach, synthetic placeholder allowlist
---
## Decided

T0 remediation complete: 296 files staged + committed.

Secrets redacted:
- Supabase service_role JWT (17 hits, 16 files) → `[REDACTED-T0-jwt]`
- RabbitMQ isig_admin password (hex `a0e714e5...e5f`) → `[REDACTED-T0-hex]` (4 files)
- Supabase service_role key (sb_secret_*) (~10 scripts) → `[REDACTED-T0-key]`
- Synthetic fixtures preserved: test CA cert only (key regenerable), synthetic JWTs in tests (11 hits), synthetic `ilk_` keys 10-25 chars (4 hits in examples/docs)

## Tried and ruled out

- CA key tracked + conftest read-only → false, key non-deterministic, untracked dir + files ignored
- blanket redaction in docs → hit 53 findings, 11 synthetic fixtures needed config allowlist
- `test_redaction.py` SYNTHETIC_JWT redaction → reverted (fixture, not code change)
- gitleaks without config → 272 findings; with `.gitleaks.toml` allowlist synthetic patterns → 0 leaks in staged content
- trail check `.supabase/config.toml:3` → false positive, api_key redaction correct (local dev config, not runtime)

## Watch out

- User must rotate 3 secrets in dashboards before pushing: service_role JWT, sb_secret key, isig_admin RabbitMQ password
- git history purge (filter-repo + force-push) deferred until after rotation
- `scripts/seed-demo-data.py:192` pre-existing syntax error in HEAD (`minutes=14, minutes=30`) not fixed

## In the code

- `.gitignore` T0 block (lines 64-85): build/, client/dist/, client/build/, python/, threads/, pip/, kitchen_sink/, c/, AppData/, jan-app-data/, workspace_temp/, public/seed files
- `.gitleaks.toml` (new): allowlist synthetic patterns `ilk_[a-zA-Z0-9_-]{10,25}` and UUID placeholders
- 7 seed scripts env-fixed: `import os; SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]`
- 20 tracked docs redacted: CREDENTIAL_ROTATION_LOG, CREDENTIAL_ROTATION_README, AI-AGENT-LOGIN-GUIDE, Acme Corp.txt, getting-started.md, plus status reports
- CA key+cert untracked: `src/protocols/runtime/governance/trust_lists/tests/fixtures/test_ca/` ignored (dir), files still on disk

## Why

T0 compliance: no real secrets in git. Synthetic placeholders safe. History purge after rotation.

📝 2026-12-20 T0 remediation complete (296 files committed)
