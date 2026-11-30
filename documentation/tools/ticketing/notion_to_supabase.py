"""
One-shot migrator: Notion "Innerlight Full Governance tickets" DB -> Supabase.

Prereqs:
  - Supabase project created, schema.sql applied.
  - Secrets available via tools.secret_loader.get_secret (Keychain or env):
      NOTION_API_KEY          Notion integration token (with DB access)
      SUPABASE_URL            https://<ref>.supabase.co
      SUPABASE_SECRET_KEY    service_role key (NOT anon)
  - pip install requests

Usage:
  python tools/ticketing/notion_to_supabase.py             # dry run, prints plan
  python tools/ticketing/notion_to_supabase.py --apply     # actually writes

Safe to re-run: uses upsert on wq_id. Anomalies go to import_anomalies table.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from typing import Any

import requests

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from tools.secret_loader import get_secret  # noqa: E402

NOTION_DB_ID = "3424eebe-a4c1-802c-860a-faefa71e6627"
NOTION_VERSION = "2022-06-28"

CANONICAL_STATUSES = {"open", "closed", "blocked", "reopened"}

OWNER_TO_STAGE = {
    "product steward": "product_steward",
    "architect": "architect",
    "engineering": "engineering",
    "engineer": "engineering",
    "qa tester": "qa",
    "qa": "qa",
    "runtime truth keeper": "truth_keeper",
    "truth keeper": "truth_keeper",
    "distribution packager": "packager",
    "packager": "packager",
}

NOTE_FIELDS = {
    "success_criteria": "success_criteria",
    "constraints": "constraints",
    "admissibility_criteria": "admissibility",
    "admissibility_basis": "admissibility_basis",
    "failure_modes": "failure_modes",
    "evidence_required": "evidence",
    "notes": "note",
}


def _plain(prop: dict) -> str:
    """Flatten a Notion property value to a plain string."""
    if not prop:
        return ""
    t = prop.get("type")
    v = prop.get(t)
    if v is None:
        return ""
    if t in ("title", "rich_text"):
        return "".join(r.get("plain_text", "") for r in v).strip()
    if t == "select":
        return (v or {}).get("name", "") if isinstance(v, dict) else ""
    if t == "multi_select":
        return ",".join(x.get("name", "") for x in v)
    if t == "status":
        return (v or {}).get("name", "") if isinstance(v, dict) else ""
    if t == "date":
        return (v or {}).get("start", "") if isinstance(v, dict) else ""
    if t == "people":
        return ",".join(p.get("name", "") for p in v)
    if t == "checkbox":
        return "true" if v else "false"
    if t == "number":
        return str(v) if v is not None else ""
    return ""


def fetch_notion_pages(token: str) -> list[dict]:
    url = f"https://api.notion.com/v1/databases/{NOTION_DB_ID}/query"
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    out: list[dict] = []
    cursor: str | None = None
    while True:
        body: dict[str, Any] = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        r = requests.post(url, headers=headers, json=body, timeout=30)
        r.raise_for_status()
        data = r.json()
        out.extend(data.get("results", []))
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
        time.sleep(0.2)
    return out


def load_resolutions(path: str) -> dict[str, tuple[str, str]]:
    """Return {notion_page_id: (action, new_wq_id)}. action in {KEEP, RENAME, DROP}."""
    resolutions: dict[str, tuple[str, str]] = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pid = (row.get("notion_page_id") or "").strip()
            action = (row.get("ACTION") or "").strip().upper()
            new_id = (row.get("NEW_WQ_ID") or "").strip()
            if not pid or action not in {"KEEP", "RENAME", "DROP"}:
                continue
            if action == "RENAME" and not new_id:
                raise ValueError(f"RENAME row for {pid} has empty NEW_WQ_ID")
            resolutions[pid] = (action, new_id)
    return resolutions


def transform(page: dict, anomalies: list[dict], resolutions: dict[str, tuple[str, str]] | None = None) -> tuple[dict, list[dict], list[dict]] | None:
    """Return (ticket_row, note_rows, link_rows) or None if unusable."""
    props = page.get("properties", {})
    fields = {k: _plain(v) for k, v in props.items()}

    wq_id = fields.get("wq_id", "").strip()
    title = fields.get("title", "").strip()
    if not wq_id:
        anomalies.append({"wq_id": None, "field": "wq_id", "raw_value": title, "reason": "missing wq_id"})
        return None

    if resolutions and page.get("id") in resolutions:
        action, new_id = resolutions[page["id"]]
        if action == "DROP":
            anomalies.append({"wq_id": wq_id, "field": "resolution", "raw_value": page["id"], "reason": "dropped per resolution CSV"})
            return None
        if action == "RENAME":
            anomalies.append({"wq_id": wq_id, "field": "resolution", "raw_value": new_id, "reason": f"renamed from {wq_id} to {new_id} per resolution CSV"})
            wq_id = new_id

    raw_status = (fields.get("status") or "").strip()
    status_lc = raw_status.lower()
    if status_lc in CANONICAL_STATUSES:
        status = status_lc
    elif status_lc == "":
        status = "open"
    else:
        anomalies.append({"wq_id": wq_id, "field": "status", "raw_value": raw_status, "reason": "non-canonical status"})
        status = "open"

    owner_raw = (fields.get("primary_owner") or "").strip()
    stage = OWNER_TO_STAGE.get(owner_raw.lower(), "product_steward")
    if status == "closed":
        stage = "closed"

    created_at = (fields.get("date") or "").strip() or page.get("created_time")
    closed_at = page.get("last_edited_time") if status == "closed" else None

    metadata = {
        "signal": fields.get("signal", ""),
        "source": fields.get("source", ""),
        "supporting_roles": [r.strip() for r in (fields.get("supporting_roles") or "").split(",") if r.strip()],
        "imported_from_notion_at": page.get("last_edited_time"),
        "notion_page_id": page.get("id"),
    }

    ticket_row = {
        "wq_id": wq_id,
        "title": title or wq_id,
        "description": fields.get("goal", "") or None,
        "priority": fields.get("priority", "") or None,
        "stage": stage,
        "status": status,
        "current_owner": owner_raw.lower() or None,
        "created_at": created_at or None,
        "closed_at": closed_at,
        "metadata": metadata,
    }

    note_rows: list[dict] = []
    for nfield, kind in NOTE_FIELDS.items():
        body = (fields.get(nfield) or "").strip()
        if body:
            note_rows.append({"wq_id": wq_id, "author": "notion_import", "kind": kind, "body": body})

    link_rows: list[dict] = []
    depends = (fields.get("depends_on") or "").strip()
    if depends:
        for dep in [d.strip().strip("[]") for d in depends.replace(";", ",").split(",") if d.strip().strip("[]")]:
            link_rows.append({"from_id": wq_id, "to_id": dep, "kind": "depends_on"})

    return ticket_row, note_rows, link_rows


class Supabase:
    def __init__(self, url: str, key: str):
        self.url = url.rstrip("/")
        self.headers = {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        }

    def upsert(self, table: str, rows: list[dict], on_conflict: str | None = None) -> None:
        if not rows:
            return
        params = {"on_conflict": on_conflict} if on_conflict else {}
        headers = dict(self.headers)
        if on_conflict:
            headers["Prefer"] = "resolution=merge-duplicates,return=minimal"
        for i in range(0, len(rows), 500):
            chunk = rows[i : i + 500]
            r = requests.post(f"{self.url}/rest/v1/{table}", headers=headers, params=params, json=chunk, timeout=60)
            if r.status_code >= 300:
                raise RuntimeError(f"Supabase {table} insert failed {r.status_code}: {r.text[:500]}")

    def insert(self, table: str, rows: list[dict]) -> None:
        self.upsert(table, rows, on_conflict=None)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Write to Supabase (otherwise dry run).")
    ap.add_argument("--resolutions", help="Path to duplicate resolution CSV.")
    args = ap.parse_args()

    resolutions = load_resolutions(args.resolutions) if args.resolutions else {}
    if resolutions:
        print(f"Loaded {len(resolutions)} resolutions from {args.resolutions}")

    notion_token = get_secret("NOTION_API_KEY")
    sb_url = get_secret("SUPABASE_URL")
    sb_key = get_secret("SUPABASE_SECRET_KEY")
    if not notion_token:
        print("ERROR: NOTION_API_KEY not available via tools.secret_loader.", file=sys.stderr)
        return 2
    if args.apply and (not sb_url or not sb_key):
        print("ERROR: SUPABASE_URL / SUPABASE_SECRET_KEY required with --apply.", file=sys.stderr)
        return 2

    print(f"Fetching Notion pages from DB {NOTION_DB_ID} ...")
    pages = fetch_notion_pages(notion_token)
    print(f"  fetched {len(pages)} pages")

    tickets: list[dict] = []
    notes: list[dict] = []
    links: list[dict] = []
    anomalies: list[dict] = []
    skipped = 0
    for p in pages:
        res = transform(p, anomalies, resolutions)
        if res is None:
            skipped += 1
            continue
        t, n, l = res
        tickets.append(t)
        notes.extend(n)
        links.extend(l)

    valid_ids = {t["wq_id"] for t in tickets}
    bad_links = [l for l in links if l["to_id"] not in valid_ids]
    for l in bad_links:
        anomalies.append({"wq_id": l["from_id"], "field": "depends_on", "raw_value": l["to_id"], "reason": "dependency target not in migrated tickets"})
    links = [l for l in links if l["to_id"] in valid_ids]

    print(f"  transformed: {len(tickets)} tickets, {len(notes)} notes, {len(links)} links")
    print(f"  anomalies:   {len(anomalies)}    skipped (no wq_id): {skipped}    bad links filtered: {len(bad_links)}")

    seen: dict[str, int] = {}
    for t in tickets:
        seen[t["wq_id"]] = seen.get(t["wq_id"], 0) + 1
    remaining_dupes = {k: v for k, v in seen.items() if v > 1}
    if remaining_dupes:
        print(f"\nABORT: {len(remaining_dupes)} wq_ids still have duplicates after resolution:")
        for k, v in sorted(remaining_dupes.items()):
            print(f"  {k}: {v} rows")
        return 3

    if not args.apply:
        print("\nDRY RUN — sample ticket:")
        if tickets:
            print(json.dumps(tickets[0], indent=2, default=str))
        print("\nRe-run with --apply to write to Supabase.")
        return 0

    sb = Supabase(sb_url, sb_key)
    print("Writing tickets ...")
    sb.upsert("tickets", tickets, on_conflict="wq_id")
    print("Writing notes ...")
    sb.insert("ticket_notes", notes)
    print("Writing links ...")
    sb.upsert("ticket_links", links, on_conflict="from_id,to_id,kind")
    print("Writing anomalies ...")
    sb.insert("import_anomalies", anomalies)
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
