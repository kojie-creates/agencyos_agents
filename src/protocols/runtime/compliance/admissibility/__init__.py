"""WQ-SEC-004 — Dynamic admissibility ingestion path (smoke skeleton).

Package marker. Module contents:
  - dynamic_path:     FastAPI APIRouter exposing POST /v1/admissibility/action + JWKS.
  - witness_keys:     Ed25519 keypair bootstrap, persistence, sign, JCS canonicalisation.
  - pipeline_adapter: ActionRequest -> AdmissionPipelineResult-shaped verdict (always-deny).
  - event_emission:   Wraps runtime/state/immutable_event_log.append_event with
                      subsystem="dynamic_action" convention.

Consumer-side FastAPI mounting is deferred to WQ-SEC-013 (no unified governance
app exists today — 23 separate FastAPI instances; see design doc §6.5).
"""
