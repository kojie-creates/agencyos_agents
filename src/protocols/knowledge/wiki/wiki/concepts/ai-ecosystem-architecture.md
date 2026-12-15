---
authority: derived
source: raw/ai_ecosystem_architecture.md
last_updated: 2026-04-08
---

# AI Ecosystem — Layered Agent Architecture

Architectural definition for a standalone 26-agent layered system with central orchestration, five layer coordinators, and 20 specialist agents.

## Authority Model

Single Central Orchestrator owns the work queue, cross-layer routing, and feedback gate. Five Layer Coordinators (Research, Build, Operate, Distribution, Learning) each own their layer's work queue and route to specialist agents.

## Work Entry Rule

All work enters through the Central Orchestrator only. The orchestrator classifies signal, determines owning layer, and routes a bounded handoff packet. No work enters a layer directly.

## Cross-Layer Flow

Default sequence: Research → Build → Operate → Distribution. Learning is the only layer whose outputs feed upstream, always gated through the Central Orchestrator.

## Escalation

Blocked Layer Coordinators escalate to Central Orchestrator with: named blocker, blocked work item, and what's needed. Layers do not resolve each other's blockers directly.

## Agent Roster (26 total)

- **Central Orchestrator** (1) — routing, work queue, feedback gate
- **Research Layer** (5) — Research Coordinator, Research Analyst, Market Intelligence, Idea Generator, Knowledge Librarian
- **Build Layer** (5) — Build Coordinator, Architect, Code Developer, UX Designer, QA/Testing
- **Operate Layer** (5) — Operate Coordinator, DevOps, Data Pipeline, Security, Performance Optimization
- **Distribution Layer** (5) — Distribution Coordinator, Marketing Strategy, Content Creation, Sales Enablement, Community Manager
- **Learning Layer** (5) — Learning Coordinator, Analytics, Customer Insight, Experimentation, Strategy Advisor

## Relationship to InnerLight

This is a standalone system architecture document. It describes a general-purpose layered agent ecosystem, not the InnerLight runtime execution team. The InnerLight execution team (Product Steward, Architect, Engineering, QA Tester, Runtime Truth Keeper, Distribution Packager) operates under different authority rules defined in `context/agents/`.
