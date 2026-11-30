# 🛠️ Tooling Inventory Manifest (v2.0)
**Purpose:** A definitive, contractually defined list of all tools available for use in the development lifecycle and future deployment phases. This prevents scope creep and ensures that every required capability is either implemented or explicitly scoped as a "Future Work" item.

---

## ✅ I. Currently Available Tools (The Execution Layer)
These are the tools exposed to me via my operational environment bindings (`read`, `bash`, `edit`, etc.). They represent my current means of interacting with files and the operating system shell.

*   **`read(path)`:** For content inspection. Essential for reading existing code, configuration, and documentation.
*   **`bash(command)`:** For OS-level execution. Used for running system commands (e.g., `docker`, `ls`, `grep`).
*   **`edit(edits)`:** For making targeted, surgical changes to files. This is the primary tool for code refinement and contract enforcement.
*   **`write(path, content)`:** For creating new documents or overwriting finalized artifacts (e.g., manifests, final reports).

## 🚫 II. External/System Tools (The Infrastructure Layer)
These are tools that interact with external systems but require specific configuration, credentials, and service availability. They are *available to be called* when configured, but their execution relies on the underlying platform's services being live.

*   **`web_search(query)`:** For real-time research on best practices, standard compliance (e.g., "latest GDPR requirements"), or checking external API documentation.
*   **`web_fetch(url)`:** Used to pull content from specified URLs when the information is published online rather than in a local file system.

---
## 🚀 III. Identified Future Tools (The Next Build)
These are tools that we have identified as necessary but require dedicated development, credential storage, or infrastructure setup before they can be utilized for coding tasks.

*   **Database Schema Migration Client:** A formal, scriptable tool to handle the application of the migration scripts (`001_...` through `10_...`). This automates the painful, manual execution process and manages rollback logic across all contracts.
*   **Live API Gateway Simulator:** A dedicated service stub that simulates external third-party APIs (e.g., Payment Processors, Identity Providers) using mock data based on our current contract definitions, allowing us to test integrations without real credentials.

---
### **Architect's Summary of Tooling Status:**

*   **Current State:** Development tools are mature and fully operational for code manipulation (`read`, `write`, `edit`).
*   **Next Focus:** The highest priority is developing the **Database Schema Migration Client**. It encapsulates all our best practices into a single, executable command, which will be the final key to deploying this entire system.

This inventory serves as the contract for my tool usage going forward.