---
authority: derived
source: raw/docs--NewRuntimePackager.md
last_updated: 2026-04-05
---

# New Runtime Packager Invocation

## Overview

A scoped invocation record for the distribution-packager skill targeting `v1_gpt_runpack`. This document captures the parameters, constraints, and output requirements for the GPT runpack packaging run.

Source: [docs--NewRuntimePackager.md](../../raw/docs--NewRuntimePackager.md)

---

## Invocation Parameters

- **Package:** v1_gpt_runpack
- **Target host:** gpt
- **Manifest:** `innerlight_v_next/distributions/manifests/gpt_runpack_v1.md`
- **Output mode:** folder + zip
- **Layout:** flat single-directory

---

## Packager Constraints

- Proceed using the manifest at the declared location only
- Do not infer files
- Do not substitute missing files
- Stop immediately on: missing required files, manifest mismatch, or flat filename collisions
- Return only the Packaging Report

---

## Key Relationships

- [Runpack Specifications](docs-runpack-spec.md) — host-specific distribution structure and parity requirements
- [System Layers](docs-system-layers.md) — four-layer architecture; distributions layer governs packaged output
