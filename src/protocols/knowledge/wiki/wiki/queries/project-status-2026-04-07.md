# Project Status — 2026-04-07

_authority: operational (derived query page)_
_Source: work_queue.md WQ-168 through WQ-193, runtime source, canonical/governance/_

---

## Summary

26 work queue tickets closed in a single session (WQ-168–193). The project moved from governance contracts without runtime enforcement to a structurally closed enforcement layer, observable persistence, wired diagnostics, automated distribution builds, and a live domain adaptation pipeline for client delivery.

**Test suite: 882 passing, 0 failures.**
**Open tickets: 0.**

---

## What Shipped

### Domain Adaptation Pipeline
- `/profile slug --save` caches profile; `/client slug` automatically adapts + builds + delivers
- Adaptation calls Anthropic API (Haiku 4.5) in-process via `_run_domain_adaptation()` in MCP server
- Produces 7 domain-specific agent prompts per client (name, instructions, principles, starters grounded in client's profession)
- Validated with amelie-kingsbury-barry and lisa-pizzoni
- Fallback to static AGENT_SPECS if API unavailable

### Execution Boundary Gate (Bind Point 1.3)
- `execution_boundary_gate.py` wraps dispatch handlers with execution proof enforcement
- Installed externally via `install_execution_boundary(router)` — protected files untouched
- Deployed to source and both runpack distributions
- All 3 bind points now structurally closed: pre_routing, commit_boundary, execution_boundary

### Construction Gate Enforcement (WQ-168–175)
| Gate | What It Enforces |
|---|---|
| Source artifact classes (WQ-168) | Every source artifact enumerated in `allowed_classes` and mapped in `grounding_map` |
| Non-authoritative marker (WQ-169) | Candidates with non-authoritative inputs carry explicit marking |
| Formation input provenance (WQ-170) | 5-field provenance structure on all formation inputs |
| Source reference fields (WQ-171) | Governance-critical claims reference authoritative artifacts; wiki/derived-only grounding rejected |
| Provenance chain integrity (WQ-173) | Derived artifact chains non-empty, terminate at canonical/source authority |
| Field authority map (WQ-175) | Per-field source class + authority annotations; fail-closed default; no implicit authority |

### Construction Gate Wiring (WQ-183–184)
- `CandidateConstructionGate` wired into `profile_resolver()` — validates when `candidate_admissibility` present, skips for plain profiles
- `DerivedArtifactConstructionGate` wired into client delivery via `delivery_artifact_gate.py` — validates `source_provenance` when present
- Both gates conditional — activate when payloads carry the required fields, pass through current plain dicts

### Silent Failure Observability (WQ-189–193)
| Surface | What's Now Observable |
|---|---|
| persistent_context.py (WQ-189) | 5 I/O failure paths emit structured warnings instead of silent `pass` |
| memory_store.py (WQ-190) | Load and append write failures emit warnings |
| /verify (WQ-191) | RegressionTracker output: proven/unproven/regressed counts from run_manifest |
| /debug (WQ-192) | EnvironmentParity preflight check results |
| /debug (WQ-193) | Persistence health: file existence, readability, last_modified for 3 persistence files |

### Distribution Automation (WQ-176–179, 185–188)
- `app_state.py` synced to both runpacks (WQ-177)
- `execution_boundary_gate.py` deployed to both runpacks (WQ-176)
- `distributions/build_runpacks.py` automates manifest-driven sync (WQ-179)
- Manifests updated with gate files (WQ-185)
- Test coverage for runpack wiring, app_state sync, and build script (WQ-186–188)

### Canonical Governance
- `field_authority_tracking.md` written (WQ-174) — canonical spec for per-field authority
- `provenance_chain` schema corrected in 6 governance docs from `string[]` to `list[dict]` (WQ-180)
- 22 governance docs synced to `project-wiki/raw/`
- `validate_transition_to_open` extended with canonical reference check (WQ-181)

---

## Architecture State

### Layers
| Layer | Purpose | Status |
|---|---|---|
| `canonical/` | Definition — contracts, schemas, governance | 91 files, structurally closed |
| `runtime/` | Execution — host_router owns the boundary | All bind points enforced, gates wired |
| `distributions/` | External packaging — runpacks per host | Automated build, manifests current |
| `project-wiki/` | Knowledge — derived continuity | 150+ raw files, auto-ingest pipeline |

### Enforcement Surface
| Bind Point | Gate | Status |
|---|---|---|
| pre_routing | `evaluate_pre_routing()` | Enforced |
| commit_boundary | `evaluate_commit_boundary()` | Enforced |
| execution_boundary | `install_execution_boundary()` | Enforced (source + both runpacks) |
| candidate construction | `CandidateConstructionGate` | Wired (conditional on candidate_admissibility) |
| derived artifact | `DerivedArtifactConstructionGate` | Wired (conditional on source_provenance) |
| queue admission | `QueueIngestionGate` | Enforced with canonical reference warnings |

### Observability Surface
| Surface | What's Visible |
|---|---|
| `/debug` | Process agents, router events, admissibility state, environment parity, persistence health |
| `/verify` | Execution proof, regression tracking |
| `/runtime` | Runtime stage, context state, orchestration mode |
| Structured logs | Memory I/O failures, persistence warnings |

---

## Test Coverage

| Area | Tests |
|---|---|
| Construction gates (WQ-168–175) | 86 |
| Integration gates (WQ-178) | 5 |
| Queue canonical resolution (WQ-172, 181) | 10 |
| Runpack sync verification (WQ-186–188) | 24 |
| Observability (WQ-189–193) | 22 |
| Execution boundary gate | 6 |
| Delivery artifact gate (WQ-184) | 10 |
| Profile resolver gate wiring (WQ-183) | 3 |
| Pre-existing suite | ~716 |
| **Total** | **882** |

---

## What Remains

### Next Priority: Live Data Through Gates
Construction gates are wired with conditional checks — they validate when candidate_state fields are present but skip for current plain profile dicts. The next step is upgrading profile candidate payloads to carry `candidate_admissibility`, `source_artifact_classes`, `field_authority_map`, and `formation_input_provenance`. This is when the gates start accepting or rejecting real data.

### Remaining Silent Failure Paths
WQ-189/190 covered the memory layer. These modules still have silent `pass` blocks:
- `runtime/host_shims/claude/claude_host_wrapper.py` — handoff marking failures
- `runtime/entry/hook_dispatcher.py` — lifecycle checkpoint failures
- `runtime/router/host_router.py` — host probe and delivery bundle failures
- `runtime/entry/runtime_entrypoint_wired.py` — profile candidate load, artifact handoff, health state updates

### Human UI Layer
- FastAPI chat surface exists (`server/main.py`) but needs session continuity
- Agent reveal UX not yet built
- Client artifact delivery UX (download/handoff flow)

### Distribution
- Grok runpack directory doesn't exist yet (manifest does)
- Runpack entrypoints need `delivery_artifact_gate` wiring (WQ-184 only wired in source)

---

## Ticket History (2026-04-07)

| Range | Count | Theme |
|---|---|---|
| WQ-168–175 | 8 | Construction gate enforcement |
| WQ-176–177 | 2 | Runpack gate deployment |
| WQ-178–182 | 5 | Integration testing + gap verification |
| WQ-183–185 | 3 | Gate wiring + manifest sync |
| WQ-186–188 | 3 | Test coverage for runpack/build |
| WQ-189–193 | 5 | Silent failure observability |
| **Total** | **26** | |
