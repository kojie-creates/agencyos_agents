---
authority: derived
source: raw/ai_ecosystem_system_prompts.md
last_updated: 2026-04-08
---

# AI Ecosystem — Deployable System Prompts

Production-hardened system prompts for all 26 agents in the AI Ecosystem layered architecture. Version 1.1, 2026-04-07.

## Overview

Each section is a complete, self-contained system prompt deployable into any LLM-backed agent system. 26 agents total: 1 Orchestrator, 5 Coordinators, 20 Specialists.

## Production Additions (v1.1)

- **Failure Packets** — every agent can emit structured failure packets with failure type, recovery suggestion, and trace attachment
- **Trace Emitter** — routing decisions emit trace events before handoffs occur
- **Loop Termination** — Central Orchestrator enforces MAX_ORCHESTRATION_ITERATIONS (15) to prevent runaway chains

## Prompt Structure Per Agent

Each agent prompt covers: Identity, Core Function, Routing/Handoff rules, Boundaries, Stop Condition, Failure Handling, and Trace Emission.

## Companion Source

Architecture definition: [AI Ecosystem Architecture](concepts/ai-ecosystem-architecture.md) (`raw/ai_ecosystem_architecture.md`)
