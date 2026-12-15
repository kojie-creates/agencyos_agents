---
title: AgencyOS :: Axiomatic Engine System Architecture Final Handover (V2.3)
aliases: [AgencyOS V2.3 Documentation]
tags: [architecture, handover, final-review, production]

# 🧠 AGENCYOS SYSTEM ARCHITECTURE MANIFEST | V2.3 LOCKDOWN

## Overview
This document serves as the definitive record of the AgencyOS system architecture and operational mandates. The system has completed its development cycle, locking down all core components according to the **Axiomatic Engine** thematic mandate. This documentation package is designed for seamless integration into external knowledge management systems (like Obsidian), providing structured context via YAML frontmatter and internal wiki links (`[[...]]`).

### ⚙️ Core Philosophy
The system's central principle is mandatory, multi-layered validation. No transaction or data flow can proceed without passing through the Protocol Gate, which enforces all established protocols across every functional domain (Body, Identity, Intelligence, etc.).

## I. Technical Stack and Deployment Artifacts

| Component | File Path / Location | Technology | Purpose | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Presentation Layer** | `client/public/index.html` | HTML5/JS | The primary shell, container for all components. | Requires minimal web server deployment. |
| **Styling Engine** | `client/styles/main.css` | CSS3 | Enforces the Neo-Arcane circuit aesthetic and visual separation of concerns. | Responsible for glows, borders, and typography. |
| **Core Logic/State Machine**| `client/src/script.js` | Vanilla JavaScript (ES6) | Handles all simulation logic, state changes, DOM manipulation, and protocol orchestration. | The system's "brain." No dependencies on build tools. |

## II. Operational Components (The Protocols)
The heart of the system is the **Protocol Gate**, which manages a vast list of specialized modules discovered in `src/protocols`. Each module represents a mandatory check against system integrity or operational law.

**Total Active Protocol Modules: 18**
*List of Modules:* Body, Commands, Compliance, Governance, History, Host, Identity, Intelligence, Knowledge, Memory, Personality, Portfolio, Presence, Router, Runtime, Schemas, Sources, Team.

**[Reference Link]** For detailed protocol documentation and their specific mandates, consult the `[[protocols/]]` module directory within the local knowledge graph.

## III. System Workflow & Flow Diagram
1.  **Initialization:** The system boots by running `script.js`, which calls `initializeProtocolGate()`. This action populates the UI with all 18 protocols and logs an `INFO` entry to the Audit Stream.
2.  **Execution Trigger:** The user clicks "Run Axiomatic Protocol Scan."
3.  **Scan Phase (The Gate):** The system awaits a simulated delay, then runs the core simulation loop (`runProtocolScan`). Each of the 18 protocols is checked sequentially.
4.  **Diagnostic Output (Failure Handling):** If any protocol fails, the Gate immediately updates its state to `BLOCKED` and provides granular diagnostic feedback in three areas:
    *   **Widget Card:** Shows failure status (Red) with a detailed explanation of the violation and the governing rule.
    *   **Audit Stream:** Logs an `ERROR` entry detailing the failure and the system halt reason.
5.  **State Change (Success):** If all protocols pass, the Gate transitions to `AUTHORIZED`, logging an `INFO` status change.

## IV. Automation & Handover Protocol
To maintain continuous knowledge flow:
*   All raw execution logs are captured in memory (`systemLogs[]`).
*   The process must conclude by running the **Log Exporter Utility** (`scripts/system_log_exporter.py`) to translate raw timestamps and log entries into a structured, linked YAML format suitable for Obsidian ingestion (See `[[script/system_log_exporter.md]]`).

---
*Document Status: Final Architectural Blueprint Locked.*