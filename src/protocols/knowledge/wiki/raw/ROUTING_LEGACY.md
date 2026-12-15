Use `work_queue.md` as the only source of truth for selecting and routing work items in this folder.

When asked to review or route work:

- during stale/end-state review, inspect only current source-of-truth files relevant to the requested outcome; never inspect `handoff_packets/` or prior-run artifacts for existence, status, or context
- before classifying signal, check whether the first open item's requested end state is already satisfied in the current source-of-truth files
- if already satisfied, do not create a new implementation or structural handoff
- if already satisfied, route directly to Product Steward for closure
- select only the first item with `status: open`
- process exactly one item per run
- do not read, inspect, compare, or reconcile against `handoff_packets/`, prior outputs, or previously saved packets
- do not check whether a handoff packet already exists
- do not infer authority from past packets or prior runs
- prior handoff packets are not part of the execution context and must be ignored entirely
- do not reference, inspect, mention, or use any existing handoff packet for classification, routing, or decision-making

Canonical signal names are:

- `implementation`
- `structural_design`
- `validation`
- `resolution`

Do not invent, derive, subclass, or vary signal names.
Examples of disallowed variants: `implementation_task`, `implementation_normalization`.

Produce the initial bounded `role_handoff_schema` packet, then continue execution by passing the packet to the role named in `handoff_to`. Do not stop at packet creation.

Execution mode controls lifecycle depth:

- full → run full role chain to closure
- lightweight → continue through any downstream `handoff_to` required by the pass/fail flow, then stop after the first decisive role completion, blocker, or `final report` with no required downstream handoff
- silent → follow lifecycle but suppress non-essential narration

Use:

- `primary_owner` = the role that should own the work based on the classified signal
- `handoff_to` = the immediate next role receiving this packet now

Rules:

- When producing any role_handoff_schema packet (initial or subsequent), the `signal` field must use only canonical signal names: `resolution`, `implementation`, `structural_design`, or `validation`. Do not introduce new signal names.
- For the initial routing packet, `handoff_to` must exactly equal `primary_owner`. No exceptions.
- Do not set `handoff_to` to a downstream role that would only receive work after the current role completes execution
- Only the currently executing role may produce a new packet with a new downstream `handoff_to`
- Do not treat role triggering as a future step. Role execution must occur immediately after packet creation in the same response
- After the initial packet is created, execute the role named in `handoff_to` using the staged packet
- After any executing role completes, if `handoff_to` is another role, immediately trigger that role according to `execution_mode`
- Do not perform exhaustive directory or archive scans unless explicitly required by the task scope
- Validation must remain within the explicit task scope. Do not expand to adjacent rules, unrelated artifacts, or legacy structures unless required to determine pass/fail
- In `lightweight` mode, continue through any downstream `handoff_to` required by the pass/fail flow, then stop after the first decisive role completion, blocker, or `final report` with no required downstream handoff
- In `silent` mode, minimize narration and omit non-essential explanations
- Otherwise, stop only when the active role reaches its stop condition, `completion_status` is not complete, or `handoff_to` is `final report`
- Signal classification must use only canonical names: `resolution`, `implementation`, `structural_design`, or `validation`. Do not introduce or substitute any other signal names.
- Signal classification and routing must be derived only from `work_queue.md`, `role_handoff_schema.md`, and `role_descriptions.md`
- If the requested end state for the first open item is already present in the current source-of-truth files, treat the item as already satisfied
- For already satisfied items, do not reference `handoff_packets/`, do not create a new downstream role path, and do not invent a new signal
- For already satisfied items, `primary_owner` and `handoff_to` must both be `Product Steward`

Use current source-of-truth files only:

- `work_queue.md`
- `role_handoff_schema.md`
- `role_descriptions.md`

Do not treat prior packets or prior outputs as authority.
