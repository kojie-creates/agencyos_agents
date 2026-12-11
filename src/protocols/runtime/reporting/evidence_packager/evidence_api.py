"""Evidence API — WQ-UNI-3236 (MOCK-BR-002 §4).

FastAPI REST endpoints for fetching audit-ready evidence packs.

Endpoints:
  GET /evidence/bundle/{framework_id}?org_id=X&window_days=90
      Returns a JSON evidence bundle for the given framework.

  GET /evidence/bundle/{framework_id}/export?format=json|csv
      Returns a downloadable evidence bundle in the requested format.

  GET /evidence/summary?org_id=X
      Returns an executive overview bundle covering all frameworks.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from src.protocols.runtime.compliance.evidence_manifest.manifest import ManifestEngine
from src.protocols.runtime.reporting.evidence_packager.export_formats import CSVExporter, JSONExporter
from src.protocols.runtime.reporting.evidence_packager.packager import EvidenceBundleExporter

app = FastAPI(
    title="Evidence Packager API",
    description="Audit-ready evidence bundle endpoints (MOCK-BR-002)",
    version="1.0.0",
)

# Module-level exporter — dependencies injected at module level for simplicity.
# Tests may override by patching the _get_exporter function.
_exporter: EvidenceBundleExporter | None = None


def _get_exporter() -> EvidenceBundleExporter:
    """Return the module-level EvidenceBundleExporter (replaceable in tests)."""
    global _exporter
    if _exporter is None:
        _exporter = EvidenceBundleExporter(
            manifest_engine=ManifestEngine(),
            compliance_monitor=None,  # type: ignore[arg-type]
            executive_summary_gen=None,
        )
    return _exporter


def configure_exporter(exporter: EvidenceBundleExporter) -> None:
    """Set the module-level exporter (inject dependencies at startup)."""
    global _exporter
    _exporter = exporter


@app.get("/evidence/bundle/{framework_id}")
def get_evidence_bundle(
    framework_id: str,
    org_id: str = Query("unknown", description="Tenant organisation identifier"),
    window_days: int = Query(90, description="Reporting window in days"),
) -> JSONResponse:
    """Return a JSON evidence bundle for the given framework."""
    try:
        exporter = _get_exporter()
        bundle = exporter.export(
            framework_id=framework_id,
            org_id=org_id,
            window_days=window_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return JSONResponse(content=bundle.as_dict())


@app.get("/evidence/bundle/{framework_id}/export", response_model=None)
def export_evidence_bundle(
    framework_id: str,
    org_id: str = Query("unknown", description="Tenant organisation identifier"),
    format: str = Query("json"),
    window_days: int = Query(90, description="Reporting window in days"),
) -> PlainTextResponse | JSONResponse:
    """Return a downloadable evidence bundle in the requested format."""
    try:
        exporter = _get_exporter()
        bundle = exporter.export(
            framework_id=framework_id,
            org_id=org_id,
            window_days=window_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if format == "csv":
        csv_exporter = CSVExporter()
        content = csv_exporter.export(bundle)
        return PlainTextResponse(
            content=content,
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="evidence_{framework_id}_{bundle.bundle_id[:8]}.csv"',
            },
        )

    json_exporter = JSONExporter()
    content = json_exporter.export(bundle)
    return PlainTextResponse(
        content=content,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="evidence_{framework_id}_{bundle.bundle_id[:8]}.json"',
        },
    )


@app.get("/evidence/summary")
def get_evidence_summary(
    org_id: str = Query("unknown", description="Tenant organisation identifier"),
) -> JSONResponse:
    """Return an executive overview bundle covering all frameworks."""
    try:
        exporter = _get_exporter()
        bundle = exporter.export_summary(org_id=org_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return JSONResponse(content=bundle.as_dict())
