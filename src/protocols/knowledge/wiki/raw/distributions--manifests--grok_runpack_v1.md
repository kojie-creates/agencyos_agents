# InnerLight Runpack Manifest v1

## Purpose
Define the exact source manifest for a flat single-directory runtime pack.

## Packaging rules
- Use source paths only for verification and file collection.
- Final packaged output must be a flat single-directory folder plus one matching zip.
- Do not preserve canonical/ or runtime/ subfolders inside the final runpack.
- Stop immediately on any missing required file.
- Stop immediately on any flat-output filename collision.
- Do not rename files silently.
- Do not include workspace, archive, older runpack outputs, or unrelated experiments.

## Shared core — canonical
- canonical/commands/command_registry.md
- canonical/schemas/innerlight_schemas.md
- canonical/adapters/generic_adapter.md
- canonical/builder/artifact_builder.md
- canonical/host/host_wrapper_spec.md
- canonical/themes/pdf_theme_reference.md

## Shared core — runtime
- runtime/entry/runtime_entrypoint_wired.py
- runtime/entry/execution_proof.py
- runtime/entry/innerlight_bootstrap.py
- runtime/router/host_router.py
- runtime/router/conversation_mediator.py
- runtime/state/runtime_bootstrap.py
- runtime/diagnostics/host_environment.py
- runtime/build/render_client_package.py
- runtime/diagnostics/handoff_packet.py
- runtime/diagnostics/delta_handoff.py
- runtime/resolution/profile_resolver.py
- runtime/diagnostics/friction_mapper.py
- runtime/agents/active_agent_mapper.py
- runtime/agents/profile_resolver_agent.py
- runtime/agents/build_orchestrator_agent.py
- runtime/agents/capability_handoff_agent.py
- runtime/agents/verifier_agent.py
- runtime/agents/renderer_theme_guardian_agent.py
- runtime/signal/signal_engine.py
- runtime/providers/registry.py
- runtime/providers/policy.py
- runtime/identity/identity_loader.py

## Authority-only (not package-required)
- canonical/router/conversation_mediation_contract.md

## Output layout
Flat single-directory package.

## Excluded by default
- workspace/**
- archive/**
- distributions/**
- deprecated shims
- legacy response guards
- unrelated experiments
- docs unless explicitly requested

## Package
- package_name: v1_grok_runpack
- target_host: grok

## Host-specific overlay
- canonical/adapters/grok_adapter.md

## Host purity rule
Do not include GPT or Claude adapters or host-shim files.
Do not include Grok-specific wrapper authority files or response guards.

## Final verdict values
- packaged_successfully
- blocked_missing_required_files
- blocked_manifest_mismatch
