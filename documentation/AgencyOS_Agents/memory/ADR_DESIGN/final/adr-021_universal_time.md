---
name: ADR-21
title: Universal_Time
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

-- ============================================= --
ADR-010: Universal Time Standardization Protocol (UTC/ISO 8601) -----
DESCRIPTION: Mandates that all system components—including service logic, database schemas, and communication contracts—must use Coordinated Universal Time (UTC) and the ISO 8601 format for all date and time representation. This eliminates reliance on local time zones and ensures global temporal consistency for auditing and state tracking.
MANDATE LEVEL: CRITICAL/FOUNDATIONAL ----------------------
-- ============================================= --

## 📅 Rationale & Problem Statement (Why?)
The current system's reliance on various date/time formats (which may default to local time zones) creates significant risks:
1.  **Ambiguity:** Local time stamps can differ from the actual point-in-time event, leading to non-reproducible audits.
2.  **Compliance Risk:** Regulatory bodies mandate UTC for irrefutable logging and audit trails.
3.  **Debugging Nightmare:** Time discrepancies are one of the hardest bugs to reproduce or trace across time zones.

## 🌐 Solution (The Contract)
1.  **Time Standard:** All internal processing, storage, and external contracts must use **Coordinated Universal Time (UTC)**.
2.  **Format Mandate:** All date/time values MUST adhere strictly to the ISO 8601 standard: `YYYY-MM-DDTHH:MM:SSZ`.

## ⚙️ Implementation Steps & Ownership

### Phase 1: Database Schema Update (OWNER: DBA / DevOps)
All timestamp columns across all relevant tables must be updated to use a Time Zone aware type (`TIMESTAMP WITH TIME ZONE`). All migration scripts must incorporate explicit conversion functions (e.g., `AT TIME ZONE 'UTC'`) upon insertion or update, ensuring the data is *stored* as UTC time.

### Phase 2: Service Layer Update (OWNER: Backend Development)
All Python service modules (`StateService`, `ComplianceValidator`, etc.) must be refactored to adopt timezone-aware libraries (`pytz` or built-in `datetime.timezone`) for all time handling. Inputs from external APIs/users *must* be immediately converted to UTC before being passed to the database gateway.

### Phase 3: Contract Enforcement (OWNER: Backend Development)
The existing triggers must be updated to validate this contract law. They must check that incoming data fields requiring a timestamp are either null (if allowed) or, if populated, confirm they conform to the ISO 8601 format and have been correctly mapped to UTC by the preceding service layer logic.

## ♻️ Review & Future Proofing
*   **Future Guidance:** This ADR must be included in every onboarding guide for new developers and operations staff.
*   **Mandatory Tooling:** The `DatabaseGateway` is responsible for encapsulating this law, providing a single API method (`db_gateway.get_utc_timestamp()`) that handles all conversions internally.

---
## Decision Status: Accepted
This protocol elevates time zone handling from a best practice to a mandatory, non-bypassable system constraint.