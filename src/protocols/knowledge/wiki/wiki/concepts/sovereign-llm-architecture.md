---
title: Sovereign LLM Architecture for OBEXGATE
type: concept
status: draft
created: 2026-05-03
tags: [obexgate, llm, sovereignty, multi-jurisdiction, architecture]
---

## Context

Spitballing 2026-05-03. Goal: data-sovereign LLM for Indigenous data authority use case (āku/ōku). Pattern extends to any jurisdiction.

## Core Insight

OBEXGATE enforces rules based on data origin. Different authorities = different rules = different sovereignty boundaries. Single frontier model (Claude/GPT) creates API dependency and crosses sovereignty boundaries.

Replace with per-jurisdiction fine-tuned small models. Swap at runtime based on data origin.

## Method

Fine-tune open-source model (Llama 3.1 8B / Mistral 7B) per jurisdiction:

1. Convert governance corpus → instruction pairs
2. QLoRA fine-tune on Google Colab (free T4 GPU, $0)
3. Export to GGUF
4. Run via llama.cpp/Ollama inside OBEXGATE
5. Zero API calls. Fully sovereign.

## Architecture

```
OBEXGATE Engine
  → Jurisdiction detector (data origin + tenant scope)
  → Route to N relevant authority models (parallel)
  → Collect enforcement decisions
  → Conflict resolver (precedence rules per jurisdiction pair)
  → Single enforcement action
```

### Multi-jurisdiction Resolution

When data falls under multiple regimes (e.g. UK + Brazil):

- **Intersection mode** (default, high-risk): satisfy both. Hardest constraint wins.
- **Union mode** (permissive): satisfy either. Only where regs allow election.
- **Conflict resolution**: requires explicit precedence map per jurisdiction pair. Not a model problem — a rules problem. OBEXGATE governance library handles this.

## Per-Jurisdiction Model Roster (Planned)

| Authority | Regulatory Corpus | Status |
|-----------|------------------|--------|
| Indigenous (āku/ōku) | UNDRIP, OCAP, CARE, Māori governance | Blocked on Lisa boundaries |
| UK | SMCR, FCA, PRA, UK GDPR | Research |
| EU | EU AI Act, GDPR | Research |
| Brazil | LGPD | Research |

## Key Dependency

Lisa must define āku/ōku boundaries first. First model scope depends on this. Cannot build training data without knowing authority boundary.

## Related

- OBEXGATE deployment topology
- Āku/Ōku pre-gate scope (Indigenous-only)
- UK SMCR × EU AI Act overlap pattern
- Multi-tenancy architecture
