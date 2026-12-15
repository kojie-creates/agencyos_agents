# IP Lineage: EVF to OBEXGATE

**WQ Reference:** WQ-UNI-238b
**Status:** Authoritative

## Chain of Authority

This document records the independent-derivation chain from the EVF Paper (Niti Logic) to
the OBEXGATE consequence-ownership enforcement architecture (InnerLight OS / Kojie's IP).

| Step | Source | Derived Asset |
|------|--------|---------------|
| EVF Paper | Niti Logic external publication | Consequence ownership thesis (Kojie's independent derivation) |
| WQ-UNI-176 | Consequence ownership ticket | exception_registry.py — UCL criticality registry T1 controls |
| WQ-UNI-177 | Control violation integration | control_violation_writer.py — ControlViolationWriter interface |
| WQ-UNI-183 | Enforcement gate design | enforcement_gate.py — four-gate admission system |

## Code Anchors

The following files are the concrete code anchors for this lineage:

- `runtime/compliance/invariant/exception_registry.py` — UCL exception registry; T1 controls are never-exceptionable
- `runtime/compliance/invariant/enforcement_gate.py` — OBEXGATE four-gate admission enforcement
- `runtime/compliance/invariant/control_violation_writer.py` — ControlViolationWriter; injectable violation emitter

## IP Boundary

- **Witness Core Engine** — Kojie Montanez's independent IP
- **EVF (Testimony) / PRISM** — Niti Logic (Amelie); peer packages, not Kojie's
- **OBEXGATE** — combined IP: Witness Core Engine (Kojie Montanez) + EVF and PRISM (Niti Logic)
- **InnerLight** — single-user application prototype; not part of OBEXGATE

This derivation chain was documented as a vocabulary firewall per WQ-UNI-295 closure protocol
(2026-04-20). Do not accept external vocabulary scripts that cross this boundary.
