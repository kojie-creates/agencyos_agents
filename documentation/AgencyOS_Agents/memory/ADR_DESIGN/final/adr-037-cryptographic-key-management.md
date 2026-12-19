---
name: ADR-37
title:  Cryptographic Key Management
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-037: CryptographicKeyManagement

Status: Accepted

---

## Problem Statement

Secrets held in `.env` were exposed earlier and require rotation, per the AGENTS.md rule that `.env` must never be printed, copied, or committed. Beyond rotation, there is no coherent process for generating, storing, rotating, or controlling access to cryptographic keys across the AgencyOS services. Keys currently sit alongside secrets in `.env` with no lifecycle management, no defined storage location, and no access control boundaries, leaving key material exposed to the same handling risks that caused the earlier `.env` exposure. A managed approach to key generation, rotation, storage, and access control is needed so that key lifecycle is governed, secrets stay out of version control, and exposed keys can be rotated safely.

## Decision

We will establish a centralized cryptographic key management service responsible for the full key lifecycle:

- **Generation:** Keys are produced through the service rather than ad hoc, so key material is handled consistently and does not leak into `.env` or other secret files.
- **Rotation:** The service owns rotation scheduling, including immediate rotation of any key exposed during the earlier `.env` incident (per AGENTS.md). Rotation follows a defined schedule rather than ad hoc replacement.
- **Storage:** Keys are stored in a secure vault or a controlled configuration store rather than in `.env` or other plaintext secret files, with secrets excluded from version control.
- **Access control:** The service enforces scoped access boundaries so only authorized services and operators can retrieve key material, and key usage is logged rather than silent.

## Status

Accepted — approved decision. No implementation record exists for this ADR yet.

## Consequences

**Positive:**
- Key lifecycle (generation, rotation, storage) is governed in one place instead of scattered across secret files.
- Security posture improves: secrets and keys are excluded from version control, and previously exposed keys are rotated per AGENTS.md.
- Access control gives clear boundaries for who and which services can touch key material.

**Negative:**
- Operational complexity increases: a centralized key management service adds a component the existing services must interface with.
- Rotation scheduling must be maintained and monitored, and missed or failed rotations leave keys stale.
- Migration away from `.env`-embedded secrets requires moving existing secret usage to the managed store without breaking running services.