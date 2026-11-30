"""Generate v2 AGENCYOS Postman collection from three curated OpenAPI specs.

Inputs (already authored, served as ground truth):
  tools/postman/openapi/dashboard.openapi.json       (port 7070)
  tools/postman/openapi/event-rest-api.openapi.json    (port 8001)
  tools/postman/openapi/runtime-ingress.openapi.json (port 8000 + 8010)

Output:
  tools/postman/v2_agencyos.json

Sections grouped by OpenAPI tag per spec. Path params bound to collection
variables. Sample bodies generated from JSONSchema. Auto-capture scripts on
common create/submit calls.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
SPEC_DIR = ROOT / "openapi"
OUT = ROOT / "v2_obewan_collection.json"

SPECS = [
    ("Dashboard (7070)", "dashboard.openapi.json", "base_url_dashboard"),
    ("event REST API (8001)", "event-rest-api.openapi.json", "base_url_event"),
    ("Runtime Ingress (8000)", "runtime-ingress.openapi.json", "base_url_runtime"),
]

VARS = [
    ("base_url_dashboard", "http://localhost:7070"),
    ("base_url_event", "http://localhost:8001"),
    ("base_url_runtime", "http://localhost:8000"),
    ("base_url_event_upload", "http://localhost:8010"),
    ("api_key", ""),
    ("org_id", "agencyos-test-org"),
    ("workflow_id", "customer-credit-decision"),
    # auto-captured
    ("session_id", ""),
    ("submission_id", ""),
    ("trace_id", ""),
    ("decision_id", ""),
    ("contestation_id", ""),
    ("override_id", ""),
    ("report_id", ""),
    ("framework_id", ""),
    ("article_ref", ""),
    ("rule_id", ""),
    ("agent_id", ""),
    ("snapshot_id", ""),
    ("hold_id", ""),
    ("proposal_id", ""),
    ("prequal_ref", ""),
    ("control_id", ""),
    ("gap_id", ""),
    ("category", ""),
    ("override_ref", ""),
    ("framework", ""),
]

PATH_PARAM_TO_VAR = {
    p: p
    for p in [
        "session_id",
        "submission_id",
        "trace_id",
        "decision_id",
        "contestation_id",
        "override_id",
        "report_id",
        "framework_id",
        "article_ref",
        "rule_id",
        "agent_id",
        "snapshot_id",
        "hold_id",
        "proposal_id",
        "prequal_ref",
        "control_id",
        "gap_id",
        "category",
        "framework",
        "workflow_id",
        "org_id",
    ]
}


def resolve_ref(spec: dict, ref: str) -> dict:
    parts = ref.lstrip("#/").split("/")
    node = spec
    for p in parts:
        node = node[p]
    return node


def example_for_schema(spec: dict, schema: dict, depth: int = 0) -> object:
    if depth > 6 or not isinstance(schema, dict):
        return None
    if "$ref" in schema:
        return example_for_schema(spec, resolve_ref(spec, schema["$ref"]), depth + 1)
    if "example" in schema:
        return schema["example"]
    if "examples" in schema and schema["examples"]:
        ex = schema["examples"]
        return ex[0] if isinstance(ex, list) else ex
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
    if "allOf" in schema:
        merged = {}
        for s in schema["allOf"]:
            r = example_for_schema(spec, s, depth + 1)
            if isinstance(r, dict):
                merged.update(r)
        return merged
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
            for k, sub in list(props.items())[:4]:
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
        if fmt == "binary":
            return ""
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


CAPTURE_RULES = [
    # (method, path_substring, [script lines])
    (
        "post",
        "/api/event/sessions",
        [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.session && j.session.session_id) pm.collectionVariables.set('session_id', j.session.session_id);",
            "  if (j.submission_id) pm.collectionVariables.set('submission_id', j.submission_id);",
            "}",
        ],
    ),
    (
        "post",
        "/submit",
        [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.submission_result) {",
            "    if (j.submission_result.trace_id) pm.collectionVariables.set('trace_id', j.submission_result.trace_id);",
            "    if (j.submission_result.decision_id) pm.collectionVariables.set('decision_id', j.submission_result.decision_id);",
            "  }",
            "  if (j.prism_report && j.prism_report.package_id) pm.collectionVariables.set('report_id', j.prism_report.package_id);",
            "}",
        ],
    ),
    (
        "post",
        "/api/demo/simulate-blocked-action",
        [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.trace_id) pm.collectionVariables.set('trace_id', j.trace_id);",
            "  if (j.decision_id) pm.collectionVariables.set('decision_id', j.decision_id);",
            "}",
        ],
    ),
    (
        "post",
        "/api/v1/contestations",
        [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.contestation_id) pm.collectionVariables.set('contestation_id', j.contestation_id);",
            "}",
        ],
    ),
    (
        "post",
        "/api/overrides",
        [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.override_id) pm.collectionVariables.set('override_id', j.override_id);",
            "}",
        ],
    ),
    (
        "post",
        "/api/v1/frameworks",
        [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.framework_id) pm.collectionVariables.set('framework_id', j.framework_id);",
            "}",
        ],
    ),
    (
        "post",
        "/api/prism/reports",
        [
            "if (pm.response.code < 300) {",
            "  var j = pm.response.json();",
            "  if (j.report_id) pm.collectionVariables.set('report_id', j.report_id);",
            "  if (j.id) pm.collectionVariables.set('report_id', j.id);",
            "}",
        ],
    ),
]


def capture_script(method: str, path: str) -> list[str] | None:
    for m, sub, lines in CAPTURE_RULES:
        if method.lower() == m and sub in path:
            return lines
    return None


def needs_org_header(path: str, op: dict) -> bool:
    # Send X-Org-ID by default unless auth-only path
    if path.startswith("/api/auth/"):
        return False
    if path.startswith("/api/stripe-webhook"):
        return False
    return True


def needs_api_key(path: str, method: str) -> bool:
    # event list endpoint requires X-API-Key
    return path == "/api/event/sessions" and method.lower() == "get"


def build_request(spec: dict, base_var: str, method: str, path: str, op: dict) -> dict:
    raw_path, parts = path_to_postman(path)
    headers = []
    if needs_org_header(path, op):
        headers.append({"key": "X-Org-ID", "value": "{{org_id}}"})
    if needs_api_key(path, method):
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
                "raw": json.dumps(example, indent=2, default=str),
                "options": {"raw": {"language": "json"}},
            }
            headers.append({"key": "Content-Type", "value": "application/json"})
        elif "multipart/form-data" in content:
            schema = content["multipart/form-data"].get("schema", {})
            props = schema.get("properties", {}) if isinstance(schema, dict) else {}
            formdata = []
            for k, sub in props.items():
                fmt = sub.get("format") if isinstance(sub, dict) else None
                if fmt == "binary":
                    formdata.append({"key": k, "type": "file", "src": []})
                else:
                    formdata.append({"key": k, "value": "", "type": "text"})
            body = {"mode": "formdata", "formdata": formdata}
        elif "application/x-www-form-urlencoded" in content:
            body = {"mode": "urlencoded", "urlencoded": []}

    url_obj = {
        "raw": "{{" + base_var + "}}" + raw_path,
        "host": ["{{" + base_var + "}}"],
        "path": parts,
    }

    qparams = [p for p in op.get("parameters", []) if p.get("in") == "query"]
    if qparams:
        q = []
        for p in qparams:
            name = p["name"]
            sample = ""
            if name in PATH_PARAM_TO_VAR:
                sample = "{{" + PATH_PARAM_TO_VAR[name] + "}}"
            elif name == "org_id":
                sample = "{{org_id}}"
            q.append(
                {"key": name, "value": sample, "disabled": not p.get("required", False)}
            )
        url_obj["query"] = q

    summary = op.get("summary") or op.get("operationId") or path
    item = {
        "name": f"{method.upper()} {path} — {summary}",
        "request": {
            "method": method.upper(),
            "header": headers,
            "url": url_obj,
        },
    }
    if body:
        item["request"]["body"] = body
    if op.get("description"):
        item["request"]["description"] = op["description"]

    test = capture_script(method, path)
    if test:
        item["event"] = [
            {
                "listen": "test",
                "script": {"exec": test, "type": "text/javascript"},
            }
        ]
    return item


def build_spec_group(label: str, spec_path: Path, base_var: str) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    info = spec.get("info", {})
    by_tag: dict[str, list] = {}
    untagged: list = []
    for path, methods in sorted(spec.get("paths", {}).items()):
        for method, op in methods.items():
            if method.lower() not in ("get", "post", "put", "delete", "patch"):
                continue
            tags = op.get("tags", [])
            item = build_request(spec, base_var, method, path, op)
            if tags:
                by_tag.setdefault(tags[0], []).append(item)
            else:
                untagged.append(item)
    sections = []
    for tag in sorted(by_tag.keys()):
        sections.append({"name": tag, "item": by_tag[tag]})
    if untagged:
        sections.append({"name": "Untagged", "item": untagged})
    desc_lines = [info.get("description") or ""]
    servers = spec.get("servers", [])
    if servers:
        desc_lines.append("\n**Servers:**")
        for s in servers:
            desc_lines.append(f"- `{s.get('url')}` — {s.get('description','')}")
    return {
        "name": f"{label} — {info.get('title','')} v{info.get('version','')}".strip(
            " —"
        ),
        "description": "\n".join(desc_lines).strip(),
        "item": sections,
    }


def main() -> None:
    groups = []
    total = 0
    for label, fname, base_var in SPECS:
        g = build_spec_group(label, SPEC_DIR / fname, base_var)
        groups.append(g)
        cnt = sum(len(s["item"]) for s in g["item"])
        total += cnt
        print(f"  {label}: {len(g['item'])} sections, {cnt} requests")

    collection = {
        "info": {
            "name": "OBEWAN v2",
            "_postman_id": "obewan-v2",
            "description": (
                "v2 collection — built 2026-05-08 from three curated OpenAPI specs in "
                "`tools/postman/openapi/`. Source of truth: hand-authored specs (NOT live "
                "FastAPI dumps).\n\n"
                "## Servers\n"
                "- `base_url_dashboard` (7070): `python dashboard/server.py`\n"
                "- `base_url_event` (8001): `python -m uvicorn runtime.event.rest_api:get_default_app --port 8001`\n"
                "- `base_url_runtime` (8000): `python -m uvicorn tools.mcp.server.main:app --workers 1 --port 8000`\n"
                "- `base_url_event_upload` (8010): `python tools/mcp/server/dev_runner_event_upload.py`\n\n"
                "## Auth\n"
                "- `X-Org-ID` sent on most endpoints.\n"
                "- `X-API-Key` required on `GET /api/event/sessions` (set `api_key` variable).\n"
                "- Dashboard `/api/auth/*` issues session — capture per app.\n\n"
                "## Auto-captured variables\n"
                "Submit/contestation/override/framework create endpoints set "
                "`session_id`, `trace_id`, `decision_id`, `contestation_id`, `override_id`, "
                "`framework_id`, `report_id` automatically."
            ),
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [{"key": k, "value": v, "type": "string"} for k, v in VARS],
        "item": groups,
    }

    OUT.write_text(json.dumps(collection, indent=2), encoding="utf-8")
    print(
        f"\nwrote {OUT} ({OUT.stat().st_size} bytes, {total} requests across {len(groups)} servers)"
    )


if __name__ == "__main__":
    main()
