# InnerLight — packaging_readiness State Definitions

## Purpose

Define the canonical meaning of each valid `packaging_readiness` state so that
`/runtime` and `/debug` output is unambiguous and operator-facing interpretation
is consistent.

This document is the authoritative source of truth for `packaging_readiness`
semantics. Implementation in `host_router.py` must match these definitions.

---

## Valid States

### `conditional`

**Meaning:** Build preconditions have not been verified in this session.

**When set:** Boot default. Persists until `_update_runtime_health_state()` receives
a non-empty `host_probe_results` dict that satisfies all three build conditions
(`file_creation`, `pdf_rendering`, `package_creation`).

**What it does NOT mean:**
- Not an error state.
- Not a blocked state.
- Not a degraded state.

**Correct interpretation:**
No `/client` command has run in this session, so the build probe has not fired.
The runtime is fully operational. `conditional` is the expected idle truth on
MCP-only sessions and developer sessions that do not build client artifacts.

---

### `ready`

**Meaning:** All build preconditions were verified live in this session.

**When set:** Set by `_update_runtime_health_state()` when `host_probe_results`
contains all three of the following as truthy values:
- `file_creation`
- `pdf_rendering`
- `package_creation`

**Trigger path:** A `/client` command executes `_probe_client_capabilities()`,
which populates `host_probe_results`. If all three conditions are met,
`packaging_readiness` advances to `ready`.

**What it means:**
The runtime has confirmed in this session that it can create files, render PDFs,
and package delivery bundles. Client artifact builds are available.

---

## Derivation Path

```
boot
  └─ _runtime_health_defaults()
       └─ packaging_readiness = "conditional"   ← default, always

/client execution
  └─ _probe_client_capabilities()
       └─ host_probe_results populated
            └─ _update_runtime_health_state(host_probe_results=...)
                 └─ if file_creation AND pdf_rendering AND package_creation:
                        packaging_readiness = "ready"
                    else:
                        packaging_readiness = "conditional"   ← stays conditional
```

---

## Reporting

Both `/runtime` and `/debug` surface `packaging_readiness` from `host_router.py`
state. Neither command changes the value — they report it as-is.

`/runtime` reads from:
```python
state_packet.get("packaging_readiness")
or health_state.get("packaging_readiness", "conditional")
```

`_build_state_packet()` reads from:
```python
health_state.get("packaging_readiness") or "conditional"
```

---

## Operator Guidance

| Observed value  | Interpretation                                              | Action needed?      |
|-----------------|-------------------------------------------------------------|---------------------|
| `conditional`   | Normal idle state. No `/client` run this session.          | None                |
| `ready`         | `/client` ran and all build probes passed.                 | None                |

If `packaging_readiness` is `conditional` and `/client` is needed, run
`/client [slug]`. If it returns `status: executed`, `packaging_readiness`
will advance to `ready` in the same session.

---

## Constraints

- Do not add new `packaging_readiness` values without updating this document first.
- Do not treat `conditional` as a problem to be fixed at boot.
- Do not fabricate probe results to force `ready` state artificially.
- `packaging_readiness` must always reflect actual host probe results — never
  inferred or assumed.
