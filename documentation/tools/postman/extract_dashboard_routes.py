"""
Extract dashboard server routes from BaseHTTPRequestHandler dispatch chain.

Reads dashboard/server.py, parses if/elif parsed.path == "..." and
re.match(...) dispatch arms in do_GET/do_POST/do_DELETE/do_PATCH, then emits
a Postman collection JSON for port 7070 with semantic parameter naming.

Usage:
    python tools/postman/extract_dashboard_routes.py [--output COLLECTION.json]
"""

import json
import re
import sys
from pathlib import Path

SERVER_PY = Path(__file__).resolve().parent.parent.parent / "dashboard" / "server.py"
COLLECTION_LABEL = "AGENCYOS Dashboard (7070)"
COLLECTION_DESCRIPTION = (
    "Auto-extracted from dashboard/server.py BaseHTTPRequestHandler dispatch "
    "chain. Paths served directly by port 7070. "
    "Auth: Authorization: Bearer {{session_token}} for routes behind /api/auth/*. "
    "Auto-generated — bodies marked TODO where not obvious."
)
BASE_URL = "{{base_url_dashboard}}"

# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

# Common param-name heuristics keyed by path prefix
_PATH_PARAM_HINTS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"event/sessions/.*submit"), "session_id"),
    (re.compile(r"event/sessions/"), "session_id"),
    (re.compile(r"users/.*deactivate"), "user_id"),
    (re.compile(r"users/.*reset"), "user_id"),
    (re.compile(r"users/"), "uid"),
    (re.compile(r"workflows/"), "name"),
    (re.compile(r"prequal/sessions/"), "ref"),
    (re.compile(r"pipeline.*status/"), "job_id"),
    (re.compile(r"prism/reports/.*history"), "report_id"),
    (re.compile(r"prism/reports/.*narrative"), "id"),
    (re.compile(r"prism/reports/.*export"), "id"),
    (re.compile(r"prism/reports/"), "id"),
    (re.compile(r"prism/report/"), "assessment_id"),
    (re.compile(r"contestations/"), "id"),
    (re.compile(r"compliance/decisions/"), "id"),
    (re.compile(r"compliance/live/"), "tenant_id"),
    (re.compile(r"organizations/"), "org_id"),
    (re.compile(r"framework/validation/"), "validation_id"),
    (re.compile(r"policy/map/"), "binding_id"),
]


def _name_param(path: str, var_name: str | None, idx: int) -> str:
    """Pick param name: variable name from code > path heuristic > positional."""
    if var_name:
        return var_name
    for pattern, hint in _PATH_PARAM_HINTS:
        if pattern.search(path):
            return hint
    return f"param_{idx}" if idx > 0 else "id"


def _re_pattern_to_path(pattern: str) -> str:
    """Convert regex pattern to Postman-friendly path template.

    Handles:
      - Strip ^ / $ anchors
      - Strip trailing (\\?|$) / (\\?|) query-optional groups
      - Replace \\/ with /
      - Replace [^/]+ with {{param}} placeholders
    """
    path = pattern
    # Strip ^ anchor
    if path.startswith("^"):
        path = path[1:]
    # Strip trailing $ anchor (but not inside groups)
    if path.endswith("$"):
        path = path[:-1]
    # Strip trailing (\\?|$) or (\\?|) query-optional suffix
    path = re.sub(r"\(\\\?\|[^)]*\)$", "", path)
    # Replace regex escapes for /
    path = path.replace(r"\/", "/")

    # Replace [^/]+ segments with param names
    param_count = 0
    last_end = 0
    result_parts = []
    for m in re.finditer(r"\[\^/\]\+", path):
        prefix = path[last_end : m.start()]
        result_parts.append(prefix)
        param_count += 1
        # Build partial path up to this param for hint lookup
        partial = "".join(result_parts)
        name = _name_param(partial, None, param_count)
        result_parts.append(f"{{{{{name}}}}}")
        last_end = m.end()
    result_parts.append(path[last_end:])
    return "".join(result_parts)


def _extract_param_var(line: str, prefix: str, suffix: str | None) -> str | None:
    """Extract variable name assigned from a path-slice expression.

    Looks for: varname = parsed.path[len("PREFIX"):-len("SUFFIX")]
    or:        varname = parsed.path[len("PREFIX"):]
    """
    esc_prefix = re.escape(prefix)
    if suffix:
        esc_suffix = re.escape(suffix)
        m = re.search(
            rf"(\w+)\s*=\s*parsed\.path\[len\(\"{esc_prefix}\)\:-len\(\"{esc_suffix}\)\]",
            line,
        )
    else:
        m = re.search(
            rf"(\w+)\s*=\s*parsed\.path\[len\(\"{esc_prefix}\):",
            line,
        )
    return m.group(1) if m else None


def _startswith_endswith_path(line: str) -> tuple[str, str | None] | None:
    """Extract (templated_path, var_name) from startswith/endswith dispatch.

    Handles:
      startswith("/api/X/") and endswith("/Y")  -> ("/api/X/{{var}}/Y", "var")
      startswith("/api/X/")                     -> ("/api/X/{{var}}", "var")
    """
    sw_ew = re.search(
        r'parsed\.path\.startswith\("([^"]+)"\)\s+and\s+parsed\.path\.endswith\("([^"]+)"\)',
        line,
    )
    if sw_ew:
        prefix = sw_ew.group(1)
        suffix = sw_ew.group(2)
        if not prefix.startswith("/api/"):
            return None
        var = _extract_param_var(line, prefix, suffix)
        return (
            prefix.rstrip("/") + "/{{" + _name_param(prefix, var, 0) + "}}" + suffix,
            var,
        )

    sw = re.search(
        r'parsed\.path\.startswith\("([^"]+)"\)',
        line,
    )
    if sw:
        prefix = sw.group(1)
        if not prefix.startswith("/api/"):
            return None
        var = _extract_param_var(line, prefix, None)
        return (prefix + "{{" + _name_param(prefix, var, 0) + "}}", var)

    return None


# --------------------------------------------------------------------------
# Main extraction
# --------------------------------------------------------------------------


def extract_routes(source: str) -> list[dict]:
    """Parse dispatch chain for route strings.

    Handles:
      - Methods: do_GET, do_POST, do_DELETE, do_PATCH
      - Dispatch: parsed.path == "..." | re.match(...) | startswith/endswith
      - Prefix: if | elif
    """
    routes = []

    method_re = re.compile(r"^\s+def (do_GET|do_POST|do_DELETE|do_PATCH)\(self")
    path_eq_re = re.compile(r'^\s+(?:if|elif)\s+parsed\.path == "([^"]+)"')
    re_match_re = re.compile(r'^\s+(?:if|elif)\s+re\.match\(r"(.+?)", parsed\.path\):')
    path_in_re = re.compile(
        r'^\s+(?:if|elif)\s+parsed\.path in \("([^"]+)"(?:\s*,\s*"([^"]+)")?\):'
    )

    current_method = None
    in_do_method = False

    for line in source.split("\n"):
        m = method_re.match(line)
        if m:
            current_method = m.group(1)
            in_do_method = True
            continue

        if not in_do_method:
            continue

        if re.match(r"^\s+def \w+", line) and not line.startswith("        def "):
            in_do_method = False
            current_method = None
            continue

        method = current_method.replace("do_", "")

        # Pattern 1: parsed.path == "..."
        pm = path_eq_re.match(line)
        if pm:
            path = pm.group(1)
            routes.append(
                {
                    "method": method,
                    "path": path,
                    "type": "exact",
                }
            )
            continue

        # Pattern 2: parsed.path in ("a", "b") — multi-value tuple
        pim = path_in_re.match(line)
        if pim:
            for g in pim.groups():
                if g:
                    routes.append(
                        {
                            "method": method,
                            "path": g,
                            "type": "exact",
                        }
                    )
            continue

        # Pattern 3: re.match(r"...", parsed.path)
        rm = re_match_re.match(line)
        if rm:
            pattern = rm.group(1)
            path = _re_pattern_to_path(pattern)
            routes.append(
                {
                    "method": method,
                    "path": path,
                    "type": "template",
                }
            )
            continue

        # Pattern 4: startswith / endswith  (skip negative matches)
        if "not parsed.path.startswith" in line:
            continue
        result = _startswith_endswith_path(line)
        if result:
            templated_path, _ = result
            routes.append(
                {
                    "method": method,
                    "path": templated_path,
                    "type": "template",
                }
            )
            continue

    return routes


# --------------------------------------------------------------------------
# Postman collection builder
# --------------------------------------------------------------------------


def _path_segment_name(path: str) -> str:
    """Build a readable item name from a path."""
    # Strip params for naming
    name_path = re.sub(r"\{\{\w+\}\}", "", path)
    parts = [p for p in name_path.split("/") if p]
    name = " ".join(p.replace("_", " ").replace("-", " ").title() for p in parts)
    return name.strip() or "Root"


def to_postman_item(route: dict) -> dict:
    """Convert extracted route to Postman collection item."""
    method = route["method"]
    path = route["path"]

    request = {
        "method": method,
        "header": [
            {
                "key": "Authorization",
                "value": "Bearer {{session_token}}",
                "type": "text",
            }
        ],
        "url": {
            "raw": f"{BASE_URL}{path}",
            "host": [BASE_URL],
            "path": [p for p in path.split("/") if p],
        },
        "description": f"Route: {method} {path}",
    }

    if method in ("POST", "PUT", "PATCH"):
        request["body"] = {
            "mode": "raw",
            "raw": "{\n  // TODO: fill request body\n}",
            "options": {"raw": {"language": "json"}},
        }

    return {
        "name": _path_segment_name(path) or path,
        "request": request,
    }


def build_collection(routes: list[dict]) -> dict:
    """Build Postman collection dict, grouped by path prefix."""
    folders: dict[str, list[dict]] = {}
    ungrouped: list[dict] = []

    for route in routes:
        path = route["path"]
        parts = path.strip("/").split("/")
        if len(parts) >= 3:
            group_name = parts[1].replace("_", " ").replace("-", " ").title()
        elif len(parts) >= 2:
            group_name = parts[1].replace("_", " ").replace("-", " ").title()
        else:
            ungrouped.append(to_postman_item(route))
            continue

        folders.setdefault(group_name, []).append(to_postman_item(route))

    items = []
    for folder_name, folder_items in sorted(folders.items()):
        items.append(
            {
                "name": folder_name,
                "item": folder_items,
            }
        )
    items.extend(ungrouped)

    return {
        "info": {
            "name": COLLECTION_LABEL,
            "description": COLLECTION_DESCRIPTION,
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": items,
        "variable": [
            {
                "key": "base_url_dashboard",
                "value": "http://localhost:7070",
                "type": "string",
            },
            {
                "key": "session_token",
                "value": "",
                "type": "string",
            },
        ],
    }


def main():
    if not SERVER_PY.exists():
        print(f"ERROR: {SERVER_PY} not found", file=sys.stderr)
        sys.exit(1)

    source = SERVER_PY.read_text(encoding="utf-8")
    routes = extract_routes(source)

    # Deduplicate
    seen = set()
    unique = []
    for r in routes:
        key = (r["method"], r["path"])
        if key not in seen:
            seen.add(key)
            unique.append(r)

    print(f"Extracted {len(unique)} unique routes from {len(routes)} dispatch arms")

    collection = build_collection(unique)

    output = (
        Path(sys.argv[2])
        if len(sys.argv) > 2
        else Path(__file__).parent / "dashboard_7070.postman_collection.json"
    )
    output.write_text(json.dumps(collection, indent=2), encoding="utf-8")
    print(f"Written to {output}")


if __name__ == "__main__":
    main()
