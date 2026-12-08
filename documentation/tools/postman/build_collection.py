"""Generate AGENCYOS Postman collection from live OpenAPI dumps.

Run after dumping:
  curl -s http://localhost:8001/openapi.json > tools/postman/openapi/event_8001.openapi.json
  curl -s http://localhost:8000/openapi.json > tools/postman/openapi/mcp_8000.openapi.json
  python tools/postman/build_collection.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
SPEC_event = ROOT / "openapi" / "event_8001.openapi.json"
SPEC_MCP = ROOT / "openapi" / "mcp_8000.openapi.json"
OUT = ROOT / "OBEXGATE_Live_Test.json"

VARS = [
    ("base_url_event", "http://localhost:8001"),
    ("base_url_mcp", "http://localhost:8000"),
    ("api_key", ""),
    ("org_id", "agencyos-test-org"),
    ("session_id", ""),
    ("trace_id", ""),
    ("decision_id", ""),
    ("contestation_id", ""),
    ("override_id", ""),
    ("report_id", ""),
    ("framework_id", ""),
    ("rule_id", ""),
    ("agent_id", ""),
    ("snapshot_id", ""),
    ("hold_id", ""),
    ("proposal_id", ""),
    ("prequal_ref", ""),
    ("workflow_id", "customer-credit-decision"),
]

# Section grouping rules: (section_name, predicate)
SECTION_RULES_event = [
    ("1. Sessions", lambda p: p.startswith("/api/event/sessions")),
    ("2. DSI", lambda p: p.startswith("/api/event/dsi")),
    ("3. PRISM Reports", lambda p: p.startswith("/api/prism/")),
    (
        "4. Authority + Contestations",
        lambda p: p.startswith("/api/v1/authority")
        or p.startswith("/api/v1/contestations"),
    ),
    ("5. Frameworks", lambda p: p.startswith("/api/v1/frameworks")),
]

SECTION_RULES_MCP = [
    (
        "1. Health + Trust",
        lambda p: p in ("/healthz", "/debug") or p.startswith("/api/trust/"),
    ),
    ("2. Metrics + Monitor", lambda p: p.startswith("/api/metrics") or p == "/monitor"),
    (
        "3. Evaluate + Demo",
        lambda p: p.startswith("/api/evaluate") or p.startswith("/api/demo/"),
    ),
    ("4. Events", lambda p: p.startswith("/api/events/")),
    (
        "5. Trace + Replay",
        lambda p: p == "/api/trace"
        or p.startswith("/api/replay/")
        or p.startswith("/api/reports/"),
    ),
    ("6. Decision", lambda p: p.startswith("/api/decision/")),
    (
        "7. Boundary + Attribution",
        lambda p: p.startswith("/api/boundary/") or p.startswith("/api/attribution/"),
    ),
    ("8. Regulator Proof", lambda p: p.startswith("/regulator/proof/")),
    (
        "9. Audit Export",
        lambda p: p.startswith("/api/audit/")
        or p.startswith("/api/export/")
        or p.startswith("/api/access-log")
        or p.startswith("/api/snapshot/"),
    ),
    ("10. Scope", lambda p: p.startswith("/api/scope/")),
    ("11. Coverage", lambda p: p.startswith("/api/coverage/")),
    ("12. Compliance", lambda p: p.startswith("/api/compliance/")),
    ("13. Governance", lambda p: p.startswith("/api/governance/")),
    ("14. Overrides", lambda p: p.startswith("/api/overrides")),
    (
        "15. Retention + Legal Hold",
        lambda p: p.startswith("/api/retention/") or p.startswith("/api/legal-hold/"),
    ),
    (
        "16. Roles + Users",
        lambda p: p.startswith("/api/roles") or p.startswith("/api/users"),
    ),
    (
        "17. Agents + Sessions + State",
        lambda p: p.startswith("/agents") or p in ("/sessions", "/state"),
    ),
    ("18. Prequal", lambda p: p.startswith("/api/prequal/")),
    ("19. event Upload (proxy)", lambda p: p.startswith("/api/event/")),
    ("20. PRISM (proxy)", lambda p: p.startswith("/api/prism/")),
    ("21. Chat + UI", lambda p: p in ("/chat", "/")),
]

PATH_PARAM_TO_VAR = {
    "session_id": "session_id",
    "submission_id": "session_id",
    "trace_id": "trace_id",
    "decision_id": "decision_id",
    "contestation_id": "contestation_id",
    "override_id": "override_id",
    "report_id": "report_id",
    "framework_id": "framework_id",
    "rule_id": "rule_id",
    "proposal_id": "proposal_id",
    "agent_id": "agent_id",
    "snapshot_id": "snapshot_id",
    "hold_id": "hold_id",
    "prequal_ref": "prequal_ref",
    "workflow_id": "workflow_id",
    "org_id": "org_id",
    "gap_id": "gap_id",
    "article_ref": "article_ref",
    "control_id": "control_id",
    "framework": "framework_id",
    "category": "category",
    "full_path": "full_path",
}


def resolve_ref(spec: dict, ref: str) -> dict:
    parts = ref.lstrip("#/").split("/")
    node = spec
    for p in parts:
        node = node[p]
    return node


def example_for_schema(spec: dict, schema: dict, depth: int = 0) -> object:
    if depth > 6:
        return None
    if "$ref" in schema:
        return example_for_schema(spec, resolve_ref(spec, schema["$ref"]), depth + 1)
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    if "enum" in schema and schema["enum"]:
        return schema["enum"][0]
    if "anyOf" in schema:
        for s in schema["anyOf"]:
            if s.get("type") != "null":
                return example_for_schema(spec, s, depth + 1)
        return None
    if "oneOf" in schema:
        return example_for_schema(spec, schema["oneOf"][0], depth + 1)
    t = schema.get("type")
    if t == "object" or "properties" in schema:
        out = {}
        props = schema.get("properties", {})
        required = set(schema.get("required", []))
        for k, sub in props.items():
            if required and k not in required:
                continue
            out[k] = example_for_schema(spec, sub, depth + 1)
        if not out and props:
            for k, sub in list(props.items())[:3]:
                out[k] = example_for_schema(spec, sub, depth + 1)
        return out
    if t == "array":
        items = schema.get("items", {})
        return [example_for_schema(spec, items, depth + 1)] if items else []
    if t == "integer":
        return 0
    if t == "number":
        return 0.0
    if t == "boolean":
        return False
    if t == "string":
        fmt = schema.get("format")
        if fmt == "date-time":
            return "2026-05-04T00:00:00Z"
        if fmt == "date":
            return "2026-05-04"
        if fmt == "uuid":
            return "00000000-0000-0000-0000-000000000000"
        return ""
    return None


def path_to_postman(path: str) -> tuple[str, list[str]]:
    raw_parts = []
    parts = []
    for seg in path.strip("/").split("/"):
        m = re.fullmatch(r"\{([^}]+)\}", seg)
        if m:
            var = PATH_PARAM_TO_VAR.get(m.group(1), m.group(1))
            raw_parts.append(f"{{{{{var}}}}}")
            parts.append(f"{{{{{var}}}}}")
        else:
            raw_parts.append(seg)
            parts.append(seg)
    return "/" + "/".join(raw_parts), parts


def build_request(
    spec: dict,
    base_var: str,
    method: str,
    path: str,
    op: dict,
    send_org: bool,
    send_api_key: bool,
) -> dict:
    raw_path, parts = path_to_postman(path)
    headers = []
    if send_org:
        headers.append({"key": "X-Org-ID", "value": "{{org_id}}"})
    if send_api_key:
        headers.append({"key": "X-API-Key", "value": "{{api_key}}"})

    body = None
    rb = op.get("requestBody")
    if rb:
        content = rb.get("content", {})
        if "application/json" in content:
            schema = content["application/json"].get("schema", {})
            example = example_for_schema(spec, schema)
            body = {
                "mode": "raw",
                "raw": json.dumps(example, indent=2),
                "options": {"raw": {"language": "json"}},
            }
            headers.append({"key": "Content-Type", "value": "application/json"})
        elif "multipart/form-data" in content:
            body = {"mode": "formdata", "formdata": []}

    url_obj = {
        "raw": "{{" + base_var + "}}" + raw_path,
        "host": ["{{" + base_var + "}}"],
        "path": parts,
    }

    # Query params
    qparams = [p for p in op.get("parameters", []) if p.get("in") == "query"]
    if qparams:
        q = []
        for p in qparams:
            name = p["name"]
            sample = ""
            if name == "trace_id":
                sample = "{{trace_id}}"
            elif name == "org_id":
                sample = "{{org_id}}"
            q.append(
                {"key": name, "value": sample, "disabled": not p.get("required", False)}
            )
        url_obj["query"] = q

    req = {"method": method.upper(), "header": headers, "url": url_obj}
    if body:
        req["body"] = body

    item = {
        "name": f"{method.upper()} {path}",
        "request": req,
    }

    # Capture scripts
    test_script = capture_script(method, path)
    if test_script:
        item["event"] = [
            {
                "listen": "test",
                "script": {"exec": test_script, "type": "text/javascript"},
            }
        ]
    return item


def capture_script(method: str, path: str) -> list[str] | None:
    m = method.lower()
    if m == "post" and path == "/api/event/sessions":
        return [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.session && j.session.session_id) {",
            "    pm.collectionVariables.set('session_id', j.session.session_id);",
            "  }",
            "}",
        ]
    if m == "post" and path.endswith("/submit"):
        return [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.submission_result) {",
            "    if (j.submission_result.trace_id) pm.collectionVariables.set('trace_id', j.submission_result.trace_id);",
            "    if (j.submission_result.decision_id) pm.collectionVariables.set('decision_id', j.submission_result.decision_id);",
            "  }",
            "  if (j.prism_report && j.prism_report.package_id) pm.collectionVariables.set('report_id', j.prism_report.package_id);",
            "}",
        ]
    if m == "post" and path == "/api/demo/simulate-blocked-action":
        return [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.trace_id) pm.collectionVariables.set('trace_id', j.trace_id);",
            "  if (j.decision_id) pm.collectionVariables.set('decision_id', j.decision_id);",
            "}",
        ]
    if m == "post" and path == "/api/v1/contestations":
        return [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.contestation_id) pm.collectionVariables.set('contestation_id', j.contestation_id);",
            "}",
        ]
    if m == "post" and path == "/api/overrides":
        return [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.override_id) pm.collectionVariables.set('override_id', j.override_id);",
            "}",
        ]
    if m == "post" and path == "/api/v1/frameworks":
        return [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.framework_id) pm.collectionVariables.set('framework_id', j.framework_id);",
            "}",
        ]
    return None


def build_section(
    spec: dict, base_var: str, rules: list, send_org_default: bool
) -> list[dict]:
    sections: dict[str, list] = {name: [] for name, _ in rules}
    other: list = []
    paths = spec.get("paths", {})
    for path, methods in paths.items():
        if path.startswith("/v1/"):
            continue  # skip versioned mirror
        if path == "/{full_path}":
            continue
        for method, op in methods.items():
            if method not in ("get", "post", "put", "delete", "patch"):
                continue
            send_api_key = (
                base_var == "base_url_event"
                and path.startswith("/api/event/sessions")
                and method == "get"
            )
            item = build_request(
                spec, base_var, method, path, op, send_org_default, send_api_key
            )
            placed = False
            for name, pred in rules:
                if pred(path):
                    sections[name].append(item)
                    placed = True
                    break
            if not placed:
                other.append(item)
    out = []
    for name, _ in rules:
        if sections[name]:
            out.append({"name": name, "item": sections[name]})
    if other:
        out.append({"name": "Other", "item": other})
    return out


def gov_r_section() -> dict:
    rules = [
        ("8a. GOV-R001 No Provenance", {"input_source": "UNKNOWN"}),
        ("8b. GOV-R002 Assumed Authority", {"authority_binding": None}),
        ("8c. GOV-R003 Stale Inputs", {"input_source": "EXTERNAL_FEED"}),
        (
            "8d. GOV-R004 No Execution Boundary",
            {"transformation": "score_credit_application"},
        ),
        ("8e. GOV-R005 Manual Verification", {"verification_method": "NONE"}),
        ("8f. GOV-R006 Unassigned Owner", {"owner_id": None}),
        ("8g. GOV-R007 Attestation Expired", {"attestation_status": "EXPIRED"}),
        ("8h. GOV-R008 Algorithm Deprecated", {"algorithm_phase": "DEPRECATED"}),
        ("8i. GOV-R009 Missing Actor Role", {"actor_role": None}),
        ("8j. GOV-R010 PQC Unavailable", {"pqc_status": "UNAVAILABLE"}),
        (
            "8k. Fire All 10 Rules",
            {
                "input_source": "UNKNOWN",
                "authority_binding": None,
                "transformation": "score_credit_application",
                "verification_method": "NONE",
                "owner_id": None,
                "attestation_status": "EXPIRED",
                "algorithm_phase": "DEPRECATED",
                "actor_role": None,
                "pqc_status": "UNAVAILABLE",
            },
        ),
    ]
    items = []
    for name, step in rules:
        body = {"workflow_id": "{{workflow_id}}", "actor_id": "sdk_actor", "step": step}
        items.append(
            {
                "name": name,
                "request": {
                    "method": "POST",
                    "header": [{"key": "Content-Type", "value": "application/json"}],
                    "body": {
                        "mode": "raw",
                        "raw": json.dumps(body, indent=2),
                        "options": {"raw": {"language": "json"}},
                    },
                    "url": {
                        "raw": "{{base_url_mcp}}/api/evaluate",
                        "host": ["{{base_url_mcp}}"],
                        "path": ["api", "evaluate"],
                    },
                },
            }
        )
    return {
        "name": "MCP — GOV-R Rule Fixtures",
        "description": "POST /api/evaluate payloads triggering each GOV-R gap rule.",
        "item": items,
    }


def benchmark_section() -> dict:
    open_body = {
        "domains": [
            "execution_boundary_ownership",
            "evidence_quality",
            "gate_integrity_under_pressure",
            "legal_and_liability_exposure",
        ]
    }
    submit_body = {
        "field_values": {
            "session": {
                "session_reference": "BENCH-{{$timestamp}}",
                "assessment_type": "initial",
                "session_date_of_intake": "2026-05-04",
            },
            "domain_responses": {
                "execution_boundary_ownership": {
                    "boundary_defined": "yes",
                    "enforcement_mechanism": "event_gate",
                    "authority_holder": "bench_org",
                    "authority_valid": True,
                    "ttl_valid": True,
                    "risk_valid": True,
                },
                "evidence_quality": {
                    "evidence_traceable": "yes",
                    "evidence_freshness_days": 30,
                    "evidence_chain_intact": True,
                },
                "gate_integrity_under_pressure": {
                    "gate_mechanism": "event_blocking",
                    "bypass_possible": False,
                    "stress_tested": True,
                },
                "legal_and_liability_exposure": {
                    "liability_framework": "eu_ai_act",
                    "consequence_owner": "bench_org_legal",
                    "regulatory_mapping": "complete",
                },
            },
            "diagnostic": {
                "system_criticality": "low",
                "deployment_scope": "test",
                "regulatory_regime": "benchmark",
                "review_urgency": "standard",
            },
        }
    }
    items = [
        {
            "name": "Bench: Open Session",
            "event": [
                {
                    "listen": "test",
                    "script": {
                        "exec": [
                            "var j = pm.response.json();",
                            "if (j.session) pm.collectionVariables.set('session_id', j.session.session_id);",
                        ]
                    },
                }
            ],
            "request": {
                "method": "POST",
                "header": [
                    {"key": "Content-Type", "value": "application/json"},
                    {"key": "X-Org-ID", "value": "{{org_id}}"},
                ],
                "body": {
                    "mode": "raw",
                    "raw": json.dumps(open_body, indent=2),
                    "options": {"raw": {"language": "json"}},
                },
                "url": {
                    "raw": "{{base_url_event}}/api/event/sessions",
                    "host": ["{{base_url_event}}"],
                    "path": ["api", "event", "sessions"],
                },
            },
        },
        {
            "name": "Bench: Submit",
            "event": [
                {
                    "listen": "test",
                    "script": {
                        "exec": [
                            "var j = pm.response.json();",
                            "if (j.submission_result && j.submission_result.trace_id)",
                            "  pm.collectionVariables.set('trace_id', j.submission_result.trace_id);",
                        ]
                    },
                }
            ],
            "request": {
                "method": "POST",
                "header": [
                    {"key": "Content-Type", "value": "application/json"},
                    {"key": "X-Org-ID", "value": "{{org_id}}"},
                ],
                "body": {
                    "mode": "raw",
                    "raw": json.dumps(submit_body, indent=2),
                    "options": {"raw": {"language": "json"}},
                },
                "url": {
                    "raw": "{{base_url_event}}/api/event/sessions/{{session_id}}/submit",
                    "host": ["{{base_url_event}}"],
                    "path": ["api", "event", "sessions", "{{session_id}}", "submit"],
                },
            },
        },
        {
            "name": "Bench: Trace",
            "request": {
                "method": "GET",
                "header": [{"key": "X-Org-ID", "value": "{{org_id}}"}],
                "url": {
                    "raw": "{{base_url_mcp}}/api/trace?trace_id={{trace_id}}&org_id={{org_id}}",
                    "host": ["{{base_url_mcp}}"],
                    "path": ["api", "trace"],
                    "query": [
                        {"key": "trace_id", "value": "{{trace_id}}"},
                        {"key": "org_id", "value": "{{org_id}}"},
                    ],
                },
            },
        },
        {
            "name": "Bench: Audit Bundle",
            "request": {
                "method": "GET",
                "header": [{"key": "X-Org-ID", "value": "{{org_id}}"}],
                "url": {
                    "raw": "{{base_url_mcp}}/api/export/audit-bundle",
                    "host": ["{{base_url_mcp}}"],
                    "path": ["api", "export", "audit-bundle"],
                },
            },
        },
    ]
    return {
        "name": "Benchmark Runner",
        "description": "End-to-end open→submit→trace→bundle. Run via Collection Runner with 0ms delay.",
        "item": items,
    }


def main() -> None:
    event = json.loads(SPEC_event.read_text(encoding="utf-8"))
    mcp = json.loads(SPEC_MCP.read_text(encoding="utf-8"))

    event_group = {
        "name": "event API (port 8001)",
        "description": "event Intake REST API. Sessions, validation, submit, DSI, PRISM, authority, contestations, frameworks.",
        "item": build_section(
            event, "base_url_event", SECTION_RULES_event, send_org_default=True
        ),
    }
    mcp_group = {
        "name": "MCP Server (port 8000)",
        "description": "Runtime ingress + governance + accountability + compliance + retention. Note: /v1/* mirror omitted (use unversioned).",
        "item": build_section(
            mcp, "base_url_mcp", SECTION_RULES_MCP, send_org_default=True
        ),
    }

    collection = {
        "info": {
            "name": "AGENCYOS Live Test",
            "_postman_id": "agencyos-live-test",
            "description": (
                "Regenerated 2026-05-04 from live OpenAPI dumps "
                "(tools/postman/openapi/). Source of truth: FastAPI auto-spec.\n\n"
                "## Servers\n- event Intake (8001): `python -m uvicorn runtime.event.rest_api:get_default_app --port 8001`\n"
                "- MCP Server (8000): `python -m uvicorn tools.mcp.server.main:app --port 8000`\n\n"
                "## Auth\n- Most event endpoints accept `X-Org-ID`. `GET /api/event/sessions` requires `X-API-Key`.\n\n"
                "## Variables\nSet `api_key` for event list endpoints. `session_id`/`trace_id`/`decision_id` auto-captured."
            ),
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [{"key": k, "value": v, "type": "string"} for k, v in VARS],
        "item": [event_group, mcp_group, gov_r_section(), benchmark_section()],
    }

    OUT.write_text(json.dumps(collection, indent=2), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
    print(f"  event sections: {len(event_group['item'])}")
    print(f"  MCP sections: {len(mcp_group['item'])}")


if __name__ == "__main__":
    main()
