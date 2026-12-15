# Adapter Propagation Contract
# WQ-101 — Enforce adapter propagation contract

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/entry/host_validation.py, canonical/adapters/generic_adapter.md,
            innerlight_mcp.py, runtime/router/host_router.py

---

## Purpose

Require explicit host and authority context on all adapter calls.
No process-level fallback. No ambient host resolution.
Invalid propagation blocked at runtime.

---

## 1. Required Context Fields

Every adapter call must carry:

```
AdapterCallContext:
  host:            string        # declared model_host from active host adapter
                                 # one of: "claude" | "gpt" | "grok" | "gemini" | "llama"
  surface:         string        # invocation surface — "mcp" for MCP tool calls
  authority_context: authority_context  # per WQ-095 authority_context_contract.md
```

All three fields are required on every adapter call. No field may be omitted,
defaulted silently, or resolved from process-level environment without explicit
caller declaration.

---

## 2. Host Propagation Rules

Derived from: canonical/adapters/generic_adapter.md § MCP Host Propagation Rule
Enforced by: runtime/entry/host_validation.py

```
propagation_rules:
  1. The caller must read model_host from its active host adapter and pass it
     explicitly as `host` on every MCP tool call.

  2. `host` must not be omitted on MCP surface calls.
     Omission → rejected: reason="host_required_for_mcp"

  3. `host` must be a value in VALID_HOSTS: {claude, gpt, grok, gemini, llama}
     Invalid value → rejected: reason="invalid_host"

  4. `host` must not be fabricated or inferred — it must come from the
     declared model_host of the active host adapter only.

  5. Process-level fallback (INNERLIGHT_SURFACE env var resolution without
     explicit caller declaration) is not a valid substitute for explicit host.

  6. On non-MCP surfaces: if host is absent, host_unspecified is allowed
     (non-blocking), but explicit host is preferred.
```

---

## 3. Validation Gate

runtime/entry/host_validation.py implements the gate. Gate logic (fixed order):

```
1. invalid_host_check
   condition: host_arg non-empty AND host_arg not in VALID_HOSTS
   result:    reject — reason="invalid_host"

2. mcp_host_required_check
   condition: surface == "mcp" AND host_arg is None or empty
   result:    reject — reason="host_required_for_mcp — host identity must be
              passed on every MCP call when a host adapter is active;
              do not rely on process-level fallback"

3. non_mcp_missing_host
   condition: surface != "mcp" AND host_arg is None or empty
   result:    allow — effective_host = "host_unspecified" (non-blocking)

4. valid_host_pass
   condition: host_arg non-empty AND host_arg in VALID_HOSTS
   result:    allow — effective_host = host_arg
```

---

## 4. Conformance Test Scope

Engineering must implement tests confirming:

```
conformance_tests:
  CT-001: MCP call with valid host → allowed (effective_host = host value)
  CT-002: MCP call with no host → rejected (host_required_for_mcp)
  CT-003: MCP call with invalid host string → rejected (invalid_host)
  CT-004: Non-MCP call with no host → allowed (host_unspecified)
  CT-005: Non-MCP call with valid host → allowed (effective_host = host value)
  CT-006: MCP call with host="host_unspecified" literal → rejected (invalid_host,
          not in VALID_HOSTS)
  CT-007: authority_context absent on adapter call → rejected (missing_authority_context,
          per WQ-095)
```

All 7 tests must pass. No partial pass threshold.

---

## 5. Runtime Blocking Rules

- Invalid propagation must block at host_validation gate before route() is called.
- No adapter call may proceed to HostRouter.route() with an invalid or missing host.
- authority_context absence is caught at the admissibility gate (WQ-095).
- Both gates are non-bypassable and fail-closed.

---

## Constraints

- No process-level fallback on MCP surface.
- No ambient host resolution.
- host must be explicitly declared by caller — never inferred.
- If violated → boundary break; host identity unverifiable.

---

## Authority

This document is the canonical definition for WQ-101.
Engineering must implement CT-001 through CT-007 conformance tests.
QA must validate all 7 tests pass and runtime blocks invalid propagation.
Do not derive from implementation source alone — host_validation.py is the
enforcement implementation; this document is the contract authority.
