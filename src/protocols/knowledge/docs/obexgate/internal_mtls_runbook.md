# OBEXGATE Internal mTLS Runbook (WQ-UNI-3039)

**Scope:** the dashboard<->FastAPI :8010 internal hop. Layered with the
HMAC service-trust token (`X-Service-Trust`) per architect design §3.

**Authority:** architect design `team/handoffs/WQ-UNI-3039_architect_design.md` §6 constraint #9 + §6a deployment guidance.

---

## Cert provisioning

Single internal CA per deployment issues two certs:

- `dashboard-client.pem` — presented by the dashboard process.
- `fastapi-server.pem` — presented by FastAPI :8010.

CN/SAN convention:
- `svc-dashboard.<deployment>.internal`
- `svc-fastapi.<deployment>.internal`

### Dev / co-located

`scripts/start-dev-evf.sh` exports a fixed `EVF_UPLOAD_TRUST_SECRET`
default. mTLS is **optional** in dev (loopback bind); the dashboard
falls back to plain HTTP when the four `OBEXGATE_*` env vars are unset.

### Prod on-prem (IDA MVP)

Customer ops generates the CA in their HSM/KMS. Certs delivered to
`/etc/obexgate/mtls/` with mode `0400`, owned by the service user.

### Prod sovereign cloud

Same as on-prem; cert material provisioned via the sovereign cloud's
secret manager. Trust-secret distribution uses the same secret manager;
no plaintext secrets in process env beyond the bootstrap token.

---

## Rotation

### HMAC trust secret (two-phase)

```
EVF_UPLOAD_TRUST_SECRET=<new>,<current>
```

1. Deploy dashboard + FastAPI with `<new>,<current>`. Verify side accepts both; mint side uses `<new>`.
2. On the next deploy, drop `<current>`.

The verify branch records `secret_index` (0=current, 1=previous) on every
successful auth-audit row so the rotation completion can be observed.

### mTLS certs

Recommended interval: 90 days.

1. Issue new server cert -> reload FastAPI (graceful).
2. Issue new client cert -> reload dashboard.
3. Old certs remain valid until expiry; CA bundle accepts both during
   the overlap window.

### CA compromise

Re-issue CA + both certs + force restart of both services. Total-
compromise recovery; this is intentionally manual for MVP — dynamic
CA pinning is out of scope.

---

## Single-worker uvicorn constraint

Per architect design §6 #6 the FastAPI :8010 process MUST run
`--workers 1` in production until a shared nonce store (Redis / sqlite
/ postgres) is introduced.

The replay defence is a per-process LRU; multi-worker would silently
admit replay across workers within the 60s clock window. Storage-layer
object-key UUID remains the backstop, but the auth-layer guarantee
relies on single-worker.

Cut a follow-up ticket the moment horizontal scale is needed.

---

## Error codes (failure_reason -> HTTP status)

All emitted into `_auth_audit` rows with `auth_method=service_trust`:

| failure_reason          | status | meaning                                    |
|-------------------------|--------|--------------------------------------------|
| `invalid_trust_token`   | 401    | HMAC fails or token malformed              |
| `expired_trust_token`   | 401    | timestamp outside +/- 60s                  |
| `replayed_nonce`        | 401    | nonce already in process LRU               |
| `unknown_org`           | 401    | `monitor.org.get_org` returns None         |
| `org_id_mismatch`       | 401    | `X-Original-Org-Id` != HMAC payload org_id |
| `scope_denied`          | 403    | token scope != required scope              |
| `ambiguous_credential`  | 401    | trust token co-present with X-API-Key/Bearer |
| `mtls_required`         | 502    | TLS handshake rejected (dashboard side)    |
| `mtls_invalid_client`   | 502    | client cert not trusted (dashboard side)   |

The dashboard maps mTLS handshake errors (`ssl.SSLError`, raw or wrapped
in `urllib.error.URLError`) to `502 ERR_MTLS_REQUIRED`.

---

## Observability

Both services log:

- cert subject CN on every successful mTLS handshake (sampled),
- `mtls_required` / `mtls_invalid_client` failures with cert subject (where parseable),
- `auth_method=service_trust`, `asserted_org_id`, `secret_index`, `failure_reason` on every trust-token verify outcome.

These flow into the same audit channel as legacy X-API-Key outcomes.

---

## Phase-1 migration

Both paths are accepted on the FastAPI verify side: the new trust-token
branch (when `X-Service-Trust` is present) AND the legacy X-API-Key
branch (including the `_EVF_UPLOAD_INTERNAL_KEY` loopback key).

When `EVF_UPLOAD_TRUST_SECRET` is unset, the dashboard falls back to
forwarding the legacy loopback key so a partial deploy cannot break the
dev-loop.

Phase-2 cleanup (legacy-key removal) is tracked in a separate follow-up
ticket per architect design §5 step 3.
