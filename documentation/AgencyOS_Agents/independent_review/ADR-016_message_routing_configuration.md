# ADR-016 Message Routing Configuration Pattern (Draft)
*Status:* Proposed (Awaiting Implementation & Review)
*Date:* YYYY-MM-DD

## Goal
To centralize, validate, and enforce the mapping between a logical `Message Type` and its physical message transport configuration: `{Exchange Name}`, `{Target Queue Name}`, and `{Binding Key/Routing Key}`. This moves routing key determination from ad-hoc code logic to a centralized, declarative mechanism, greatly enhancing system robustness.

## Problem Addressed
Currently, the relationship between a conceptual "Message Type" (e.g., `compliance.audits`) and its physical routing key (`compliance.audits` or similar) is scattered across multiple service modules and environment variables. This creates coupling risk and makes auditing the message flow difficult.

## Proposed Solution: Centralized Configuration Service
A dedicated helper function, `determine_routing_configuration(message_type: str)`, should be implemented in core services (like `IntakeGateService`).

This function must accept a high-level string identifier (`message_type`) and return a structured dictionary containing the full publishing configuration.

### Required Output Schema:
The helper function must return:
```python
Dict[str, str] = {
    "exchange": "agencyos_exchange",
    "queue_name": "compliance_events", # The binding target (for logging/tracking)
    "routing_key": "compliance.audits", # The key used for routing
}
```

### Key Logic Points:
1.  **Environment Overrides:** The logic must respect environment variables for production overrides (`RABBITMQ_*`).
2.  **Fallback:** If no specific configuration is found, a safe default (e.g., `intake_gateway.default`) must be used or an exception raised if the message type is critical.

## Implementation Details
The function signature and logic should mirror the pattern provided in the Architectural Analysis Report. This requires updating service modules like `IntakeGateService.py` to call this helper *before* calling `basic_publish`.