"""Evidence Manifest API — WQ-UNI-283.

FastAPI endpoint:
  GET /api/evidence/manifest?framework=<id>

Returns a structured manifest of every artifact satisfying each requirement
for the named compliance framework, citing each artifact by path + sha256 +
timestamp + owner, and flagging requirements with missing or stale evidence.

Query parameters:
  framework  — required; one of SOC2_TSC, EU_AI_ACT_ART12, EU_AI_ACT_ART14,
                HIPAA, LGPD

Response codes:
  200  — manifest generated successfully
  400  — unknown framework identifier
  500  — unexpected internal error
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

from src.protocols.runtime.compliance.evidence_manifest.manifest import ManifestEngine


app = FastAPI(
    title="Evidence Manifest API",
    description="Compliance evidence manifest endpoint (WQ-UNI-283)",
    version="1.0.0",
)

# Module-level engine — artifacts are collected lazily at request time.
# Tests may override by patching this variable or by patching collector.collect_all.
_engine = ManifestEngine()


def _get_engine() -> ManifestEngine:
    """Return the module-level ManifestEngine (replaceable in tests)."""
    return _engine


@app.get("/api/evidence/manifest")
def get_evidence_manifest(
    framework: str = Query(..., description="Framework identifier, e.g. SOC2_TSC"),
) -> JSONResponse:
    """Return a structured evidence manifest for the named compliance framework.

    The manifest lists every requirement for the framework, the artifacts that
    satisfy it (path + sha256 + timestamp + owner), and flags requirements as
    missing or stale where evidence is absent or outdated.
    """
    try:
        manifest = _get_engine().generate(framework)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(content=manifest.as_dict())


@app.get("/api/evidence/frameworks")
def list_frameworks() -> JSONResponse:
    """Return the list of supported framework identifiers."""
    return JSONResponse(content={"frameworks": _get_engine().supported_frameworks()})
