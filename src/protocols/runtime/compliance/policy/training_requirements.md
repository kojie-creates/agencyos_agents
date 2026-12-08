---
version: "1.0"
ref: "policy:training_requirements/v1.0"
---

# Training Requirements — Gate 3

Training requirements for session actors before field work can commence.

## Format

```json
{
  "actor_id": "uuid",
  "required_trainings": [
    { "training_id": "string", "name": "string", "mandatory": true },
    { "training_id": "string", "name": "string", "mandatory": false }
  ]
}
```

## Mandatory Trainings

- **SECURITY_FUNDAMENTALS**: Security Awareness Fundamentals — mandatory
- **DATA_HANDLING**: Data Handling and Classification — mandatory
- **INCIDENT_RESPONSE**: Incident Response Procedures — mandatory
- **COMPLIANCE_OVERVIEW**: Compliance and Governance Overview — mandatory

## Optional Trainings

- **ADVANCED_THREAT**: Advanced Threat Modeling — optional
- **PRIVACY_ENGINEERING**: Privacy Engineering Practices — optional

## Policy

- Only **mandatory** trainings block gate passage.
- Completion status is verified via the training system adapter.
- Training requirements are actor-specific; resolve by `actor_id`.
