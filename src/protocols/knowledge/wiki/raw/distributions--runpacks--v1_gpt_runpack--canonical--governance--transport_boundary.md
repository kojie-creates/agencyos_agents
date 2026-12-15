# Transport Boundary

Status: Canonical
Owner: InnerLight OS
Purpose: Declare what the MCP transport layer automates, what it excludes, the criteria for bulk-case readiness, and the boundary governing any future transport optimization work.

---

## 1. Name

Transport Boundary

---

## 2. Scope

Governance rules for the MCP-based packet transport layer.

This document governs what the transport layer may do when carrying packets between the Claude host and the InnerLight runtime. It does not define packet contents (see `bridge_packet_schema.md`) or runtime execution behavior.

---

## 3. What the Transport Automates

The transport layer automates exactly two operations:

- **Packet submission** — delivering the input payload (`slug`) from the Claude host to the InnerLight runtime via the `client_run` MCP tool call
- **Result retrieval** — returning the structured output payload from the InnerLight runtime to the Claude host

Both operations are bounded by the field contract defined in `bridge_packet_schema.md`. No content outside that contract is added, modified, or interpreted by the transport layer.

Rules:

- The transport carries packets; it does not evaluate their contents
- The transport initiates a runtime subprocess with the declared input; it does not determine what that subprocess does
- The transport returns exactly what the runtime produces; it does not filter, summarize, or reframe the result
- The only permitted transformation at the transport edge is the artifact handoff upgrade defined in `bridge_packet_schema.md` Section 5 (`blocked → executed` when delivery conditions are met)

---

## 4. What the Transport Excludes

The transport layer must not perform any of the following:

- **Judgment** — interpreting whether a packet's contents are correct, complete, or valid
- **Framing** — modifying the context or scope in which a packet is submitted or a result is interpreted
- **Validation** — confirming whether execution outcomes satisfy quality or truth criteria (that is the validation layer's authority per `validation_authority.md`)
- **Conversational bridging** — passing free-form model output as packet input, or converting packet results into prompts for further model reasoning within the same transport call
- **Hidden state accumulation** — retaining information from one transport call to influence the next
- **Governance decisions** — determining whether a packet should be accepted, routed, or modified based on its contents

If any of these operations are required, they belong to the role chain defined in `governance_router.md`, not to the transport layer.

---

## 5. Bulk-Case Readiness Criteria

The transport is ready for bulk use — repeated calls across multiple profiles or sessions — when the following conditions hold:

- **Stateless per call** — each `client_run` invocation is fully independent; no state from a prior call is accessible to or assumed by a subsequent call
- **No cross-call accumulation** — the transport does not aggregate results, merge outputs, or carry forward context from one invocation to the next
- **Clean packet per invocation** — each call begins with only its own declared input (`slug`) and returns only its own declared output fields
- **No shared execution state** — parallel or sequential calls do not share runtime subprocess state; each call initiates a clean subprocess
- **Bounded output per call** — each call returns exactly one structured result conforming to `bridge_packet_schema.md`; no batched or merged result sets

These criteria are derivable from the packet discipline already established in `bridge_packet_schema.md` and `context_discipline.md`. Bulk-case readiness requires no new mechanisms — it requires adherence to the existing per-call packet contract.

---

## 6. Optimization Boundary

Future transport optimization work may include:

- Reducing latency of packet submission and result retrieval
- Improving reliability of the subprocess invocation path
- Improving delivery confirmation for the artifact handoff upgrade defined in `bridge_packet_schema.md` Section 5

Future transport optimization work must not include:

- Adding logic that interprets packet contents before or after transfer
- Adding state that persists across calls
- Adding a second transport path that bypasses the `client_run` MCP tool call contract
- Adding model-to-model communication that is not mediated by a bounded packet
- Expanding the packet schema without a corresponding update to `bridge_packet_schema.md`
- Adding any governance decision logic at the transport edge

Any work that falls outside the permitted list above requires a new work item routed through the full role chain, not an optimization to the existing transport layer.

---

## 7. What Transport Boundary Is Not

- **Not a new routing layer** — this document does not add a new routing step to the role chain defined in `governance_router.md`
- **Not a governance engine at the edge** — transport does not evaluate packets, it carries them; evaluation belongs to the execution and validation layers
- **Not a new MCP tool** — no new tool is introduced; this document governs the existing `client_run` tool call surface
- **Not a memory mechanism** — the transport's stateless-per-call requirement is a constraint, not a memory design; it excludes accumulation rather than managing it
- **Not a schema change** — this document does not add fields to `bridge_packet_schema.md`; it governs behavior at the transport edge using the schema that already exists

---

## 8. Authority

- `bridge_packet_schema.md` — defines the packet field contract governing what transport carries
- `governance_router.md` — defines the role chain sequence; transport operates outside the role chain
- `validation_authority.md` — establishes that validation is the terminal authority on outcomes; transport must not duplicate or bypass this
- `context_discipline.md` — establishes stateless, packet-bounded execution inputs; transport readiness criteria derive from this rule
