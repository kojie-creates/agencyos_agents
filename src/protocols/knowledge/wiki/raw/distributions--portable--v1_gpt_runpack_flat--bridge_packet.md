# Skill Definition — Bridge Packet

Status: Canonical
Owner: InnerLight OS

---

## 1. Name

Bridge Packet

---

## 2. Scope

Structured data contract between the MCP host and the InnerLight runtime.

---

## 3. Purpose

Define the structured input/output contract that governs data exchange between the MCP host layer and the InnerLight runtime subprocess.

---

## 4. Input

A command string and target identifier provided by the MCP host layer, conforming to the input contract defined in `canonical/schemas/bridge_packet_schema.md`.

---

## 5. Output

A structured result conforming to the Bridge Packet output contract, including fields: `ok`, `command`, `status`, `raw_output`, and conditionally `delivery_path`, `timestamp_utc`, `runtime_host`, and `source`.

---

## 6. Invocation

Invoked by the MCP host layer when dispatching a command to the InnerLight runtime.

Not user-invokable directly. The user does not call this skill. The system invokes it as part of the MCP tool call path.

---

## 7. Boundary

This skill does not:

- route commands
- execute runtime logic
- modify runtime state
- determine which command to run
- validate output correctness
- package or deliver artifacts

---

## 8. Authority

- `canonical/schemas/bridge_packet_schema.md` — defines the full input/output contract
- `canonical/governance/command_skill_boundary.md` — defines what this skill is and is not
