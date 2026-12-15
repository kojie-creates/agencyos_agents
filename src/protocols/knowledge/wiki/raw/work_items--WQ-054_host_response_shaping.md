## Work Item: WQ-054 — Tighten Host Response Shaping Under SignalContext

**Source:** Live conversation transcript — post-patch verification of channel-separation fix (WQ-053). Model stopped rejecting InnerLight context blocks but still drifts into generic assistant scaffolding (multi-question intake, broad support framing, unnecessary clarification loops).

**Owner:** Engineer

### Goal

Host responses stay within InnerLight tone/structure as defined by canonical identity (USER.md, SOUL.md, IDENTITY.md) and signal pipeline output (`response_type: clarify | reflect | resolve`). The model does not default to generic multi-question intake unless `response_type` explicitly requires `clarify`.

### Tasks

1. Add explicit behavioral instruction to the `[INNERLIGHT SIGNAL CONTEXT]` block that tells the host model how to use `response_type`. Currently the block only names the field — it does not instruct the model on what each value means for response shape.
   - `clarify` → ask one focused question, do not scaffold
   - `reflect` → mirror back what the user said, name the signal, stay short
   - `resolve` → give a direct answer or direction, no hedging
2. Add a response-shape instruction line to the `[INNERLIGHT IDENTITY CONTEXT]` block that reinforces USER.md constraints at the system-prompt level: "Short. Grounded. Clear. Do not offer three options when one direction is true. Do not explain yourself in the middle of an interaction."
3. When `response_type` is `reflect` or `resolve`, inject an explicit negative constraint: "Do not ask clarifying questions unless the input is genuinely ambiguous."
4. Verify that the signal pipeline's `response_type` output is deterministic for the transcript turns that drifted (test with the exact inputs from the conversation log).
5. Confirm contamination guard still passes — no InnerLight context blocks leak into model output.

### Files to review

- `runtime/router/host_router.py` — `_handle_general_conversation()` lines 682–723 (signal context block assembly)
- `runtime/signal/signal_engine.py` — response_type determination logic
- `runtime/identity/identity_loader.py` — identity context block assembly
- `canonical/identity/USER.md` — tone/interaction constraints (authoritative source)
- `canonical/identity/SOUL.md` — operating principles
- `canonical/identity/IDENTITY.md` — persona grounding

### Success criteria

- [ ] `clarify` / `reflect` / `resolve` behavior is visibly distinct in model output
- [ ] Model does not default to generic multi-question intake unless `response_type` is `clarify`
- [ ] Host responses stay within InnerLight tone: short, grounded, clear, one direction when one is true
- [ ] Technical conversations do not drift into unnecessary assistant scaffolding ("a few questions to get oriented", "what I want to confirm", etc.)
- [ ] Signal pipeline produces correct `response_type` for the drifted transcript turns
- [ ] Contamination guard remains quiet under normal operation
- [ ] No changes to SignalEngine classification logic or token sets
- [ ] GPT and Claude hosts both respect the same shaping constraints

### Constraints

- Do not modify signal classification logic (token sets, archetype map, pipeline steps) — this is response shaping only
- Do not add host-specific branching in the router — shaping instructions go into the system context and apply uniformly
- Identity files (USER.md, SOUL.md, IDENTITY.md) are locked — read from them but do not modify
- Response shaping must work through the system channel established by the channel-separation patch — no user-message injection
- Keep the signal context block machine-readable — behavioral instructions are additive lines, not prose paragraphs

### Stop condition

If response shaping requires changes to the signal engine's classification logic or archetype mapping, stop and file a separate work item. This ticket is delivery-layer only.
