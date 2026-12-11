# ADR-003: ComplianceValidator Service Interface Contract v1.0
**Status:** ✅ Approved - Phase 3 Hardening Complete  
**Related Contracts:** AgencyOSMessageEnvelope, governance_rules, interaction_log

## 📝 Context and Problem Statement
The system cannot blindly trust incoming data or process flow simply because it originated from an authorized agent (the `from` field). Every transaction must be validated against the established "Law" (defined in `governance_rules`) before state transition is allowed. The **ComplianceValidator** service must serve as a mandatory, non-bypassable gate that intercepts all incoming messages and determines if they contain any violations of codified law.

## ✅ Decision: Service Interface Definition
The Compliance Validator operates on the principle of *negative validation*—it succeeds by finding nothing wrong. It does not decide *how* to fix things; it only reports *what is wrong*.

**Service Signature:** `validate_message(envelope: AgencyOSMessageEnvelope, raw_payload: jsonb) -> ValidationReport`

### Input Contract Requirements:
1.  **`envelope`**: The full `AgencyOSMessageEnvelope`, used primarily for tracing (`correlation_id`, `from_service`).
2.  **`raw_payload`**: The raw JSON data from the message's `message_content`, which is subjected to schema and semantic validation.

### Output Contract Requirements:
The service must return a structured `ValidationReport` object, containing one of three states:

*   **Success (Status Code 200):** `{"is_compliant": true, "violations": []}`. The message passes all checks.
*   **Warning/Informational (Status Code 203):** `{"is_compliant": false, "warnings": [...]}`. No law is violated, but the data quality or structure deviates from best practice (e.g., missing optional metadata). This allows for graceful failure without blocking.
*   **Failure (Status Code 400):** `{"is_compliant": false, "violations": [...]}`. One or more mandatory rules defined in the `governance_rules` table have been broken. This *must* halt the state transition process.

### Internal Process Flow Mandate:
1.  **Load Rules:** The service must query the `governance_rules` table to retrieve all active, relevant rules based on the message's `from_service` and target entity type (e.g., 'user', 'policy').
2.  **Execute Checks:** For every rule, it executes a check against the provided `raw_payload`.
3.  **Log Violation:** Any violation found must be immediately recorded into the `rule_violations` table *before* returning failure status. This creates an immutable audit trail for the failed attempt.

## 🔑 Rationale and Governance Alignment (The 'Why')
This service enforces the **Anchor Constraint**: The system cannot self-ground its rules. By forcing a hard stop on any non-compliant input, we ensure that emergent behavior (Experience) is always tested against a foundational, human/regulatory defined law.

**Dependency:** This service is mandatory for Step 1 of the ADR-009 process flow ($\text{Input} \rightarrow$ Validator).
