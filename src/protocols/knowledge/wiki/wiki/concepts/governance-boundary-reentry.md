---
authority: derived
source: raw/governance--boundary_reentry_contract.md, raw/canonical--governance--boundary_reentry_contract.md
last_updated: 2026-04-07
---

# Boundary Re-entry Contract (WQ-156)

## Overview

Prevents loopback contamination by defining how artifacts that exit the system boundary and later re-enter are classified and handled.

**Governing rule:** An artifact that exits the system boundary and later re-enters is not the same artifact. It must be wrapped, identified, hash-verified, and deterministically classified before any re-admission decision is made. Default posture: distrust. An artifact that cannot be classified must be denied. Re-entry without classification is loopback contamination.

**Canonical source:** `canonical/governance/boundary_reentry_contract.md`

## ExternalArtifactEnvelope Schema

Required fields for any re-entering artifact:
- `envelope_id` — unique identifier
- `original_artifact_id` — ID at time of exit
- `exit_timestamp` — when it left the boundary
- `reentry_timestamp` — when it returned
- `content_hash` — SHA-256 of content at exit
- `current_hash` — SHA-256 at reentry
- `classification` — result of classification evaluation

## Classification Enum

- `trusted_reentry` — hash matches, classification confirmed
- `modified_reentry` — content changed since exit; requires full re-admissibility evaluation
- `unclassifiable` — cannot determine origin or integrity; must be denied
- `loopback_contamination` — artifact traces back to this system's own output; denied

## Preconditions

Both WQ-132 (cross-system admissibility) and WQ-140 (immutable input validation) remain preconditions for any artifact claiming admissibility after re-entry.
