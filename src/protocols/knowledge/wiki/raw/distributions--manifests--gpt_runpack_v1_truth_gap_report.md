# InnerLight — Runpack Manifest Truth Gap Report

## Purpose

Document the reconciliation between `gpt_runpack_v1.md` declared contents and
actual packaged contents of `v1_gpt_runpack/`. Identifies undeclared files and
confirms all declared files are present.

**Date:** 2026-03-28
**Status:** Resolved — manifest updated to declare `runtime/memory/`

---

## Reconciliation Result

### Declared files — all present ✓

Every file declared in `gpt_runpack_v1.md` was confirmed present in the runpack:

**Canonical shared core:**
- canonical/commands/command_registry.md ✓
- canonical/schemas/innerlight_schemas.md ✓
- canonical/adapters/generic_adapter.md ✓
- canonical/builder/artifact_builder.md ✓
- canonical/host/host_wrapper_spec.md ✓
- canonical/themes/pdf_theme_reference.md ✓
- canonical/router/conversation_mediation_contract.md ✓

**Runtime shared core:**
- runtime/entry/runtime_entrypoint_wired.py ✓
- runtime/entry/execution_proof.py ✓
- runtime/entry/innerlight_bootstrap.py ✓ (copy; working copy at runpack root)
- runtime/router/host_router.py ✓
- runtime/router/conversation_mediator.py ✓
- runtime/state/runtime_bootstrap.py ✓
- runtime/diagnostics/host_environment.py ✓
- runtime/build/render_client_package.py ✓
- runtime/diagnostics/handoff_packet.py ✓
- runtime/diagnostics/delta_handoff.py ✓
- runtime/resolution/profile_resolver.py ✓
- runtime/diagnostics/friction_mapper.py ✓
- runtime/agents/active_agent_mapper.py ✓
- runtime/agents/profile_resolver_agent.py ✓
- runtime/agents/build_orchestrator_agent.py ✓
- runtime/agents/capability_handoff_agent.py ✓
- runtime/agents/verifier_agent.py ✓
- runtime/agents/renderer_theme_guardian_agent.py ✓
- runtime/signal/signal_engine.py ✓
- runtime/providers/registry.py ✓
- runtime/providers/policy.py ✓
- runtime/identity/identity_loader.py ✓

**GPT host overlay:**
- canonical/adapters/gpt_adapter.md ✓
- runtime/host_shims/gpt/gpt_host_wrapper.py ✓
- runtime/host_shims/gpt/gpt_kernel_state.py ✓
- runtime/host_shims/gpt/gpt_runtime_append.py ✓
- runtime/host_shims/gpt/gpt_runtime_snapshot.py ✓
- runtime/host_shims/gpt/gpt_artifact_handoff.py ✓

---

### Undeclared files present in runpack — findings

| File | Status | Resolution |
|------|--------|------------|
| `runtime/memory/memory_store.py` | **Undeclared — required** | Add to manifest |
| `runtime/memory/__init__.py` | **Undeclared — structural** | Covered by `__init__.py` blanket note |
| `innerlight_bootstrap.py` (runpack root) | Intentional duplicate of `runtime/entry/innerlight_bootstrap.py` | Document as intentional in manifest |
| All `__init__.py` files throughout `runtime/` | Structural package files | Not enumerated in manifest by design; acceptable |
| `runtime_state/`, `staged/`, `artifacts/` directories | Runtime-generated state directories | Not content files; excluded by default is correct |

---

### Root cause

`runtime/memory/memory_store.py` was added during the memory layer implementation
(Phase: "Persist memory_store across subprocess boundaries") but the manifest was
not updated at that time. The module is imported directly by:
- `runtime/router/host_router.py`
- `runtime/entry/runtime_entrypoint_wired.py`

It is a required runtime dependency, not optional.

---

## Resolution

`gpt_runpack_v1.md` updated to declare `runtime/memory/memory_store.py`.
Intentional duplicate of `innerlight_bootstrap.py` documented in manifest notes.

---

## `__init__.py` policy

`__init__.py` files are structural package requirements. They are present at every
`runtime/` subdirectory level and are not individually enumerated in the manifest.
This is intentional and correct. The manifest packaging rule "runtime/ directory must
be a valid Python package tree with `__init__.py` files present at every level"
covers these implicitly.
