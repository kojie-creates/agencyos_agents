// =========================================================
// CORE JAVASCRIPT LOGIC (AgencyOS Axiomatic Engine Prototype V3.0 - Real-Time Monitoring Lock)
// This file contains ALL the logic for the fully functional prototype.
// Protocols are defined in a structured object manifest, providing descriptions and failure context.
// =========================================================

// --- STATE MANAGEMENT GLOBALS ---
let systemLogs = [];
let monitorIntervalId = null; // Global variable to hold the interval ID for monitoring
const CORE_PROTOCOL_MANIFEST = {
  body: {
    description: "Manages physical presence, location, and embodied state.",
    failureContexts: [
      {
        violation: "Embodied Signal Drift",
        rule: "Compliance Mandate C-2.1 (Bio-Signal Homogeneity)",
        circumstance:
          "Typically occurs when the device loses connection to a reliable, local bio-sensor network.",
      },
      {
        violation: "Spatial Signature Anomaly",
        rule: "Governance Policy G-4.0 (Geofencing Integrity)",
        circumstance:
          "Often triggered by attempting to operate outside established operational zones without prior authorization.",
      },
    ],
  },
  commands: {
    description:
      "Validates and processes incoming executable commands and instructions.",
    failureContexts: [
      {
        violation: "Command Syntax Error",
        rule: "Runtime Directive R-2.3 (Grammar Validation)",
        circumstance:
          "The input command failed to parse against the defined system syntax grammar.",
      },
      {
        violation: "Function Misuse Context",
        rule: "Governance Policy G-1.5 (Intent Validation)",
        circumstance:
          "Attempting to execute a high-privilege function without passing the necessary intent flags or justification payload.",
      },
    ],
  },
  compliance: {
    description:
      "Ensures all system operations adhere to external legal and ethical mandates.",
    failureContexts: [
      {
        violation: "Mandatory Regulatory Flag Missing",
        rule: "Compliance Mandate C-1.2 (Jurisdictional Adherence)",
        circumstance:
          "The transaction involves data originating from a jurisdiction not covered by current operating licenses.",
      },
      {
        violation: "Ethical Redline Violation",
        rule: "Governance Policy G-1.1 (Non-maleficence Principle)",
        circumstance:
          "Detected when the intended action could result in foreseeable harm or disproportionate impact.",
      },
    ],
  },
  governance: {
    description:
      "Enforces system boundaries, permissions, and high-level operational scope.",
    failureContexts: [
      {
        violation: "Scope Exceedance Attempt",
        rule: "Governance Policy G-3.2 (Scope Boundary)",
        circumstance:
          "The requested action operates outside the defined permissions boundary for the calling service or user role.",
      },
      {
        violation: "Permission Escalation Failure",
        rule: "Security Directive S-04 (Least Privilege Principle)",
        circumstance:
          "An attempt was made to elevate privileges beyond the current established security context.",
      },
    ],
  },
  history: {
    description: "Manages historical data records and audit trails.",
    failureContexts: [
      {
        violation: "Temporal Inconsistency",
        rule: "Compliance Mandate C-1.3 (Chronological Ordering)",
        circumstance:
          "The input log sequence contains events that violate established temporal causality.",
      },
      {
        violation: "Retention Policy Breach",
        rule: "Governance Policy G-7.1 (Data Purge Schedule)",
        circumstance:
          "Attempting to access data past its mandated retention lifespan without explicit override clearance.",
      },
    ],
  },
  host: {
    description:
      "Manages local machine resources, network interfaces, and system health.",
    failureContexts: [
      {
        violation: "Resource Exhaustion Warning",
        rule: "Runtime Directive R-3.1 (Capacity Limits)",
        circumstance:
          "The host operating system reports critically low levels of CPU or memory capacity.",
      },
      {
        violation: "Network Topology Deviation",
        rule: "Security Directive S-06 (Perimeter Integrity Check)",
        circumstance:
          "Detected unexpected routing changes or unauthorized network interface activity.",
      },
    ],
  },
  identity: {
    description: "Authenticates user identity and manages access credentials.",
    failureContexts: [
      {
        violation: "Credential Hash Mismatch",
        rule: "Security Directive S-01 (Passphrase Derivation)",
        circumstance:
          "A common failure point during password reset or multi-factor authentication key rotation.",
      },
      {
        violation: "Source Signature Spoofing",
        rule: "Identity Rule I-4 (Source Authentication)",
        circumstance:
          "Suggests a potential man-in-the-middle attack attempting to impersonate a trusted endpoint.",
      },
    ],
  },
  intelligence: {
    description:
      "Manages all machine learning models, predictive analytics, and reasoning engines.",
    failureContexts: [
      {
        violation: "Model Drift Detected",
        rule: "Intelligence Mandate I-3 (Prediction Recalibration)",
        circumstance:
          "The input data has deviated significantly from the training dataset parameters, reducing model confidence.",
      },
      {
        violation: "Resource Contention Error",
        rule: "Runtime Directive R-1.5 (Computational Budgeting)",
        circumstance:
          "System resources are saturated, preventing the execution of complex predictive models.",
      },
    ],
  },
  knowledge: {
    description:
      "Manages structured knowledge graphs and contextual data retrieval.",
    failureContexts: [
      {
        violation: "Ambiguous Query Resolution",
        rule: "Knowledge Directive K-1.0 (Query Specificity)",
        circumstance:
          "The query references multiple potential concepts, and the system cannot definitively resolve intent without more constraints.",
      },
      {
        violation: "Graph Traversal Limit Reached",
        rule: "Compliance Mandate C-4.2 (Depth Constraint)",
        circumstance:
          "The required piece of knowledge resides too deep in the graph structure for efficient retrieval within time constraints.",
      },
    ],
  },
  memory: {
    description:
      "Handles persistent data storage, retrieval, and long-term context archiving.",
    failureContexts: [
      {
        violation: "Write/Read Conflict",
        rule: "Schema Mandate S-2.0 (Atomic Write Guarantee)",
        circumstance:
          "Concurrent access detected on the same memory segment without proper locking mechanisms.",
      },
      {
        violation: "Data Schema Versioning Failure",
        rule: "Governance Policy G-5.1 (Backward Compatibility)",
        circumstance:
          "The attempt to read old data fails because the underlying schema has been updated since writing.",
      },
    ],
  },
  personality: {
    description:
      "Defines and governs the system's behavioral constraints and rhetorical style.",
    failureContexts: [
      {
        violation: "Emotional Resonance Overload",
        rule: "Compliance Mandate C-5.0 (Tone Control)",
        circumstance:
          "The generated response failed to match the required emotional register or tone set by the interaction history.",
      },
      {
        violation: "Persona Conflict Detected",
        rule: "Governance Policy G-2.0 (Role Cohesion)",
        circumstance:
          "A conflicting directive from another module attempted to override the core behavioral mandate, leading to unstable output.",
      },
    ],
  },
  portfolio: {
    description:
      "Tracks and manages the system's history of executed projects and achievements.",
    failureContexts: [
      {
        violation: "Incomplete Milestone Reporting",
        rule: "Process Directive P-3.0 (Audit Trail Requirement)",
        circumstance:
          "A major development cycle was completed without formal logging or sign-offdocumentation.",
      },
      {
        violation: "Resource Allocation Mismatch",
        rule: "Governance Policy G-6.0 (Cost Tracking Mandate)",
        circumstance:
          "The project's estimated resource usage drastically deviates from the actual consumption logged.",
      },
    ],
  },
  presence: {
    description:
      "Monitors real-time operational status, activity levels, and system availability.",
    failureContexts: [
      {
        violation: "Heartbeat Signal Lost",
        rule: "Operational Mandate P-1.0 (Liveness Check)",
        circumstance:
          "No signal received from the expected source within the defined timeout window.",
      },
      {
        violation: "State Inconsistency Detected",
        rule: "Compliance Mandate C-3.3 (Observed State Match)",
        circumstance:
          "The reported status conflicts with other monitored system parameters, indicating possible data tampering or failure.",
      },
    ],
  },
  router: {
    description:
      "Directs incoming requests to the correct functional protocol module.",
    failureContexts: [
      {
        violation: "Endpoint Not Found",
        rule: "Runtime Directive R-4.1 (Addressing Scheme)",
        circumstance:
          "The request URL path does not map to any defined, active service endpoint.",
      },
      {
        violation: "Protocol Version Mismatch",
        rule: "Governance Policy G-7.0 (API Contract Enforcement)",
        circumstance:
          "The calling client is using a version of the API that has been deprecated or altered from the expected contract.",
      },
    ],
  },
  runtime: {
    description:
      "Manages the operational lifecycle, resource allocation, and execution environment.",
    failureContexts: [
      {
        violation: "Memory Leak Detected",
        rule: "System Directive S-10 (Resource Management)",
        circumstance:
          "Persistent object references are preventing garbage collection, leading to gradual system performance decay.",
      },
      {
        violation: "Dependency Resolution Failure",
        rule: "Development Policy D-2.2 (Package Contract Lock)",
        circumstance:
          "A required external library or internal module dependency could not be found or loaded by the execution environment.",
      },
    ],
  },
  schemas: {
    description:
      "Defines and validates the structural integrity of all data models.",
    failureContexts: [
      {
        violation: "Field Type Violation",
        rule: "Data Integrity Rule D-1.1 (Type Enforcement)",
        circumstance:
          "Attempting to store a non-numeric value into a field explicitly defined as integer.",
      },
      {
        violation: "Required Field Null",
        rule: "Governance Policy G-8.0 (Non-Nullable Constraint)",
        circumstance:
          "A mandatory field was submitted with a NULL or empty value, violating the schema contract.",
      },
    ],
  },
  sources: {
    description:
      "Validates and traces all incoming data inputs to their origin point.",
    failureContexts: [
      {
        violation: "Untraceable Payload Origin",
        rule: "Security Directive S-05 (Data Lineage Tracking)",
        circumstance:
          "Incoming data lacks headers or metadata linking it back to an approved, trusted input source.",
      },
      {
        violation: "Source Trust Level Too Low",
        rule: "Compliance Mandate C-2.3 (Risk Scoring)",
        circumstance:
          "The data originates from a known low-trust or unverified external source, requiring mandatory pre-processing quarantine.",
      },
    ],
  },
  team: {
    description:
      "Coordinates collaboration efforts and manages inter-module dependencies.",
    failureContexts: [
      {
        violation: "Dependency Cycle Detected",
        rule: "Architectural Rule A-1.0 (Circular Dependency Prevention)",
        circumstance:
          "Two or more protocols are attempting to call each other in a circular, unresolvable loop.",
      },
      {
        violation: "Role Ambiguity Error",
        rule: "Process Directive P-5.1 (Clear Ownership Assignment)",
        circumstance:
          "Multiple modules claim ownership of the same data segment or process flow simultaneously.",
      },
    ],
  },
};

// ----------------------
// LOGGING UTILITY (The Audit Stream)
// ----------------------
function addLogEntry(message, severity) {
  const timestamp = new Date().toLocaleTimeString("en-US", { hour12: false });
  // Use <br> for log entries to ensure HTML rendering works correctly.
  const entryHtml = `[${timestamp}] [${severity}]: ${message}`;
  systemLogs.push(entryHtml);
  renderAuditStream();
}

function renderAuditStream() {
  const logArea = document.getElementById("audit-log-area");
  if (logArea) {
    // Clear and redraw all entries for the "live" feel
    logArea.innerHTML = "";
    systemLogs.forEach((entry, index) => {
      let severityClass;
      if (entry.includes("[INFO]")) severityClass = "info";
      else if (entry.includes("[WARNING]")) severityClass = "warning";
      else severityClass = "error";

      const p = document.createElement("p");
      // USE innerHTML to preserve newline characters and formatting for logs
      p.className = `log-entry log-${severityClass}`;
      p.innerHTML = entry;
      logArea.appendChild(p);
    });
  }
}

// ----------------------
// PROTOCOL GATE LOGIC (The Engine)
// ----------------------

function initializeProtocolGate() {
  const protocolListDiv = document.getElementById("protocol-check-list");
  let html = "";
  for (const key in CORE_PROTOCOL_MANIFEST) {
    const manifestEntry = CORE_PROTOCOL_MANIFEST[key];

    html += `
         <div class="protocol-card" data-protocol="${key}">
             <strong>${key.replace(/([A-Z])/g, " $1").trim()} Protocol</strong>
             <!-- Use innerHTML here to ensure rich text (description) displays correctly -->
             <p>${manifestEntry.description}</p>
         </div>`;
  }
  protocolListDiv.innerHTML = html;
}

/**
 * @function monitorSystemHealth
 * Performs a background check on the system's overall health score, providing proactive warnings.
 */
function monitorSystemHealth() {
  // This is our continuous "Presence" check.
  // We simulate calculating an aggregate P_Score based on current manifest status.

  let protocolCount = Object.keys(CORE_PROTOCOL_MANIFEST).length;

  // Simulation: Randomly calculate a score (0 to 100) for demonstration purposes.
  const simulatedPScore = Math.random() * 80 + 20; // Range 20-100

  if (simulatedPScore >= 90) {
    addLogEntry(
      `[System Health Check] Protocol Score: ${Math.round(simulatedPScore)}%. System is Optimal.`,
      "INFO",
    );
  } else if (simulatedPScore >= 60 && simulatedPScore < 90) {
    // --- WARNING STATE TRIGGERED ---
    const warningMessage = `[WARNING] Protocol Score Degradation Detected (${Math.round(simulatedPScore)}%). A pre-emptive scan is required to identify the root cause of degradation.`;
    addLogEntry(warningMessage, "WARNING");
  } else {
    // P_Score < 60
    // --- CRITICAL STATE TRIGGERED ---
    const criticalMessage = `[ERROR] Critical Presence Failure Detected (P_Score: ${Math.round(simulatedPScore)}%). IMMEDIATE MANUAL OVERRIDE REQUIRED.`;
    addLogEntry(criticalMessage, "ERROR");
  }
}

async function runProtocolScan() {
  const button = document.getElementById("scan-button");
  const gateVisual = document.getElementById("gate-visual");

  // 1. Disable UI and set loading state
  button.disabled = true;
  button.textContent = "SCANNING...";
  document.querySelectorAll(".protocol-card").forEach((card) => {
    card.className = "protocol-card "; // Default to failure visually while scanning
  });
  gateVisual.className = "gate-visual";
  gateVisual.style.boxShadow = "inset 0 0 20px rgba(71, 128, 255, 0.1)";

  // 2. Simulate network delay and processing time (The core simulation)
  await new Promise((resolve) => setTimeout(resolve, 1500));

  // --- SIMULATED CORE PROTOCOL EXECUTION ---
  // const success = Math.random() > 0.3; // Overall pass rate check
  let success = true; // Assume success unless any protocol fails

  let scanResults = {};
  for (const key in CORE_PROTOCOL_MANIFEST) {
    const manifestEntry = CORE_PROTOCOL_MANIFEST[key];
    // Determine if the protocol fails randomly (approx 40% chance of failure)
    const passed = Math.random() > 0.1; // 90% chance to pass each protocol
    if (!passed) success = false; // If any protocol fails, overall success is false

    let message;
    if (!passed) {
      // --- DETAILED FAILURE LOGIC START ---
      // Select a random, detailed failure context for maximum diagnostic value
      const failureContext =
        manifestEntry.failureContexts[
          Math.floor(Math.random() * manifestEntry.failureContexts.length)
        ];

      // Format the message using <br> tags to ensure visual line breaks in innerHTML
      message = `FAILURE: ${failureContext.violation} | GOVERNING RULE: ${failureContext.rule}<br><span class="diagnostic-context">[Diagnostic Context]: ${failureContext.circumstance}</span>`;
    } else {
      message = "Compliance standards met.";
    }

    scanResults[key] = {
      passed: passed,
      msg: message,
    };

    // Update DOM and CSS classes immediately
    const cardElement = document.querySelector(
      `.protocol-card[data-protocol="${key}"]`,
    );
    if (cardElement) {
      cardElement.className =
        "protocol-card " + (passed ? "success" : "failure");
      // USE innerHTML here to render the complex, formatted diagnostic message correctly
      cardElement.querySelector("p").innerHTML = scanResults[key].msg;
    }
  }

  // 3. Finalize Gate State and Log Results
  if (success) {
    gateVisual.className = "gate-visual success";
    document.querySelector(".gate-status-text").textContent = "AUTHORIZED";
    addLogEntry("Protocol Scan Complete. Status: SUCCESS", "INFO");
    alert(
      `[SYSTEM LOG] Protocol Gate Finished.\nSuccess: YES \nMessage: Transaction authorized. Proceeding to next stage.`,
    );
  } else {
    gateVisual.className = "gate-visual failure";
    document.querySelector(".gate-status-text").textContent = "BLOCKED";
    addLogEntry("Protocol Scan Complete. Status: FAILURE", "ERROR");
    alert(
      `[SYSTEM LOG] Protocol Gate Finished.\nSuccess: NO \nMessage: System halted due to protocol failure.`,
    );
  }

  // 4. Reset UI controls (And restart monitoring)
  button.disabled = false;
  button.textContent = "RUN AXIOMATIC PROTOCOL SCAN";
}

/**
 * @function startPresenceMonitor
 * Initializes the background, continuous health check loop. This is the core real-time capability.
 */
function startPresenceMonitor() {
  // Clear any existing monitor to prevent overlap on reloads/restarts
  if (monitorIntervalId) clearInterval(monitorIntervalId);

  const monitorLoop = () => {
    // Call the logic that calculates P_Score and logs INFO, WARNING, or ERROR
    monitorSystemHealth();
  };

  // Set up a persistent interval check every 3 seconds.
  monitorIntervalId = setInterval(monitorLoop, 3000);
}

// ----------------------
// INITIALIZATION (The App Lifecycle)
// ----------------------
document.addEventListener("DOMContentLoaded", () => {
  // Initial state setup
  addLogEntry("Audit Stream Activated. Waiting for Protocol Scan...", "INFO");

  initializeProtocolGate();

  // Attach event listener to the button, which will call our simulation function
  document
    .getElementById("scan-button")
    .addEventListener("click", runProtocolScan);

  // CRITICAL: Start the background monitoring loop immediately upon loading.
  startPresenceMonitor();
});
