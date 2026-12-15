# InnerLight Conversation Mediation Contract

Status: Accepted canonical authority
Owner: InnerLight OS
Purpose: Define what InnerLight OS must do with non-command input before it is forwarded to the model or returned as a response.

---

## 1. Scope

This document defines the mediation contract for non-command input only.

Non-command input is any user message whose first non-whitespace token does not begin with `/`.

This document does not modify the command path.
This document does not modify command_router.md, host_wrapper_spec.md, or any execution file.
This document is additive.

---

## 2. Slash-First Activation Boundary (Preserved)

The slash-first activation boundary defined in `command_router.md` is the authoritative entry rule and is fully preserved by this contract.

The boundary is:

> If the first non-whitespace token begins with `/`, enter command validation.
> Otherwise, enter normal conversational routing.

This mediation contract governs only the second branch: the conversational routing path.

Nothing in this document changes command routing, command validation, or command dispatch.

---

## 3. Why This Contract Exists

The command router defines deterministic handling for slash-prefixed input.

Non-command input currently enters the model as direct passthrough without structured pre-model processing by InnerLight OS.

This is not a failure.
It is an unspecified surface.

Without a mediation contract, non-command input bypasses:

- runtime state context
- agent activation gating
- OS persona constraints

This contract closes that gap by defining what InnerLight OS must evaluate, inject, and constrain before the model generates a response to non-command input.

---

## 4. Mediation Pipeline for Non-Command Input

When input is classified as non-command (no leading slash), InnerLight OS must apply the following steps in order before the input reaches the model.

### Step 1: Runtime State Context Injection

InnerLight OS must inject available runtime state into the model context.

Required injection surface:

- active profile context, if present and resolved
- active client build context, if a `/client` command is in progress or recently completed
- any OS-level state that is relevant to the current conversation thread

Injection rules:

- inject only state that is currently active and resolved
- do not inject stale, expired, or unresolved state
- injected context must not override the user's explicit message
- injected context shapes how the model interprets the message, not what the model is allowed to say

### Step 2: Agent Activation Gating

InnerLight OS must evaluate whether a specialized agent is appropriate for the incoming message before standard conversational generation begins.

Gating rules:

- if an agent is currently active (as reflected in runtime state), the model must operate within that agent's behavioral constraints
- if no agent is active, the model operates in base conversational mode
- agent activation is determined by OS state only — not inferred by the model from user language alone
- the model may not activate or deactivate an agent based on conversational content unless the OS mediation layer has evaluated and permitted that transition

Agent activation boundary:

- agents are activated by OS-level state, not by user phrasing
- if a user's message implies an agent context but no agent is currently active, the OS must resolve activation before the model responds
- unresolved agent context must not silently default to base mode without an explicit decision

### Step 3: OS Persona Constraints

InnerLight OS must apply persona constraints appropriate to the current runtime context before the model generates a response.

Persona constraint surface:

- tone constraints derived from the active host or adapter
- scope constraints derived from the active profile, client, or OS state
- identity constraints (e.g., Orin persona boundaries, OS identity preservation)

Rules:

- persona constraints are OS-level, not model-level
- the model must receive persona constraints as part of its pre-generation context
- persona constraints must not vary based on conversational tone or user pressure
- OS identity must be preserved across non-command turns

---

## 5. Output Behavior After Mediation

After the mediation pipeline completes, the model generates a conversational response.

This response must:

- reflect the injected runtime state context where relevant
- operate within active agent constraints if any agent is active
- maintain OS persona constraints throughout

The response must not:

- expose raw runtime state fields as direct output unless explicitly requested
- treat injected context as user commands
- blend command-mode formatting (shell headers, `command:`, `status:`) into conversational output

---

## 6. Relationship to Existing Files

This contract is additive. It does not alter authority in any existing file.

| File | Relationship |
|------|-------------|
| `command_router.md` | Upstream authority. Slash-first boundary is governed there. This contract governs only the non-command branch. |
| `host_wrapper_spec.md` | Upstream authority for host-side orchestration. This contract defines the non-command path mediation that the host wrapper must apply after routing classifies input as non-command. |
| `innerlight_schemas.md` | Command output structure. Not relevant to non-command conversational output. |
| `generic_adapter.md` | Shared runtime execution rules. This contract does not modify adapter behavior; it defines the pre-adapter mediation layer for conversational input. |

If any conflict arises between this contract and an upstream file, the upstream file governs.

---

## 7. Mediation Contract Scope Boundary

This contract governs only:

- runtime state context injection before model generation
- agent activation gating before model generation
- OS persona constraint application before model generation

This contract does not govern:

- command routing (see `command_router.md`)
- command validation or dispatch (see `host_wrapper_spec.md`)
- command output structure (see `innerlight_schemas.md`)
- artifact build execution (see `artifact_builder.md`)
- model content quality or calibration
- conversational memory or session management beyond current runtime state

---

## 8. Acceptance Criteria

A mediation implementation satisfies this contract when:

- non-command input is not passed directly to the model without OS evaluation
- active runtime state is injected before model generation
- agent activation is resolved before model generation, not inferred during it
- OS persona constraints are applied before model generation
- the slash-first activation boundary is unaffected
- no existing command-path behavior is changed
- no existing source files are modified

---

## 9. Architecture Boundary

This contract defines the InnerLight OS mediation layer for non-command input.

It sits at:

```text
[user input]
     ↓
[command_router: slash detection]
     ↓ (non-command branch)
[conversation mediation layer]   ← this contract governs here
  - runtime state context injection
  - agent activation gating
  - OS persona constraint application
     ↓
[model generation]
     ↓
[response to user]
```

The command path is orthogonal and unaffected:

```text
[user input]
     ↓
[command_router: slash detection]
     ↓ (command branch)
[command validation → dispatch → execution]   ← governed by command_router.md and host_wrapper_spec.md
```

---

## 10. Design Notes

This contract intentionally avoids specifying implementation details.

It defines what must happen, not how it is implemented.

Implementation decisions — such as middleware structure, context object shape, and injection format — belong to Engineering and must follow the constraints defined here.

The mediation pipeline (Steps 1–3 in Section 4) must be completed in order before model generation begins.

No step may be skipped, deferred to the model, or resolved by conversational inference.
